"""tg-tell, tg-ask, tg-reply and tg-read: messages between the coding agents in one agent
terminal (the Tiny Guy plugin "messaging").

A copy's (or group's) agent terminal is a tmux session with one window per agent, named by
its id. While the plugin is on:

    tg-tell <agent> <message...>   types this line into <agent>'s window and presses Enter:
        [from <me>: to answer, run  tg-tell <me> '<answer>'] <message>
    tg-ask <agent> [--wait SECONDS] <message...>
                                   types this line into <agent>'s window and presses Enter:
        [from <me>, ask <id>: answer with  tg-reply <id> '<answer>'  (or  tg-reply <id> -  with the answer on stdin)] <message>
                                   then waits (default 600 seconds, at most 1800) for the
                                   answer and prints it. Exit 3: no answer in time.
    tg-reply <id> <answer...>      answers an ask (or `tg-reply <id> -`: the answer on stdin)
    tg-read <agent> [lines]        prints the last <lines> (default 40) of <agent>'s window

<me> is the name of the window the command runs in. All of them work only inside an agent
terminal (pluginapi.Terminal.current). A message reaches tmux on stdin, never in a
process's arguments; an answer reaches tg-ask through a file.

Asks, in the plugin's runtime folder (pluginapi.runtime_dir, 700): tinyguy-asks/<id>.json
(from, to, session, created, deadline, the asker's pid, expired) and
tinyguy-asks/<id>.answer, each mode 600. tg-reply writes the answer file while the asker
waits; once the ask has expired (tg-ask timed out, was interrupted, or is no longer
running) it types "[late answer from <me> to ask <id>] <answer>" into the asker's window
instead. Asks older than a day are removed by the next tg-ask or tg-reply.

Limits, per session: one message every 3 seconds and 10 a minute (kept in the runtime
folder). tg-tell and tg-ask are refused inside the 3 seconds; tg-reply waits for its turn.
Two pauses stop all of them but tg-read: the terminal's own (the tmux option
@tg_messaging_paused, set from the Messages panel) and the machine's (the plugin's setting
"paused", set by an admin).

Each delivered message, and each refused one, is added to the terminal's message log (log.py).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import secrets
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

from tinyguy import pluginapi as api

from . import files
from . import log

PLUGIN = "messaging"
MIN_GAP = 3            # seconds between two messages
PER_MINUTE = 10
MAX_QUEUE = 30         # seconds tg-reply waits for its turn at most
MAX_MESSAGE = 4000     # characters
MAX_ANSWER = 64 * 1024  # bytes, in the answer file
MAX_LATE = 2000        # characters of a late answer typed into the asker's window
DEFAULT_WAIT = 600     # seconds tg-ask waits
MAX_WAIT = 1800
POLL = 1.0             # seconds between tg-ask's looks for the answer file
ASK_TTL = 86400        # seconds an ask's files are kept
DEFAULT_LINES = 40
MAX_LINES = 2000
ASKS = "tinyguy-asks"
ID_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"
ID_RE = re.compile(r"[a-z0-9]{1,32}")
PAUSE_OPTION = "@tg_messaging_paused"
OFF = ("Messaging between agents is off on this machine. An admin turns it on in "
       "System settings → Plugins.")
PAUSED = ("Messaging is paused in this terminal (Pause, in the Messages panel beside the "
          "agent terminal). Nothing was sent.")
MACHINE_PAUSED = ("Messaging is paused on this machine (an admin's setting, in System settings → "
                  "Plugins). Nothing was sent.")


class TellError(api.Refused):
    """Why a command refuses; printed, and the command exits 1."""


class Session:
    """Where the command runs: the agent terminal and the agent's window, checked."""

    def __init__(self, env: dict | None = None, run=api.tmux):
        if not api.is_on(PLUGIN):
            raise TellError(OFF)
        try:
            self.term = api.Terminal.current(env, run)
        except api.Refused as e:
            raise TellError(str(e)) from None
        self.session, self.me, self.run = self.term.session, self.term.window, run

    def target(self, agent: str) -> str:
        """tmux's target for <agent>'s window (TellError when it can't take a message)."""
        try:
            return self.term.target(agent)
        except api.Refused as e:
            raise TellError(str(e)) from None

    def pause_reason(self) -> str:
        """"machine-paused", "paused" (this terminal) or "" when messages may go."""
        if api.settings(PLUGIN).get("paused") is True:
            return "machine-paused"
        return "paused" if self.term.option(PAUSE_OPTION) == "1" else ""

    def deliver(self, agent: str, line: str) -> None:
        """Type <line> (one line, as one_line() makes it) into <agent>'s window and press
        Enter (pluginapi's Terminal.type_into: the text goes to tmux on stdin, never in its
        arguments, as given, so the envelopes' double spaces stay)."""
        try:
            self.term.type_into(agent, line)
        except api.Refused as e:
            raise TellError(str(e)) from None


