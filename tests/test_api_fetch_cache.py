import logging
import tempfile
import unittest
from pathlib import Path

from api_fetch_cache import fetch_cached_json


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        return self._payload


class ApiCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "cache.sqlite3")
        self.sources = [("primary", "https://primary.example/api"), ("mirror", "https://mirror.example/api")]
        self.today = "2026-12-07"
        self.normalize = lambda value: value if value.get("news") else None
        self.logger = logging.getLogger("api-cache-test")

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_is_cached(self):
        calls = []
        payload = {"code": 200, "data": {"date": self.today, "news": ["headline"]}}
        def get(url, **kwargs):
            calls.append(url)
            return FakeResponse(200, payload)
        first, state = fetch_cached_json(self.sources, self.today, self.logger, self.normalize, self.db, request_get=get)
        second, state2 = fetch_cached_json(self.sources, self.today, self.logger, self.normalize, self.db, request_get=lambda *a, **k: self.fail("unexpected cache miss"))
        self.assertEqual((state, state2), ("ok", "ok"))
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)

    def test_429_stops_mirrors_and_persists_cooldown(self):
        calls = []
        def get(url, **kwargs):
            calls.append(url)
            return FakeResponse(429, headers={"Retry-After": "600"})
        result, state = fetch_cached_json(self.sources, self.today, self.logger, self.normalize, self.db, request_get=get)
        self.assertIsNone(result)
        self.assertEqual(state, "stale")
        self.assertEqual(calls, [self.sources[0][1]])
        result2, state2 = fetch_cached_json(self.sources, self.today, self.logger, self.normalize, self.db, request_get=lambda *a, **k: self.fail("unexpected cooldown request"))
        self.assertIsNone(result2)
        self.assertEqual(state2, "stale")

    def test_forbidden_response_is_not_retried(self):
        result, state = fetch_cached_json(self.sources, self.today, self.logger, self.normalize, self.db, request_get=lambda *a, **k: FakeResponse(403))
        self.assertIsNone(result)
        self.assertEqual(state, "error")


    def test_stale_response_stops_without_mirror_fanout(self):
        calls = []
        stale_payload = {"code": 200, "data": {"date": "2026-12-06", "news": ["yesterday"]}}

        def get(url, **kwargs):
            calls.append(url)
            return FakeResponse(200, stale_payload)

        result, state = fetch_cached_json(
            self.sources, self.today, self.logger, self.normalize, self.db,
            request_get=get,
        )
        self.assertIsNone(result)
        self.assertEqual(state, "stale")
        self.assertEqual(calls, [self.sources[0][1]])


if __name__ == "__main__":
    unittest.main()
