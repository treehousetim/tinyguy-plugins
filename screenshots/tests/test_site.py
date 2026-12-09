"""site.py: which copy's site tg-shot looks at, and the page's address."""
import unittest
from pathlib import Path

import fixture

from tgshots import site
from tgshots.site import SiteError


def no_dev(copy):
    return {}


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.home = fixture.TMP / "resolve-home"
        self.web = fixture.copy("web", self.home)
        fixture.copy("shop-PROJ-1", self.home)

    def resolve(self, copy="", env=None, cwd=None, dev=no_dev):
        return site.resolve(copy, env or {}, cwd or self.home, self.home, dev)

    def test_the_copy_of_the_folder(self):
        (self.web / "src").mkdir(exist_ok=True)
        env = {"COPY_WEB_PORT": "18010", "COPY_WEB_URL": "https://web-pat.example.com"}
        s = self.resolve(env=env, cwd=self.web / "src")
        self.assertEqual((s.copy, s.port, s.url, s.host, s.proxy_host),
                         ("web", 18010, "https://web-pat.example.com", "web-pat.example.com", False))

    def test_a_named_copy(self):
        env = {"COPY_SHOP_PROJ_1_PORT": "18020", "COPY_SHOP_PROJ_1_URL": "https://shop-proj-1-pat.example.com",
               "COPY_WEB_PORT": "18010", "COPY_WEB_URL": "https://web-pat.example.com",
               "COPY_DOCS_PORT": "x", "COPY_DOCS_URL": "https://docs-pat.example.com",
               "PORT": "18010", "SITE_URL": "https://web-pat.example.com"}
        s = self.resolve("shop-PROJ-1", env, cwd=self.web)
        self.assertEqual((s.copy, s.port, s.host), ("shop-PROJ-1", 18020, "shop-proj-1-pat.example.com"))
        self.assertEqual(s.others, {"web-pat.example.com": 18010})

    def test_the_terminals_own_port(self):
        s = self.resolve(env={"PORT": "18010", "SITE_URL": "https://web-pat.example.com"}, cwd=self.web)
        self.assertEqual((s.copy, s.port), ("web", 18010))
        s = self.resolve(env={"PORT": "18030", "SITE_URL": "https://docs-pat.example.com"}, cwd=Path("/"))
        self.assertEqual((s.copy, s.port, s.host), ("", 18030, "docs-pat.example.com"))

    def test_dev_env_when_the_environment_hasnt_it(self):
        asked = []

        def dev(copy):
            asked.append(copy)
            return {"PORT": "18040", "SITE_URL": "https://web-pat.example.com", "SITE_HOST": "web-pat.example.com",
                    "COPY_API_PORT": "18050", "COPY_API_URL": "https://api-pat.example.com"}
        s = self.resolve("web", dev=dev)
        self.assertEqual((s.port, asked, s.others), (18040, ["web"], {"api-pat.example.com": 18050}))

    def test_refusals(self):
        with self.assertRaisesRegex(SiteError, "which copy"):
            self.resolve(cwd=Path("/"))
        with self.assertRaisesRegex(SiteError, "no copy called 'nope'"):
            self.resolve("nope")
        with self.assertRaisesRegex(SiteError, "hasn't been turned on yet"):
            self.resolve("web")
        with self.assertRaisesRegex(SiteError, "isn't a copy's name"):
            self.resolve("../etc")
        with self.assertRaisesRegex(SiteError, "isn't a port"):
            self.resolve("web", {"COPY_WEB_PORT": "x", "COPY_WEB_URL": "https://web-pat.example.com"})

    def test_proxy_host_from_the_repositorys_file(self):
        (self.web / ".tinyguy.toml").write_text('[serve]\ncommand = "npm run dev"\nproxy_host = true\n')
        self.addCleanup((self.web / ".tinyguy.toml").unlink)
        s = self.resolve("web", {"COPY_WEB_PORT": "18010", "COPY_WEB_URL": "https://web-pat.example.com"})
        self.assertTrue(s.proxy_host)


class PageTests(unittest.TestCase):
    s = site.Site("web", 18010, "https://web-pat.example.com", "web-pat.example.com", False, {})

    def test_paths_and_addresses(self):
        u = lambda p: site.page_url(self.s, p)     # noqa: E731
        self.assertEqual(u("/"), "https://web-pat.example.com/")
        self.assertEqual(u("/a/b?c=1#d"), "https://web-pat.example.com/a/b?c=1#d")
        self.assertEqual(u("https://web-pat.example.com/x"), "https://web-pat.example.com/x")
        self.assertEqual(u("http://127.0.0.1:18010/y?z"), "https://web-pat.example.com/y?z")
        self.assertEqual(u("http://localhost:18010"), "https://web-pat.example.com/")
        for bad in ("login", "https://example.net/", "http://127.0.0.1:9999/", "/a b", "/a\nb"):
            with self.assertRaises(SiteError, msg=bad):
                u(bad)

    def test_copy_key(self):
        self.assertEqual(site.copy_key("web-PROJ-116"), "WEB_PROJ_116")
        self.assertEqual(site.copy_key("my.site"), "MY_SITE")


if __name__ == "__main__":
    unittest.main()
