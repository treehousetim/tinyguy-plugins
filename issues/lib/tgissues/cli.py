"""tg-issue: the GitHub issues of the repository the current folder is in (its origin).

    tg-issue <number>                         the issue as a brief, with a branch name for it
    tg-issue list [--mine] [--label LABEL]    the open issues
    tg-issue start <number>                   a branch for it, assigned to you, then the brief
    tg-issue comment <number> <text>          a comment as you (<text> "-": read it from stdin)

Exit status: 0 done; 1 refused (the reason on stderr); 2 a usage error.
"""
from __future__ import annotations

import re
import subprocess
import sys

from . import brief as br
from .github import GitHub, Refused, repo_of_url, token_for

USAGE = """usage:
  tg-issue <number>                         the issue as a brief, with a branch name for it
  tg-issue list [--mine] [--label LABEL]    the open issues
  tg-issue start <number>                   switch to a branch for it (from the default branch),
                                            assign it to you, and print the brief
  tg-issue comment <number> <text>          add a comment as you ("-" for the text on stdin)
Run it in a copy's folder: the repository is its origin on GitHub."""
COMMENT_MAX = 65536
LIST_MAX = 50


class Usage(Exception):
    pass


def git(*args: str, cwd: str | None = None, timeout: float = 120) -> subprocess.CompletedProcess:
    """git as the person, with their own credential helpers (Tiny Guy's answers with the same token)."""
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False,
                          stdin=subprocess.DEVNULL)


def _last(p: subprocess.CompletedProcess) -> str:
    return ((p.stderr or p.stdout or "").strip().splitlines() or ["no message"])[-1][:300]


def here_repo() -> tuple[str, str]:
    """(the working tree's top folder, owner/repo of its origin)."""
    top = git("rev-parse", "--show-toplevel")
    if top.returncode:
        raise Refused("This folder isn't in a git repository: run tg-issue in a copy's folder.")
    root = top.stdout.strip()
    url = git("remote", "get-url", "origin", cwd=root)
    if url.returncode:
        raise Refused(f"{root} has no remote named origin, so there is no GitHub repository to use.")
    repo = repo_of_url(url.stdout.strip())
    if not repo:
        raise Refused(f"origin isn't a github.com repository ({url.stdout.strip()[:200]}).")
    return root, repo


def number(word: str) -> int:
    m = re.fullmatch(r"#?([1-9][0-9]{0,9})", word or "")
    if not m:
        raise Usage(f"{word!r} isn't an issue number")
    return int(m.group(1))


def show(gh: GitHub, n: int) -> str:
    issue = gh.issue(n)
    return br.brief(gh.repo, issue, gh.comments(n, int(issue.get("comments") or 0), br.COMMENTS_SHOWN))


def do_list(gh: GitHub, args: list[str]) -> str:
    mine, label = False, ""
    it = iter(args)
    for a in it:
        if a == "--mine":
            mine = True
        elif a == "--label":
            label = next(it, "")
            if not label:
                raise Usage("--label needs a label")
        elif a.startswith("--label="):
            label = a.split("=", 1)[1]
        else:
            raise Usage(f"list doesn't take {a!r}")
    who = ""
    if mine:
        who, why = gh.own_login()
        if not who:
            raise Refused(f"--mine needs your GitHub login: {why}.")
    issues = gh.open_issues(who, label)
    what = "open issues" + (f" assigned to {who}" if who else "") + (f" labeled {label}" if label else "")
    if not issues:
        return f"{gh.repo}: no {what}.\n"
    out = [f"{gh.repo}: {what}" + (f" (the newest {LIST_MAX})" if len(issues) > LIST_MAX else "")]
    out += [br.one_line(i) for i in issues[:LIST_MAX]]
    if len(issues) > LIST_MAX:
        out.append(f"More: https://github.com/{gh.repo}/issues")
    return "\n".join(out) + "\n"


def default_branch(gh: GitHub, root: str) -> str:
    r = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", cwd=root)
    name = r.stdout.strip().removeprefix("origin/") if r.returncode == 0 else ""
    return name or gh.default_branch()


