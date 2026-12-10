"""The Design panel's model (panel/model.js, run in node): colors and contrast, captions, the
panel's place, search, and the Markdown parser. And the page: no inline script, files
referred to relatively, no innerHTML, no network use."""
import json
import re
import shutil
import subprocess
import unittest

import fixture

PANEL = fixture.PLUGIN / "panel"


def node(expr: str):
    """The JSON value of <expr>, evaluated in node after model.js."""
    exe = shutil.which("node")
    if not exe:
        raise unittest.SkipTest("node isn't installed")
    src = (PANEL / "model.js").read_text() + f"\nconsole.log(JSON.stringify({expr}));"
    r = subprocess.run([exe, "-e", src], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


MODEL = {"name": "x", "themes": [{"id": "light", "name": "Light"}], "readme": "", "cover": None, "sections": [], "problems": [],
         "color": [{"name": "bg", "group": "Surfaces", "value": {"light": "#ffffff"}, "usage": ""},
                   {"name": "text", "group": "Text", "value": {"light": "#1c2326"}, "usage": "Body text"},
                   {"name": "subtle", "group": "Text", "value": {"light": "#a9b0b3"}, "usage": ""},
                   {"name": "primary", "group": "Brand", "value": {"light": "#3f6f4a"}, "usage": ""},
                   {"name": "on-primary", "group": "Text", "value": {"light": "#ffffff"}, "usage": ""}],
         "type": {"families": {"sans": "Lato, Arial, sans-serif"}, "fonts": [{"family": "Own", "path": "f.woff2"}],
                  "groups": [{"name": "Text", "styles": [{"name": "body", "family": "Lato, Arial, sans-serif", "fontSize": "16px"},
                                                        {"name": "mono", "family": "ui-monospace, monospace", "fontSize": "1rem"},
                                                        {"name": "own", "family": "Own, serif"}]}]},
         "spacing": [{"name": "space-1", "value": "4px", "usage": ""}], "radius": [], "shadow": [], "blur": [], "container": [],
         "other": [], "components": [{"name": "Button", "group": "Actions", "summary": "The primary action"}],
         "assets": [], "files": [{"path": "README.md", "bytes": 10}]}


class ColorTests(unittest.TestCase):
    def test_parse_and_hex(self):
        self.assertEqual(node('[hex("#abc"), hex("#12345680"), hex("rgb(255 0 0 / 50%)"), hex("hsl(120, 100%, 25%)"), hex("white"), hex("oklch(0.7 0.1 240)")]'),
                         ["#AABBCC", "#12345680", "#FF000080", "#008000", "#FFFFFF", ""])

    def test_contrast(self):
        self.assertEqual(node('[ratioText(contrast("#000", "#fff")), ratioText(contrast("#777", "#fff")), ratioText(contrast("#fff", "#fff")), contrast("oklch(1 0 0)", "#fff")]'),
                         ["21:1", "4.4:1", "1:1", None])

    def test_readability(self):
        m = json.dumps(MODEL["color"])
        got = node(f'[{m}].map((c) => c.map((t) => readability(c, "light", t)))[0]')
        self.assertIsNone(got[0])                                     # bg isn't text
        self.assertEqual((got[1]["on"], got[1]["ok"]), ("bg", True))
        self.assertEqual((got[2]["on"], got[2]["ok"], got[2]["text"]), ("bg", False, "2.1:1"))
        self.assertIsNone(got[3])
        self.assertEqual(got[4]["on"], "primary")                     # on-<x> is read on <x>


class CaptionTests(unittest.TestCase):
    def test_sizes_and_captions(self):
        self.assertEqual(node('[bytes(512), bytes(1421), bytes(24255), bytes(3 * 1024 * 1024), bytes(-1)]'),
                         ["512 B", "1 KB", "24 KB", "3 MB", ""])
        self.assertEqual(node('[shadowCaption("0 1px 2px #1c23260f"), shadowCaption("0 4px 12px 2px rgba(0, 0, 0, 0.2), 0 1px 1px #000"), shadowCaption("none")]'),
                         ["0, 1 · 2px   6%", "0, 4 · 12px +2   20%", "none"])
        self.assertEqual(node('[splitUnit("4px"), splitUnit("1.5rem"), splitUnit("auto"), toPx("2rem"), toPx("50%")]'),
                         [["4", "px"], ["1.5", "rem"], ["auto", ""], 32, None])
        self.assertEqual(node('[fontChip({family: "\\"Source Sans 3\\", sans-serif", fontSize: "56px"}), fontChip({family: "", fontSize: "1rem"})]'),
                         ["Source Sans 3 · 56", "inherited · 1rem"])

    def test_google_families(self):
        self.assertEqual(node(f"googleFamilies({json.dumps(MODEL)})"), ["Lato"])


class PlaceTests(unittest.TestCase):
    def test_hash(self):
        self.assertEqual(node('[parseHash("#colors"), parseHash("card:Primary%20button;ds=design%2FFernwood;copy=two"), parseHash("#;ds=%E0%A4%A"), parseHash("#Bad!")]'),
                         [{"section": "colors", "card": "", "root": None, "copy": ""},
                          {"section": "", "card": "Primary button", "root": "design/Fernwood", "copy": "two"},
                          {"section": "", "card": "", "root": None, "copy": ""}, {"section": "", "card": "", "root": None, "copy": ""}])
        self.assertEqual(node('[stateOf({section: "colors"}, "a", false), stateOf({card: "A b"}, "design/x", true), stateOf({card: "x".repeat(300)}, "r", true).length, stateOf({section: "assets"}, "r", false, "two")]'),
                         ["colors", "card:A%20b;ds=design%2Fx", 200, "assets;copy=two"])

    def test_sections(self):
        got = node(f"sections({json.dumps(MODEL)})")
        self.assertEqual([s["id"] for s in got], ["overview", "colors", "typography", "spacing", "components", "files"])
        self.assertEqual(got[-1], {"id": "files", "label": "Files", "count": 1})

    def test_search(self):
        got = node(f'search({json.dumps(MODEL)}, "TEXT")')
        self.assertEqual([(h["section"], h["label"]) for h in got], [("colors", "text")])
        self.assertEqual([h["section"] for h in node(f'search({json.dumps(MODEL)}, "primary")')], ["colors", "colors", "components"])
        self.assertEqual(node(f'search({json.dumps(MODEL)}, "  ")'), [])

    def test_links(self):
        self.assertEqual(node('[linkTarget("https://example.com/a"), linkTarget("#color"), linkTarget("../notes.md#x", "design/Fernwood/components"), '
                              'linkTarget("javascript:alert(1)"), linkTarget("data:text/html,x"), linkTarget("//evil.example"), linkTarget("/etc/passwd"), '
                              'linkTarget("../../x", "a"), linkTarget(".git/config", "a"), linkTarget("a%2e%2e/b%5cc", "")]'),
                         [{"url": "https://example.com/a"}, {"anchor": "color"}, {"file": "design/Fernwood/notes.md"},
                          None, None, None, None, None, None, None])
        self.assertEqual(node('[tokenRef("bg"), tokenRef("--bg"), tokenRef("var(--brand-deep)"), tokenRef("a b"), tokenRef("color.brand.leaf")]'),
                         ["bg", "bg", "brand-deep", None, "color.brand.leaf"])


class MarkdownTests(unittest.TestCase):
    def md(self, text):
        return node(f"markdown({json.dumps(text)})")

    def test_blocks(self):
        got = self.md("# Title\n\nLead line\nwraps.\n\n## Color\n\n- one\n- two\n  - nested\n\n3. c\n4. d\n\n---\n\n> quoted\n")
        self.assertEqual([b["t"] for b in got], ["h", "p", "h", "ul", "ol", "hr", "quote"])
        self.assertEqual(got[1]["c"], [{"t": "text", "v": "Lead line wraps."}])
        self.assertEqual(got[3]["items"][1][1]["t"], "ul")
        self.assertEqual(got[4]["start"], 3)

    def test_code_and_tables(self):
        got = self.md("```css\n.a { color: red; }\n```\n\n| Token | Value |\n| --- | :-: |\n| `bg` | white \\| snow |\n")
        self.assertEqual(got[0], {"t": "code", "lang": "css", "text": ".a { color: red; }"})
        self.assertEqual(got[1]["align"], ["", "center"])
        self.assertEqual(got[1]["rows"][0], [[{"t": "code", "v": "bg"}], [{"t": "text", "v": "white | snow"}]])

    def test_inline(self):
        got = node('inline("a **b `c`** _d_ *e* snake_case_name [f](g.md) ![h](i.svg) <https://x.example> \\\\*j\\\\*")')
        self.assertEqual(got, [
            {"t": "text", "v": "a "}, {"t": "strong", "c": [{"t": "text", "v": "b "}, {"t": "code", "v": "c"}]},
            {"t": "text", "v": " "}, {"t": "em", "c": [{"t": "text", "v": "d"}]}, {"t": "text", "v": " "},
            {"t": "em", "c": [{"t": "text", "v": "e"}]}, {"t": "text", "v": " snake_case_name "},
            {"t": "link", "href": "g.md", "c": [{"t": "text", "v": "f"}]}, {"t": "text", "v": " "},
            {"t": "img", "src": "i.svg", "alt": "h"}, {"t": "text", "v": " "},
            {"t": "link", "href": "https://x.example", "c": [{"t": "text", "v": "https://x.example"}]},
            {"t": "text", "v": " *j*"}])

    def test_comments_and_html_stay_text(self):
        got = self.md("<!-- @generated\nby a tool -->\n<script>alert(1)</script>\n")
        self.assertEqual(got, [{"t": "p", "c": [{"t": "text", "v": "<script>alert(1)</script>"}]}])

    def test_unclosed_marks(self):
        self.assertEqual(node('inline("2 * 3 and **open")'), [{"t": "text", "v": "2 * 3 and **open"}])


class PageTests(unittest.TestCase):
    def test_no_inline_script_and_relative_files(self):
        html = (PANEL / "index.html").read_text()
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        self.assertNotRegex(html, r"\son[a-z]+=")
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertNotRegex(ref, r"^(/|[a-z]+:)", ref)
            self.assertTrue((PANEL / ref).is_file(), ref)

    def test_no_network_use_and_no_innerHTML(self):
        for f in PANEL.glob("*.js"):
            text = f.read_text()
            for word in ("fetch(", "XMLHttpRequest", "WebSocket", "innerHTML", "outerHTML", "insertAdjacentHTML",
                         "document.write", "eval(", "new Function"):
                self.assertNotIn(word, text, f"{f.name} uses {word}")

    def test_messages_from_the_parent_only(self):
        tgjs = (PANEL / "tg.js").read_text()
        self.assertIn("e.source !== window.parent", tgjs)
        self.assertIn('send("fullscreen"', tgjs)

    def test_scripts_parse(self):
        exe = shutil.which("node")
        if not exe:
            raise unittest.SkipTest("node isn't installed")
        for f in PANEL.glob("*.js"):
            r = subprocess.run([exe, "--check", str(f)], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, f"{f.name}: {r.stderr}")


if __name__ == "__main__":
    unittest.main()
