"""gh, run as the person, with the GitHub token Tiny Guy links for the repository.

Tiny Guy keeps ~/.config/tinyguy/github/repo/<owner>__<repo>.token pointing at the token the
person's copies of that repository use (their own covering it, else a shared one). When it
is there, gh gets it as GH_TOKEN, in its environment (never in arguments); otherwise GH_TOKEN
stays as it was, and without one gh uses its own login. Bodies go to gh on stdin.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from tinyguy import pluginapi as api

from .copies import Budget, last_lines, run

FIELDS = ("number,title,url,state,isDraft,reviewDecision,latestReviews,statusCheckRollup,headRefName,"
          "baseRefName,isCrossRepository,headRepositoryOwner,body,updatedAt")
PULL_RE = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/(\d+)")
PASSING = {"SUCCESS", "NEUTRAL", "SKIPPED", "STALE"}
FAILING = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}


def token_file(home: Path, repo: str) -> Path:
    return home / ".config" / "tinyguy" / "github" / "repo" / f"{repo.replace('/', '__')}.token"


def env_for(home: Path, repo: str, base: dict | None = None) -> dict:
    """The environment for gh and git: <base> (this process's), with the repository's linked
    token as GH_TOKEN when there is one, and no prompts."""
    env = dict(os.environ if base is None else base)
    try:
        tok = token_file(home, repo).read_text().strip()
    except OSError:
        tok = ""
    if tok and "\n" not in tok:
        env["GH_TOKEN"] = tok
        env.pop("GITHUB_TOKEN", None)
    env.update({"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "GIT_TERMINAL_PROMPT": "0",
                "NO_COLOR": "1"})
    return env


def explain(stderr: str, repo: str) -> str:
    text = last_lines(stderr)
    low = text.lower()
    if "auth login" in low or "http 401" in low or "bad credentials" in low:
        return (f"GitHub didn't accept a login for {repo}: add a GitHub token that covers it on Tiny Guy "
                f"(Settings → GitHub tokens), or sign in to gh. gh said: {text}")
    if "could not resolve to a repository" in low or "http 404" in low:
        return f"GitHub didn't show {repo} to this login (no access, or no such repository). gh said: {text}"
    return f"gh: {text}" if text else "gh failed and said nothing"


class GitHub:
    def __init__(self, repo: str, env: dict | None, cwd: Path | str, budget: Budget | None = None):
        self.repo, self.env, self.cwd, self.budget = repo, env, cwd, budget

    def gh(self, *args: str, stdin: str | None = None, timeout: float = 60) -> str:
        r = run(["gh", *args], self.cwd, self.env, timeout, stdin, self.budget)
        if r.returncode:
            raise api.Refused(explain(r.stderr or r.stdout, self.repo))
        return r.stdout

    def default_branch(self) -> str:
        out = self.gh("repo", "view", self.repo, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name")
        name = out.strip()
        if not name:
            raise api.Refused(f"GitHub gave no default branch for {self.repo}")
        return name

    def find(self, branch: str) -> dict | None:
        """The pull request from <branch> of this repository (not a fork's branch of the same
        name): the open one, else the newest closed or merged one; None when there is none."""
        out = self.gh("pr", "list", "--repo", self.repo, "--head", branch, "--state", "all", "--limit", "20",
                      "--json", FIELDS)
        try:
            prs = json.loads(out or "[]")
        except ValueError:
            raise api.Refused("gh's answer wasn't JSON") from None
        owner = self.repo.split("/")[0].lower()
        mine = [p for p in prs if isinstance(p, dict) and p.get("headRefName") == branch
                and not p.get("isCrossRepository")
                and ((p.get("headRepositoryOwner") or {}).get("login") or owner).lower() == owner]
        open_ = [p for p in mine if p.get("state") == "OPEN"]
        if open_:
            return open_[0]
        mine.sort(key=lambda p: p.get("number") or 0, reverse=True)
        return mine[0] if mine else None

    def create(self, base: str, branch: str, title: str, body: str, draft: bool) -> tuple[int, str]:
        args = ["pr", "create", "--repo", self.repo, "--base", base, "--head", branch, "--title", title,
                "--body-file", "-"]
        if draft:
            args.append("--draft")
        out = self.gh(*args, stdin=body)
        m = None
        for m in PULL_RE.finditer(out):
            pass
        if not m:
            raise api.Refused(f"gh opened something but gave no pull request address: {last_lines(out)}")
        return int(m.group(1)), m.group(0)

    def set_body(self, number: int, body: str) -> None:
        self.gh("pr", "edit", str(number), "--repo", self.repo, "--body-file", "-", stdin=body)


# ------------------------------------------------------------------ reading a pull request
def rollup(items) -> dict:
    """CI from statusCheckRollup: {"state": "failing" | "pending" | "passing" | "none",
    "failing": [{name, url}], "pending": [{name, url}], "passing": n, "total": n}."""
    failing, pending, passing = [], [], 0
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        if it.get("__typename") == "StatusContext" or "context" in it:
            name, url, state = it.get("context") or "", it.get("targetUrl") or "", (it.get("state") or "").upper()
            kind = "passing" if state == "SUCCESS" else "failing" if state in FAILING else "pending"
        else:
            name = it.get("name") or ""
            wf = it.get("workflowName") or ""
            name = f"{wf} / {name}" if wf and name and wf != name else name or wf
            url = it.get("detailsUrl") or ""
            if (it.get("status") or "").upper() != "COMPLETED":
                kind = "pending"
            else:
                c = (it.get("conclusion") or "").upper()
                kind = "passing" if c in PASSING else "failing" if c in FAILING else "pending"
        entry = {"name": str(name)[:200], "url": str(url)[:500]}
        if kind == "failing":
            failing.append(entry)
        elif kind == "pending":
            pending.append(entry)
        else:
            passing += 1
    total = len(failing) + len(pending) + passing
    state = "failing" if failing else "pending" if pending else "passing" if total else "none"
    return {"state": state, "failing": failing, "pending": pending, "passing": passing, "total": total}


def reviews(latest) -> list[dict]:
    """Each reviewer's latest review: [{author, state}] (state: approved, changes_requested,
    commented, dismissed, pending)."""
    out = []
    for r in latest if isinstance(latest, list) else []:
        if isinstance(r, dict):
            who = (r.get("author") or {}).get("login") or "someone"
            out.append({"author": str(who)[:60], "state": str(r.get("state") or "").lower()[:30]})
    return out


def summary(pr: dict) -> dict:
    """What the panel and tg-pr --status show of a pull request."""
    state = str(pr.get("state") or "").lower()
    return {"number": pr.get("number"), "title": str(pr.get("title") or "")[:300], "url": str(pr.get("url") or ""),
            "state": state if state in ("open", "closed", "merged") else "open",
            "draft": pr.get("isDraft") is True, "head": pr.get("headRefName") or "", "base": pr.get("baseRefName") or "",
            "review": str(pr.get("reviewDecision") or "").lower(), "reviews": reviews(pr.get("latestReviews")),
            "ci": rollup(pr.get("statusCheckRollup")), "updated": pr.get("updatedAt") or ""}
