"""The Design panel's handler: finding design systems, reading Claude's export and DTCG files
as one model, and the file action's refusals."""
import base64
import io
import json
import unittest

import fixture

from tinyguy import pluginapi as api  # noqa: E402
from tgdesign import common, handle  # noqa: E402

WEB = {"login": "pat@example.com", "unix": "pat", "role": "member", "session": {"name": "web", "label": "web", "tmux": "claude-web"},
       "settings": {}, "agents": [{"id": "claude", "label": "Claude Code"}]}


def call(request, context=WEB, status=0):
    out = io.StringIO()
    code = handle.main(io.StringIO(json.dumps({"api": 1, "plugin": {"id": "design-system", "version": "1.0.0"},
                                               "request": request, "context": context})), out)
    assert code == status, code
    return json.loads(out.getvalue())


class FindTests(unittest.TestCase):
    def test_finds_both_formats(self):
        ans = call({"action": "find", "copy": "web"})
        self.assertFalse(ans["partial"])
        self.assertEqual(ans["systems"], [
            {"root": "tokens", "format": "dtcg", "name": "web"},
            {"root": "app/brand.tokens.json", "format": "dtcg", "name": "brand"},
            {"root": "design/Fernwood", "format": "claude", "name": "Fernwood"},
        ])

    def test_none(self):
        self.assertEqual(call({"action": "find", "copy": "api"}), {"systems": [], "partial": False})

    def test_copy_checked(self):
        for copy in ("nope", "../web", "", None, "shop"):
            self.assertIn("error", call({"action": "find", "copy": copy}), copy)

    def test_copies(self):
        self.assertEqual(call({"action": "copies"}), {"copies": ["web"], "group": False})
        shop = {**WEB, "session": {"name": "shop", "label": "Shop", "tmux": "claude-shop"}}
        self.assertEqual(call({"action": "copies"}, shop), {"copies": ["one", "two"], "group": True})
        self.assertEqual(call({"action": "copies"}, {**WEB, "session": None}), {"copies": [], "group": False})


class ClaudeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = call({"action": "load", "copy": "web", "root": "design/Fernwood"})

    def color(self, name):
        return next(t for t in self.m["color"] if t["name"] == name)

    def test_name_and_themes(self):
        self.assertEqual((self.m["name"], self.m["format"], self.m["root"]), ("Fernwood", "claude", "design/Fernwood"))
        self.assertEqual(self.m["themes"], [{"id": "light", "name": "Light"}, {"id": "dark", "name": "Dark"}])

    def test_colors(self):
        self.assertEqual(self.color("bg"), {"name": "bg", "group": "Surfaces", "value": {"light": "#fbfaf7", "dark": "#14171a"},
                                            "usage": "Page background."})
        self.assertEqual(self.color("primary")["value"], {"light": "#3f6f4a", "dark": "#3f6f4a"})      # an alias
        self.assertEqual(self.color("primary")["group"], "Brand")
        self.assertEqual(self.color("border")["value"], {"light": "#e3e0d8", "dark": "#eef1f2"})     # an alias in one theme
        self.assertEqual(self.color("text")["group"], "Text")
        names = [t["name"] for t in self.m["color"]]
        for gone in ("ghost", "loop-a", "loop-b"):
            self.assertNotIn(gone, names)
        self.assertIn("ghost: the alias {nowhere} names no token", self.m["problems"])
        self.assertTrue(any("refers back to itself" in p for p in self.m["problems"]))

    def test_other_families(self):
        self.assertEqual(self.m["spacing"], [{"name": "space-1", "value": "4px", "usage": "Icon gap."},
                                             {"name": "space-2", "value": "4px", "usage": ""}])
        self.assertEqual(self.m["radius"][0]["value"], "6px")
        self.assertEqual(self.m["shadow"][0]["value"], "0 1px 2px #00000014")
        self.assertEqual(self.m["other"], [{"name": "motion", "tokens": [{"name": "fast", "value": "120ms", "usage": ""}]}])

    def test_type(self):
        t = self.m["type"]
        self.assertEqual(t["families"]["serif"], "Merriweather, Georgia, serif")
        self.assertEqual(t["fonts"], [{"family": "Fernwood Sans", "path": "design/Fernwood/fonts/fernwood.woff2", "weight": "400", "style": "normal"}])
        display = t["groups"][0]["styles"][0]
        self.assertEqual((display["name"], display["family"], display["fontSize"], display["fontWeight"]),
                         ("display", "Merriweather, Georgia, serif", "48px", "700"))

    def test_components(self):
        cover = self.m["cover"]
        self.assertEqual((cover["name"], cover["height"], cover["path"]), ("Cover", 320, "design/Fernwood/components/Cover/preview.html"))
        b = next(c for c in self.m["components"] if c["name"] == "Button")
        self.assertEqual((b["group"], b["height"], b["width"], b["subtitle"]), ("Actions", 120, 400, "Primary and quiet"))
        self.assertEqual(b["summary"], "The primary action on a page. One per view.")
        plain = next(c for c in self.m["components"] if c["name"] == "Plain")
        self.assertEqual((plain["height"], plain["group"]), (240, ""))

    def test_assets(self):
        g = self.m["assets"][0]
        self.assertEqual((g["group"], g["tile"]), ("Icons", "l"))
        self.assertEqual(g["files"], [{"name": "leaf.svg", "path": "design/Fernwood/assets/Icons/leaf.svg", "type": "image/svg+xml", "bytes": 77}])
        self.assertIn("Line icons", g["readme"])
        self.assertIn("assets: assets/Icons/gone.svg is listed but isn't in the folder", self.m["problems"])

    def test_texts_and_files(self):
        self.assertTrue(self.m["readme"].startswith("# Fernwood"))
        self.assertEqual([(s["title"], s["path"]) for s in self.m["sections"]], [("Writing", "design/Fernwood/notes.md")])
        paths = [f["path"] for f in self.m["files"]]
        self.assertIn("design/Fernwood/api/tokens.md", paths)
        self.assertIn("design/Fernwood/tokens.json", paths)

    def test_root_checked(self):
        for root in ("../api", "/etc", "design/.hidden", "design", "leak"):
            self.assertIn("error", call({"action": "load", "copy": "web", "root": root}), root)


class DtcgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = call({"action": "load", "copy": "web", "root": "tokens"})
        cls.one = call({"action": "load", "copy": "web", "root": "app/brand.tokens.json"})

    def color(self, m, name):
        return next(t for t in m["color"] if t["name"] == name)

    def test_themes_from_file_names(self):
        self.assertEqual(self.m["themes"], [{"id": "dark", "name": "Dark"}, {"id": "light", "name": "Light"}])
        self.assertEqual(self.color(self.m, "surface")["value"], {"dark": "#101418", "light": "#ffffff"})
        self.assertEqual(self.color(self.m, "ink")["value"], {"dark": "oklch(0.7 0.1 240)", "light": "#101418"})

    def test_colors_and_aliases(self):
        leaf = self.color(self.m, "leaf")
        self.assertEqual((leaf["group"], leaf["value"]["light"]), ("brand", "#336699"))
        action = self.color(self.m, "action")
        self.assertEqual((action["value"]["dark"], action["usage"]), ("#336699", "Buttons and links."))

    def test_dimensions_type_shadow_other(self):
        self.assertEqual(self.m["spacing"], [{"name": "sm", "value": "8px", "usage": ""}, {"name": "md", "value": "16px", "usage": ""}])
        self.assertEqual(self.m["radius"], [{"name": "card", "value": "0.5rem", "usage": ""}])
        self.assertEqual(self.m["type"]["families"], {"font.body": '"Source Sans 3", sans-serif'})
        body = self.m["type"]["groups"][0]
        self.assertEqual(body["name"], "text")
        self.assertEqual({k: body["styles"][0][k] for k in ("name", "family", "fontSize", "lineHeight", "fontWeight")},
                         {"name": "body", "family": '"Source Sans 3", sans-serif', "fontSize": "16px", "lineHeight": "1.5", "fontWeight": "400"})
        self.assertEqual(self.m["shadow"], [{"name": "raised", "value": "0px 2px 4px 0px #00000033", "usage": ""}])
        self.assertEqual(self.m["other"], [{"name": "duration", "tokens": [{"name": "motion.quick", "value": "150ms", "usage": ""}]}])
        self.assertEqual(self.m["problems"], [])

    def test_broken_and_circular_aliases(self):
        names = [t["name"] for t in self.one["color"]]
        self.assertEqual(names, ["a", "b"])
        self.assertEqual(self.color(self.one, "b")["value"], {"default": "#123456"})
        self.assertIn("color.broken: the alias {color.missing} names no token", self.one["problems"])
        self.assertTrue(any("refers back to itself" in p for p in self.one["problems"]))
        self.assertEqual(self.one["themes"], [{"id": "default", "name": "Value"}])

    def test_color_objects(self):
        self.assertEqual(common.color({"colorSpace": "srgb", "components": [1, 0, 0], "alpha": 0.5}), "#ff000080")
        self.assertEqual(common.color({"colorSpace": "display-p3", "components": [1, 0.5, 0]}), "color(display-p3 1 0.5 0)")
        self.assertEqual(common.color({"colorSpace": "hsl", "components": [120, 50, 40], "alpha": 0.8}), "hsl(120 50% 40% / 0.8)")
        self.assertEqual(common.color({"colorSpace": "srgb", "components": [0, 0, 0], "hex": "#000000"}), "#000000")
        self.assertIsNone(common.color({"colorSpace": "srgb", "components": [0, 0]}))


