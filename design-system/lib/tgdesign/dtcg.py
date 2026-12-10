"""Design Tokens Community Group files (the 2025.10 format, and the earlier drafts) as the
model (common.py).

A token is an object with $value; groups are the objects around it. $type is inherited from
the nearest group that has one. A value "{a.b.c}" (or {"$ref": "#/a/b/c"}) is another
token's value; aliases inside composite values are resolved too. An alias to no token, or
one that refers back to itself, is a problem and the token is left out.

The root is one file, or a tokens/ folder: each file in it is read; files named after a
theme (light, dark, or any name ending -light / -dark / .light / .dark) are that theme's
values over the others.

Tokens go to the model by $type: color to color (group: its first group under "color"),
dimension to spacing, radius, blur or container by the words in its path (else "Dimension"
under other), fontFamily to type.families, typography to type.groups, shadow to shadow, and
every other type to other, one family per type.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import common
from .find import dtcg_files, read_json

ALIAS_RE = re.compile(r"^\{([^{}]+)\}$")
THEME_RE = re.compile(r"(?:^|[-_.])(light|dark|dim|high-contrast)$", re.I)
MAX_TOKENS = 3000


def flatten(doc, model: dict, out: dict, path: tuple = (), inherited: str | None = None, depth: int = 0) -> None:
    """Every token in <doc> as out[dotted path] = {path, type, value, description}."""
    if not isinstance(doc, dict) or depth > 30 or len(out) >= MAX_TOKENS:
        return
    typ = doc.get("$type") if isinstance(doc.get("$type"), str) else inherited
    if "$value" in doc:
        out[".".join(path)] = {"path": path, "type": typ, "value": doc["$value"],
                               "description": doc.get("$description") if isinstance(doc.get("$description"), str) else ""}
        return
    for k, v in doc.items():
        if k.startswith("$"):
            if k == "$root" and isinstance(v, dict):
                flatten(v, model, out, path, typ, depth + 1)
            continue
        if "." in k or "{" in k or "}" in k:
            common.problem(model, f"{'.'.join(path + (k,))}: a name can't hold . {{ or }}")
            continue
        flatten(v, model, out, path + (k,), typ, depth + 1)


class Resolver:
    def __init__(self, model: dict, tokens: dict):
        self.model, self.tokens = model, tokens
        self.done: dict = {}
        self.bad: set = set()

    def ref_of(self, v) -> str | None:
        if isinstance(v, str):
            m = ALIAS_RE.match(v.strip())
            return m.group(1).strip() if m else None
        if isinstance(v, dict) and set(v) == {"$ref"} and isinstance(v["$ref"], str):
            parts = [p for p in v["$ref"].lstrip("#").split("/") if p]
            if parts and parts[-1] == "$value":
                parts.pop()
            return ".".join(parts)
        return None

    def value(self, key: str, seen: tuple = ()):
        """The token's value with every alias in it resolved, and its type; None when broken."""
        if key in self.done:
            return self.done[key]
        tok = self.tokens[key]
        try:
            v = self.deep(tok["value"], key, seen + (key,))
        except LookupError:
            self.bad.add(key)
            self.done[key] = None
            return None
        typ = tok["type"]
        ref = self.ref_of(tok["value"])
        if typ is None and ref in self.tokens:
            typ = self.tokens[ref]["type"]
        self.done[key] = (v, typ)
        return self.done[key]

    def deep(self, v, who: str, seen: tuple):
        ref = self.ref_of(v)
        if ref is not None:
            if ref in seen:
                common.problem(self.model, f"{who}: the alias {{{ref}}} refers back to itself")
                raise LookupError(ref)
            if ref not in self.tokens:
                common.problem(self.model, f"{who}: the alias {{{ref}}} names no token")
                raise LookupError(ref)
            got = self.value(ref, seen)
            if got is None:
                raise LookupError(ref)
            return got[0]
        if isinstance(v, dict):
            return {k: self.deep(x, who, seen) for k, x in v.items()}
        if isinstance(v, list):
            return [self.deep(x, who, seen) for x in v]
        return v


