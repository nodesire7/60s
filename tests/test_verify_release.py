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


if __name__ == "__main__":
    unittest.main()
