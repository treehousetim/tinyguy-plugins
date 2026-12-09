"""tg-errors-brief: a copy's errors as a short brief for a coding agent's context.

    tg-errors-brief [<copy>] [--top N] [--frames N] [--since-start]
        the top N groups (default 5), newest first, numbered as in `dev errors <copy>`:
        each one's level, count, when it was last seen, its source, its message and the
        first N lines of its stack trace that are the project's own code (default 4;
        library and vendor frames left out)
    tg-errors-brief --pick [<copy>] [<n> | <text>]
        one error in full, for working on it: number n, the newest one whose message
        contains <text>, or by default the most frequent fatal error, else the most
        frequent error

Without a copy, the copy is the one the current folder is in (~/projects/<copy>); in a
group's folder, each of its copies. It reads `dev errors <copy> --json` and runs as the
person who runs it. Exit status 1, with a line on stderr, when it refuses.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time

from tinyguy import pluginapi as api

from . import errors

TOP = 5
FRAMES = 4
MESSAGE = 600               # characters of a message in the list
FULL_MESSAGE = 4000

# Frames of code that isn't the project's own: dependencies, the language's own library,
# the runtime's internals.
LIBRARY = re.compile(
    r"/vendor/|/node_modules/|[/\\](?:site|dist)-packages[/\\]|/usr/(?:local/)?lib/(?:python|php|node|ruby|jvm)|"
    r"/usr/share/(?:php|java)/|<frozen |\bnode:internal\b|\(node:|\(internal/|\binternal/(?:modules|process|timers)|"
    r"/\.?gems?/|/go/pkg/mod/|/usr/local/go/src/|/rustc/|\.cargo/registry/|/\.pnpm/|webpack-internal:|"
    r"\[internal function\]|^\s*at (?:java|javax|jdk|sun|kotlin|scala|org\.springframework|org\.apache)\.|"
    r"^\s*at <anonymous>|^\s*at new Promise \(<anonymous>\)")
# Lines that only say a trace starts or ends.
HEADER = re.compile(r"^\s*(?:Stack trace:|PHP Stack trace:|\[stacktrace\]|Traceback \(most recent call last\):|"
                    r"\{main\}|#\d+ \{main\}|\"\}|PHP\s+\d+\.\s+\{main\}\(\).*)\s*$")
PY_FRAME = re.compile(r'^\s*File "')


def frames(detail: list[str], keep: int | None) -> tuple[list[str], int, int]:
    """The stack trace's lines of the project's own code, without their indentation (a
    Python frame's source line follows it, indented by two): (the first <keep> of them;
    for None, all of them, with each run of library and vendor lines as one line, "… N
    library frames"), how many library frames were left out, how many project lines weren't shown."""
    out: list[str] = []
    library = hidden = shown = 0
    run = 0                             # library frames in a row (all kept: shown as one line)
    py_owner: bool | None = None        # the Python frame a source line belongs to: True kept, False left out
    for line in detail:
        text = line.rstrip()
        if not text.strip() or HEADER.match(text):
            py_owner = None
            continue
        if py_owner is not None and not PY_FRAME.match(text) and text.startswith("    "):
            if py_owner:                # the source line of a Python frame shown above it
                out.append("  " + text.strip())
            py_owner = None
            continue
        is_py = bool(PY_FRAME.match(text))
        if LIBRARY.search(text):
            library += 1
            run += 1
            py_owner = False if is_py else None
            continue
        if run and keep is None:
            out.append(f"… {run} library frame{'' if run == 1 else 's'}")
        run = 0
        if keep is None or shown < keep:
            out.append(text.strip())
            shown += 1
            py_owner = True if is_py else None
        else:
            hidden += 1
            py_owner = False if is_py else None
    if run and keep is None:
        out.append(f"… {run} library frame{'' if run == 1 else 's'}")
    return out, library, hidden


def seen(t: float | None, now: float) -> str:
    if t is None:
        return "no time in the log"
    stamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(t))
    ago = max(0, now - t)
    if ago < 90:
        rel = f"{int(ago)} s ago"
    elif ago < 90 * 60:
        rel = f"{round(ago / 60)} min ago"
    elif ago < 36 * 3600:
        rel = f"{round(ago / 3600)} h ago"
    else:
        rel = f"{round(ago / 86400)} days ago"
    return f"{stamp} ({rel})"


def cut(text: str, n: int) -> str:
    text = " ".join(text.split()) if "\n" not in text else text.strip()
    return text if len(text) <= n else text[:n - 1] + "…"


def heading(res: dict) -> list[str]:
    name = res["copy"]
    if not res.get("declared"):
        return [f"{name}: its .tinyguy.toml has no [errors] table, so Tiny Guy doesn't know where its errors are "
                "written (Tiny Guy's docs/REPO-CONFIG.md, [errors])."] + [f"note: {n}" for n in res["notes"]]
    since = (f" since its site started at {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(res['since']))}"
             if isinstance(res.get("since"), (int, float)) else "")
    n, g = res.get("count", 0), len(res["groups"])
    mb = (res.get("read_bytes") or 0) // (1024 * 1024)
    where = f", from the last {mb} MB of {', '.join(res['sources'])}" if mb and res["sources"] else ""
    return [f"{name}: {n} error{'' if n == 1 else 's'}{since} in {g} group{'' if g == 1 else 's'}, newest first{where}."]