def theme_of(p: Path) -> str | None:
    stem = p.name
    for suffix in (".tokens.json", ".json", ".tokens"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    m = THEME_RE.search(stem)
    return m.group(1).lower() if m else None


def name_of(path: tuple, drop: tuple = ()) -> tuple[str, str]:
    """(group, name) for a token path; a first part in <drop> (such as "color") is left out."""
    parts = list(path)
    if len(parts) > 1 and parts[0].lower() in drop:
        parts = parts[1:]
    if len(parts) >= 2:
        return parts[0], ".".join(parts[1:]) if len(parts) > 2 else parts[1]
    return "", ".".join(parts)


DIM_FAMILY = [("radius", re.compile(r"radius|rounded|corner", re.I)),
              ("blur", re.compile(r"blur", re.I)),
              ("container", re.compile(r"container|breakpoint|screen|max-?width|layout", re.I)),
              ("spacing", re.compile(r"spac|gap|inset|padding|margin|gutter|size|space", re.I))]


def load(base: Path, root: Path, name: str) -> dict:
    rel = root.relative_to(base).as_posix() if root != base else ""
    model = common.empty(name, "dtcg", rel)
    files = dtcg_files(root) if root.is_dir() else [root]
    plain, themed = [], {}
    for p in files:
        th = theme_of(p) if root.is_dir() else None
        (themed.setdefault(th, []) if th else plain).append(p)
    theme_ids = sorted(themed) if themed else ["default"]
    model["themes"] = [{"id": t, "name": t.capitalize() if t != "default" else "Value"} for t in theme_ids]

    per_theme: dict[str, dict] = {}
    for th in theme_ids:
        toks: dict = {}
        for p in plain + themed.get(th, []):
            doc = read_json(p)
            if not isinstance(doc, dict):
                common.problem(model, f"{p.relative_to(base).as_posix()}: isn't a JSON object")
                continue
            flatten(doc, model, toks)
        per_theme[th] = toks
    resolved: dict[str, dict] = {}
    for th in theme_ids:
        r = Resolver(model, per_theme[th])
        resolved[th] = {k: r.value(k) for k in per_theme[th]}
    model["problems"] = list(dict.fromkeys(model["problems"]))      # a problem shows once, not per theme

    first = theme_ids[0]
    keys = list(per_theme[first])
    for th in theme_ids[1:]:
        keys += [k for k in per_theme[th] if k not in per_theme[first] and k not in keys]
    groups: dict[str, list] = {}
    others: dict[str, list] = {}
    for key in keys:
        got = next((resolved[th].get(key) for th in theme_ids if resolved[th].get(key)), None)
        if got is None:
            continue
        value, typ = got
        tok = next(per_theme[th][key] for th in theme_ids if key in per_theme[th])
        path, usage = tok["path"], tok["description"][:500]
        if typ == "color":
            vals = {}
            for th in theme_ids:
                g = resolved[th].get(key)
                c = common.color(g[0]) if g else None
                if c:
                    vals[th] = c[:200]
            if not vals:
                common.problem(model, f"{key}: isn't a color this viewer can read")
                continue
            group, nm = name_of(path, ("color", "colors", "colour", "colours"))
            model["color"].append({"name": nm, "group": group or "Colors", "value": vals, "usage": usage})
        elif typ == "fontFamily":
            model["type"]["families"][".".join(path)] = common.font_family(value) or ""
        elif typ == "typography" and isinstance(value, dict):
            group, nm = name_of(path, ("typography", "type", "text", "font", "fonts"))
            style = {"name": nm, "family": common.font_family(value.get("fontFamily")) or "", "usage": usage}
            for k in ("fontSize", "lineHeight", "letterSpacing"):
                if value.get(k) is not None:
                    style[k] = (common.dimension(value[k]) if k != "lineHeight" or isinstance(value[k], dict)
                                else common.num(value[k])) or ""
            if value.get("fontWeight") is not None:
                style["fontWeight"] = common.num(value["fontWeight"])
            groups.setdefault(group or "Styles", []).append(style)
        elif typ == "shadow":
            v = common.shadow(value)
            if v:
                model["shadow"].append({"name": ".".join(path[1:] if len(path) > 1 and path[0].lower() in ("shadow", "shadows", "elevation") else path), "value": v, "usage": usage})
        elif typ == "dimension":
            v = common.dimension(value)
            if v is None:
                common.problem(model, f"{key}: isn't a dimension this viewer can read")
                continue
            fam = next((f for f, rx in DIM_FAMILY if rx.search(key)), None)
            nm = ".".join(path[1:]) if len(path) > 1 else key
            row = {"name": nm, "value": v, "usage": usage}
            (model[fam] if fam else others.setdefault("Dimension", [])).append(row)
        else:
            v = common.css(value, typ)
            if v is not None:
                others.setdefault(typ or "Other", []).append({"name": key, "value": v[:300], "usage": usage})
    model["type"]["groups"] = [{"name": g, "styles": s} for g, s in groups.items()]
    model["other"] = [{"name": t, "tokens": rows} for t, rows in others.items()]
    model["files"] = [{"path": p.relative_to(base).as_posix(), "bytes": p.stat().st_size} for p in files]
    if root.is_dir():
        readme = root / "README.md"
        if not readme.is_file() and root.name == "tokens":
            readme = root.parent / "README.md"
        model["readme"] = common.read_text(readme) if readme.is_file() else ""
    return common.fit(model)
