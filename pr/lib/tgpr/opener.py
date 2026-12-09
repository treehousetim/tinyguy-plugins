"""Opening a pull request from a copy's branch, or updating the open one; and reading it back.

The same work for tg-pr and the panel's Open button:
  1. the branch: not detached, not the repository's default branch;
  2. no uncommitted changes, and every required check passed (checks.py);
  3. the pull request from that branch, if one is open (gh);
  4. a push of the branch when GitHub doesn't have its last commit (never a force-push);
  5. an open pull request: only its Checks section is rewritten. None: one is opened with the
     summary and the Checks section as its description.
"""
from __future__ import annotations

import re

from tinyguy import pluginapi as api

from . import body, checks, github
from .copies import Copy

MAX_TITLE = 256


def target(c: Copy, gh: github.GitHub, base: str | None = None) -> tuple[str, str, str]:
    """(branch, base, default branch); Refused on a detached HEAD or the default branch."""
    branch = c.branch()
    if not branch:
        raise api.Refused(f"{c.name} isn't on a branch (HEAD is detached). Switch to the branch for the pull request.")
    default = c.default_branch() or gh.default_branch()
    if branch == default:
        raise api.Refused(f"{c.name} is on {branch}, the repository's default branch. A pull request needs a "
                          f"branch of its own: git switch -c <name>.")
    base = base or default
    if branch == base:
        raise api.Refused(f"{branch} can't be the base of its own pull request")
    return branch, base, default


def uncommitted(c: Copy) -> str:
    ch = c.changes()
    if not ch:
        return ""
    shown = ", ".join(ch[:5]) + (f" and {len(ch) - 5} more" if len(ch) > 5 else "")
    return f"{c.name} has uncommitted changes ({len(ch)} file{'s' if len(ch) != 1 else ''}: {shown}). Commit them first."


def reasons(c: Copy, branch: str, base: str, st: dict) -> list[str]:
    """Why a pull request can't be opened from <branch> now, without asking GitHub."""
    out = [x for x in (uncommitted(c), checks.refusal(st, c.name)) if x]
    if c.ahead(base) == 0:
        out.append(f"{branch} has no commits that origin/{base} doesn't have.")
    return out


def default_title(c: Copy, base: str, branch: str) -> str:
    """The only commit's subject; with several, the branch's name in words."""
    subjects = c.subjects(base)
    if len(subjects) == 1:
        return subjects[0][:MAX_TITLE]
    words = re.sub(r"[-_/]+", " ", branch).strip() or branch
    return (words[0].upper() + words[1:])[:MAX_TITLE]


def open_or_update(c: Copy, gh: github.GitHub, *, title: str | None = None, summary: str = "",
                   base: str | None = None, draft: bool | None = None, draft_default: bool = False) -> dict:
    """{"lines": [what was done, ..., the address], "url", "number", "opened": bool}."""
    branch, base, _ = target(c, gh, base)
    st = checks.state(c.home, c.name, c.path)
    why = reasons(c, branch, base, st)
    if why:
        raise api.Refused("\n".join(why))
    pr = gh.find(branch)
    if pr and pr.get("state") != "OPEN":
        pr = None
    lines = []
    pushed = c.push(branch)
    head = c.head()
    lines.append(f"Pushed {branch} to {gh.repo} ({pushed} commit{'s' if pushed != 1 else ''})." if pushed
                 else f"GitHub already has {branch} at {head[:12]}.")
    sec = body.section(st, head, c.head_time())
    if pr:
        number, url = int(pr["number"]), str(pr["url"])
        old = (pr.get("body") or "").replace("\r\n", "\n")
        new = body.replace(old, sec)
        if not body.fits(new):
            raise api.Refused(f"The description of pull request #{number} would be longer than GitHub takes.")
        if new != old:
            gh.set_body(number, new)
            lines.append(f"Rewrote the Checks section of pull request #{number} ({branch} into {pr.get('baseRefName') or base}).")
        else:
            lines.append(f"The Checks section of pull request #{number} was up to date already.")
        if summary.strip():
            lines.append("The summary passed in wasn't used: on an open pull request tg-pr changes only the Checks section.")
        if title:
            lines.append("The title passed in wasn't used: on an open pull request tg-pr changes only the Checks section.")
        if draft is not None and draft != (pr.get("isDraft") is True):
            lines.append(f"It stays {'a draft' if pr.get('isDraft') else 'ready for review'}: tg-pr doesn't change that.")
        opened = False
    else:
        as_draft = draft_default if draft is None else draft
        t = (title or "").strip() or default_title(c, base, branch)
        text = body.compose(summary, sec)
        if not body.fits(text):
            raise api.Refused(f"The summary is too long: GitHub takes {body.MAX_BODY} characters with the Checks section.")
        number, url = gh.create(base, branch, t[:MAX_TITLE], text, as_draft)
        lines.append(f"Opened pull request #{number}{' as a draft' if as_draft else ''}: {branch} into {base}.")
        opened = True
    lines.append(url)
    return {"lines": lines, "url": url, "number": number, "opened": opened}


# ------------------------------------------------------------------ reading
REVIEW_WORDS = {"approved": "approved", "changes_requested": "changes requested", "commented": "commented",
                "dismissed": "dismissed", "pending": "pending", "review_required": "review required"}


def status_lines(s: dict) -> list[str]:
    """tg-pr --status: the pull request (github.summary) in lines."""
    state = {"open": "open", "closed": "closed", "merged": "merged"}[s["state"]]
    if s["state"] == "open":
        state += ", draft" if s["draft"] else ", ready for review"
    lines = [f"Pull request #{s['number']}: {s['title']}", s["url"], f"State: {state}",
             f"Branch: {s['head']} into {s['base']}"]
    who = "; ".join(f"{r['author']}: {REVIEW_WORDS.get(r['state'], r['state'])}" for r in s["reviews"])
    decision = REVIEW_WORDS.get(s["review"], "")
    lines.append("Review: " + (f"{decision} ({who})" if decision and who else decision or who or "none"))
    ci = s["ci"]
    if ci["state"] == "none":
        lines.append("CI: no checks reported")
    else:
        parts = [f"{len(ci['failing'])} failing"] if ci["failing"] else []
        parts += [f"{len(ci['pending'])} pending"] if ci["pending"] else []
        parts.append(f"{ci['passing']} passing")
        lines.append(f"CI: {ci['state']} ({', '.join(parts)} of {ci['total']})")
        for x in ci["failing"]:
            lines.append(f"  failing: {x['name']}" + (f"  {x['url']}" if x["url"] else ""))
        for x in ci["pending"]:
            lines.append(f"  pending: {x['name']}")
    return lines
