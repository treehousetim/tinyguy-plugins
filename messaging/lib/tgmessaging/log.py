"""The message log: one JSON object per line, per person and per agent terminal.

tg-tell, tg-ask and tg-reply append a record for each message they deliver, and for each
one they refuse; the Messages panel's handler reads it (handle.py). The file is
<folder>/log-<session>.jsonl, where <folder> is pluginapi.state_dir("messaging")
(~/.local/state/tinyguy/plugins/messaging, mode 700) and <session> the agent terminal's tmux
session with any character outside A-Z a-z 0-9 . _ - written as _. The file is mode 600,
locked while it changes, and keeps the last KEEP records.

A record:
    id        8 hexadecimal digits
    t         when (Unix time, seconds)
    kind      "tell", "ask", "reply" (the answer the waiting asker received), "late" (an
              answer typed in after the asker stopped waiting), "timeout" (tg-ask stopped
              waiting), "refused"
    from, to  agent ids
    ask       the ask's id ("" for tell and a refused tell)
    text      the message, at most MAX_TEXT bytes (with "cut": true when it was longer)
    deadline  (asks) when tg-ask stops waiting
    why       (refused) "paused", "machine-paused" or "rate"
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import secrets
import time
from pathlib import Path

from . import files

KEEP = 500
MAX_TEXT = 16 * 1024
KINDS = ("tell", "ask", "reply", "late", "timeout", "refused")
WHYS = ("paused", "machine-paused", "rate")


def log_path(folder: Path, session: str) -> Path:
    """The log file of one agent terminal, in <folder>."""
    return Path(folder) / ("log-" + re.sub(r"[^A-Za-z0-9._-]", "_", session) + ".jsonl")


def cut(text: str, limit: int) -> tuple[str, bool]:
    """<text> in at most <limit> bytes of UTF-8 (never splitting a character), and whether it was cut."""
    raw = text.encode()
    if len(raw) <= limit:
        return text, False
    return raw[:limit].decode(errors="ignore"), True


def record(kind: str, sender: str, to: str, text: str = "", ask: str = "", deadline: float | None = None,
           why: str = "", now: float | None = None) -> dict:
    """A log record (see the module's docstring)."""
    if kind not in KINDS or (why and why not in WHYS):
        raise ValueError("not a log record")
    rec = {"id": secrets.token_hex(4), "t": time.time() if now is None else now, "kind": kind,
           "from": sender, "to": to, "ask": ask}
    if text:
        rec["text"], was_cut = cut(text, MAX_TEXT)
        if was_cut:
            rec["cut"] = True
    if deadline is not None:
        rec["deadline"] = deadline
    if why:
        rec["why"] = why
    return rec


def append(folder: Path, session: str, rec: dict, keep: int = KEEP) -> None:
    """Add <rec> to the session's log, keeping its last <keep> records. Raises OSError when
    the file can't be written (callers ignore it: a message never fails for its log)."""
    fd = files.open_regular(log_path(folder, session), os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "r+b") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        os.fchmod(fh.fileno(), 0o600)
        fh.seek(0)
        lines = fh.read().splitlines()
        line = json.dumps(rec, ensure_ascii=False).encode()
        if len(lines) + 1 <= keep:
            fh.write(line + b"\n")
            return
        kept = lines[-(keep - 1):] if keep > 1 else []
        fh.seek(0)
        fh.truncate()
        fh.write(b"".join(x + b"\n" for x in kept) + line + b"\n")


def safe_append(folder_of, session: str, rec: dict) -> None:
    """append() into folder_of() (a function: finding the folder may fail too); any OSError
    or refusal is ignored, so logging never stops a message."""
    try:
        append(folder_of(), session, rec)
    except Exception:  # noqa: BLE001  (the log is a record of messages, never a reason to fail one)
        pass


def read(folder: Path, session: str) -> list[dict]:
    """The session's records, oldest first (lines that aren't records are skipped)."""
    try:
        fd = files.open_regular(log_path(folder, session), os.O_RDONLY)
    except FileNotFoundError:
        return []
    with os.fdopen(fd, "rb") as fh:
        fcntl.flock(fh, fcntl.LOCK_SH)
        lines = fh.read().splitlines()
    out = []
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("kind") in KINDS and isinstance(rec.get("id"), str):
            out.append(rec)
    return out
