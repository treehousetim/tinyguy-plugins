"""The tests' Tiny Guy and home folder: imported by every test module before the plugin's code.

pluginapi reads Tiny Guy's machine files from paths in the environment; this points them at a
temporary folder (removed when the tests end), with the plugin installed and on. The home
folder holds made-up design systems (no real brand's material):

    ~/projects/web                    a copy (a git checkout)
      design/Fernwood/                exported from Claude's Design System type: tokens.json
                                      (Light and Dark), manifest.json, README.md, notes.md,
                                      tokens.css, components/Cover and components/Button,
                                      assets/Icons, api/tokens.md (generated)
      tokens/                         DTCG files: base.tokens.json, light.tokens.json, dark.tokens.json
      app/brand.tokens.json           one DTCG file, with a broken and a circular alias
      node_modules/kit/x.tokens.json  skipped
      a/b/c/d/e/f/g/deep.tokens.json  deeper than the walk goes
      leak                            a link to a file outside the copy
    ~/projects/api                    a copy with no design system
    ~/projects/shop/{one,two}         a group's copies
    <tmp>/secret.txt                  outside every copy

Tiny Guy's checkout: $TINYGUY_CORE, else ../tinyguy beside this repository. Without one,
every test module is skipped.
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = Path(os.environ.get("TINYGUY_CORE") or REPO.parent / "tinyguy").resolve()
if not (CORE / "lib" / "tinyguy" / "pluginapi.py").is_file():
    raise unittest.SkipTest(f"no Tiny Guy checkout with plugin API 1 at {CORE} (set TINYGUY_CORE)")

TMP = Path(tempfile.mkdtemp(prefix="tinyguy-design-system-tests-")).resolve()
atexit.register(shutil.rmtree, TMP, True)
CONFIG = TMP / "config.toml"
STATE = TMP / "plugins.json"
PLUGINS = TMP / "plugins"
HOME = TMP / "home"
WEB = HOME / "projects" / "web"
DS = WEB / "design" / "Fernwood"
for d in ("projects.d", "groups.d", "lists"):
    (TMP / d).mkdir()
(PLUGINS / "design-system").mkdir(parents=True)
(PLUGINS / "design-system" / "1.0.0").symlink_to(PLUGIN)
(PLUGINS / "design-system" / "current").symlink_to("1.0.0")

ENV = {"TINYGUY_CORE": str(CORE), "TINYGUY_CONFIG": str(CONFIG), "TINYGUY_PLUGINS_STATE": str(STATE),
       "TINYGUY_PLUGINS_DIR": str(PLUGINS), "TINYGUY_PROJECTS_D": str(TMP / "projects.d"),
       "TINYGUY_GROUPS_D": str(TMP / "groups.d"), "TINYGUY_MACHINE_CONFIG": str(TMP / "none.toml"),
       "TINYGUY_LISTS_DIR": str(TMP / "lists"), "HOME": str(HOME)}
os.environ.update(ENV)
sys.path[:0] = [str(PLUGIN / "lib"), str(CORE / "lib")]

CONFIG.write_text('domain = "example.com"\n\n[plugins]\non = ["design-system"]\n')
STATE.write_text(json.dumps({"installed": {"design-system": {"version": "1.0.0", "commit": "0" * 40,
                                                             "source": "file:///tests", "path": "design-system"}},
                             "settings": {}}))


def write(p: Path, text) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, (dict, list)):
        text = json.dumps(text, indent=2)
    p.write_text(text) if isinstance(text, str) else p.write_bytes(text)
    return p


for d in (WEB / ".git", HOME / "projects" / "api" / ".git", HOME / "projects" / "shop" / "one" / ".git",
          HOME / "projects" / "shop" / "two" / ".git"):
    d.mkdir(parents=True)

# ------------------------------------------------------------------ Claude's export
TOKENS = {
    "name": "Fernwood", "version": 1,
    "color": {
        "themes": [{"id": "light", "name": "Light"}, {"id": "dark", "name": "Dark"}],
        "tokens": [
            {"name": "bg", "value": {"light": "#fbfaf7", "dark": "#14171a"}, "usage": "Page background."},
            {"name": "text", "value": {"light": "#1c2326", "dark": "#eef1f2"}, "usage": "Body text."},
            {"name": "subtle", "value": {"light": "#a9b0b3", "dark": "#5a6266"}, "usage": "Captions only."},
            {"name": "moss", "value": "#3f6f4a", "group": "Brand"},
            {"name": "primary", "value": "{moss}", "group": "Brand", "usage": "Buttons."},
            {"name": "on-primary", "value": "#ffffff"},
            {"name": "border", "value": {"light": "#e3e0d8", "dark": "{text}"}},
            {"name": "ghost", "value": "{nowhere}"},
            {"name": "loop-a", "value": "{loop-b}"},
            {"name": "loop-b", "value": "{loop-a}"},
        ],
    },
    "type": {
        "families": {"sans": "Lato, Arial, sans-serif", "serif": "Merriweather, Georgia, serif"},
        "fonts": [{"family": "Fernwood Sans", "path": "fonts/fernwood.woff2", "weight": "400"}],
        "groups": [{"name": "Headings", "family": "serif", "styles": [
            {"name": "display", "fontSize": "48px", "lineHeight": "52px", "fontWeight": 700, "letterSpacing": "-0.5px"}]},
            {"name": "Text", "family": "sans", "styles": [{"name": "body", "fontSize": "16px", "lineHeight": "26px", "fontWeight": 400}]}],
    },
    "spacing": {"tokens": [{"name": "space-1", "value": "4px", "usage": "Icon gap."}, {"name": "space-2", "value": "{space-1}"}]},
    "radius": {"tokens": [{"name": "radius", "value": "6px"}]},
    "shadow": {"tokens": [{"name": "shadow", "value": "0 1px 2px #00000014"}]},
    "motion": {"tokens": [{"name": "fast", "value": "120ms"}]},
}
MANIFEST = {"manifestVersion": 3, "name": "Fernwood", "components": [],
            "assetGroups": [{"name": "Icons", "tile": "l", "order": ["leaf.svg"],
                             "files": [{"path": "assets/Icons/leaf.svg", "id": "1"}, {"path": "assets/Icons/gone.svg", "id": "2"}]}],
            "storage": {"files": {"assets/Icons/leaf.svg": {"bytes": 77, "type": "image/svg+xml"}}}}
LEAF = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle cx="4" cy="4" r="3"/></svg>\n'
write(DS / "tokens.json", TOKENS)
write(DS / "manifest.json", MANIFEST)
write(DS / "tokens.css", ':root, [data-theme="light"] { --bg: #fbfaf7; }\n[data-theme="dark"] { --bg: #14171a; }\n')
write(DS / "README.md", "# Fernwood\n\nA made-up garden supply shop.\n\n## Color\n\n`bg` is the ground; `primary` for actions.\n")
write(DS / "notes.md", "# Writing\n\nShort sentences.\n")
write(DS / "api" / "tokens.md", "<!-- @generated by the Design System type -->\n# Tokens\n")
write(DS / "components" / "Cover" / "preview.html", '<!-- @dsCard height=320 -->\n<div class="cover">Fernwood</div>\n')
write(DS / "components" / "Button" / "preview.html",
      '<!-- @dsCard group="Actions" height=120 width=400 subtitle="Primary and quiet" -->\n<button>Plant</button>\n')
write(DS / "components" / "Button" / "README.md", "# Button\n\nThe primary action on a page. One per view.\n")
write(DS / "components" / "Plain" / "preview.html", "<p>no marker</p>\n")
write(DS / "assets" / "Icons" / "leaf.svg", LEAF)
write(DS / "assets" / "Icons" / "README.md", "# Icons\n\nLine icons at 1.5px.\n")
write(DS / "fonts" / "fernwood.woff2", b"wOF2fake")

# ------------------------------------------------------------------ DTCG
write(WEB / "tokens" / "base.tokens.json", {
    "color": {"$type": "color",
              "brand": {"leaf": {"$value": {"colorSpace": "srgb", "components": [0.2, 0.4, 0.6], "alpha": 1}},
                        "sky": {"$value": {"colorSpace": "oklch", "components": [0.7, 0.1, 240]}},
                        "action": {"$value": "{color.brand.leaf}", "$description": "Buttons and links."}}},
    "space": {"$type": "dimension", "sm": {"$value": {"value": 8, "unit": "px"}}, "md": {"$value": "16px"}},
    "radius": {"card": {"$type": "dimension", "$value": {"value": 0.5, "unit": "rem"}}},
    "font": {"body": {"$type": "fontFamily", "$value": ["Source Sans 3", "sans-serif"]}},
    "typography": {"$type": "typography", "text": {"body": {"$value": {
        "fontFamily": "{font.body}", "fontSize": {"value": 16, "unit": "px"}, "fontWeight": 400,
        "lineHeight": 1.5, "letterSpacing": {"value": 0, "unit": "px"}}}}},
    "shadow": {"raised": {"$type": "shadow", "$value": {"color": "#00000033", "offsetX": {"value": 0, "unit": "px"},
                                                       "offsetY": {"value": 2, "unit": "px"}, "blur": {"value": 4, "unit": "px"},
                                                       "spread": {"value": 0, "unit": "px"}}}},
    "motion": {"quick": {"$type": "duration", "$value": {"value": 150, "unit": "ms"}}},
})
write(WEB / "tokens" / "light.tokens.json", {"color": {"$type": "color", "surface": {"$value": "#ffffff"},
                                                      "ink": {"$value": "#101418"}}})
write(WEB / "tokens" / "dark.tokens.json", {"color": {"$type": "color", "surface": {"$value": "#101418"},
                                                     "ink": {"$value": "{color.brand.sky}"}}})
write(WEB / "app" / "brand.tokens.json", {
    "color": {"$type": "color", "a": {"$value": "#123456"}, "b": {"$value": "{color.a}"},
              "broken": {"$value": "{color.missing}"}, "x": {"$value": "{color.y}"}, "y": {"$value": "{color.x}"}}})
write(WEB / "node_modules" / "kit" / "x.tokens.json", {"c": {"$value": "#000", "$type": "color"}})
write(WEB / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "deep.tokens.json", {"c": {"$value": "#000", "$type": "color"}})
write(WEB / "package.json", {"name": "web"})

SECRET = write(TMP / "secret.txt", "outside\n")
(WEB / "leak").symlink_to(SECRET)
