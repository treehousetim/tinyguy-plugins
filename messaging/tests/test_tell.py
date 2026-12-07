"""tg-tell, tg-ask, tg-reply and tg-read (lib/tgmessaging/tell.py), with a stand-in tmux, and
with a real one when tmux is installed.

Run from the repository's top: python3 -m unittest discover -s messaging/tests
"""
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import fixture  # noqa: F401  (Tiny Guy's files: a temporary config and plugins.json)

from tinyguy import pluginapi as api  # noqa: E402
from tgmessaging import log, tell  # noqa: E402


class FakeTmux:
    """tmux for tests: one session, its windows, and the pause option."""

    def __init__(self, session="claude-web", me="claude", windows=("claude", "gemini"), paused=False):
        self.session, self.me, self.windows, self.paused = session, me, list(windows), paused
        self.calls: list[tuple[list[str], str | None]] = []

    def __call__(self, args, stdin=None):
        self.calls.append((args, stdin))
        out, rc = "", 0
        if args[0] == "display-message":
            out = f"{self.session}\t{self.me}\n"
        elif args[0] == "list-windows":
            out = "\n".join(self.windows) + "\n"
        elif args[0] == "show-options":
            out = "1\n" if self.paused else ""
        elif args[0] == "capture-pane":
            out = "".join(f"line {i}\n" for i in range(100))
        return subprocess.CompletedProcess(["tmux", *args], rc, out, "")


ENV = {"TMUX": "/tmp/tmux-1000/default,1,0", "TMUX_PANE": "%3"}


