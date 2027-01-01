"""Regression coverage for narrowly recognized Cloudflare edge additions."""
import hashlib
import unittest

from verify_release import CF_AGENT_META, matches_public_digest, normalize_public_html

HTML = b"<html><head><title>Daily</title></head><body>2026-12-25 news</body></html>"
SCRIPT = (
    b"<script>window.__CF$cv$params={r:'0123456789abcdef',t:'MTIzNA==',"
    b"u:'0123456789abcdef0123456789abcdef',ut:'test_token-123',i:60};"
    b"(function(){if(!document.body)return;var l=window.location,o;try{o=new URL(l.origin).origin}"
    b"catch(e){try{o=new URL(new URL(l.href).origin).origin}catch(e){o=''}}"
    b"var u='/cdn-cgi/challenge-platform/scripts/precursor/main.js?ray=0123456789abcdef',"
    b"s=document.createElement('script');s.src=o?new URL(u,o).href:u;"
    b"document.head.appendChild(s);})();</script>"
)
HASH = hashlib.sha256(HTML).hexdigest()
INJECTED = HTML.replace(b"</head>", CF_AGENT_META + b"</head>").replace(
    b"</body>", SCRIPT + b"</body>"
)


class PublicVerifierTests(unittest.TestCase):
    def check(self, payload, name="index.html"):
        return matches_public_digest(name, payload, HASH)

    def test_raw(self):
        self.assertTrue(self.check(HTML))

    def test_both_cloudflare_additions(self):
        self.assertEqual(normalize_public_html(INJECTED), HTML)
        self.assertTrue(self.check(INJECTED))
        self.assertTrue(self.check(INJECTED, "60s.html"))

    def test_either_addition_alone(self):
        self.assertTrue(self.check(HTML.replace(b"</head>", CF_AGENT_META + b"</head>")))
        self.assertTrue(self.check(HTML.replace(b"</body>", SCRIPT + b"</body>")))

    def test_stale_news_still_fails(self):
        self.assertFalse(self.check(INJECTED.replace(b"2026-12-25", b"2026-12-24")))

    def test_altered_script_still_fails(self):
        self.assertFalse(self.check(INJECTED.replace(b"document.head.appendChild(s);", b"alert(1);")))
        self.assertFalse(self.check(INJECTED.replace(b"?ray=0123456789abcdef", b"?ray=ffffffffffffffff")))

    def test_unknown_script_still_fails(self):
        self.assertFalse(self.check(INJECTED.replace(b"</body>", b"<script>extra()</script></body>")))

    def test_modified_metadata_still_fails(self):
        self.assertFalse(self.check(INJECTED.replace(b'content="GET"', b'content="POST"')))

    def test_duplicate_metadata_still_fails(self):
        self.assertFalse(self.check(INJECTED.replace(CF_AGENT_META, CF_AGENT_META * 2)))

    def test_non_html_still_strict(self):
        for path in ("60s.mp3", "60s.webp", "zhihu_daily_news.xml", "build-manifest.json", "data-date.txt"):
            self.assertFalse(self.check(INJECTED, path))
            self.assertTrue(self.check(HTML, path))


class MediaPropagationTests(unittest.TestCase):
    def test_mismatch_diagnostics_only_allowlisted_headers(self):
        import verify_release as v
        from unittest.mock import patch, MagicMock
        resp = MagicMock()
        resp.status = 200
        resp.read.return_value = b"old"
        resp.headers = {"CF-Cache-Status":"HIT", "Age":"60", "ETag":"old-etag",
                        "Set-Cookie":"secret", "Authorization":"secret"}
        cm = MagicMock()
        cm.__enter__.return_value = resp
        with patch.object(v.urllib.request,"urlopen",return_value=cm) as op:
            path, err = v.check(("60s.mp3", v.digest(b"new")))
        self.assertEqual(path,"60s.mp3")
        self.assertIn(v.digest(b"old"),err)
        self.assertIn(v.digest(b"new"),err)
        self.assertIn('"bytes": 3',err)
        self.assertIn('"Age": "60"',err)
        self.assertNotIn("secret",err)
        self.assertEqual(op.call_args.args[0].full_url,v.BASE+"60s.mp3")

    def test_probe_uses_unique_keys_and_never_changes_canonical(self):
        import verify_release as v
        from unittest.mock import patch,MagicMock
        response=MagicMock()
        response.status=200
        response.read.return_value=b"new"
        response.headers={}
        cm=MagicMock();cm.__enter__.return_value=response
        item=("60s.webp",v.digest(b"new"))
        with patch.object(v.urllib.request,"urlopen",return_value=cm) as op:
            self.assertEqual(v.check(item,True),("60s.webp",None))
            self.assertEqual(v.check(item,True),("60s.webp",None))
            self.assertEqual(v.check(item),("60s.webp",None))
        urls=[x.args[0].full_url for x in op.call_args_list]
        self.assertTrue(urls[0].startswith(v.BASE+"60s.webp?gbt_verify="))
        self.assertNotEqual(urls[0],urls[1])
        self.assertEqual(urls[2],v.BASE+"60s.webp")

    def test_classification_never_counts_pending_as_strict_pass(self):
        import verify_release as v
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import json
        files={p:"hash" for p in v.FILES|{"build-manifest.json","data-date.txt"}}
        with TemporaryDirectory() as d:
            p=Path(d)/"purge.json"
            with patch.object(v,"expected",return_value=files),patch.object(v,"verify",return_value=["60s.webp"]):
                self.assertEqual(v.main(["--attempts","1"]),1)
                self.assertEqual(v.main(["--classify","--media-purge-list",str(p)]),2)
                self.assertEqual(json.loads(p.read_text()),{"files":[v.BASE+"60s.webp"]})
            with patch.object(v,"expected",return_value=files),patch.object(v,"verify",return_value=["60s.mp3","data-date.txt"]):
                self.assertEqual(v.main(["--classify","--media-purge-list",str(p)]),1)
                self.assertFalse(p.exists())
            with patch.object(v,"expected",return_value=files),patch.object(v,"verify",return_value=[]):
                self.assertEqual(v.main(["--classify","--media-purge-list",str(p)]),0)
                self.assertFalse(p.exists())

    def test_probe_selects_only_media(self):
        import verify_release as v
        from unittest.mock import patch
        files={p:"hash" for p in v.FILES|{"build-manifest.json","data-date.txt"}}
        with patch.object(v,"expected",return_value=files),patch.object(v,"verify",return_value=[]) as test:
            self.assertEqual(v.main(["--probe-media","--attempts","7"]),0)
            self.assertEqual(set(test.call_args.args[0]),v.MEDIA)
            self.assertTrue(test.call_args.args[2])

    def test_retries_recheck_entire_set_and_fail_closed(self):
        import verify_release as v
        from unittest.mock import patch
        files={"60s.mp3":"a","data-date.txt":"b"}
        count={"60s.mp3":0,"data-date.txt":0}
        def check(item,probe):
            count[item[0]]+=1
            return item[0],("mismatch" if item[0]=="60s.mp3" and count[item[0]]<4 else None)
        with patch.object(v,"check",side_effect=check),patch.object(v.time,"sleep") as sleep:
            self.assertEqual(v.verify(files,7),[])
            self.assertEqual(count,{"60s.mp3":4,"data-date.txt":4})
            self.assertEqual([x.args[0] for x in sleep.call_args_list],[5,10,20])
        with patch.object(v,"check",side_effect=lambda item,probe:(item[0],"mismatch")),patch.object(v.time,"sleep"):
            self.assertEqual(set(v.verify(files,7)),set(files))


if __name__ == "__main__":
    unittest.main()
