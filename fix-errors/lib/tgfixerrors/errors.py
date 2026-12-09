"""A person's copies and their errors, as Tiny Guy's `dev errors <copy> --json` lists them.

Copies: ~/projects/<copy>, each a git checkout. A group is ~/projects/<group>, a folder
holding its members' copies (each ~/projects/<member> is a link into it), with one agent
terminal for the group.

Errors: `dev errors <copy> --json` (Tiny Guy 0.18.24 and later; the levels fatal, error and
warning from 0.18.25) prints {copy, declared, read_bytes, since, sources, count, notes,
groups: [{source, format, count, first_seen, last_seen, message, level, detail}]}, groups
newest first. Each group's number here is its place in that list, from 1.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from tinyguy import pluginapi as api

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
LEVEL_RANK = {"fatal": 0, "critical": 0, "error": 1, "warning": 2}
READ_TIMEOUT = 150          # seconds for `dev errors` (it reads compose services' output for up to 15 s each)


def projects(env: dict | None = None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("HOME") or Path.home()) / "projects"


def is_copy(name: str, env: dict | None = None) -> bool:
    """Is ~/projects/<name> one of the person's copies (a git checkout, or a link to one)?"""
    return bool(NAME_RE.fullmatch(name or "")) and (projects(env) / name / ".git").exists()


def members(group_dir: Path) -> list[str]:
    """The copies in a group's folder, by name."""
    try:
        return sorted(d.name for d in group_dir.iterdir()
                      if NAME_RE.fullmatch(d.name) and d.is_dir() and (d / ".git").exists())
    except OSError:
        return []


def of_name(name: str, env: dict | None = None) -> tuple[list[str], bool]:
    """The copies a copy's or group's name stands for: ([name], False) for a copy, (its
    members, True) for a group. Refused when it is neither."""
    if not NAME_RE.fullmatch(name or ""):
        raise api.Refused("that isn't a copy's or group's name")
    if is_copy(name, env):
        return [name], False
    d = projects(env) / name
    if d.is_dir() and not d.is_symlink():
        found = members(d)
        if found:
            return found, True
    raise api.Refused(f"there is no copy or group called {name} in ~/projects")


def from_cwd(cwd: str | None = None, env: dict | None = None) -> tuple[list[str], bool]:
    """The copies the folder a program runs in belongs to: inside ~/projects/<copy> (or a
    group member's folder), ([copy], False); in a group's own folder, (its members, True).
    Refused elsewhere."""
    base = projects(env)
    try:
        here = Path(cwd or os.getcwd()).resolve()
        rel = here.relative_to(base.resolve())
    except (OSError, ValueError):
        raise api.Refused("this folder isn't inside ~/projects: name the copy (tg-errors-brief <copy>)") from None
    parts = rel.parts
    if not parts:
        raise api.Refused("name the copy (tg-errors-brief <copy>); `dev status` lists your copies")
    top = base / parts[0]
    if (top / ".git").exists():
        return [parts[0]], False
    if len(parts) > 1 and (top / parts[1] / ".git").exists():
        return [parts[1]], False
    found = members(top)
    if found:
        return found, True
    raise api.Refused(f"~/projects/{parts[0]} isn't a copy or a group: name the copy (tg-errors-brief <copy>)")


def dev_program(env: dict | None = None) -> str:
    """Tiny Guy's `dev`: on PATH (it is /usr/local/bin/dev on a machine), else in Tiny
    Guy's checkout."""
    env = os.environ if env is None else env
    found = shutil.which("dev", path=env.get("PATH") or "/usr/local/bin:/usr/bin:/bin")
    if found:
        return found
    for core in (env.get("TINYGUY_CORE"), "/opt/tinyguy/core"):
        if core and os.access(os.path.join(core, "bin", "dev"), os.X_OK):
            return os.path.join(core, "bin", "dev")
    raise api.Refused("Tiny Guy's dev command isn't on this machine's PATH")


