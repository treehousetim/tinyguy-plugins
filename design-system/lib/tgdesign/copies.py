"""A person's copies, and paths inside them.

Copies: ~/projects/<copy>, each a git checkout. A group is ~/projects/<group>, a folder
holding its members' copies (each ~/projects/<member> is a link into it).

Every path the panel sends is relative to a copy's folder. inside() refuses anything that
leaves the folder: an absolute path, a `..` or `.` part, a part starting with a dot, a
backslash or NUL, and a path whose links resolve outside the copy.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from tinyguy import pluginapi as api

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
MAX_PATH = 1024


def projects(env: dict | None = None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("HOME") or Path.home()) / "projects"


def is_copy(name: str, env: dict | None = None) -> bool:
    """Is ~/projects/<name> one of the person's copies (a git checkout, or a link to one)?"""
    return isinstance(name, str) and bool(NAME_RE.fullmatch(name)) and (projects(env) / name / ".git").exists()


def folder(name, env: dict | None = None) -> Path:
    """The copy's folder, links resolved. Refused when <name> isn't one of the person's copies."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise api.Refused("copy must be a copy's name")
    if not is_copy(name, env):
        raise api.Refused(f"there is no copy called {name} in ~/projects")
    return (projects(env) / name).resolve()


def of_card(name, env: dict | None = None) -> list[str]:
    """The copies a card's name stands for: [name] for a copy, its members for a group."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        return []
    if is_copy(name, env):
        return [name]
    d = projects(env) / name
    if d.is_dir() and not d.is_symlink():
        try:
            return sorted(x.name for x in d.iterdir()
                          if NAME_RE.fullmatch(x.name) and x.is_dir() and (x / ".git").exists())
        except OSError:
            return []
    return []


def clean(rel) -> str:
    """<rel> as a relative POSIX path with no empty, `.` or `..` parts and no part starting
    with a dot; "" stands for the copy's folder itself. Refused otherwise."""
    if not isinstance(rel, str) or len(rel) > MAX_PATH:
        raise api.Refused("path must be a path inside the copy")
    if rel in ("", "."):
        return ""
    if "\\" in rel or "\0" in rel or rel.startswith("/"):
        raise api.Refused("path must be a path inside the copy")
    parts = rel.split("/")
    if any(p == "" or p.startswith(".") for p in parts):
        raise api.Refused("path must be a path inside the copy")
    return rel


def inside(base: Path, rel) -> Path:
    """base/<rel>, links resolved, refused when it isn't inside <base> (already resolved)."""
    rel = clean(rel)
    p = (base / rel).resolve() if rel else base
    if p != base and base not in p.parents:
        raise api.Refused("that path leads outside the copy")
    return p


def relative(base: Path, p: Path) -> str:
    return p.relative_to(base).as_posix() if p != base else ""
