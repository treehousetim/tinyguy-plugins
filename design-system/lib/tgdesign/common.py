"""What both formats share: the model's shape, text files, sizes, CSS values from DTCG
values, @dsCard markers, and fitting the answer under Tiny Guy's 256 KB.

The model (the "load" action's answer):

    {name, format, root, themes: [{id, name}],
     color: [{name, group, value: {theme: css}, usage}],
     type: {families: {key: stack}, fonts: [{family, path, weight, style}],
            groups: [{name, styles: [{name, family, fontSize, lineHeight, fontWeight,
                                      letterSpacing, fontStyle, textTransform, usage}]}]},
     spacing, radius, shadow, blur, container: [{name, value, usage}],
     other: [{name, tokens: [{name, value, usage}]}],
     components: [{name, group, height, width, page, subtitle, floor, path, readme, summary}],
     cover: <the component named Cover> or null,
     assets: [{group, tile, readme, files: [{name, path, type, bytes}]}],
     readme, sections: [{title, path, markdown}], files: [{path, bytes}], problems: [text]}

Every path in it is relative to the copy's folder.
"""
from __future__ import annotations

import json
import mimetypes
import re
from pathlib import Path

FAMILIES = ("spacing", "radius", "shadow", "blur", "container")
MAX_TEXT = 120 * 1024           # bytes of a README or section read
MAX_FILES = 500                 # files listed
BUDGET = 240 * 1024             # bytes of the answer (Tiny Guy takes up to 256 KB)
MAX_PROBLEMS = 100

TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif", ".woff2": "font/woff2",
         ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".html": "text/html",
         ".htm": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json",
         ".md": "text/markdown", ".txt": "text/plain", ".mp4": "video/mp4", ".webm": "video/webm",
         ".pdf": "application/pdf"}


def media_type(name: str) -> str:
    ext = Path(name).suffix.lower()
    return TYPES.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def empty(name: str, fmt: str, root: str) -> dict:
    return {"name": name, "format": fmt, "root": root, "themes": [], "color": [],
            "type": {"families": {}, "fonts": [], "groups": []},
            **{f: [] for f in FAMILIES}, "other": [], "components": [], "cover": None, "assets": [],
            "readme": "", "sections": [], "files": [], "problems": []}


def problem(model: dict, text: str) -> None:
    if len(model["problems"]) < MAX_PROBLEMS:
        model["problems"].append(text[:300])


def read_text(p: Path, limit: int = MAX_TEXT) -> str:
    """The start of a text file (at most <limit> bytes), "" when it can't be read."""
    try:
        if p.is_symlink() or not p.is_file():
            return ""
        with open(p, "rb") as f:
            data = f.read(limit + 1)
    except OSError:
        return ""
    text = data[:limit].decode("utf-8", "replace")
    return text + ("\n\n…" if len(data) > limit else "")


def is_generated(text: str) -> bool:
    return text.lstrip().startswith("<!-- @generated")


def summary(markdown: str, limit: int = 240) -> str:
    """The first paragraph of a Markdown text that isn't a heading, a comment or a list."""
    para: list[str] = []
    for line in markdown.splitlines():
        s = line.strip()
        if not s:
            if para:
                break
            continue
        if s.startswith(("#", "<!--", "```", "|", "- ", "* ", ">")) and not para:
            continue
        para.append(s)
    text = re.sub(r"[`*_]", "", " ".join(para))
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


