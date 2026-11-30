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
