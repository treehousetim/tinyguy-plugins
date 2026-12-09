"""cdp.Pipe: the DevTools protocol over a pipe (NUL-separated JSON), against a fake browser."""
import json
import os
import threading
import unittest

import fixture  # noqa: F401

from tgshots.cdp import CDPError, Pipe


class FakeBrowser:
    """Reads commands from one pipe and answers on another: Echo returns its params,
    Fail an error, Quiet nothing; every command is followed by an event."""

    def __init__(self):
        cr, self.cw = os.pipe()     # commands: the Pipe writes cw, the browser reads cr
        self.ar, aw = os.pipe()     # answers: the browser writes aw, the Pipe reads ar
        self.r = os.fdopen(cr, "rb", buffering=0)
        self.w = os.fdopen(aw, "wb", buffering=0)
        self.seen = []
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        buf = b""
        while True:
            chunk = self.r.read(4096)
            if not chunk:
                self.w.close()
                return
            buf += chunk
            while b"\0" in buf:
                raw, buf = buf.split(b"\0", 1)
                m = json.loads(raw)
                self.seen.append(m)
                if m["method"] == "Echo":
                    self.send({"id": m["id"], "result": m["params"]})
                elif m["method"] == "Fail":
                    self.send({"id": m["id"], "error": {"code": -32000, "message": "no such thing"}})
                elif m["method"] == "Close":
                    self.w.close()
                    return
                self.send({"method": "Test.event", "params": {"after": m["method"]}, "sessionId": m.get("sessionId")})

    def send(self, msg):
        self.w.write(json.dumps(msg).encode() + b"\0")


class PipeTests(unittest.TestCase):
    def setUp(self):
        self.b = FakeBrowser()
        self.r, self.w = os.fdopen(self.b.ar, "rb"), os.fdopen(self.b.cw, "wb")
        self.pipe = Pipe(self.r, self.w)
        self.addCleanup(self.close)

    def close(self):
        for f in (self.w, self.b.r):
            f.close()
        self.pipe.closed.wait(5)
        for f in (self.r, self.b.w):
            f.close()

    def test_calls_events_and_errors(self):
        events = []
        self.pipe.on("Test.event", lambda p, s: events.append((p["after"], s)))
        self.assertEqual(self.pipe.call("Echo", {"a": 1}, session="S1"), {"a": 1})
        self.assertEqual(self.b.seen[0], {"id": 1, "method": "Echo", "params": {"a": 1}, "sessionId": "S1"})
        with self.assertRaisesRegex(CDPError, "Fail: no such thing"):
            self.pipe.call("Fail")
        with self.assertRaisesRegex(CDPError, "no answer to Quiet in time"):
            self.pipe.call("Quiet", timeout=0.5)
        self.pipe.call("Echo")
        self.assertIn(("Echo", "S1"), events)

    def test_calls_from_several_threads(self):
        out = {}

        def one(i):
            out[i] = self.pipe.call("Echo", {"i": i})["i"]
        ts = [threading.Thread(target=one, args=(i,)) for i in range(20)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        self.assertEqual(out, {i: i for i in range(20)})

    def test_a_closed_browser(self):
        self.pipe.send("Close")
        self.assertTrue(self.pipe.closed.wait(5))
        with self.assertRaisesRegex(CDPError, "closed"):
            self.pipe.call("Echo")


if __name__ == "__main__":
    unittest.main()
