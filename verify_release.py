"""Strict local and public release verification, standard library only."""
import argparse
import hashlib
import json
import re
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = "https://60s.gbtgame.me/"
FILES = {"60s.mp3", "60s.webp", "60s.html", "index.html", "zhihu_daily_news.xml"}
MEDIA = {"60s.mp3", "60s.webp"}
CACHE_HEADERS = ("CF-Cache-Status", "Cache-Status", "Age", "ETag", "Last-Modified",
                 "Content-Encoding", "Cache-Control", "CF-Ray", "X-Cache", "Via")
# Maximum 7 attempts; the existing first 3 attempts still wait 5 and 10 seconds.
RETRY_DELAYS = (5, 10, 20, 40, 60, 60)

def digest(data):
    return hashlib.sha256(data).hexdigest()


# Cloudflare AI Search and browser detection add these exact, non-content
# elements at the edge. Restrict the fallback to the observed signatures;
# any other changed bytes (including unknown scripts or stale news) fail.
HTML_FILES = {"index.html", "60s.html"}
CF_AGENT_META = (
    b'<meta name="agent:instructions" content="Use this search API to find relevant content across this site with keywords or natural-language queries, instead of crawling individual pages. Results are returned in Markdown.">'
    b'<meta name="agent:endpoint" content="https://60s.gbtgame.me/.well-known/search?q={query}">'
    b'<meta name="agent:method" content="GET">'
    b'<meta name="agent:documentation" content="https://developers.cloudflare.com/ai-search/how-to/search-for-agents/">'
)
CF_BROWSER_SCRIPT = re.compile(
    re.escape(b"<script>window.__CF$cv$params={r:'")
    + rb"(?P<ray>[0-9a-f]{16})"
    + rb"',t:'[A-Za-z0-9+/=]{1,128}',u:'[0-9a-f]{32}',ut:'[A-Za-z0-9_-]{1,1024}',i:60"
    + re.escape(b"};(function(){if(!document.body)return;var l=window.location,o;try{o=new URL(l.origin).origin}catch(e){try{o=new URL(new URL(l.href).origin).origin}catch(e){o=''}}var u='/cdn-cgi/challenge-platform/scripts/precursor/main.js?ray=")
    + rb"(?P=ray)"
    + re.escape(b"',s=document.createElement('script');s.src=o?new URL(u,o).href:u;document.head.appendChild(s);})();</script>")
    + rb"(?=</body>)"
)


def normalize_public_html(data):
    head_start = data.find(b"<head>")
    head_end = data.find(b"</head>")
    if 0 <= head_start < head_end and data.count(CF_AGENT_META) == 1:
        start = data.find(CF_AGENT_META)
        if head_start < start < head_end:
            data = data[:start] + data[start + len(CF_AGENT_META):]
    matches = list(CF_BROWSER_SCRIPT.finditer(data))
    if len(matches) == 1:
        match = matches[0]
        if 0 <= data.find(b"<body") < match.start() and data.find(b"</body>") == match.end():
            data = data[:match.start()] + data[match.end():]
    return data


def matches_public_digest(path, data, expected_hash):
    if digest(data) == expected_hash:
        return True
    if path in HTML_FILES:
        return digest(normalize_public_html(data)) == expected_hash
    return False