def group_lines(i: int, g: dict, now: float, keep: int | None, message: int) -> list[str]:
    times = "once" if g["count"] == 1 else f"{g['count']} times"
    when = f"last {seen(g['last_seen'], now)}" if g["last_seen"] is not None else seen(None, now)
    out = [f"{i + 1}. {g['level']}, {times}, {when}, {g['source']}",
           "   " + cut(g["message"], message).replace("\n", "\n   ")]
    lines, library, hidden = frames(g["detail"], keep)
    out += [f"     {x}" for x in lines]
    rest = []
    if hidden:
        rest.append(f"{hidden} more line{'' if hidden == 1 else 's'}")
    if library and keep is not None:
        rest.append(f"{library} library frame{'' if library == 1 else 's'} left out")
    if rest:
        out.append(f"     ({', '.join(rest)})")
    return out


def brief(res: dict, top: int = TOP, keep: int = FRAMES, now: float | None = None) -> str:
    """The brief of one copy's errors (errors.read)."""
    now = time.time() if now is None else now
    out = heading(res)
    if not res.get("declared"):
        return "\n".join(out) + "\n"
    groups = res["groups"]
    if not groups:
        out.append("No errors.")
    for i, g in enumerate(groups[:top]):
        out += [""] + group_lines(i, g, now, keep, MESSAGE)
    out += [f"note: {n}" for n in res["notes"]]
    if len(groups) > top:
        out += ["", f"Showing {top} of {len(groups)}: `tg-errors-brief {res['copy']} --top {len(groups)}` lists them all."]
    if groups:
        out += ["", f"One in full: `tg-errors-brief --pick {res['copy']} <n>`."]
    return "\n".join(out) + "\n"


def picked(res: dict, i: int, how: str, now: float | None = None) -> str:
    """One error in full: its message, and every line of its stack trace (runs of library
    frames as one line each)."""
    now = time.time() if now is None else now
    g = res["groups"][i]
    out = heading(res) + ["", f"Picked {how}:", ""] + group_lines(i, g, now, None, FULL_MESSAGE)
    if g.get("first_seen") and g["count"] > 1:
        out.append(f"   first seen {seen(g['first_seen'], now)}")
    out += [f"note: {n}" for n in res["notes"]]
    out += ["", f"Read the list again after the fix: `tg-errors-brief {res['copy']}` (or `dev errors {res['copy']}`); "
            f"`--since-start` counts only the errors since the site last started."]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ the command
def parse(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="tg-errors-brief", description="A copy's errors as a short brief for a coding agent.")
    ap.add_argument("words", nargs="*", help="[<copy>]; with --pick: [<copy>] [<n> | <text>]")
    ap.add_argument("--pick", action="store_true", help="one error in full: number n, the newest matching <text>, "
                                                        "or the most frequent fatal error, then error")
    ap.add_argument("--top", type=int, default=TOP, help=f"how many groups to list (default {TOP})")
    ap.add_argument("--frames", type=int, default=FRAMES, help=f"stack-trace lines of the project's code per group (default {FRAMES})")
    ap.add_argument("--since-start", action="store_true", help="only the errors since the copy's site last started")
    a = ap.parse_args(argv)
    if not 1 <= a.top <= 200 or not 0 <= a.frames <= 40:
        ap.error("--top is 1 to 200, --frames 0 to 40")
    return a


def run(argv: list[str], out=None, env: dict | None = None, cwd: str | None = None) -> int:
    out = out or sys.stdout
    a = parse(argv)
    words = list(a.words)
    if words and errors.is_copy(words[0], env):
        copies, group = [words.pop(0)], False
    else:
        if words and not a.pick:
            raise api.Refused(f"there is no copy called {words[0]} in ~/projects (`dev status` lists your copies)")
        copies, group = errors.from_cwd(cwd, env)
    if not a.pick:
        texts = [brief(errors.read(c, a.since_start, env=env), a.top, a.frames) for c in copies]
        out.write("\n".join(texts))
        return 0
    what = " ".join(words)
    if group and what.isdigit():
        raise api.Refused(f"this is a group's folder: name the copy with the number (tg-errors-brief --pick <copy> {what}); "
                          f"its copies: {', '.join(copies)}")
    results = [errors.read(c, a.since_start, env=env) for c in copies]
    found = [(r, *_try_pick(r, what)) for r in results if r.get("declared") and r["groups"]]
    found = [f for f in found if f[1] is not None]
    if not found:
        why = [r for r in results if not r.get("declared")]
        if what and any(r.get("declared") and r["groups"] for r in results):
            raise api.Refused(f"no error's message contains {what!r}")
        out.write("\n".join(brief(r, a.top, a.frames) for r in results))
        if not why:
            out.write("Nothing to fix.\n")
        return 0
    if len(found) > 1:              # a group's folder: the copy whose pick ranks first
        found.sort(key=lambda f: (errors.LEVEL_RANK.get(f[0]["groups"][f[1]]["level"], 1),
                                  -f[0]["groups"][f[1]]["count"]) if not what else (-(f[0]["groups"][f[1]]["last_seen"] or 0),))
    r, i, how = found[0]
    out.write(picked(r, i, how))
    return 0


def _try_pick(res: dict, what: str) -> tuple[int | None, str]:
    try:
        return errors.pick(res["groups"], what)
    except api.Refused:
        if what and not what.isdigit():
            return None, ""
        raise


def main(argv: list[str]) -> int:
    os.umask(0o077)
    try:
        return run(argv)
    except api.Refused as e:
        print(f"tg-errors-brief: {e}", file=sys.stderr)
        return 1
