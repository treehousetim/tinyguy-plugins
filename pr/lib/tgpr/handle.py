"""The Pull request panel's handler: Tiny Guy runs `handle` as the person using the panel on a
copy's card (or a group's), with one call on stdin (pluginapi.handler). The card is
context["session"]["name"]; a group's card covers the copies in its folder.

    view {copy?}    a copy's card, or a group's with {copy} naming one of its copies:
                    {"kind": "copy", "copy", "repo", "branch", "base", "pr": <github.summary> or null,
                     "blocked": [why a pull request can't be opened now], "github_error": gh's refusal or ""}
                    a group's card without {copy}: {"kind": "group", "group", "members": [copy, ...]}
    open {copy?}    tg-pr --draft with an empty summary: {"lines": [...], "url", "number", "opened"}
"""
from __future__ import annotations

import os
from pathlib import Path

from tinyguy import pluginapi as api

from . import checks, copies, github, opener

BUDGET = 18          # seconds of the 20 Tiny Guy gives a call


class Actions:
    def __init__(self, home: Path | None = None, budget: float = BUDGET):
        self.home, self.seconds = home, budget

    def _home(self) -> Path:
        return self.home or Path.home()

    def _name(self, request: dict, context: dict) -> tuple[str, list[str] | None]:
        """(the card's name, its group's copies or None)."""
        s = context.get("session") if isinstance(context, dict) else None
        name = s.get("name") if isinstance(s, dict) else None
        if not isinstance(name, str) or not copies.NAME_RE.fullmatch(name):
            raise api.Refused("this panel belongs to a copy's card; none was named")
        return name, copies.group_members(self._home(), name)

    def _copy(self, request: dict, context: dict) -> str | None:
        """The copy a call is about; None for a group's card without {copy}."""
        name, members = self._name(request, context)
        want = request.get("copy")
        if want is not None and not isinstance(want, str):
            raise api.Refused("copy must be a copy's name")
        if members is None:
            if want not in (None, name):
                raise api.Refused("that copy isn't this card's")
            return name
        if want is None:
            return None
        if want not in members:
            raise api.Refused(f"{want} isn't in this group")
        return want

    def _open_copy(self, name: str) -> tuple[copies.Copy, github.GitHub]:
        home = self._home()
        budget = copies.Budget(self.seconds)
        c = copies.by_name(name, home, None, budget)
        repo = c.repo()
        c.env = github.env_for(home, repo)
        return c, github.GitHub(repo, c.env, c.path, budget)

    def view(self, request: dict, context: dict) -> dict:
        name = self._copy(request, context)
        if name is None:
            group, members = self._name(request, context)
            return {"kind": "group", "group": group, "members": members}
        c, gh = self._open_copy(name)
        out = {"kind": "copy", "copy": name, "repo": gh.repo, "branch": c.branch(), "base": "", "pr": None,
               "blocked": [], "github_error": ""}
        try:
            branch, base, _ = opener.target(c, gh)
            out["base"] = base
            out["blocked"] = opener.reasons(c, branch, base, checks.state(c.home, name, c.path))
        except api.Refused as e:
            out["blocked"] = [str(e)]
        if out["branch"]:
            try:
                pr = gh.find(out["branch"])
                out["pr"] = github.summary(pr) if pr else None
            except api.Refused as e:
                out["github_error"] = str(e)
        return out

    def open(self, request: dict, context: dict) -> dict:
        name = self._copy(request, context)
        if name is None:
            raise api.Refused("name one of the group's copies")
        c, gh = self._open_copy(name)
        return opener.open_or_update(c, gh, summary="", draft=True)

    def table(self) -> dict:
        return {"view": self.view, "open": self.open}


def main(stdin=None, stdout=None, actions: Actions | None = None) -> int:
    os.umask(0o077)
    return api.handler((actions or Actions()).table(), stdin, stdout)