class CardMarkerTests(unittest.TestCase):
    def test_ds_card(self):
        self.assertEqual(common.ds_card('<!-- @dsCard height=320 width="960px" group=\'Forms\' subtitle="A, b" floor=2 page=x -->'),
                         {"height": 320, "width": 960, "group": "Forms", "subtitle": "A, b", "floor": 2, "page": "x"})
        self.assertEqual(common.ds_card("<!-- nothing -->"), {})
        self.assertEqual(common.ds_card("<!-- @dsCard height=-5 width=big -->"), {})


class FileTests(unittest.TestCase):
    def test_reads(self):
        ans = call({"action": "file", "copy": "web", "path": "design/Fernwood/assets/Icons/leaf.svg"})
        self.assertEqual((ans["ok"], ans["type"]), (True, "image/svg+xml"))
        self.assertEqual(base64.b64decode(ans["data"]).decode(), fixture.LEAF)

    def test_preview_is_a_page_with_tokens_and_theme(self):
        ans = call({"action": "file", "copy": "web", "path": "design/Fernwood/components/Button/preview.html"})
        html = base64.b64decode(ans["data"]).decode()
        self.assertEqual(ans["type"], "text/html")
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertIn('<link rel="stylesheet" href="../../tokens.css">', html)
        self.assertIn("data-theme", html)
        self.assertTrue(html.endswith('<!-- @dsCard group="Actions" height=120 width=400 subtitle="Primary and quiet" -->\n<button>Plant</button>\n'))
        plain = call({"action": "file", "copy": "web", "path": "design/Fernwood/components/Plain/preview.html"})
        self.assertEqual(base64.b64decode(plain["data"]).decode(), "<p>no marker</p>\n")

    def test_refusals(self):
        for path in ("../api/x", "/etc/passwd", ".git/config", "design/../package.json", "design//Fernwood/README.md",
                     "design\\Fernwood\\README.md", "design/Fernwood/./README.md", "leak", "nothing.txt", "design",
                     "", None, 5, "a\0b", "x" * 2000):
            ans = call({"action": "file", "copy": "web", "path": path})
            self.assertIn("error", ans, repr(path))
            self.assertNotIn("data", ans)

    def test_another_copy_or_none(self):
        for copy in ("../web", "nope", None, "shop"):
            self.assertIn("error", call({"action": "file", "copy": copy, "path": "package.json"}), copy)

    def test_size_limit(self):
        from tgdesign import files
        big = fixture.write(fixture.WEB / "big.bin", b"")
        with open(big, "wb") as f:
            f.truncate(files.MAX_BYTES + 1)
        try:
            self.assertEqual(call({"action": "file", "copy": "web", "path": "big.bin"}), {"error": "that file is larger than 15 MiB"})
        finally:
            big.unlink()

    def test_unknown_action(self):
        self.assertEqual(call({"action": "nope"}, status=2), {"error": "not a call this plugin knows"})


class FitTests(unittest.TestCase):
    def test_fits_under_the_budget(self):
        m = common.empty("x", "claude", "")
        m["readme"] = "a" * 50000
        m["sections"] = [{"title": str(i), "path": f"{i}.md", "markdown": "b" * 20000} for i in range(20)]
        m["files"] = [{"path": f"f{i}" * 20, "bytes": i} for i in range(500)]
        out = common.fit(m, 100 * 1024)
        self.assertLessEqual(common.size(out), 100 * 1024)
        self.assertTrue(out["cut"])


if __name__ == "__main__":
    unittest.main()