def _logs(env: dict | None):
    """The function that finds the log folder (called only when a record is written)."""
    return lambda: api.state_dir(PLUGIN, env)


def check_pause(s: Session, to: str, logs, ask: str = "") -> None:
    """Refuse (and log the refusal) while messaging is paused here or on the machine."""
    why = s.pause_reason()
    if why:
        log.safe_append(logs, s.session, log.record("refused", s.me, to, ask=ask, why=why))
        raise TellError(MACHINE_PAUSED if why == "machine-paused" else PAUSED)


def turn(folder: Path, s: Session, to: str, logs, queue: bool = False, sleep=None, ask: str = "") -> None:
    """take_turn(), logging a refusal for the rate limit."""
    try:
        take_turn(folder, s.session, queue=queue, sleep=sleep)
    except TellError:
        log.safe_append(logs, s.session, log.record("refused", s.me, to, ask=ask, why="rate"))
        raise


# ------------------------------------------------------------------ the rate limit
def take_turn(folder: Path, session: str, now: float | None = None, queue: bool = False,
              sleep=None) -> None:
    """Record a message for <session>, or refuse it when it is too soon after the last
    one or the eleventh in a minute. With <queue> (tg-reply), a message too soon after
    the last one waits for its turn instead, for up to MAX_QUEUE seconds."""
    sleep = sleep or time.sleep
    waited = 0.0
    while True:
        wait = _turn(folder, session, time.time() if now is None else now, queue and waited < MAX_QUEUE)
        if not wait:
            return
        sleep(wait)
        waited += wait
        if now is not None:
            now += wait


def _turn(folder: Path, session: str, now: float, queue: bool) -> float:
    f = folder / ("tinyguy-tell-" + re.sub(r"[^A-Za-z0-9._-]", "_", session) + ".json")
    fd = files.open_regular(f, os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            sent = [float(t) for t in json.loads(fh.read() or "[]") if isinstance(t, (int, float))]
        except ValueError:
            sent = []
        sent = [t for t in sent if now - 60 < t <= now]
        if len(sent) >= PER_MINUTE:
            raise TellError(f"{PER_MINUTE} messages in the last minute already; wait "
                            f"{60 - (now - min(sent)):.0f}s.")
        if sent and now - max(sent) < MIN_GAP:
            if queue:
                return MIN_GAP - (now - max(sent))
            raise TellError(f"Wait {MIN_GAP - (now - max(sent)):.0f}s: one message every {MIN_GAP} seconds.")
        sent.append(now)
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps(sent))
    return 0.0


