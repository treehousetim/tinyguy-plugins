"""Finding the design systems in a copy.

Two formats:

- claude: the folder of a design system exported from Claude's Design System type: a
  tokens.json whose color.tokens is a list, with a manifest.json (it has manifestVersion) or
  a design-system.json beside it. Its root is that folder.
- dtcg: Design Tokens Community Group files: a *.tokens.json file, a tokens.json whose
  leaves have $value, or a folder named tokens/ holding such files (its root is the folder,
  and the files in it are one design system).

The walk goes at most MAX_DEPTH folders down, skips SKIP and every folder whose name starts
with a dot, never follows a link, and stops after MAX_DIRS folders.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

MAX_DEPTH = 6
MAX_DIRS = 20000
MAX_FOUND = 50
MAX_JSON = 8 * 1024 * 1024
TIME_BUDGET = 10.0              # seconds (a handler has 20)
SKIP = {"node_modules", "vendor", ".git", "dist", "build", ".next", "target", "venv", ".venv",
        "__pycache__", "bower_components", "coverage"}


def read_json(p: Path):
    """The JSON in <p>, or None when it isn't a readable JSON file of at most MAX_JSON bytes."""
    try:
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_JSON:
            return None
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None


def is_claude(d: Path) -> dict | None:
    """The tokens of a Claude design system folder, or None."""
    tokens = read_json(d / "tokens.json") if (d / "tokens.json").is_file() else None
    if not isinstance(tokens, dict):
        return None
    color = tokens.get("color")
    if not isinstance(color, dict) or not isinstance(color.get("tokens"), list):
        return None
    manifest = read_json(d / "manifest.json") if (d / "manifest.json").is_file() else None
    if isinstance(manifest, dict) and "manifestVersion" in manifest:
        return tokens
    if (d / "design-system.json").is_file():
        return tokens
    return None


def has_value_leaves(doc, depth: int = 0) -> bool:
    """Does the JSON have a DTCG token (an object with $value) anywhere?"""
    if depth > 40 or not isinstance(doc, dict):
        return False
    if "$value" in doc:
        return True
    return any(has_value_leaves(v, depth + 1) for k, v in doc.items() if not k.startswith("$"))


def is_dtcg_file(p: Path) -> bool:
    if p.name.endswith(".tokens.json") or p.name.endswith(".tokens"):
        return isinstance(read_json(p), dict)
    if p.name == "tokens.json":
        return has_value_leaves(read_json(p))
    return False


def dtcg_files(d: Path) -> list[Path]:
    """The DTCG files in a tokens/ folder (and its subfolders, two levels), sorted."""
    out = []
    for root, dirs, files in os.walk(d):
        depth = len(Path(root).relative_to(d).parts)
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in SKIP and depth < 2
                         and not os.path.islink(os.path.join(root, x)))
        for f in sorted(files):
            p = Path(root) / f
            if not f.startswith(".") and not p.is_symlink() and (f.endswith(".json") or f.endswith(".tokens")):
                if is_dtcg_file(p) or has_value_leaves(read_json(p)):
                    out.append(p)
    return out


def claude_name(d: Path, tokens: dict) -> str:
    for src in (read_json(d / "manifest.json"), read_json(d / "design-system.json"), tokens):
        if isinstance(src, dict) and isinstance(src.get("name"), str) and src["name"].strip():
            return src["name"].strip()[:100]
    return d.name


def dtcg_name(p: Path) -> str:
    if p.is_dir():
        return (p.parent.name if p.name == "tokens" else p.name) or "Tokens"
    stem = p.name[:-len(".tokens.json")] if p.name.endswith(".tokens.json") else p.stem
    if stem in ("tokens", ""):
        return p.parent.name or "Tokens"
    return stem


def detect(base: Path, p: Path) -> dict | None:
    """What design system <p> (a folder or a file inside the copy) is, or None."""
    if p.is_dir():
        tokens = is_claude(p)
        if tokens is not None:
            return {"format": "claude", "name": claude_name(p, tokens)}
        if p.name == "tokens" and dtcg_files(p):
            return {"format": "dtcg", "name": dtcg_name(p)}
        return None
    if p.is_file() and is_dtcg_file(p):
        return {"format": "dtcg", "name": dtcg_name(p)}
    return None


def find(base: Path, clock=time.monotonic) -> dict:
    """{"systems": [{root, format, name}], "partial": bool}: the design systems in the copy
    folder <base> (resolved), roots relative to it ("" for the copy's folder itself)."""
    found: list[dict] = []
    seen_dirs = 0
    start = clock()
    partial = False
    stack = [(base, 0)]
    while stack:
        d, depth = stack.pop()
        seen_dirs += 1
        if seen_dirs > MAX_DIRS or clock() - start > TIME_BUDGET or len(found) >= MAX_FOUND:
            partial = True
            break
        rel = d.relative_to(base).as_posix() if d != base else ""
        hit = detect(base, d)
        if hit:
            found.append({"root": rel, **hit})
            if hit["format"] == "dtcg":
                continue                    # a tokens/ folder: its files are this one
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            continue
        claude_here = bool(hit)
        subdirs = []
        for e in entries:
            if e.name.startswith("."):
                continue
            try:
                if e.is_symlink():
                    continue
                if e.is_dir():
                    if e.name not in SKIP and depth < MAX_DEPTH:
                        subdirs.append(Path(e.path))
                elif e.is_file() and not claude_here:
                    if (e.name.endswith(".tokens.json") or e.name == "tokens.json" or e.name.endswith(".tokens")) \
                            and is_dtcg_file(Path(e.path)):
                        r = Path(e.path).relative_to(base).as_posix()
                        found.append({"root": r, "format": "dtcg", "name": dtcg_name(Path(e.path))})
            except OSError:
                continue
        stack.extend((s, depth + 1) for s in reversed(subdirs))
    found.sort(key=lambda s: (s["root"].count("/"), s["root"]))
    return {"systems": found[:MAX_FOUND], "partial": partial}
