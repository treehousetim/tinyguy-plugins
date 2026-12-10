"""A design system exported from Claude's Design System type, as the model (common.py).

The folder holds:

    tokens.json         {name, color: {themes: [{id, name}], tokens: [{name, value, usage, group?}]},
                         type: {families: {key: stack}, fonts: [...], groups: [{name, family,
                         styles: [{name, fontSize, lineHeight, fontWeight, letterSpacing}]}]},
                         spacing / radius / shadow / blur / container / any other: {tokens: [...]}}
    manifest.json       {manifestVersion, name, components, assetGroups: [{name, tile, order,
                         files: [{path}]}], storage: {files: {path: {bytes, type}}}}
    README.md           the design system's guide
    components/<Name>/preview.html   one card each; line 1 may be <!-- @dsCard height=320 ... -->
    components/<Name>/README.md
    assets/<Group>/...  files, with an optional README.md per group
    api/                pages Claude generates from the rest (listed under Files only)

A token's value is a string, or {theme id: string} for a token that differs per theme. A
value "{name}" (or "{family.name}") is another token's value.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import common
from .find import read_json

ALIAS_RE = re.compile(r"^\{([^{}]+)\}$")
KNOWN = {"name", "version", "meta", "color", "type", "description"}
MAX_COMPONENTS = 200
MAX_ASSETS = 400


def group_of(name: str) -> str:
    """A color token's group when tokens.json gives none, from its name."""
    n = name.lower()
    if re.match(r"^(bg|background|canvas|surface|page|overlay|backdrop)\b", n):
        return "Surfaces"
    if re.match(r"^(text|fg|foreground|muted|subtle|heading|body|caption|placeholder|on-)", n):
        return "Text"
    if re.match(r"^(border|ring|outline|divider|focus|stroke)", n):
        return "Borders"
    if re.match(r"^(success|warning|danger|error|info|critical|positive|negative|caution)", n):
        return "Status"
    return "Palette"


def tokens_of(fam) -> list[dict]:
    toks = fam.get("tokens") if isinstance(fam, dict) else fam
    return [t for t in toks if isinstance(t, dict) and isinstance(t.get("name"), str)] if isinstance(toks, list) else []


class Resolver:
    """Resolves "{name}" values across every token of the file (per theme for colors)."""

    def __init__(self, model: dict, tables: dict[str, dict[str, object]]):
        self.model, self.tables = model, tables

    def lookup(self, ref: str):
        if "." in ref:
            fam, _, name = ref.partition(".")
            if fam in self.tables and name in self.tables[fam]:
                return self.tables[fam][name]
        for table in self.tables.values():
            if ref in table:
                return table[ref]
        return None

    def resolve(self, value, theme: str | None, who: str, seen: tuple = ()):
        if isinstance(value, dict):
            value = value.get(theme) if theme in value else next((v for v in value.values() if isinstance(v, str)), None)
        if not isinstance(value, str):
            return None
        m = ALIAS_RE.match(value.strip())
        if not m:
            return value
        ref = m.group(1).strip()
        if ref in seen:
            common.problem(self.model, f"{who}: the alias {{{ref}}} refers back to itself")
            return None
        target = self.lookup(ref)
        if target is None:
            common.problem(self.model, f"{who}: the alias {{{ref}}} names no token")
            return None
        return self.resolve(target, theme, who, seen + (ref,))


