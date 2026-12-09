"""The Fix errors panel's handler (lib/tgfixerrors/handle.py), through pluginapi.handler as
Tiny Guy calls it, and through the handle program."""
import copy
import io
import json
import os
import subprocess
import unittest

import fixture

from tinyguy import pluginapi as api  # noqa: E402
from tgfixerrors import handle  # noqa: E402

api.PASTE_DELAY = 0
AGENTS = [{"id": "claude", "label": "Claude Code"}, {"id": "codex", "label": "Codex CLI"}]
WEB = {"login": "pat@example.com", "unix": "pat", "role": "member", "session": {"name": "web", "label": "web", "tmux": "claude-web"},
       "settings": {}, "agents": AGENTS}
SHOP = {**WEB, "session": {"name": "shop", "label": "Shop", "tmux": "claude-shop"}}


class FakeTmux:
    """tmux for tests: the agent windows running in every session, and what was typed."""

    def __init__(self, windows=("claude", "codex")):
        self.windows = list(windows)
        self.calls = []

    def __call__(self, args, stdin=None):
        self.calls.append((args, stdin))
        out = "\n".join(self.windows) + "\n" if args[0] == "list-windows" else ""
        return subprocess.CompletedProcess(["tmux", *args], 0, out, "")

    def typed(self):
        """[(the line, the window it was pasted into)]"""
        loads = [stdin for a, stdin in self.calls if a[0] == "load-buffer"]
        pastes = [a[-1] for a, _ in self.calls if a[0] == "paste-buffer"]
        return list(zip(loads, pastes))


class HandleTests(unittest.TestCase):
    def setUp(self):
        fixture.errors("web", fixture.PHP)
        fixture.errors("api", fixture.PY)
        fixture.errors("docs", None)
        self.tmux = FakeTmux()
        self.actions = handle.Actions(run=self.tmux)

    def call(self, request, context=WEB):
        out = io.StringIO()
        code = handle.main(io.StringIO(json.dumps({"api": 1, "plugin": {"id": "fix-errors", "version": "1.0.0"},
                                                    "request": request, "context": context})), out, self.actions)
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def test_errors(self):
        ans = self.call({"action": "errors"})
        self.assertEqual((ans["copies"], ans["group"], ans["copy"], ans["declared"], ans["count"], ans["total"]),
                         (["web"], False, "web", True, 14, 3))
        self.assertEqual(ans["running"], ["claude", "codex"])
        g = ans["groups"][1]
        self.assertEqual((g["n"], g["level"], g["count"], g["source"], g["cut"]), (2, "fatal", 9, "service php", False))
        self.assertEqual(g["frames"], ["#1 /var/www/html/app/Payments.php(3): GuzzleHttp\\Client->post()",
                                       "#4 /var/www/html/app/Checkout.php(41): App\\Payments->charge()",
                                       "#5 /var/www/html/app/Http/Controllers/CheckoutController.php(18): App\\Checkout->run()"])
        self.assertNotIn("detail", g)

    def test_a_group_card(self):
        ans = self.call({"action": "errors"}, SHOP)
        self.assertEqual((ans["copies"], ans["group"], ans["copy"]), (["api", "docs"], True, "api"))
        ans = self.call({"action": "errors", "copy": "docs"}, SHOP)
        self.assertEqual((ans["copy"], ans["declared"], ans["groups"]), ("docs", False, []))
        self.assertIn("error", self.call({"action": "errors", "copy": "web"}, SHOP))       # not one of the card's

    def test_big_lists_are_cut_to_fit(self):
        many = copy.deepcopy(fixture.PHP)
        many["groups"] = [{**many["groups"][1], "message": f"{i} " + "x" * 5000} for i in range(200)]
        fixture.errors("web", many)
        ans = self.call({"action": "errors"})
        self.assertEqual((len(ans["groups"]), ans["total"]), (50, 200))
        self.assertTrue(ans["groups"][0]["cut"])
        self.assertLess(len(json.dumps(ans)), 256 * 1024)

    def test_fix_types_the_command(self):
        g = fixture.PHP["groups"][1]
        ans = self.call({"action": "fix", "copy": "web", "agent": "claude", "n": 2, "message": g["message"], "source": g["source"]})
        self.assertEqual(ans, {"typed": "/fix-errors 2", "agent": "claude"})
        self.assertEqual(self.tmux.typed(), [("/fix-errors 2", "=claude-web:=claude")])
        self.assertIn((["send-keys", "-t", "=claude-web:=claude", "Enter"], None), self.tmux.calls)

    def test_fix_finds_the_errors_place_now(self):
        """Newer errors came in after the panel read the list: the number typed is the one it has now."""
        g = fixture.PHP["groups"][1]
        newer = copy.deepcopy(fixture.PHP)
        newer["groups"].insert(0, {**g, "source": "service nginx", "message": "upstream timed out"})
        newer["groups"][2]["message"] = g["message"].replace("1042", "1043")             # the same error, a newer order
        fixture.errors("web", newer)
        ans = self.call({"action": "fix", "copy": "web", "agent": "codex", "n": 2, "message": g["message"], "source": g["source"]})
        self.assertEqual(ans["typed"], "/prompts:fix-errors 3")                           # Codex CLI's name for it

    def test_fix_in_a_group_names_the_copy(self):
        g = fixture.PY["groups"][0]
        ans = self.call({"action": "fix", "copy": "api", "agent": "claude", "n": 1, "message": g["message"], "source": g["source"]}, SHOP)
        self.assertEqual(self.tmux.typed(), [("/fix-errors api 1", "=claude-shop:=claude")])
        self.assertEqual(ans["typed"], "/fix-errors api 1")

    def test_fix_refusals(self):
        g = fixture.PHP["groups"][1]
        good = {"action": "fix", "copy": "web", "agent": "claude", "n": 2, "message": g["message"], "source": g["source"]}
        for bad, words in (({"agent": "grok"}, "agents turned on"), ({"n": "2"}, "say which error"),
                           ({"n": True}, "say which error"), ({"copy": "api"}, "isn't one of this card's copies"),
                           ({"message": "something else"}, "isn't in the copy's list")):
            with self.subTest(bad):
                self.assertIn(words, self.call({**good, **bad})["error"])
        self.tmux.windows = ["codex"]
        self.assertIn("Claude Code isn't running in this terminal", self.call(good)["error"])
        self.assertEqual(self.tmux.typed(), [])
        self.assertEqual(self.call({"action": "errors"})["running"], ["codex"])

    def test_the_card_is_checked(self):
        for ctx in ({**WEB, "session": None}, {**WEB, "session": {"name": "nope", "tmux": "claude-nope"}},
                    {**WEB, "session": {"name": "../web", "tmux": "claude-web"}}):
            with self.subTest(ctx["session"]):
                self.assertIn("error", self.call({"action": "errors"}, ctx))
        g = fixture.PHP["groups"][1]
        ctx = {**WEB, "session": {"name": "web", "tmux": "claude-someone-else"}}
        self.assertIn("isn't a copy's or a group's agent terminal",
                      self.call({"action": "fix", "copy": "web", "agent": "claude", "n": 2, "message": g["message"],
                                 "source": g["source"]}, ctx)["error"])

    def test_the_program(self):
        """handle, as Tiny Guy runs it: python3 -I, one call on stdin, the answer on stdout."""
        p = subprocess.run([str(fixture.PLUGIN / "handle")], input=json.dumps(
            {"api": 1, "plugin": {"id": "fix-errors", "version": "1.0.0"}, "request": {"action": "errors"}, "context": WEB}),
            capture_output=True, text=True, env=os.environ, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["total"], 3)
