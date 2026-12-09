"""upstream.Upstream: the site's requests, sent to 127.0.0.1:<port> as the edge web server sends them."""
import unittest

import fixture  # noqa: F401

from stub_site import CSS, Site
from tgshots.upstream import Upstream


class UpstreamTests(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.addCleanup(self.site.close)
        self.up = Upstream("web-pat.example.com", self.site.port)

    def test_targets(self):
        t = self.up.target
        self.assertEqual(t("https://web-pat.example.com/x?y=1"), (self.site.port, "web-pat.example.com"))
        self.assertEqual(t("http://WEB-PAT.example.com/"), (self.site.port, "web-pat.example.com"))
        self.assertEqual(t("http://127.0.0.1:5173/@vite/client"), (5173, ""))
        self.assertEqual(t("http://localhost:8080/"), (8080, ""))
        self.assertIsNone(t("https://web-pat.example.com:8443/"))
        self.assertIsNone(t("https://fonts.example.net/a.woff2"))
        self.assertIsNone(t("http://127.0.0.1/"))
        self.assertIsNone(t("http://evil.example/?u=web-pat.example.com"))

    def test_another_copys_site(self):
        other = Site()
        self.addCleanup(other.close)
        up = Upstream("web-pat.example.com", self.site.port, others={"API-pat.example.com": other.port})
        self.assertEqual(up.target("https://api-pat.example.com/v1"), (other.port, "api-pat.example.com"))
        status, _, body = up.fetch("https://api-pat.example.com/", "GET", {}, None)
        self.assertEqual(status, 200)
        self.assertIn(b"host=api-pat.example.com", body)
        self.assertEqual(other.requests[-1]["headers"]["X-Forwarded-Host"], "api-pat.example.com")

    def test_the_edge_headers(self):
        status, hdrs, body = self.up.fetch("https://web-pat.example.com/?a=1", "GET", {"Accept": "text/html"}, None)
        self.assertEqual(status, 200)
        self.assertIn(b"host=web-pat.example.com", body)
        self.assertIn(b"proto=https", body)
        r = self.site.requests[-1]
        self.assertEqual(r["path"], "/?a=1")
        self.assertEqual(r["headers"]["X-Forwarded-Host"], "web-pat.example.com")
        # the edge's Content-Security-Policy, in place of the site's own
        self.assertEqual([v for k, v in hdrs if k.lower() == "content-security-policy"], ["upgrade-insecure-requests"])
        self.assertFalse(any(k.lower() in ("content-length", "transfer-encoding", "connection") for k, _ in hdrs))

    def test_gzip_is_decoded(self):
        status, hdrs, body = self.up.fetch("https://web-pat.example.com/style.css", "GET", {}, None)
        self.assertEqual((status, body), (200, CSS))
        self.assertFalse(any(k.lower() == "content-encoding" for k, _ in hdrs))

    def test_post_body_and_redirect(self):
        status, _, body = self.up.fetch("https://web-pat.example.com/echo", "POST", {"Content-Type": "text/plain"}, b"hello")
        self.assertEqual((status, body), (200, b"hello"))
        status, hdrs, _ = self.up.fetch("https://web-pat.example.com/login", "GET", {}, None)
        self.assertEqual(status, 302)       # the browser follows it, and keeps the cookie
        self.assertIn(("Location", "/"), hdrs)
        self.assertIn(("Set-Cookie", "sid=abc; Path=/; HttpOnly"), hdrs)

    def test_localhost_keeps_its_host(self):
        self.up.fetch(f"http://localhost:{self.site.port}/", "GET", {}, None)
        r = self.site.requests[-1]
        self.assertEqual(r["headers"]["Host"], f"127.0.0.1:{self.site.port}")
        self.assertNotIn("X-Forwarded-Host", r["headers"])

    def test_a_dev_server_that_refuses_the_host(self):
        self.site.vite = True
        status, _, body = self.up.fetch("https://web-pat.example.com/", "GET", {}, None)
        self.assertEqual(status, 200)
        self.assertIn(f"host=127.0.0.1:{self.site.port}".encode(), body)
        self.assertTrue(self.up.proxy_host)
        self.site.requests.clear()
        self.up.fetch("https://web-pat.example.com/app.js", "GET", {}, None)
        self.assertEqual(len(self.site.requests), 1)     # asked once: the run keeps the local host

    def test_proxy_host_from_the_start(self):
        up = Upstream("web-pat.example.com", self.site.port, proxy_host=True)
        up.fetch("https://web-pat.example.com/", "GET", {}, None)
        self.assertEqual(self.site.requests[-1]["headers"]["Host"], f"127.0.0.1:{self.site.port}")

    def test_event_streams_and_other_hosts_are_refused(self):
        with self.assertRaisesRegex(OSError, "event stream"):
            self.up.fetch("https://web-pat.example.com/events", "GET", {}, None)
        with self.assertRaisesRegex(OSError, "not the copy's site"):
            self.up.fetch("https://example.net/", "GET", {}, None)

    def test_a_site_that_isnt_running(self):
        up = Upstream("web-pat.example.com", self.site.port)
        self.site.close()
        with self.assertRaises(OSError):
            up.fetch("https://web-pat.example.com/", "GET", {}, None)


if __name__ == "__main__":
    unittest.main()