def load(base: Path, root: Path) -> dict:
    """The model of the Claude design system in folder <root> (inside the copy <base>)."""
    rel = root.relative_to(base).as_posix() if root != base else ""
    pre = f"{rel}/" if rel else ""
    tokens = read_json(root / "tokens.json") or {}
    manifest = read_json(root / "manifest.json")
    if not isinstance(manifest, dict):
        manifest = read_json(root / "design-system.json")
    manifest = manifest if isinstance(manifest, dict) else {}
    name = next((x["name"].strip() for x in (manifest, tokens) if isinstance(x.get("name"), str) and x["name"].strip()),
                root.name)[:100]
    model = common.empty(name, "claude", rel)

    color = tokens.get("color") if isinstance(tokens.get("color"), dict) else {}
    themes = [{"id": str(t["id"])[:40], "name": str(t.get("name") or t["id"])[:40]}
              for t in color.get("themes") or [] if isinstance(t, dict) and t.get("id")]
    if not themes:
        themes = [{"id": "default", "name": "Value"}]
    model["themes"] = themes

    families = {k: v for k, v in tokens.items() if k not in KNOWN and tokens_of(v)}
    tables = {"color": {t["name"]: t.get("value") for t in tokens_of(color)}}
    for k, fam in families.items():
        tables[k] = {t["name"]: t.get("value") for t in tokens_of(fam)}
    res = Resolver(model, tables)

    for t in tokens_of(color):
        vals = {}
        for th in themes:
            v = res.resolve(t.get("value"), th["id"], t["name"])
            if v is not None:
                vals[th["id"]] = v[:200]
        if not vals:
            continue
        model["color"].append({"name": t["name"][:100], "group": str(t.get("group") or group_of(t["name"]))[:60],
                               "value": vals, "usage": str(t.get("usage") or t.get("description") or "")[:500]})

    for k, fam in families.items():
        rows = []
        for t in tokens_of(fam):
            v = res.resolve(t.get("value"), themes[0]["id"], t["name"])
            if v is None:
                continue
            rows.append({"name": t["name"][:100], "value": v[:300], "usage": str(t.get("usage") or t.get("description") or "")[:500]})
        if k in common.FAMILIES:
            model[k] = rows
        elif rows:
            model["other"].append({"name": k[:60], "tokens": rows})

    load_type(model, tokens.get("type"), pre)
    load_components(model, base, root, manifest, pre)
    load_assets(model, base, root, manifest, pre)
    load_texts(model, root, pre)
    load_files(model, root, pre)
    return common.fit(model)


def load_type(model: dict, typ, pre: str) -> None:
    if not isinstance(typ, dict):
        return
    fams = typ.get("families") if isinstance(typ.get("families"), dict) else {}
    model["type"]["families"] = {str(k)[:60]: common.font_family(v) or "" for k, v in fams.items()}
    for f in typ.get("fonts") or []:
        if not isinstance(f, dict):
            continue
        path = next((f[k] for k in ("path", "src", "file", "url") if isinstance(f.get(k), str)), None)
        family = f.get("family") or f.get("name")
        if not isinstance(family, str) or not path or re.match(r"^[a-z]+:|^/|\.\.", path):
            continue
        model["type"]["fonts"].append({"family": family[:100], "path": pre + path.removeprefix("./"),
                                       "weight": str(f.get("weight") or "400")[:20], "style": str(f.get("style") or "normal")[:20]})
    for g in typ.get("groups") or []:
        if not isinstance(g, dict) or not isinstance(g.get("styles"), list):
            continue
        styles = []
        for s in g["styles"]:
            if not isinstance(s, dict) or not isinstance(s.get("name"), str):
                continue
            fam = s.get("family") or s.get("fontFamily") or g.get("family") or ""
            stack = model["type"]["families"].get(fam, fam) if isinstance(fam, str) else ""
            styles.append({"name": s["name"][:100], "family": stack,
                           **{k: str(s[k])[:40] for k in ("fontSize", "lineHeight", "fontWeight", "letterSpacing",
                                                           "fontStyle", "textTransform") if s.get(k) is not None},
                           "usage": str(s.get("usage") or "")[:300]})
        model["type"]["groups"].append({"name": str(g.get("name") or "Styles")[:60], "styles": styles})


def preview_of(base: Path, d: Path) -> dict | None:
    p = d / "preview.html"
    if not p.is_file() or p.is_symlink():
        return None
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            first = f.readline(2000)
    except OSError:
        return None
    card = common.ds_card(first)
    readme = common.read_text(d / "README.md", 8 * 1024)
    return {"name": card.get("name") or d.name, "group": card.get("group", ""), "height": card.get("height", 240),
            "width": card.get("width"), "page": card.get("page", ""), "subtitle": card.get("subtitle", ""),
            "floor": card.get("floor"), "path": p.relative_to(base).as_posix(), "readme": readme,
            "summary": common.summary(readme)}