# ------------------------------------------------------------------ asks
class Asks:
    """The pending asks in <folder>/tinyguy-asks: <id>.json and <id>.answer, mode 600.
    lock() serialises the answer's hand-over between tg-reply and the waiting tg-ask."""

    def __init__(self, folder: Path):
        self.dir = api.private_dir(Path(folder) / ASKS)

    def record(self, ask_id: str) -> Path:
        return self.dir / f"{ask_id}.json"

    def answer(self, ask_id: str) -> Path:
        return self.dir / f"{ask_id}.answer"

    def lock(self):
        fh = os.fdopen(files.open_regular(self.dir / ".lock", os.O_RDWR | os.O_CREAT, 0o600), "r+")
        fcntl.flock(fh, fcntl.LOCK_EX)
        return fh

    def create(self, rec: dict) -> str:
        """Write a new ask's record under a new id; returns the id."""
        for _ in range(20):
            ask_id = "".join(secrets.choice(ID_CHARS) for _ in range(6))
            try:
                fd = files.open_regular(self.record(ask_id), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                continue
            with os.fdopen(fd, "w") as fh:
                fh.write(json.dumps({**rec, "id": ask_id}))
            return ask_id
        raise TellError("No free ask id; try again.")

    def load(self, ask_id: str) -> dict | None:
        try:
            fd = files.open_regular(self.record(ask_id), os.O_RDONLY)
        except OSError:
            return None
        with os.fdopen(fd) as fh:
            try:
                rec = json.loads(fh.read())
            except ValueError:
                return None
        return rec if isinstance(rec, dict) else None

    def write(self, path: Path, text: str) -> None:
        """Write <path> whole, mode 600: a temporary file in the same folder, then renamed."""
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".tmp-")
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(text)
            os.replace(tmp, path)
        except BaseException:
            os.unlink(tmp)
            raise

    def remove(self, ask_id: str) -> None:
        self.record(ask_id).unlink(missing_ok=True)
        self.answer(ask_id).unlink(missing_ok=True)

    def clean(self, now: float | None = None) -> None:
        """Remove the files of asks older than a day."""
        now = time.time() if now is None else now
        for p in self.dir.iterdir():
            if p.name == ".lock":
                continue
            try:
                if now - p.lstat().st_mtime > ASK_TTL:
                    p.unlink()
            except OSError:
                pass