def read(copy: str, since_start: bool = False, timeout: float = READ_TIMEOUT, env: dict | None = None) -> dict:
    """`dev errors <copy> --json` (as the person running this), checked; Refused when it
    can't be read."""
    if not NAME_RE.fullmatch(copy or ""):
        raise api.Refused("that isn't a copy's name")
    cmd = [dev_program(env), "errors", copy, "--json"] + (["--since-start"] if since_start else [])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           env=None if env is None else env)
    except subprocess.TimeoutExpired:
        raise api.Refused(f"reading {copy}'s errors took more than {int(timeout)} seconds") from None
    except OSError as e:
        raise api.Refused(f"couldn't run dev errors: {e}") from None
    try:
        res = json.loads(p.stdout)
    except ValueError:
        why = (p.stderr.strip().splitlines() or [f"exit status {p.returncode}"])[-1][:300]
        raise api.Refused(f"dev errors {copy}: {why}") from None
    if not isinstance(res, dict) or not isinstance(res.get("groups"), list):
        raise api.Refused(f"dev errors {copy} printed something other than its error list (Tiny Guy 0.18.25 or later lists them)")
    res["groups"] = [g for g in res["groups"] if isinstance(g, dict) and isinstance(g.get("message"), str)]
    for g in res["groups"]:
        g["detail"] = [str(x) for x in g.get("detail") or []] if isinstance(g.get("detail"), list) else []
        g["count"] = g["count"] if isinstance(g.get("count"), int) else 1
        g["level"] = g["level"] if g.get("level") in LEVEL_RANK else "error"
        g["source"] = str(g.get("source") or "")
        if not isinstance(g.get("last_seen"), (int, float)) or isinstance(g.get("last_seen"), bool):
            g["last_seen"] = None
    res.setdefault("copy", copy)
    for k in ("sources", "notes"):
        res[k] = [str(x) for x in res.get(k) or []] if isinstance(res.get(k), list) else []
    return res


_VARIES = re.compile(r"0x[0-9a-f]+|[0-9a-f]{8,}|\d+", re.I)


def same_error(a: dict, b: dict) -> bool:
    """Are these the same group (its source, and its message with numbers and ids taken out)?"""
    def key(g):
        return (g.get("source"), re.sub(r"\s+", " ", _VARIES.sub("#", str(g.get("message") or ""))).strip())
    return key(a) == key(b)


# ------------------------------------------------------------------ picking one
def default_pick(groups: list[dict]) -> int | None:
    """The index of the error to work on: the most frequent fatal one, else the most frequent
    error, else the most frequent warning (the newest on a tie); None for no groups."""
    best = None
    for i, g in enumerate(groups):
        rank = (LEVEL_RANK.get(g["level"], 1), -g["count"], i)
        if best is None or rank < best[0]:
            best = (rank, i)
    return None if best is None else best[1]


def pick(groups: list[dict], what: str) -> tuple[int, str]:
    """(index, how it was picked) for <what>: "" (default_pick), a number from 1 (its place
    in the list), or text found in a message or source (the newest match). Refused when
    nothing matches."""
    what = (what or "").strip()
    if not groups:
        raise api.Refused("no errors to pick from")
    if not what:
        i = default_pick(groups)
        g = groups[i]
        how = {"fatal": "the most frequent fatal error", "critical": "the most frequent fatal error",
               "error": "the most frequent error (no fatal ones)",
               "warning": "the most frequent warning (no fatal errors or errors)"}[g["level"]]
        return i, how
    if what.isdigit():
        n = int(what)
        if not 1 <= n <= len(groups):
            raise api.Refused(f"there is no error {n}: the list has {len(groups)} (1 to {len(groups)})")
        return n - 1, f"number {n}"
    low = what.lower()
    hits = [i for i, g in enumerate(groups) if low in g["message"].lower() or low == g["source"].lower()]
    if not hits:
        raise api.Refused(f"no error's message contains {what!r}")
    more = f"; {len(hits) - 1} more match it" if len(hits) > 1 else ""
    return hits[0], f"the newest one matching {what!r}{more}"