def expected(today=False):
    m = json.loads(Path("build-manifest.json").read_text())
    date = Path("data-date.txt").read_text().strip()
    if m["date"] != date or set(m["files"]) != FILES:
        raise ValueError("Invalid manifest")
    # The manifest date alone is not enough: verify that the RSS actually
    # contains news for the same date, preventing stale XML from being
    # published with a freshly-written data-date.txt.
    import re
    import xml.etree.ElementTree as ET
    root = ET.parse("zhihu_daily_news.xml").getroot()
    item = root.find(".//item")
    if item is None:
        raise ValueError("RSS contains no items")
    title = item.findtext("title") or ""
    description = item.findtext("description") or ""
    pub_date = item.findtext("pubDate") or ""
    rss_date = None
    for value in (description, title):
        match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", value)
        if match:
            rss_date = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3))).date().isoformat()
            break
    if rss_date is None:
        match = re.search(r"(\d{1,2})月(\d{1,2})日", title)
        if match:
            year = datetime.now(timezone(timedelta(hours=8))).year
            rss_date = datetime(year, int(match.group(1)), int(match.group(2))).date().isoformat()
    if rss_date is None and pub_date:
        from email.utils import parsedate_to_datetime
        rss_date = parsedate_to_datetime(pub_date).date().isoformat()
    if rss_date != date:
        raise ValueError(f"RSS date mismatch: {rss_date!r} != manifest date {date!r}")
    if today and date != datetime.now(timezone(timedelta(hours=8))).date().isoformat():
        raise ValueError("Daily data is stale: " + date)
    files = dict(m["files"])
    for p, h in files.items():
        if digest(Path(p).read_bytes()) != h:
            raise ValueError("Local mismatch: " + p)
    for p in ("build-manifest.json", "data-date.txt"):
        files[p] = digest(Path(p).read_bytes())
    return files

def check(item, probe=False):
    p, h = item
    try:
        # Only the readiness probe uses a unique cache key. The final public
        # check always fetches the real canonical URL, including its cache.
        url = BASE + p
        if probe:
            url += "?gbt_verify=" + h[:16] + "-" + uuid.uuid4().hex
        req = urllib.request.Request(url,
            headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
            if r.status != 200 or not matches_public_digest(p, data, h):
                details = {
                    "expected": h, "actual": digest(data), "bytes": len(data),
                    "status": r.status,
                    "cache": {k: r.headers.get(k) for k in CACHE_HEADERS
                              if r.headers.get(k) is not None},
                }
                return p, "SHA256/HTTP mismatch " + json.dumps(details, ensure_ascii=True)
        return p, None
    except Exception as e:
        return p, str(e)


def verify(files, attempts=3, probe=False):
    """Recheck all selected files together; never pool successes across rounds."""
    prefix = "PROBE " if probe else ""
    for attempt in range(attempts):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda item: check(item, probe), files.items()))
        failed = []
        for p, error in results:
            print(prefix + ("FAIL" if error else "PASS"), p, error or "", flush=True)
            if error:
                failed.append(p)
        if not failed:
            return []
        if attempt + 1 < attempts:
            delay = RETRY_DELAYS[attempt]
            print(f"{prefix}retry in {delay}s ({attempt + 2}/{attempts})", flush=True)
            time.sleep(delay)
    return failed


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", action="store_true")
    parser.add_argument("--attempts", type=int, choices=range(1, 8), default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe-media", action="store_true",
                      help="Check current media bytes via fresh cache keys before purge; not public acceptance")
    mode.add_argument("--classify", action="store_true",
                      help="Exit 2 only if all non-media files match but media fail; not public acceptance")
    parser.add_argument("--media-purge-list", type=Path,
                        help="With --classify, write only the failed media URLs as a Cloudflare purge payload")
    args = parser.parse_args(argv)
    if args.media_purge_list and not args.classify:
        parser.error("--media-purge-list requires --classify")
    if args.media_purge_list:
        args.media_purge_list.unlink(missing_ok=True)
    files = expected(args.today)
    if args.probe_media:
        files = {p: h for p, h in files.items() if p in MEDIA}
    failed = verify(files, args.attempts, args.probe_media)
    if not failed:
        return 0
    if args.classify and set(failed) <= MEDIA:
        if args.media_purge_list:
            args.media_purge_list.write_text(json.dumps({"files": [BASE + p for p in sorted(failed)]}))
        print("MEDIA_PENDING: public release metadata and non-media match; strict media verification still failed", flush=True)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