# ------------------------------------------------------------------ @dsCard
CARD_RE = re.compile(r"<!--\s*@dsCard\b(.*?)-->", re.S)
ATTR_RE = re.compile(r"""([A-Za-z][\w-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
NUMBERS = ("height", "width", "floor")


def ds_card(first_line: str) -> dict:
    """The attributes of a `<!-- @dsCard key=value ... -->` marker on a preview's first line:
    group, height, width, subtitle, floor, page (numbers as numbers)."""
    m = CARD_RE.search(first_line or "")
    if not m:
        return {}
    out: dict = {}
    for a in ATTR_RE.finditer(m.group(1)):
        key, val = a.group(1).lower(), next(v for v in a.groups()[1:] if v is not None)
        if key in NUMBERS:
            try:
                num = float(val.removesuffix("px"))
            except ValueError:
                continue
            if 0 < num <= 10000:
                out[key] = int(num) if num.is_integer() else num
        elif key in ("group", "subtitle", "page", "name"):
            out[key] = val[:200]
    return out


# ------------------------------------------------------------------ DTCG values as CSS
def num(x) -> str:
    if isinstance(x, bool):
        return str(x).lower()
    if isinstance(x, float):
        return f"{x:.6g}"
    return str(x)


def dimension(v) -> str | None:
    """A DTCG dimension ("4px", or {"value": 4, "unit": "px"}) as CSS."""
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{num(v)}px" if v else "0"
    if isinstance(v, dict) and isinstance(v.get("value"), (int, float)) and isinstance(v.get("unit"), str):
        return f"{num(v['value'])}{v['unit']}"
    return None


SPACES = {"srgb": None, "srgb-linear": None, "display-p3": None, "a98-rgb": None, "prophoto-rgb": None,
          "rec2020": None, "xyz-d65": None, "xyz-d50": None, "xyz": None}
FUNCS = {"hsl": "hsl", "hwb": "hwb", "lab": "lab", "lch": "lch", "oklab": "oklab", "oklch": "oklch"}


def color(v) -> str | None:
    """A DTCG color (a string, or the 2025.10 object {colorSpace, components, alpha, hex}) as CSS."""
    if isinstance(v, str):
        return v
    if not isinstance(v, dict):
        return None
    space, comps, alpha = v.get("colorSpace"), v.get("components"), v.get("alpha", 1)
    if not isinstance(comps, list) or len(comps) != 3 or not isinstance(space, str):
        return v.get("hex") if isinstance(v.get("hex"), str) else None
    if not all(c == "none" or (isinstance(c, (int, float)) and not isinstance(c, bool)) for c in comps):
        return None
    a = alpha if isinstance(alpha, (int, float)) and not isinstance(alpha, bool) else 1
    if space == "srgb" and isinstance(v.get("hex"), str) and a == 1:
        return v["hex"]
    if space == "srgb" and all(isinstance(c, (int, float)) for c in comps):
        r, g, b = (round(max(0.0, min(1.0, c)) * 255) for c in comps)
        hexa = f"#{r:02x}{g:02x}{b:02x}" + (f"{round(max(0.0, min(1.0, a)) * 255):02x}" if a != 1 else "")
        return hexa
    parts = " ".join(num(c) for c in comps)
    tail = f" / {num(a)}" if a != 1 else ""
    if space in FUNCS:
        if space in ("hsl", "hwb"):
            c = comps
            parts = " ".join([num(c[0])] + [f"{num(x)}%" if x != "none" else "none" for x in c[1:]])
        return f"{FUNCS[space]}({parts}{tail})"
    if space in SPACES:
        return f"color({space} {parts}{tail})"
    return None


def shadow(v) -> str | None:
    """A DTCG shadow (one object or a list) as CSS box-shadow."""
    items = v if isinstance(v, list) else [v]
    out = []
    for s in items:
        if isinstance(s, str):
            out.append(s)
            continue
        if not isinstance(s, dict):
            return None
        bits = [dimension(s.get(k, 0)) or "0" for k in ("offsetX", "offsetY", "blur", "spread")]
        c = color(s.get("color", "#000"))
        if c is None:
            return None
        out.append(("inset " if s.get("inset") is True else "") + " ".join(bits) + " " + c)
    return ", ".join(out) if out else None


def font_family(v) -> str | None:
    if isinstance(v, str):
        return v
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        return ", ".join(f'"{x}"' if " " in x and not x.startswith('"') else x for x in v)
    return None


def css(value, typ: str | None) -> str | None:
    """A token's value as one CSS string (composites other than shadow as compact JSON)."""
    if typ == "color":
        return color(value)
    if typ == "dimension":
        return dimension(value)
    if typ == "shadow":
        return shadow(value)
    if typ == "fontFamily":
        return font_family(value)
    if typ == "duration":
        return dimension(value) if isinstance(value, dict) else (value if isinstance(value, str) else None)
    if typ == "cubicBezier" and isinstance(value, list):
        return f"cubic-bezier({', '.join(num(x) for x in value)})"
    if isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return num(value) if not isinstance(value, str) else value
    try:
        return json.dumps(value, separators=(",", ":"))[:500]
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ the answer's size
def size(x) -> int:
    return len(json.dumps(x).encode())


def fit(model: dict, budget: int = BUDGET) -> dict:
    """Shorten the model until its JSON is at most <budget> bytes: component READMEs, then
    sections, the file list, the README, and finally the token lists."""
    if size(model) <= budget:
        return model
    for c in model["components"]:
        c["readme"] = ""
    if model.get("cover"):
        model["cover"]["readme"] = ""
    while model["sections"] and size(model) > budget:
        model["sections"].pop()
        model["cut"] = True
    while len(model["files"]) > 20 and size(model) > budget:
        model["files"] = model["files"][: len(model["files"]) // 2]
        model["cut"] = True
    if size(model) > budget:
        model["readme"] = model["readme"][:20000]
        model["cut"] = True
    for key in ("color", *FAMILIES):
        while len(model[key]) > 10 and size(model) > budget:
            model[key] = model[key][: len(model[key]) * 3 // 4]
            model["cut"] = True
    return model