def _alive(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def waiting(rec: dict, now: float | None = None) -> bool:
    """Is the asker still waiting for this ask's answer?"""
    now = time.time() if now is None else now
    return (not rec.get("expired") and isinstance(rec.get("deadline"), (int, float))
            and now < rec["deadline"] + 5 and _alive(rec.get("pid")))


# ------------------------------------------------------------------ message text
def one_line(text: str) -> str:
    """Printable characters on one line: a newline would press Enter in the middle."""
    return " ".join("".join(ch if ch.isprintable() or ch in "\t\n" else " " for ch in text).split())


def printable(text: str) -> str:
    """Printable characters, newlines and tabs; other control characters become spaces."""
    return "".join(ch if ch.isprintable() or ch in "\t\n" else " " for ch in text)


def tell_envelope(me: str, text: str) -> str:
    return f"[from {me}: to answer, run  tg-tell {me} '<answer>'] {text}"


def ask_envelope(me: str, ask_id: str, text: str) -> str:
    return (f"[from {me}, ask {ask_id}: answer with  tg-reply {ask_id} '<answer>'  "
            f"(or  tg-reply {ask_id} -  with the answer on stdin)] {text}")


def late_envelope(me: str, ask_id: str, answer: str) -> str:
    return f"[late answer from {me} to ask {ask_id}] {one_line(answer)[:MAX_LATE]}"


def _message(words: list[str], stdin, usage: str) -> str:
    text = " ".join(words)
    if not words:
        src = stdin if stdin is not None else sys.stdin
        text = "" if src.isatty() else src.read(MAX_MESSAGE + 1)
    text = one_line(text)
    if not text:
        raise TellError(f"No message: {usage}")
    if len(text) > MAX_MESSAGE:
        raise TellError(f"The message is longer than {MAX_MESSAGE} characters.")
    return text


def runtime(env: dict | None) -> Path:
    """The runtime folder of this person's asks and rate limits."""
    try:
        return api.runtime_dir(PLUGIN, env)
    except api.Refused as e:
        raise TellError(str(e)) from None


# ------------------------------------------------------------------ the commands
def tell(argv: list[str], env: dict | None = None, run=api.tmux, stdin=None, folder: Path | None = None,
         logs=None) -> str:
    if len(argv) < 1 or argv[0] in ("-h", "--help"):
        raise TellError("usage: tg-tell <agent> <message...>   (or the message on stdin)")
    agent, words = argv[0], argv[1:]
    s = Session(env, run)
    if agent == s.me:
        raise TellError("That is this agent's own window.")
    s.target(agent)
    logs = logs or _logs(env)
    check_pause(s, agent, logs)
    text = _message(words, stdin, "tg-tell <agent> <message...>")
    turn(folder or runtime(env), s, agent, logs)
    s.deliver(agent, tell_envelope(s.me, text))
    log.safe_append(logs, s.session, log.record("tell", s.me, agent, text))
    return f"Sent to {agent}."


def _wait_option(words: list[str]) -> tuple[int, list[str]]:
    """tg-ask's --wait SECONDS (or --wait=SECONDS) at the start of <words>."""
    if not words or not (words[0] == "--wait" or words[0].startswith("--wait=")):
        return DEFAULT_WAIT, words
    if words[0] == "--wait":
        value, words = (words[1] if len(words) > 1 else ""), words[2:]
    else:
        value, words = words[0][len("--wait="):], words[1:]
    if not value.isdigit() or not 0 < int(value) <= MAX_WAIT:
        raise TellError(f"--wait takes a number of seconds from 1 to {MAX_WAIT}.")
    return int(value), words


def ask(argv: list[str], env: dict | None = None, run=api.tmux, stdin=None, folder: Path | None = None,
        poll: float | None = None, logs=None) -> tuple[str, int]:
    """Send a question and wait for its answer. Returns (what to print, exit code):
    0 with the answer, 3 when none came in time (or tg-ask was interrupted)."""
    usage = "usage: tg-ask <agent> [--wait SECONDS] <message...>   (or the message on stdin)"
    if len(argv) < 1 or argv[0] in ("-h", "--help"):
        raise TellError(usage)
    agent = argv[0]
    wait, words = _wait_option(argv[1:])
    s = Session(env, run)
    if agent == s.me:
        raise TellError("That is this agent's own window.")
    s.target(agent)
    logs = logs or _logs(env)
    check_pause(s, agent, logs)
    text = _message(words, stdin, "tg-ask <agent> <message...>")
    folder = folder or runtime(env)
    asks = Asks(folder)
    asks.clean()
    turn(folder, s, agent, logs)
    now = time.time()
    ask_id = asks.create({"from": s.me, "to": agent, "session": s.session, "created": now,
                          "deadline": now + wait, "pid": os.getpid(), "expired": False})
    try:
        s.deliver(agent, ask_envelope(s.me, ask_id, text))
    except BaseException:
        asks.remove(ask_id)
        raise
    log.safe_append(logs, s.session, log.record("ask", s.me, agent, text, ask=ask_id, deadline=now + wait, now=now))
    out, code = _wait(asks, ask_id, agent, now + wait, wait, POLL if poll is None else poll)
    if code == 3:
        log.safe_append(logs, s.session, log.record("timeout", s.me, agent, ask=ask_id))
    return out, code


class _Stop(Exception):
    """SIGTERM or SIGHUP while tg-ask waits."""


def _stop(signum, frame):
    raise _Stop()


def _wait(asks: Asks, ask_id: str, agent: str, deadline: float, wait: int, poll: float) -> tuple[str, int]:
    answer_file = asks.answer(ask_id)
    old = {}
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGHUP):
            old[sig] = signal.signal(sig, _stop)
    try:
        try:
            while time.time() < deadline:
                if answer_file.exists():
                    break
                time.sleep(poll)
        except (KeyboardInterrupt, _Stop):
            pass
        with asks.lock():
            try:
                fd = files.open_regular(answer_file, os.O_RDONLY)
            except FileNotFoundError:
                fd = None
            if fd is not None:
                with os.fdopen(fd) as fh:
                    answer = fh.read()
                asks.remove(ask_id)
                return f"[answer from {agent}]\n{answer}", 0
            rec = asks.load(ask_id)
            if rec is not None:
                rec["expired"] = True
                asks.write(asks.record(ask_id), json.dumps(rec))
    finally:
        for sig, h in old.items():
            signal.signal(sig, h)
    return (f"{agent} hasn't answered ask {ask_id} yet (waited up to {wait} seconds). If it "
            f"answers later, the answer will be typed into this window as "
            f"\"[late answer from {agent} to ask {ask_id}] <answer>\"."), 3


