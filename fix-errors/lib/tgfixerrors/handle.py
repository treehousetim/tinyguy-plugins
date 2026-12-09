"""The Errors to fix panel's handler: Tiny Guy runs `handle` as the person using the panel
(a copy's or group's card), with one call on stdin (pluginapi.handler). The card's name is
context["session"]["name"]; its agent terminal is context["session"]["tmux"].

    errors {copy?}          {"copies": [...], "group": bool, "copy", "declared", "count", "sources",
                             "notes", "shown", "groups": [{n, level, count, message, source,
                             last_seen, frames, cut}], "running": [agent ids]}
                            the copy's errors (`dev errors <copy> --json`), the first
                            PANEL_GROUPS of them; copy: one of the card's copies (default the first)
    fix {copy, agent, n, message, source}
                            {"typed": line, "agent"}: reads the errors again, finds that error's
                            number in the list (it moves when newer errors come), and types
                            `/fix-errors [<copy>] <n>` and Enter into that agent's window of the
                            card's agent terminal (`/prompts:fix-errors` for Codex CLI)
"""
from __future__ import annotations

import os
import subprocess

from tinyguy import pluginapi as api

from . import brief, errors

PANEL_GROUPS = 50           # errors in an answer (Tiny Guy takes answers up to 256 KB)
PANEL_MESSAGE = 1000        # characters of each message
PANEL_FRAMES = 3            # project frames of each
READ_TIMEOUT = 16           # seconds: a handler has 20
COMMAND = {"codex": "/prompts:fix-errors"}       # how each agent names the plugin's command; others /fix-errors


def card(context: dict) -> tuple[str, str]:
    """The card's name and its agent terminal's tmux session."""
    s = context.get("session") if isinstance(context, dict) else None
    name = s.get("name") if isinstance(s, dict) else None
    tmux = s.get("tmux") if isinstance(s, dict) else None
    if not isinstance(name, str) or not name or not isinstance(tmux, str) or not tmux:
        raise api.Refused("this panel belongs to a copy's card; none was named")
    return name, tmux


class Actions:
    """The handler's actions, with reading the errors and tmux as parameters (tests)."""

    def __init__(self, read=None, run=api.tmux, env: dict | None = None):
        self.env = env
        self.read = read or (lambda copy: errors.read(copy, timeout=READ_TIMEOUT, env=self.env))
        self.run = run

    def copies(self, context: dict, request: dict) -> tuple[list[str], bool, str]:
        name, _ = card(context)
        copies, group = errors.of_name(name, self.env)
        copy = request.get("copy") or copies[0]
        if not isinstance(copy, str) or copy not in copies:
            raise api.Refused(f"{copy} isn't one of this card's copies")
        return copies, group, copy

    def running(self, context: dict) -> list[str]:
        try:
            return api.Terminal.of(card(context)[1], self.run).agents_running()
        except (api.Refused, OSError, subprocess.SubprocessError):     # no agent terminal running, no tmux
            return []

    def errors(self, request: dict, context: dict) -> dict:
        copies, group, copy = self.copies(context, request)
        res = self.read(copy)
        shown = []
        for i, g in enumerate(res["groups"][:PANEL_GROUPS]):
            lines, _, _ = brief.frames(g["detail"], PANEL_FRAMES)
            msg = g["message"]
            shown.append({"n": i + 1, "level": g["level"], "count": g["count"], "source": g["source"],
                          "last_seen": g["last_seen"], "message": msg[:PANEL_MESSAGE],
                          "cut": len(msg) > PANEL_MESSAGE, "frames": [x[:300] for x in lines]})
        return {"copies": copies, "group": group, "copy": copy, "declared": bool(res.get("declared")),
                "count": res.get("count", 0) if isinstance(res.get("count"), int) else 0,
                "sources": res["sources"][:20], "notes": [n[:300] for n in res["notes"][:10]],
                "total": len(res["groups"]), "groups": shown, "running": self.running(context)}

    def fix(self, request: dict, context: dict) -> dict:
        copies, group, copy = self.copies(context, request)
        agent = request.get("agent")
        if not isinstance(agent, str) or agent not in {a.get("id") for a in context.get("agents") or []}:
            raise api.Refused("pick one of the agents turned on on this machine")
        n, message, source = request.get("n"), request.get("message"), request.get("source")
        if not isinstance(n, int) or isinstance(n, bool) or n < 1 or not isinstance(message, str) \
                or not isinstance(source, str):
            raise api.Refused("say which error: its number, message and source")
        terminal = api.Terminal.of(card(context)[1], self.run)
        terminal.target(agent)                          # Refused when that agent isn't running there
        try:
            groups = self.read(copy)["groups"]
        except api.Refused:
            groups = None                               # couldn't read them again in time: the panel's number
        if groups is not None:
            want = {"message": message, "source": source}
            at = [i for i, g in enumerate(groups) if g["source"] == source and g["message"].startswith(message)] or \
                 [i for i, g in enumerate(groups) if errors.same_error(g, want)]
            if not at:
                raise api.Refused("that error isn't in the copy's list of errors: select Read again")
            n = at[0] + 1
        line = f"{COMMAND.get(agent, '/fix-errors')} {copy + ' ' if group else ''}{n}"
        terminal.type_into(agent, line)
        return {"typed": line, "agent": agent}

    def table(self) -> dict:
        return {"errors": self.errors, "fix": self.fix}


def main(stdin=None, stdout=None, actions: Actions | None = None) -> int:
    os.umask(0o077)
    return api.handler((actions or Actions()).table(), stdin, stdout)
