"""The Chrome DevTools protocol over a pipe: Chrome's --remote-debugging-pipe reads commands
on its file descriptor 3 and writes answers and events on 4, each message one JSON object
followed by a NUL byte. browser.py runs Chrome so that its 3 is the container's stdin and its
4 the container's stdout, so the protocol travels on `docker run -i`'s stdin and stdout and
Chrome opens no port.

Pipe(reader, writer) starts a thread that reads messages: an answer wakes its call(), an
event goes to the functions registered with on(method, fn), on that thread (keep them short;
hand slow work to another thread). call() may be used from any thread.
"""
from __future__ import annotations

import json
import threading


class CDPError(Exception):
    pass


class Pipe:
    MAX_MESSAGE = 256 * 1024 * 1024

    def __init__(self, reader, writer):
        self._r = reader
        self._w = writer
        self._wlock = threading.Lock()
        self._lock = threading.Lock()
        self._next = 0
        self._waiting: dict[int, list] = {}
        self._handlers: dict[str, list] = {}
        self.closed = threading.Event()
        self._t = threading.Thread(target=self._read, daemon=True)
        self._t.start()

    def on(self, method: str, fn) -> None:
        self._handlers.setdefault(method, []).append(fn)

    def send(self, method: str, params: dict | None = None, session: str | None = None) -> int:
        """Sends a command without waiting for its answer."""
        with self._lock:
            self._next += 1
            mid = self._next
        self._write(mid, method, params, session)
        return mid

    def _write(self, mid: int, method: str, params: dict | None, session: str | None) -> None:
        msg = {"id": mid, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        data = json.dumps(msg, separators=(",", ":")).encode() + b"\0"
        with self._wlock:
            if self.closed.is_set():
                raise CDPError("the browser has closed")
            try:
                self._w.write(data)
                self._w.flush()
            except (OSError, ValueError) as e:
                raise CDPError(f"the browser has closed ({e})") from None

    def call(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30) -> dict:
        """Sends a command and returns its result; CDPError for an error answer, a closed
        browser or no answer in time."""
        done = threading.Event()
        slot: list = [done, None]
        with self._lock:
            self._next += 1
            mid = self._next
            self._waiting[mid] = slot
        try:
            self._write(mid, method, params, session)
            while not done.wait(0.2):
                timeout -= 0.2
                if self.closed.is_set():
                    raise CDPError("the browser has closed")
                if timeout <= 0:
                    raise CDPError(f"no answer to {method} in time")
        finally:
            with self._lock:
                self._waiting.pop(mid, None)
        msg = slot[1]
        if msg is None:
            raise CDPError("the browser has closed")
        if "error" in msg:
            raise CDPError(f"{method}: {msg['error'].get('message', msg['error'])}")
        return msg.get("result") or {}

    def _read(self) -> None:
        buf = b""
        try:
            while True:
                chunk = self._r.read1(1 << 20) if hasattr(self._r, "read1") else self._r.read(1 << 16)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > self.MAX_MESSAGE:
                    break
                while b"\0" in buf:
                    raw, buf = buf.split(b"\0", 1)
                    try:
                        msg = json.loads(raw)
                    except ValueError:
                        continue
                    self._dispatch(msg)
        except (OSError, ValueError):
            pass
        finally:
            self.closed.set()
            with self._lock:
                for slot in self._waiting.values():
                    slot[0].set()

    def _dispatch(self, msg: dict) -> None:
        if "id" in msg:
            with self._lock:
                slot = self._waiting.get(msg["id"])
            if slot:
                slot[1] = msg
                slot[0].set()
            return
        for fn in self._handlers.get(msg.get("method", ""), ()):
            try:
                fn(msg.get("params") or {}, msg.get("sessionId"))
            except Exception:   # noqa: BLE001  (one handler's failure doesn't stop the reader)
                pass