def start(gh: GitHub, root: str, n: int) -> str:
    """Switch to the issue's branch (made from the default branch when it is new), assign
    the issue to the person when GitHub allows it, and return what happened and the brief."""
    changed = git("status", "--porcelain", "--untracked-files=no", cwd=root)
    if changed.returncode:
        raise Refused("git status failed: " + _last(changed))
    if changed.stdout.strip():
        files = [ln[3:] for ln in changed.stdout.splitlines() if ln.strip()]
        more = f" and {len(files) - 10} more" if len(files) > 10 else ""
        raise Refused(f"{root} has uncommitted changes ({', '.join(files[:10])}{more}): "
                      "commit or stash them, then run tg-issue start again.")
    issue = gh.issue(n)
    branch = br.branch_name(n, str(issue.get("title") or ""))
    said = []
    if issue.get("state") == "closed":
        said.append(f"#{n} is {br.state_of(issue)}.")
    current = git("branch", "--show-current", cwd=root).stdout.strip()
    if current == branch:
        said.append(f"Already on {branch}.")
    elif git("show-ref", "--verify", "--quiet", f"refs/heads/{branch}", cwd=root).returncode == 0:
        sw = git("switch", branch, cwd=root)
        if sw.returncode:
            raise Refused(f"git switch {branch} failed: {_last(sw)}")
        said.append(f"Switched to {branch} (it already existed here).")
    else:
        base = default_branch(gh, root)
        if not base:
            raise Refused(f"Couldn't tell which branch is {gh.repo}'s default branch.")
        remote = git("ls-remote", "--exit-code", "--heads", "origin", branch, cwd=root)
        if remote.returncode not in (0, 2):
            raise Refused("git ls-remote origin failed: " + _last(remote))
        fetch = git("fetch", "--quiet", "origin", base, *([branch] if remote.returncode == 0 else []), cwd=root)
        if fetch.returncode:
            raise Refused(f"git fetch origin {base} failed: {_last(fetch)}")
        if remote.returncode == 0:
            sw = git("switch", "-c", branch, "--track", f"origin/{branch}", cwd=root)
            done = f"Switched to {branch}, following origin/{branch} (the branch is already on GitHub)."
        else:
            sw = git("switch", "-c", branch, "--no-track", f"origin/{base}", cwd=root)
            done = f"Switched to a branch made from origin/{base}: {branch}."
        if sw.returncode:
            raise Refused(f"git switch -c {branch} failed: {_last(sw)}")
        said.append(done)
    login, why = gh.own_login()
    assigned = [str(a.get("login", "")).lower() for a in issue.get("assignees") or [] if isinstance(a, dict)]
    if not login:
        said.append(f"Not assigned: {why}.")
    elif login.lower() in assigned:
        said.append(f"#{n} is already assigned to {login}.")
    else:
        said.append(gh.assign(n, login))
        issue = gh.issue(n)               # the brief shows the assignees as they are now
    body = br.brief(gh.repo, issue, gh.comments(n, int(issue.get("comments") or 0), br.COMMENTS_SHOWN))
    return "\n".join(said) + "\n\n" + body


def comment(gh: GitHub, n: int, words: list[str], stdin=None) -> str:
    text = (stdin or sys.stdin).read(COMMENT_MAX + 1) if words == ["-"] else " ".join(words)
    text = text.strip()
    if not text:
        raise Usage("comment needs the text (or - and the text on stdin)")
    if len(text) > COMMENT_MAX:
        raise Refused(f"A comment is at most {COMMENT_MAX} characters on GitHub.")
    data = gh.comment(n, text)
    return f"Commented on {gh.repo}#{n}: {data.get('html_url') or ''}\n"


def run(args: list[str], stdin=None) -> str:
    if not args or args[0] in ("-h", "--help", "help"):
        raise Usage("")
    what, rest = args[0], args[1:]
    root, repo = here_repo()
    gh = GitHub(repo, token_for(repo))
    if what == "list":
        return do_list(gh, rest)
    if what == "start":
        if len(rest) != 1:
            raise Usage("start takes one issue number")
        return start(gh, root, number(rest[0]))
    if what == "comment":
        if len(rest) < 2:
            raise Usage("comment takes an issue number and the text")
        return comment(gh, number(rest[0]), rest[1:], stdin)
    if not re.fullmatch(r"#?[0-9]+", what):
        raise Usage(f"{what!r} isn't an issue number, list, start or comment")
    if rest:
        raise Usage(f"tg-issue <number> takes nothing after the number (to start work on it: tg-issue start {what})")
    return show(gh, number(what))


def main(args: list[str]) -> int:
    try:
        sys.stdout.write(run(args))
        return 0
    except Usage as e:
        print((f"tg-issue: {e}\n" if str(e) else "") + USAGE, file=sys.stderr)
        return 0 if args[:1] in (["-h"], ["--help"], ["help"]) else 2
    except Refused as e:
        print(f"tg-issue: {e}", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("tg-issue: git didn't finish in time.", file=sys.stderr)
        return 1