class Case(unittest.TestCase):
    """A runtime folder and a log folder of its own; the machine as fixture.machine() makes it."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.folder = Path(self.d.name) / "run"
        self.folder.mkdir(mode=0o700)
        self.logdir = Path(self.d.name) / "log"
        self.logdir.mkdir(mode=0o700)
        self.addCleanup(fixture.machine)
        fixture.machine()

    def logs(self):
        return self.logdir

    def logged(self, session="claude-web"):
        return log.read(self.logdir, session)


class TellTests(Case):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(tell.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def send(self, argv, env=ENV, t=None, stdin=None):
        t = t or FakeTmux()
        return tell.tell(argv, env, t, stdin=stdin, folder=self.folder, logs=self.logs), t

    def test_sends_through_a_buffer(self):
        msg, t = self.send(["gemini", "please", "review", "web/app.py"])
        self.assertEqual(msg, "Sent to gemini.")
        loads = [(a, s) for a, s in t.calls if a[0] == "load-buffer"]
        self.assertEqual(len(loads), 1)
        self.assertEqual(loads[0][1], "[from claude: to answer, run  tg-tell claude '<answer>'] please review web/app.py")
        for args, _ in t.calls:                     # the message never appears in tmux's arguments
            self.assertNotIn("please", " ".join(args))
        paste = next(a for a, _ in t.calls if a[0] == "paste-buffer")
        self.assertEqual(paste[-2:], ["-t", "=claude-web:=gemini"])
        self.assertEqual(t.calls[-1][0], ["send-keys", "-t", "=claude-web:=gemini", "Enter"])
        [rec] = self.logged()
        self.assertEqual({k: rec[k] for k in ("kind", "from", "to", "ask", "text")},
                         {"kind": "tell", "from": "claude", "to": "gemini", "ask": "", "text": "please review web/app.py"})

    def test_sender_is_the_window_never_an_argument(self):
        _, t = self.send(["claude", "--from", "codex", "hi"], t=FakeTmux(me="gemini"))
        self.assertEqual(next(s for a, s in t.calls if a[0] == "load-buffer"),
                         "[from gemini: to answer, run  tg-tell gemini '<answer>'] --from codex hi")

    def test_one_line_and_stdin(self):
        _, t = self.send(["gemini"], stdin=io.StringIO("two\nlines\x1b[31m here\n"))
        self.assertEqual(next(s for a, s in t.calls if a[0] == "load-buffer"), tell.tell_envelope("claude", "two lines [31m here"))

    def test_refused_when_off(self):
        fixture.machine(on=False)
        with self.assertRaisesRegex(tell.TellError, "System settings → Plugins"):
            self.send(["gemini", "hi"])
        with self.assertRaisesRegex(tell.TellError, "System settings → Plugins"):
            tell.read(["gemini"], ENV, FakeTmux())

    def test_refused_outside_an_agent_terminal(self):
        with self.assertRaisesRegex(tell.TellError, "only inside an agent terminal"):
            self.send(["gemini", "hi"], env={})
        with self.assertRaisesRegex(tell.TellError, "isn't a copy's or a group's"):
            self.send(["gemini", "hi"], t=FakeTmux(session="home"))
        with self.assertRaisesRegex(tell.TellError, "isn't an agent's window"):
            self.send(["gemini", "hi"], t=FakeTmux(me="bash"))
        with self.assertRaisesRegex(tell.TellError, "isn't an agent's window"):     # codex is off here
            self.send(["claude", "hi"], t=FakeTmux(me="codex", windows=("claude", "codex")))
        # A group's session counts; a member's own name doesn't.
        self.assertEqual(self.send(["gemini", "hi"], t=FakeTmux(session="claude-shop"))[0], "Sent to gemini.")
        with self.assertRaises(tell.TellError):
            self.send(["gemini", "hi"], t=FakeTmux(session="claude-api"))

    def test_refused_targets(self):
        for argv, why in ((["claude", "hi"], "own window"), (["codex", "hi"], "isn't turned on"),
                          (["copilot", "hi"], "isn't an agent"), (["gemini"], "No message")):
            with self.subTest(argv), self.assertRaisesRegex(tell.TellError, why):
                self.send(argv, stdin=io.StringIO(""))
        with self.assertRaisesRegex(tell.TellError, "isn't running in this terminal"):
            self.send(["gemini", "hi"], t=FakeTmux(windows=("claude",)))

    def test_paused(self):
        with self.assertRaisesRegex(tell.TellError, "paused in this terminal"):
            self.send(["gemini", "hi"], t=FakeTmux(paused=True))
        self.assertEqual(list(self.folder.iterdir()), [])          # a refused message isn't counted
        [rec] = self.logged()
        self.assertEqual((rec["kind"], rec["why"], rec["to"]), ("refused", "paused", "gemini"))
        self.assertNotIn("text", rec)

    def test_paused_on_the_machine(self):
        fixture.machine(paused=True)
        with self.assertRaisesRegex(tell.TellError, "paused on this machine"):
            self.send(["gemini", "hi"])
        self.assertEqual(self.logged()[0]["why"], "machine-paused")

    def test_rate_limit(self):
        t0 = 1_000_000.0
        tell.take_turn(self.folder, "claude-web", t0)
        with self.assertRaisesRegex(tell.TellError, "every 3 seconds"):
            tell.take_turn(self.folder, "claude-web", t0 + 2)
        tell.take_turn(self.folder, "claude-other", t0 + 1)        # per session
        for i in range(1, 10):
            tell.take_turn(self.folder, "claude-web", t0 + 3 * i)
        with self.assertRaisesRegex(tell.TellError, "10 messages in the last minute"):
            tell.take_turn(self.folder, "claude-web", t0 + 30)
        tell.take_turn(self.folder, "claude-web", t0 + 61)          # the first one is a minute old
        f = next(self.folder.glob("tinyguy-tell-claude-web.json"))
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)

    def test_rate_limit_through_tell(self):
        self.send(["gemini", "one"])
        with self.assertRaisesRegex(tell.TellError, "Wait"):
            self.send(["gemini", "two"])
        self.assertEqual([(r["kind"], r.get("why")) for r in self.logged()], [("tell", None), ("refused", "rate")])

    def test_runtime_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"TINYGUY_PLUGIN_TMP": tmp}
            d = tell.runtime(env)
            self.assertEqual(d, Path(tmp) / f"tinyguy-messaging-{os.getuid()}")
            self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)
            self.assertEqual(tell.runtime({"XDG_RUNTIME_DIR": tmp}), Path(tmp) / "tinyguy-messaging")
            shutil.rmtree(d)
            d.symlink_to(tmp)                       # a link put there by someone else
            with self.assertRaises(tell.TellError):
                tell.runtime(env)

    def test_read(self):
        out = tell.read(["gemini", "5"], ENV, t := FakeTmux())
        self.assertEqual(out.split("\n"), [f"line {i}" for i in range(95, 100)])
        self.assertIn(["capture-pane", "-p", "-J", "-t", "=claude-web:=gemini", "-S", "-5"], [a for a, _ in t.calls])
        for bad in (["gemini", "0"], ["gemini", "x"], ["gemini", "99999"], []):
            with self.subTest(bad), self.assertRaises(tell.TellError):
                tell.read(bad, ENV, FakeTmux())

    def test_a_log_failure_doesnt_stop_a_message(self):
        def broken():
            raise OSError("read-only")
        msg = tell.tell(["gemini", "hi"], ENV, FakeTmux(), folder=self.folder, logs=broken)
        self.assertEqual(msg, "Sent to gemini.")

    def test_command_exit_codes(self):
        fixture.machine(on=False)
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            self.assertEqual(tell.main(["tell", "gemini", "hi"]), 1)
        self.assertIn("tg-tell: Messaging between agents is off", err.getvalue())


class AskTests(Case):
    """tg-ask and tg-reply with FakeTmux: the asker in one window, the agent asked in another,
    sharing one runtime folder."""

    def setUp(self):
        super().setUp()
        for mod, name, value in ((api, "PASTE_DELAY", 0), (tell, "MIN_GAP", 0.05)):
            p = mock.patch.object(mod, name, value)
            p.start()
            self.addCleanup(p.stop)

    def asks(self) -> Path:
        return self.folder / tell.ASKS

    def ask(self, argv, t=None, stdin=None):
        t = t or FakeTmux()
        return tell.ask(argv, ENV, t, stdin=stdin, folder=self.folder, poll=0.02, logs=self.logs), t

    def reply(self, argv, t=None, stdin=None, sleep=None):
        t = t or FakeTmux(me="gemini")
        return tell.reply(argv, ENV, t, stdin=stdin, folder=self.folder, sleep=sleep, logs=self.logs), t

    def ask_in_thread(self, argv):
        """Start tg-ask in a thread; returns (the thread, its result list, its FakeTmux, the id)."""
        out, t = [], FakeTmux()
        th = threading.Thread(target=lambda: out.append(tell.ask(argv, ENV, t, folder=self.folder, poll=0.02,
                                                                 logs=self.logs)))
        th.start()
        self.addCleanup(th.join, 5)
        for _ in range(200):
            ids = [p.stem for p in self.asks().glob("*.json")] if self.asks().exists() else []
            if ids:
                return th, out, t, ids[0]
            time.sleep(0.01)
        self.fail("tg-ask wrote no record")

    def pending_ask(self, **extra) -> tuple[tell.Asks, str]:
        a = tell.Asks(self.folder)
        rec = {"from": "claude", "to": "gemini", "session": "claude-web", "created": time.time(),
               "deadline": time.time() + 600, "pid": os.getpid(), "expired": False, **extra}
        return a, a.create(rec)

    def test_envelopes(self):
        self.assertEqual(tell.tell_envelope("claude", "hi"), "[from claude: to answer, run  tg-tell claude '<answer>'] hi")
        self.assertEqual(tell.ask_envelope("codex", "k3x9a2", "which port?"),
                         "[from codex, ask k3x9a2: answer with  tg-reply k3x9a2 '<answer>'  "
                         "(or  tg-reply k3x9a2 -  with the answer on stdin)] which port?")
        self.assertEqual(tell.late_envelope("gemini", "k3x9a2", "line one\nline two"),
                         "[late answer from gemini to ask k3x9a2] line one line two")
        self.assertEqual(len(tell.late_envelope("gemini", "a", "x" * 5000)), len("[late answer from gemini to ask a] ") + 2000)

    def test_ask_reply_and_receive(self):
        th, out, t, ask_id = self.ask_in_thread(["gemini", "which", "port", "does", "web", "use?"])
        self.assertRegex(ask_id, r"^[a-z0-9]{6}$")
        rec = json.loads((self.asks() / f"{ask_id}.json").read_text())
        self.assertEqual({k: rec[k] for k in ("from", "to", "session")},
                         {"from": "claude", "to": "gemini", "session": "claude-web"})
        self.assertAlmostEqual(rec["deadline"] - rec["created"], tell.DEFAULT_WAIT)
        self.assertEqual(stat.S_IMODE((self.asks() / f"{ask_id}.json").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.asks().stat().st_mode), 0o700)
        for _ in range(200):                                # the paste comes after the record
            if any(a[0] == "send-keys" for a, _ in t.calls) and self.logged():
                break
            time.sleep(0.01)
        line = next(s for a, s in t.calls if a[0] == "load-buffer")
        self.assertEqual(line, tell.ask_envelope("claude", ask_id, "which port does web use?"))
        for args, _ in t.calls:
            self.assertNotIn("port", " ".join(args))
        msg, rt = self.reply([ask_id, "8080,", "from", "docker/.env"])
        self.assertIn("was waiting", msg)
        self.assertFalse([a for a, _ in rt.calls if a[0] in ("load-buffer", "paste-buffer")])   # nothing typed
        th.join(5)
        self.assertEqual(out, [("[answer from gemini]\n8080, from docker/.env", 0)])
        self.assertEqual([p.name for p in self.asks().iterdir() if p.name != ".lock"], [])
        ask_rec, reply_rec = self.logged()
        self.assertEqual((ask_rec["kind"], ask_rec["ask"], ask_rec["text"]), ("ask", ask_id, "which port does web use?"))
        self.assertAlmostEqual(ask_rec["deadline"] - ask_rec["t"], tell.DEFAULT_WAIT)
        self.assertEqual({k: reply_rec[k] for k in ("kind", "from", "to", "ask", "text")},
                         {"kind": "reply", "from": "gemini", "to": "claude", "ask": ask_id, "text": "8080, from docker/.env"})

    def test_timeout_then_a_late_reply(self):
        msg, t = self.ask(["gemini", "--wait", "1", "still", "there?"])
        self.assertEqual(msg[1], 3)
        ask_id = re.search(r"ask ([a-z0-9]+)", msg[0])[1]
        self.assertIn("hasn't answered", msg[0])
        self.assertIn(f"[late answer from gemini to ask {ask_id}]", msg[0])
        self.assertTrue(json.loads((self.asks() / f"{ask_id}.json").read_text())["expired"])
        time.sleep(0.06)                                     # MIN_GAP
        out, rt = self.reply([ask_id, "yes,\nhere"])
        self.assertIn("typed into its window", out)
        self.assertEqual(next(s for a, s in rt.calls if a[0] == "load-buffer"),
                         f"[late answer from gemini to ask {ask_id}] yes, here")
        self.assertEqual(next(a for a, _ in rt.calls if a[0] == "paste-buffer")[-2:], ["-t", "=claude-web:=claude"])
        self.assertFalse((self.asks() / f"{ask_id}.json").exists())
        with self.assertRaisesRegex(tell.TellError, "no ask"):
            self.reply([ask_id, "again"])
        self.assertEqual([(r["kind"], r["ask"]) for r in self.logged()], [("ask", ask_id), ("timeout", ask_id), ("late", ask_id)])
        self.assertEqual(self.logged()[2]["text"], "yes,\nhere")

    def test_interrupted_is_a_timeout(self):
        def sleep(seconds):
            if seconds == 0.02:                     # the wait for the answer: Ctrl-C
                raise KeyboardInterrupt
        with mock.patch.object(tell.time, "sleep", side_effect=sleep):
            (out, code), _ = self.ask(["gemini", "hi"])
        self.assertEqual(code, 3)
        self.assertIn("hasn't answered", out)

    def test_an_asker_that_is_gone_gets_a_late_answer(self):
        _, ask_id = self.pending_ask(pid=2 ** 22 + 12345)
        out, rt = self.reply([ask_id, "done"])
        self.assertIn("typed into its window", out)

    def test_refused_replies(self):
        a, ask_id = self.pending_ask()
        for argv, t, why in (([ask_id, "hi"], FakeTmux(me="claude"), "no ask"),      # meant for gemini
                             (["zzzzzz", "hi"], None, "no ask"),                     # unknown
                             (["../x", "hi"], None, "isn't an ask id"),
                             ([ask_id], None, "usage"),
                             ([ask_id, "hi"], FakeTmux(me="gemini", session="claude-shop"), "no ask"),
                             ([ask_id, "hi"], FakeTmux(me="gemini", paused=True), "paused")):
            with self.subTest(argv=argv, why=why), self.assertRaisesRegex(tell.TellError, why):
                self.reply(argv, t=t)
        fixture.machine(on=False)
        with self.assertRaisesRegex(tell.TellError, "System settings → Plugins"):
            self.reply([ask_id, "hi"])
        fixture.machine()
        self.assertFalse(a.answer(ask_id).exists())
        self.reply([ask_id, "one"])
        with self.assertRaisesRegex(tell.TellError, "already answered"):
            self.reply([ask_id, "two"])
        self.assertEqual([(r["kind"], r.get("why"), r["ask"]) for r in self.logged()],
                         [("refused", "paused", ask_id), ("reply", None, ask_id)])

    def test_stdin_answer_and_the_cap(self):
        a, ask_id = self.pending_ask()
        out, _ = self.reply([ask_id, "-"], stdin=io.StringIO("line one\n  'quoted' line\x1b[0m\n"))
        self.assertNotIn("KB", out)
        self.assertEqual(a.answer(ask_id).read_text(), "line one\n  'quoted' line [0m")
        self.assertEqual(stat.S_IMODE(a.answer(ask_id).stat().st_mode), 0o600)
        _, ask_id = self.pending_ask()
        out, _ = self.reply([ask_id, "-"], stdin=io.StringIO("é" * 40000))
        self.assertIn("longer than 64 KB", out)
        got = a.answer(ask_id).read_bytes()
        self.assertLessEqual(len(got), 64 * 1024)
        self.assertEqual(got.decode(), "é" * 32768)
        self.assertTrue(self.logged()[-1]["cut"])                     # the log keeps 16 KB of it
        self.assertLessEqual(len(self.logged()[-1]["text"].encode()), log.MAX_TEXT)
        with self.assertRaisesRegex(tell.TellError, "No answer"):
            self.reply([self.pending_ask()[1], "-"], stdin=io.StringIO("\n"))

    def test_reply_rate_limit(self):
        t0 = 1_000_000.0
        slept = []
        with mock.patch.object(tell, "MIN_GAP", 3):
            tell.take_turn(self.folder, "claude-web", t0)
            tell.take_turn(self.folder, "claude-web", t0 + 1, queue=True, sleep=slept.append)   # waits its turn
            self.assertEqual(slept, [2.0])
            with self.assertRaisesRegex(tell.TellError, "every 3 seconds"):                     # tg-tell doesn't
                tell.take_turn(self.folder, "claude-web", t0 + 4)
            for i in range(2, 10):
                tell.take_turn(self.folder, "claude-web", t0 + 3 * i)
            with self.assertRaisesRegex(tell.TellError, "10 messages"):                         # the minute's limit
                tell.take_turn(self.folder, "claude-web", t0 + 30, queue=True, sleep=slept.append)

    def test_reply_waits_for_its_turn(self):
        a, ask_id = self.pending_ask()
        tell.take_turn(self.folder, "claude-web")
        slept = []
        with mock.patch.object(tell, "MIN_GAP", 0.3):
            self.reply([ask_id, "ok"], sleep=lambda s: (slept.append(s), time.sleep(s)))
        self.assertTrue(slept and 0 < slept[0] <= 0.3)
        self.assertEqual(a.answer(ask_id).read_text(), "ok")

    def test_ask_refusals(self):
        for argv, t, why in ((["gemini", "--wait", "0", "hi"], None, "--wait"),
                             (["gemini", "--wait", "1801", "hi"], None, "--wait"),
                             (["gemini", "--wait=x", "hi"], None, "--wait"),
                             (["claude", "hi"], None, "own window"),
                             (["gemini", "hi"], FakeTmux(paused=True), "paused")):
            with self.subTest(argv), self.assertRaisesRegex(tell.TellError, why):
                self.ask(argv, t=t)
        with self.assertRaisesRegex(tell.TellError, "only inside an agent terminal"):
            tell.ask(["gemini", "hi"], {}, FakeTmux(), folder=self.folder, logs=self.logs)
        tell.take_turn(self.folder, "claude-web")
        with mock.patch.object(tell, "MIN_GAP", 3), self.assertRaisesRegex(tell.TellError, "Wait"):
            self.ask(["gemini", "hi"])
        self.assertEqual(list(self.asks().glob("*.json")), [])

    def test_old_asks_are_removed(self):
        a = tell.Asks(self.folder)
        old = a.create({"from": "claude", "to": "gemini", "session": "claude-web"})
        a.write(a.answer(old), "x")
        day_ago = time.time() - tell.ASK_TTL - 10
        for p in (a.record(old), a.answer(old)):
            os.utime(p, (day_ago, day_ago))
        _, new = self.pending_ask()
        self.reply([new, "ok"])
        self.assertFalse(a.record(old).exists() or a.answer(old).exists())
        self.assertTrue(a.record(new).exists())

    def test_command_exit_codes(self):
        fixture.machine(on=False)
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            self.assertEqual(tell.main(["ask", "gemini", "hi"]), 1)
            self.assertEqual(tell.main(["reply", "abc123", "hi"]), 1)
        self.assertIn("tg-ask: Messaging between agents is off", err.getvalue())
        self.assertIn("tg-reply: Messaging between agents is off", err.getvalue())


@unittest.skipUnless(shutil.which("tmux"), "tmux isn't installed here")
class TmuxTests(unittest.TestCase):
    """tg-tell, tg-ask and tg-reply with a real tmux server (a private socket)."""

    def setUp(self):
        fixture.machine()
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        d = self.d.name
        self.env = {**os.environ, "TMUX_TMPDIR": d, "TINYGUY_PLUGIN_TMP": d, "XDG_STATE_HOME": d}
        for k in ("TMUX", "TMUX_PANE", "XDG_RUNTIME_DIR"):
            self.env.pop(k, None)

    def run_tmux(self, *a):
        return subprocess.run(["tmux", *a], env=self.env, capture_output=True, text=True)

    def test_tell_and_read(self):
        d = Path(self.d.name)
        self.run_tmux("new-session", "-d", "-s", "claude-web", "-n", "claude", "cat")
        self.run_tmux("new-window", "-d", "-t", "=claude-web:", "-n", "gemini", "cat")
        self.addCleanup(self.run_tmux, "kill-server")
        pane = self.run_tmux("display-message", "-p", "-t", "=claude-web:=claude", "#{pane_id}").stdout.strip()
        sock = self.run_tmux("display-message", "-p", "#{socket_path}").stdout.strip()

        def t(args, stdin=None):
            return subprocess.run(["tmux", *args], input=stdin, env=self.env, capture_output=True, text=True)
        env = {"TMUX": f"{sock},1,0", "TMUX_PANE": pane}
        msg = tell.tell(["gemini", "hello", "there"], env, t, folder=d, logs=lambda: d)
        self.assertEqual(msg, "Sent to gemini.")
        time.sleep(0.3)
        self.assertIn(tell.tell_envelope("claude", "hello there"), tell.read(["gemini"], env, t))

    def test_ask_and_reply_end_to_end(self):
        """Window claude runs tg-ask; window gemini runs a shell loop that reads each line
        typed into it, takes the ask id from it and answers with tg-reply."""
        d = Path(self.d.name)
        out = d / "out"
        bin_dir = fixture.PLUGIN / "bin"
        loop = ("while IFS= read -r line; do "
                "id=$(printf '%s\\n' \"$line\" | sed -n 's/^\\[from claude, ask \\([a-z0-9]*\\):.*/\\1/p'); "
                f"[ -n \"$id\" ] && {bin_dir}/tg-reply \"$id\" 'forty-two'; done")
        self.run_tmux("new-session", "-d", "-s", "claude-web", "-n", "gemini", "bash", "--norc", "-c", loop)
        self.addCleanup(self.run_tmux, "kill-server")
        time.sleep(0.3)
        self.run_tmux("new-window", "-d", "-t", "=claude-web:", "-n", "claude", "bash", "--norc", "-c",
                      f"{bin_dir}/tg-ask gemini --wait 20 'what is six times seven?' > {out} 2>&1; "
                      f"echo \"exit $?\" >> {out}; sleep 30")
        deadline = time.time() + 15
        while time.time() < deadline and "exit" not in (out.read_text() if out.exists() else ""):
            time.sleep(0.1)
        self.assertEqual(out.read_text(), "[answer from gemini]\nforty-two\nexit 0\n")
        asks = d / f"tinyguy-messaging-{os.getuid()}" / tell.ASKS
        self.assertEqual([p.name for p in asks.iterdir() if p.name != ".lock"], [])
        kinds = [r["kind"] for r in log.read(d / "tinyguy" / "plugins" / "messaging", "claude-web")]
        self.assertEqual(kinds, ["ask", "reply"])


if __name__ == "__main__":
    unittest.main()