def load_components(model: dict, base: Path, root: Path, manifest: dict, pre: str) -> None:
    dirs: list[Path] = []
    for c in manifest.get("components") or []:
        path = c.get("path") if isinstance(c, dict) else c if isinstance(c, str) else None
        if isinstance(path, str) and not re.search(r"\.\.|^/", path):
            d = root / path
            dirs.append(d.parent if d.name == "preview.html" else d)
    cdir = root / "components"
    if cdir.is_dir() and not cdir.is_symlink():
        try:
            dirs += sorted(x for x in cdir.iterdir() if x.is_dir() and not x.is_symlink() and not x.name.startswith("."))
        except OSError:
            pass
    seen = set()
    for d in dirs:
        if d in seen or len(model["components"]) >= MAX_COMPONENTS:
            continue
        seen.add(d)
        c = preview_of(base, d)
        if c is None:
            continue
        if c["name"].lower() == "cover" and model["cover"] is None:
            model["cover"] = c
        else:
            model["components"].append(c)


def load_assets(model: dict, base: Path, root: Path, manifest: dict, pre: str) -> None:
    storage = (manifest.get("storage") or {}).get("files") if isinstance(manifest.get("storage"), dict) else None
    storage = storage if isinstance(storage, dict) else {}
    groups: list[tuple[str, str, list[str]]] = []
    for g in manifest.get("assetGroups") or []:
        if not isinstance(g, dict) or not isinstance(g.get("name"), str):
            continue
        paths = [f["path"] for f in g.get("files") or [] if isinstance(f, dict) and isinstance(f.get("path"), str)]
        groups.append((g["name"], str(g.get("tile") or ""), paths))
    adir = root / "assets"
    if not groups and adir.is_dir() and not adir.is_symlink():
        try:
            for d in sorted(x for x in adir.iterdir() if x.is_dir() and not x.is_symlink() and not x.name.startswith(".")):
                files = sorted(f"assets/{d.name}/{f.name}" for f in d.iterdir()
                               if f.is_file() and not f.is_symlink() and not f.name.startswith(".") and f.name != "README.md")
                groups.append((d.name, "", files))
        except OSError:
            pass
    count = 0
    for gname, tile, paths in groups:
        files = []
        for path in paths:
            if count >= MAX_ASSETS or re.search(r"(^|/)\.|^/|\\", path):
                continue
            p = root / path
            if not p.is_file() or p.is_symlink():
                common.problem(model, f"assets: {path} is listed but isn't in the folder")
                continue
            st = storage.get(path) if isinstance(storage.get(path), dict) else {}
            files.append({"name": p.name, "path": pre + path, "type": common.media_type(p.name),
                          "bytes": p.stat().st_size if not isinstance(st.get("bytes"), int) else st["bytes"]})
            count += 1
        readme = ""
        gdir = root / "assets" / gname
        if (gdir / "README.md").is_file():
            readme = common.read_text(gdir / "README.md", 8 * 1024)
        model["assets"].append({"group": gname[:60], "tile": tile[:4], "readme": readme, "files": files})


def load_texts(model: dict, root: Path, pre: str) -> None:
    model["readme"] = common.read_text(root / "README.md")
    try:
        mds = sorted(p for p in root.glob("*.md") if p.name != "README.md" and p.is_file() and not p.is_symlink())
    except OSError:
        mds = []
    for p in mds[:20]:
        text = common.read_text(p, 40 * 1024)
        if not text or common.is_generated(text):
            continue
        m = re.search(r"^#\s+(.+)$", text, re.M)
        model["sections"].append({"title": (m.group(1).strip() if m else p.stem)[:100], "path": pre + p.name, "markdown": text})


def load_files(model: dict, root: Path, pre: str) -> None:
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(dirpath, d))
                         and d not in ("node_modules",))
        for f in sorted(files):
            if f.startswith("."):
                continue
            p = Path(dirpath) / f
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                out.append({"path": pre + p.relative_to(root).as_posix(), "bytes": p.stat().st_size})
            except OSError:
                continue
            if len(out) >= common.MAX_FILES:
                model["files"] = out
                model["files_cut"] = True
                return
    model["files"] = out
