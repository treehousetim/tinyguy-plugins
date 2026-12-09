"""tg-pr: open a pull request from a copy's branch with gh, or update the one that is open.

    tg-pr [<copy>] [--title TITLE] [--body TEXT] [--base BRANCH] [--draft | --ready] [--run-checks]
    tg-pr [<copy>] --status

Runs as the person who runs it. Without <copy>, the copy is the one the current folder is in.
The summary comes from --body, or from stdin when stdin is a pipe or a file (a heredoc).
Exit status: 0 done, 1 refused or failed (one or more lines on stderr), 2 a usage error.
"""
from __future__ import annotations

import argparse
import os
import stat
import sys
from pathlib import Path

from tinyguy import pluginapi as api

from . import PLUGIN, checks, copies, github, opener

MAX_SUMMARY = 50_000


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="tg-pr",
        description="Open a pull request from a copy's branch, or update the open one (Tiny Guy).",
        epilog="The summary comes from --body, or from stdin when stdin is a pipe or a file "
               "(tg-pr <<'EOF' ... EOF). An open pull request gets only its Checks section rewritten.")
    ap.add_argument("copy", nargs="?", help="the copy (default: the one this folder is in)")
    ap.add_argument("--title", help="the title of a new pull request (default: the only commit's "
                                    "subject, or the branch's name)")
    ap.add_argument("--body", help="the summary at the top of a new pull request's description")
    ap.add_argument("--base", help="the branch to merge into (default: the repository's default branch)")
    d = ap.add_mutually_exclusive_group()
    d.add_argument("--draft", dest="draft", action="store_const", const=True, help="open it as a draft")
    d.add_argument("--ready", dest="draft", action="store_const", const=False, help="open it ready for review")
    ap.add_argument("--run-checks", action="store_true", help="run the copy's checks first (dev check <copy>)")
    ap.add_argument("--status", action="store_true", help="print the pull request's state, reviews and CI")
    return ap


def piped_stdin() -> bool:
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError, AttributeError):
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISREG(mode)


def read_summary(a) -> str:
    if a.body is not None:
        text = a.body
    elif not a.status and piped_stdin():
        text = sys.stdin.read(MAX_SUMMARY + 1)
    else:
        text = ""
    if len(text) > MAX_SUMMARY:
        raise api.Refused(f"The summary is longer than {MAX_SUMMARY} characters.")
    return text


def draft_default() -> bool:
    return api.settings(PLUGIN).get("draft_default") is True


def main(argv: list[str] | None = None, cwd: str | None = None, home: Path | None = None) -> int:
    a = parser().parse_args(argv)
    if a.status and (a.title or a.body is not None or a.base or a.draft is not None or a.run_checks):
        parser().error("--status takes only the copy")
    home = home or Path.home()
    try:
        summary = read_summary(a)
        c = copies.by_name(a.copy, home) if a.copy else copies.from_folder(cwd or os.getcwd(), home)
        repo = c.repo()
        c.env = github.env_for(home, repo)
        gh = github.GitHub(repo, c.env, c.path)
        if a.status:
            branch = c.branch()
            if not branch:
                raise api.Refused(f"{c.name} isn't on a branch (HEAD is detached).")
            pr = gh.find(branch)
            print("\n".join(opener.status_lines(github.summary(pr)) if pr
                            else [f"No pull request for {branch} in {repo}."]))
            return 0
        if a.run_checks:
            opener.target(c, gh, a.base)          # the refusals that need no checks, before running them
            if checks.declared(c.path):
                print(f"Running {c.name}'s checks (dev check {c.name}):", flush=True)
                rc = checks.run_all(c.name)
                if rc:
                    st = checks.state(home, c.name, c.path)
                    for x in st["checks"]:
                        if x["status"] not in ("passed", "never run"):
                            print(f"  {x['name']}: {x['status']}; its output: {checks.log_path(home, c.name, x['name'])}")
            else:
                print(f"{c.name} has no checks ([checks] in .tinyguy.toml).")
        res = opener.open_or_update(c, gh, title=a.title, summary=summary, base=a.base, draft=a.draft,
                                    draft_default=draft_default())
        print("\n".join(res["lines"]))
        return 0
    except api.Refused as e:
        print(f"tg-pr: {e}".replace("\n", "\ntg-pr: "), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("tg-pr: interrupted", file=sys.stderr)
        return 130
