"""The Messages panel's handler (lib/tgmessaging/handle.py), through pluginapi.handler as
Tiny Guy calls it, and through the handle program."""
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import fixture  # noqa: F401

from tgmessaging import handle, log  # noqa: E402
from test_tell import FakeTmux  # noqa: E402

CONTEXT = {"login": "pat@example.com", "unix": "pat", "role": "member",
           "session": {"name": "web", "tmux": "claude-web"}, "settings": {"paused": False},
           "agents": [{"id": "claude", "label": "Claude Code"}]}


class HandleTests(unittest.TestCase):
    def setUp(self):
        fixture.machine()
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.folder = Path(self.d.name)
        self.tmux = FakeTmux()
        self.now = 10_000.0
        self.actions = handle.Actions(logs=lambda: self.folder, run=self.tmux, clock=lambda: self.now)

    def call(self, request, context=CONTEXT):
        out = io.StringIO()
        code = handle.main(io.StringIO(json.dumps({"api": 1, "plugin": {"id": "messaging", "version": "1.0.0"},
                                                    "request": request, "context": context})), out, self.actions)
        return code, json.loads(out.getvalue())

    def add(self, *recs):
        for r in recs:
            log.append(self.folder, "claude-web", r)

    def test_thread_and_pending(self):
        self.add(log.record("ask", "claude", "gemini", "q1", ask="a1", deadline=self.now + 100, now=self.now - 10),
                 log.record("ask", "claude", "codex", "q2", ask="a2", deadline=self.now + 100, now=self.now - 9),
                 log.record("reply", "codex", "claude", "a", ask="a2", now=self.now - 5),
                 log.record("ask", "claude", "gemini", "q3", ask="a3", deadline=self.now - 50, now=self.now - 700),
                 log.record("tell", "gemini", "claude", "x" * 3000, now=self.now - 1))
        code, ans = self.call({"action": "thread"})
        self.assertEqual(code, 0)
        self.assertEqual(ans["pending"], 1)                       # a1: a2 is answered, a3 past its deadline
        self.assertEqual([m["kind"] for m in ans["messages"]], ["ask", "ask", "reply", "ask", "tell"])
        self.assertEqual((len(ans["messages"][-1]["text"]), ans["messages"][-1]["cut"]), (2000, True))
        self.assertEqual((ans["paused"], ans["machine_paused"], ans["now"]), (False, False, self.now))
        self.assertEqual(self.call({"action": "badge"})[1], {"count": 1})

    def test_message_gives_the_whole_text(self):
        rec = log.record("tell", "gemini", "claude", "y" * 5000)
        self.add(rec)
        self.assertEqual(self.call({"action": "message", "id": rec["id"]})[1]["message"]["text"], "y" * 5000)
        for bad in ({"action": "message", "id": "../x"}, {"action": "message", "id": "00000000"}):
            self.assertIn("error", self.call(bad)[1])

    def test_pause(self):
        _, ans = self.call({"action": "pause", "paused": True})
        self.assertEqual(ans, {"paused": True})
        self.assertIn(["set-option", "-t", "=claude-web", "@tg_messaging_paused", "1"], [a for a, _ in self.tmux.calls])
        self.call({"action": "pause", "paused": False})
        self.assertEqual(self.tmux.calls[-1][0][-1], "0")
        self.assertIn("error", self.call({"action": "pause", "paused": "yes"})[1])
        self.tmux.paused = True
        self.assertTrue(self.call({"action": "thread"})[1]["paused"])

    def test_session_is_checked(self):
        for ctx in ({**CONTEXT, "session": None}, {**CONTEXT, "session": {"name": "x", "tmux": "claude-nope"}},
                    {**CONTEXT, "session": {"name": "api", "tmux": "claude-api"}}):        # a group member's own name
            with self.subTest(ctx["session"]):
                self.assertIn("error", self.call({"action": "thread"}, ctx)[1])
        self.assertNotIn("error", self.call({"action": "thread"}, {**CONTEXT, "session": {"name": "shop", "tmux": "claude-shop"}})[1])

    def test_machine_pause_comes_from_the_settings(self):
        self.assertTrue(self.call({"action": "thread"}, {**CONTEXT, "settings": {"paused": True}})[1]["machine_paused"])

    def test_unknown_calls(self):
        self.assertEqual(self.call({"action": "shout"})[0], 2)
        self.assertEqual(self.call({})[0], 2)

    def test_answer_fits_the_budget(self):
        for i in range(500):
            self.add(log.record("tell", "claude", "gemini", f"{i:04d}" + "z" * 1990, now=float(i)))
        _, ans = self.call({"action": "thread"})
        self.assertLessEqual(len(json.dumps(ans).encode()), 256 * 1024)
        self.assertEqual(ans["messages"][-1]["text"][:4], "0499")         # the newest are kept
        self.assertLess(len(ans["messages"]), 500)

    def test_the_handle_program(self):
        """The handle program as Tiny Guy runs it: JSON in, JSON out (no tmux needed for an error)."""
        env = {"PATH": os.environ["PATH"], "HOME": self.d.name, **fixture.ENV}   # the python3 the tests run with
        call = {"api": 1, "plugin": {"id": "messaging", "version": "1.0.0"}, "request": {"action": "badge"},
                "context": {**CONTEXT, "session": None}}
        r = subprocess.run([str(fixture.PLUGIN / "handle")], input=json.dumps(call), capture_output=True,
                           text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("error", json.loads(r.stdout))
        self.assertEqual(os.stat(fixture.PLUGIN / "handle").st_mode & 0o111, 0o111)


if __name__ == "__main__":
    unittest.main()
