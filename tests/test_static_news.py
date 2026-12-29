import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import requests
from api_fetch_cache import fetch_cached_json
import sixty_seconds_daily as daily
from test_api_fetch_cache import FakeResponse


class StaticNewsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "cache.sqlite3")
        self.sources = [("static", "https://static.example/2026-12-29.json"), ("cdn", "https://cdn.example/2026-12-29.json")]
        self.today = "2026-12-29"
        self.record = {"date": self.today, "news": [f"测试新闻 {i}" for i in range(15)], "tip": "测试微语"}
        self.logger = logging.getLogger("static")
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, *responses):
        def get(url, **kwargs):
            self.calls.append(url)
            res = responses[len(self.calls)-1]
            if isinstance(res, Exception):
                raise res
            return res
        return fetch_cached_json(self.sources, self.today, self.logger,
            daily.normalize_api_data, self.db, static_json=True, request_get=get)

    def test_exact_dated_record_and_cache(self):
        result, state = self.fetch(FakeResponse(200, self.record))
        self.assertEqual(state, "ok")
        self.assertEqual(result["data"]["news"], self.record["news"])
        self.assertEqual(daily.normalize_api_data(result["data"])["weiyu"], self.record["tip"])
        self.assertEqual(self.fetch(), (result, "ok"))
        self.assertEqual(self.calls, [self.sources[0][1]])

    def test_missing_404_waits_without_fanout(self):
        self.assertEqual(self.fetch(FakeResponse(404)), (None, "stale"))
        self.assertEqual(len(self.calls), 1)

    def test_forbidden_does_not_fan_out(self):
        self.assertEqual(self.fetch(FakeResponse(403)), (None, "error"))
        self.assertEqual(len(self.calls), 1)

    def test_429_honors_shared_cooldown(self):
        self.assertEqual(self.fetch(FakeResponse(429, headers={"Retry-After": "600"})), (None, "stale"))
        self.assertEqual(self.fetch(), (None, "stale"))
        self.assertEqual(len(self.calls), 1)

    def test_stale_never_publishes(self):
        self.record["date"]="2026-12-28"
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"stale"))
        self.assertEqual(len(self.calls), 1)

    def test_incomplete_never_publishes(self):
        self.record["news"].pop()
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"error"))

    def test_duplicate_never_publishes(self):
        self.record["news"][1]="2、"+self.record["news"][0]
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"error"))

    def test_non_string_never_publishes(self):
        self.record["news"][1] = {"title": "invalid"}
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"error"))

    def test_missing_tip_never_publishes(self):
        self.record.pop("tip")
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"error"))

    def test_invalid_date_rejected(self):
        self.record["date"]="2026-02-30"
        self.assertEqual(self.fetch(FakeResponse(200,self.record)), (None,"error"))

    def test_dynamic_envelope_not_accepted_as_static(self):
        self.assertEqual(self.fetch(FakeResponse(200,{"code":200,"data":self.record})), (None,"error"))

    @patch("api_fetch_cache.time.sleep")
    def test_transport_failover(self,sleep):
        self.assertEqual(self.fetch(requests.ConnectionError("network"), FakeResponse(200,self.record))[1],"ok")
        self.assertEqual(self.calls,[x[1] for x in self.sources])
        sleep.assert_called_once_with(60)

    @patch("api_fetch_cache.time.sleep")
    def test_5xx_failover(self,sleep):
        self.assertEqual(self.fetch(FakeResponse(503),FakeResponse(200,self.record))[1],"ok")
        self.assertEqual(self.calls,[x[1] for x in self.sources])

    @patch("sixty_seconds_daily.run_command")
    @patch("sixty_seconds_daily.fetch_data_from_api",return_value=(None,"error"))
    def test_no_automatic_scraper_or_old_xml(self,fetch,cmd):
        self.assertEqual(daily.scrape_zhihu_and_generate_rss(),"no_data")
        cmd.assert_not_called()

    def test_daily_entrypoint_same_headlines_rss_and_html(self):
        result,state=self.fetch(FakeResponse(200,self.record))
        data=daily.normalize_api_data(result["data"])
        with patch.object(daily,"fetch_data_from_api",return_value=(data,"ok")), patch.object(daily,"BASE_DIR",self.tmp.name), patch.object(daily,"HTML_PATH",str(Path(self.tmp.name)/"60s.html")), patch.object(daily,"resolve_lunar_info",return_value=("丙午年","马","冬月廿一")):
            self.assertEqual(daily.scrape_zhihu_and_generate_rss(),"ok")
            self.assertEqual(daily.read_xml_data_date(str(Path(self.tmp.name)/"zhihu_daily_news.xml")),self.today)
            html=(Path(self.tmp.name)/"60s.html").read_text()
            rss=(Path(self.tmp.name)/"zhihu_daily_news.xml").read_text()
            for headline in self.record["news"]:
                self.assertIn(headline,html)
                self.assertIn(headline,rss)

if __name__=="__main__":
    unittest.main()
