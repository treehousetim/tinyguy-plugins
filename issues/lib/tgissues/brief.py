"""An issue as a compact brief for a coding agent's context, and its branch name."""
from __future__ import annotations

import re
import unicodedata

BRANCH_MAX = 50
BODY_MAX = 20000          # characters of the description shown
COMMENT_MAX = 4000        # characters of each comment shown
COMMENTS_SHOWN = 20       # the last comments shown, at most
COMMENTS_BUDGET = 30000   # characters of all the comments shown: earlier ones are left out past it


def branch_name(n: int, title: str) -> str:
    """issue-<n>-<slug of the title>: lower-case letters, digits and hyphens, at most 50
    characters, cut at a word where it can be."""
    base = f"issue-{n}"
    ascii_title = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
    if not slug:
        return base
    name = f"{base}-{slug}"
    if len(name) <= BRANCH_MAX:
        return name
    cut = name[:BRANCH_MAX]
    if name[BRANCH_MAX] != "-" and cut.rfind("-") > len(base):
        cut = cut[:cut.rfind("-")]
    return cut.rstrip("-")


def _day(stamp) -> str:
    return str(stamp or "")[:10]


def _who(user) -> str:
    return str(user["login"]) if isinstance(user, dict) and user.get("login") else "someone"


def _text(s, limit: int, url: str) -> str:
    s = str(s or "").replace("\r\n", "\n").strip()
    if len(s) <= limit:
        return s
    return f"{s[:limit].rstrip()}\n[... {len(s) - limit} more characters: {url}]"


def state_of(issue: dict) -> str:
    state = str(issue.get("state") or "open")
    reason = str(issue.get("state_reason") or "")
    if state == "closed" and reason:
        return f"closed ({reason.replace('_', ' ')})"
    return state


def brief(repo: str, issue: dict, comments: list[dict]) -> str:
    """The issue as text: a header (state, labels, assignees, address, branch), the
    description, and the last comments (a note says how many earlier ones aren't shown)."""
    n = issue.get("number")
    url = str(issue.get("html_url") or f"https://github.com/{repo}/issues/{n}")
    labels = ", ".join(str(lb.get("name")) for lb in issue.get("labels") or [] if isinstance(lb, dict)) or "none"
    assignees = ", ".join(_who(a) for a in issue.get("assignees") or []) or "none"
    lines = [f"GitHub issue {repo}#{n}: {issue.get('title') or ''}",
             f"State: {state_of(issue)}. Opened by {_who(issue.get('user'))} on {_day(issue.get('created_at'))}"
             + (f", closed on {_day(issue.get('closed_at'))}" if issue.get("closed_at") else "") + ".",
             f"Labels: {labels}",
             f"Assignees: {assignees}"]
    milestone = issue.get("milestone")
    if isinstance(milestone, dict) and milestone.get("title"):
        lines.append(f"Milestone: {milestone['title']}")
    lines += [f"Address: {url}",
              f"Suggested branch: {branch_name(int(n or 0), str(issue.get('title') or ''))}",
              "", "## Description", "",
              _text(issue.get("body"), BODY_MAX, url) or "(no description)"]
    total = max(int(issue.get("comments") or 0), len(comments))
    if total:
        shown, used = [], 0
        for i, c in reversed(list(enumerate(comments))):
            text = _text(c.get("body"), COMMENT_MAX, str(c.get("html_url") or url)) or "(empty)"
            if shown and used + len(text) > COMMENTS_BUDGET:
                break
            shown.insert(0, (total - len(comments) + i + 1, c, text))
            used += len(text)
        lines += ["", f"## Comments ({total})"]
        hidden = total - len(shown)
        if hidden > 0:
            lines += ["", f"(The {hidden} earliest comment{'s are' if hidden != 1 else ' is'} not shown: {url})"]
        for k, c, text in shown:
            lines += ["", f"### Comment {k} of {total}: {_who(c.get('user'))}, {_day(c.get('created_at'))}", "", text]
    else:
        lines += ["", "## Comments: none"]
    return "\n".join(lines) + "\n"


def one_line(issue: dict) -> str:
    """An issue in a list: #n  title  [labels]  (assignees)"""
    labels = ", ".join(str(lb.get("name")) for lb in issue.get("labels") or [] if isinstance(lb, dict))
    assignees = ", ".join(_who(a) for a in issue.get("assignees") or [])
    out = f"#{issue.get('number')}  {issue.get('title') or ''}"
    if labels:
        out += f"  [{labels}]"
    if assignees:
        out += f"  ({assignees})"
    return out