def _answer_text(words: list[str], stdin, usage: str) -> tuple[str, str]:
    """tg-reply's answer (from its words, or stdin for "-"), cut to MAX_ANSWER bytes; and a
    note when it was cut."""
    if words == ["-"]:
        src = stdin if stdin is not None else sys.stdin
        answer = "" if src.isatty() else src.read(MAX_ANSWER + 1)
    else:
        answer = " ".join(words)
    answer = printable(answer).strip("\n")
    if not answer.strip():
        raise TellError(f"No answer: {usage[7:]}")
    raw = answer.encode()
    if len(raw) <= MAX_ANSWER:
        return answer, ""
    return (raw[:MAX_ANSWER].decode(errors="ignore"),
            f" The answer was longer than {MAX_ANSWER // 1024} KB; only the first {MAX_ANSWER // 1024} KB went.")


def reply(argv: list[str], env: dict | None = None, run=api.tmux, stdin=None, folder: Path | None = None,
          sleep=None, logs=None) -> str:
    usage = "usage: tg-reply <id> <answer...>   (or  tg-reply <id> -  with the answer on stdin)"
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        raise TellError(usage)
    ask_id, words = argv[0], argv[1:]
    if not ID_RE.fullmatch(ask_id):
        raise TellError(f"{ask_id!r} isn't an ask id (letters a-z and digits).")
    s = Session(env, run)
    answer, note = _answer_text(words, stdin, usage)
    folder = folder or runtime(env)
    logs = logs or _logs(env)
    asks = Asks(folder)
    asks.clean()
    rec = asks.load(ask_id)
    if rec is None or rec.get("session") != s.session or rec.get("to") != s.me:
        raise TellError(f"There is no ask {ask_id} for {s.me} in this terminal.")
    asker = rec.get("from", "")
    check_pause(s, asker, logs, ask=ask_id)
    turn(folder, s, asker, logs, queue=True, sleep=sleep, ask=ask_id)
    with asks.lock():
        rec = asks.load(ask_id)
        if rec is None:
            raise TellError(f"There is no ask {ask_id} for {s.me} in this terminal.")
        if asks.answer(ask_id).exists():
            raise TellError(f"Ask {ask_id} is already answered.")
        if waiting(rec):
            asks.write(asks.answer(ask_id), answer)
            log.safe_append(logs, s.session, log.record("reply", s.me, asker, answer, ask=ask_id))
            return f"Answered ask {ask_id}: {asker} was waiting and has the answer.{note}"
        asks.remove(ask_id)         # taken: a second tg-reply finds no ask
    # The asker stopped waiting: type the answer into its window.
    try:
        s.deliver(asker, late_envelope(s.me, ask_id, answer))
    except BaseException:
        asks.write(asks.record(ask_id), json.dumps(rec))
        raise
    log.safe_append(logs, s.session, log.record("late", s.me, asker, answer, ask=ask_id))
    cut = " (cut to its first 2000 characters, on one line)" if len(one_line(answer)) > MAX_LATE else " (on one line)"
    return f"{asker} had stopped waiting for ask {ask_id}; the answer was typed into its window{cut}."


def read(argv: list[str], env: dict | None = None, run=api.tmux) -> str:
    if len(argv) not in (1, 2) or argv[0] in ("-h", "--help"):
        raise TellError("usage: tg-read <agent> [lines]")
    lines = DEFAULT_LINES
    if len(argv) == 2:
        if not argv[1].isdigit() or not 0 < int(argv[1]) <= MAX_LINES:
            raise TellError(f"lines must be a number from 1 to {MAX_LINES}")
        lines = int(argv[1])
    s = Session(env, run)
    s.target(argv[0])
    try:
        return s.term.capture(argv[0], lines)
    except api.Refused as e:
        raise TellError(str(e)) from None


COMMANDS = {"tell": "tg-tell", "ask": "tg-ask", "reply": "tg-reply", "read": "tg-read"}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in COMMANDS:
        print("usage: run.py tell|ask|reply|read ...", file=sys.stderr)
        return 2
    what, rest = argv[0], argv[1:]
    try:
        if what == "ask":
            out, code = ask(rest)
            print(out)
            return code
        print({"tell": tell, "reply": reply, "read": read}[what](rest))
    except api.Refused as e:
        print(f"{COMMANDS[what]}: {e}", file=sys.stderr)
        return 1
    return 0
