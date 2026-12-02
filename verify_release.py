"""Strict local and public release verification, standard library only."""
import argparse
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timezone, timedelta

BASE = "https://60s.gbtgame.me/"
FILES = {"60s.mp3", "60s.webp", "60s.html", "index.html", "zhihu_daily_news.xml"}

def digest(data):
    return hashlib.sha256(data).hexdigest()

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
        match = re.search(r"(\\d{4})年(\\d{1,2})月(\\d{1,2})日", value)
        if match:
            rss_date = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3))).date().isoformat()
            break
    if rss_date is None:
        match = re.search(r"(\\d{1,2})月(\\d{1,2})日", title)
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

def check(item):
    p, h = item
    try:
        req = urllib.request.Request(BASE + p + "?verify=" + h + "&nonce=" + str(time.time_ns()),
            headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=10) as r:
            if digest(r.read()) != h:
                raise ValueError("SHA256 mismatch")
        return p, None
    except Exception as e:
        return p, str(e)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", action="store_true")
    parser.add_argument("--attempts", type=int, choices=(1, 2, 3), default=3)
    args = parser.parse_args()
    files = expected(args.today)
    for attempt in range(args.attempts):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(check, files.items()))
        failed = []
        for p, error in results:
            print("FAIL" if error else "PASS", p, error or "", flush=True)
            if error:
                failed.append(p)
        if not failed:
            return 0
        if attempt + 1 < args.attempts:
            time.sleep(5 * (attempt + 1))
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
