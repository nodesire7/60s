"""Persistent SQLite cache and shared rate-limit guard for the public 60s API."""
import json
import os
import re
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests


def _db_path(value):
    path = Path(value) if value else Path(os.environ.get("RUNNER_TOOL_CACHE", tempfile.gettempdir())) / "60s-api-cache" / "cache.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect(path):
    db = sqlite3.connect(str(path), timeout=15)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=15000")
    db.execute("CREATE TABLE IF NOT EXISTS response_cache (cache_key TEXT PRIMARY KEY, fetched_at REAL NOT NULL, data_date TEXT NOT NULL, payload TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS api_state (state_key TEXT PRIMARY KEY, state_value REAL NOT NULL)")
    return db


def _get(db, key):
    row = db.execute("SELECT state_value FROM api_state WHERE state_key=?", (key,)).fetchone()
    return float(row[0]) if row else 0.0


def _set(db, key, value):
    db.execute(
        "INSERT INTO api_state(state_key,state_value) VALUES(?,?) "
        "ON CONFLICT(state_key) DO UPDATE SET state_value=excluded.state_value",
        (key, float(value)),
    )


def _retry_after(response, default_seconds):
    value = response.headers.get("Retry-After")
    if not value:
        return default_seconds
    try:
        return max(1, min(3600, int(value.strip())))
    except (TypeError, ValueError):
        try:
            target = parsedate_to_datetime(value)
            if target.tzinfo is None:
                target = target.replace(tzinfo=timezone.utc)
            return max(1, min(3600, int((target - datetime.now(timezone.utc)).total_seconds())))
        except Exception:
            return default_seconds


def _static_envelope(record):
    """Accept the upstream documented dated JSON, not arbitrary API bodies."""
    if not isinstance(record, dict):
        return None
    try:
        date = record["date"]
        if not isinstance(date, str) or datetime.strptime(date, "%Y-%m-%d").date().isoformat() != date:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    news = record.get("news")
    if not isinstance(news, list) or len(news) != 15 or any(not isinstance(item, str) for item in news):
        return None
    news = [re.sub(r"^\s*\d+[、.．]\s*", "", item).strip() for item in news]
    if any(not item for item in news) or len(set(news)) != 15:
        return None
    tip = record.get("tip")
    if not isinstance(tip, str) or not tip.strip():
        return None
    return {"code": 200, "data": {"date": date, "news": news, "tip": tip.strip()}}


def fetch_cached_json(
    sources, today, logger, normalize, db_path=None, cache_ttl=300,
    min_interval=60, default_cooldown=600, request_get=requests.get,
    static_json=False,
):
    """Cache today's response; a 429 blocks all mirrors in this shared upstream family."""
    path = _db_path(db_path)
    # The documented static origin/CDN family is a distinct production
    # service, not a runtime fallback to evade the dynamic API's limit.
    family = "vikiboss-60s-static" if static_json else "vikiboss-60s"
    cache_key = ("daily-static:" if static_json else "daily-news:") + today
    cooldown_key = family + ":blocked-until"
    request_key = family + ":last-request"
    now = time.time()

    with _connect(path) as db:
        row = db.execute(
            "SELECT fetched_at,payload FROM response_cache WHERE cache_key=?", (cache_key,)
        ).fetchone()
        if row and now - float(row[0]) <= cache_ttl:
            try:
                payload = json.loads(row[1])
                data = payload.get("data") if isinstance(payload, dict) else None
                if (isinstance(payload, dict) and payload.get("code") == 200
                        and isinstance(data, dict) and data.get("date") == today
                        and (not static_json or _static_envelope(data) is not None)
                        and normalize(data)):
                    logger.info("60s API cache HIT; upstream request skipped")
                    return payload, "ok"
            except (TypeError, ValueError):
                logger.warning("Invalid cached response; never reuse it")

        blocked_until = _get(db, cooldown_key)
        if blocked_until > now:
            logger.warning(f"60s API shared cooldown active for {int(blocked_until-now)}s; all mirrors skipped")
            return None, "stale"

        wait = min_interval - (now - _get(db, request_key))
        if wait > 0:
            logger.info(f"60s API minimum request interval active for {int(wait)}s")
            return None, "stale"

        _set(db, request_key, now)
        db.commit()

    headers = {
        "User-Agent": "GBT-60s/1.0 (+https://github.com/nodesire7/60s)",
        "Accept": "application/json",
    }
    saw_stale = False

    for index, (name, url) in enumerate(sources):
        if index:
            # A secondary mirror is only a transport/5xx failover, not another
            # hourly poll. Space fallback attempts by at least 60 seconds.
            time.sleep(min(60, max(1, min_interval)))
            with _connect(path) as db:
                if _get(db, cooldown_key) > time.time():
                    logger.warning("Shared upstream cooldown activated; stop fallback requests")
                    return None, "stale"
                _set(db, request_key, time.time())
                db.commit()

        logger.info(f"Requesting public source: {name}")
        try:
            response = request_get(url, headers=headers, timeout=(5, 15))
        except requests.RequestException as exc:
            logger.warning(f"{name} transport error: {exc}")
            continue

        if response.status_code == 429:
            cooldown = _retry_after(response, default_cooldown)
            with _connect(path) as db:
                _set(db, cooldown_key, time.time() + cooldown)
                db.commit()
            logger.warning(f"{name} HTTP 429; honor Retry-After/cooldown {cooldown}s; do not fan out to mirrors")
            return None, "stale"

        if static_json and response.status_code == 404:
            logger.info(f"{name} daily file not yet published; wait for next scheduled poll")
            return None, "stale"

        if response.status_code >= 500:
            logger.warning(f"{name} HTTP {response.status_code}; try next configured source")
            continue
        if response.status_code != 200:
            logger.warning(f"{name} HTTP {response.status_code}; stop fallback")
            return None, "error"

        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning(f"{name} invalid JSON: {exc}")
            return None, "error"

        if static_json:
            payload = _static_envelope(payload)
        if not isinstance(payload, dict) or payload.get("code") != 200:
            logger.warning(f"{name} returned unexpected API envelope")
            return None, "error"

        data = normalize(payload.get("data") or {})
        if not data:
            logger.warning(f"{name} returned incomplete data")
            return None, "error"
        if data.get("date") != today:
            logger.info(f"{name} data date {data.get('date')}; waiting for today's release")
            return None, 'stale'

        with _connect(path) as db:
            db.execute(
                "INSERT INTO response_cache(cache_key,fetched_at,data_date,payload) VALUES(?,?,?,?) "
                "ON CONFLICT(cache_key) DO UPDATE SET fetched_at=excluded.fetched_at,data_date=excluded.data_date,payload=excluded.payload",
                (cache_key, time.time(), today, json.dumps(payload, ensure_ascii=False)),
            )
            _set(db, cooldown_key, 0)
            db.commit()

        logger.info(f"{name} response cached for {cache_ttl}s")
        return payload, "ok"

    return None, "stale" if saw_stale else "error"
