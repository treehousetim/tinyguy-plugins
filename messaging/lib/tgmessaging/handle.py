"""The Messages panel's handler: Tiny Guy runs `handle` as the person using the panel, with
one call on stdin (pluginapi.handler). Every action works on the agent terminal the panel
belongs to (context["session"]["tmux"], checked with pluginapi.Terminal.of) and reads that
person's own message log (log.py).

    thread              {"messages": [...], "pending": n, "paused": bool, "machine_paused": bool, "now": t}
                        the log's records, oldest first, each text cut to THREAD_TEXT
                        characters ("cut": true), as many of the newest as fit in BUDGET
    message {id}        {"message": <the whole record>}
    pause {paused}      {"paused": bool}: sets or clears this terminal's pause
    badge               {"count": n}: the asks still waiting for an answer
"""
from __future__ import annotations

import json
import os
import re
import time

from tinyguy import pluginapi as api

from . import log
from .tell import PAUSE_OPTION, PLUGIN

THREAD_TEXT = 2000           # characters of each message in a thread answer
BUDGET = 240 * 1024          # bytes of a thread answer (Tiny Guy takes up to 256 KB)
ID_RE = re.compile(r"[0-9a-f]{8}")


def terminal(context: dict, run=api.tmux) -> api.Terminal:
    """The panel's agent terminal; Refused when the call names none of this machine's."""
    session = context.get("session") if isinstance(context, dict) else None
    tmux = session.get("tmux") if isinstance(session, dict) else None
    if not isinstance(tmux, str) or not tmux:
        raise api.Refused("this panel belongs to an agent terminal; none was named")
    return api.Terminal.of(tmux, run)


def pending(records: list[dict], now: float) -> list[str]:
    """The ids of asks with no answer (reply or late), no timeout, and time left to wait."""
    closed = {r.get("ask") for r in records if r["kind"] in ("reply", "late", "timeout")}
    return [r["ask"] for r in records if r["kind"] == "ask" and r.get("ask") not in closed
            and isinstance(r.get("deadline"), (int, float)) and r["deadline"] + 5 > now]


def shorten(rec: dict) -> dict:
    """<rec> with its text cut to THREAD_TEXT characters ("cut": true when it was)."""
    text = rec.get("text")
    if isinstance(text, str) and len(text) > THREAD_TEXT:
        return {**rec, "text": text[:THREAD_TEXT], "cut": True}
    return rec


def fit(records: list[dict], budget: int = BUDGET) -> list[dict]:
    """The newest of <records> whose JSON fits in <budget> bytes, oldest first."""
    out, size = [], 0
    for rec in reversed(records):
        n = len(json.dumps(rec).encode()) + 2
        if size + n > budget:
            break
        out.append(rec)
        size += n
    return out[::-1]


class Actions:
    """The handler's actions, with the folder of the log and tmux as parameters (tests)."""

    def __init__(self, logs=None, run=api.tmux, clock=time.time):
        self.logs = logs or (lambda: api.state_dir(PLUGIN))
        self.run, self.clock = run, clock

    def records(self, t: api.Terminal) -> list[dict]:
        return log.read(self.logs(), t.session)

    def thread(self, request: dict, context: dict) -> dict:
        t = terminal(context, self.run)
        recs, now = self.records(t), self.clock()
        return {"messages": fit([shorten(r) for r in recs]), "pending": len(pending(recs, now)),
                "paused": t.option(PAUSE_OPTION) == "1",
                "machine_paused": (context.get("settings") or {}).get("paused") is True, "now": now}

    def message(self, request: dict, context: dict) -> dict:
        mid = request.get("id")
        if not isinstance(mid, str) or not ID_RE.fullmatch(mid):
            raise api.Refused("no such message")
        rec = next((r for r in self.records(terminal(context, self.run)) if r["id"] == mid), None)
        if rec is None:
            raise api.Refused("no such message (the log keeps the last 500)")
        return {"message": rec}

    def pause(self, request: dict, context: dict) -> dict:
        paused = request.get("paused")
        if not isinstance(paused, bool):
            raise api.Refused("paused must be true or false")
        terminal(context, self.run).set_option(PAUSE_OPTION, "1" if paused else "0")
        return {"paused": paused}

    def badge(self, request: dict, context: dict) -> dict:
        return {"count": len(pending(self.records(terminal(context, self.run)), self.clock()))}

    def table(self) -> dict:
        return {"thread": self.thread, "message": self.message, "pause": self.pause, "badge": self.badge}


def main(stdin=None, stdout=None, actions: Actions | None = None) -> int:
    os.umask(0o077)
    return api.handler((actions or Actions()).table(), stdin, stdout)
