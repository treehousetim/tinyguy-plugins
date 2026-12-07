"""The Messages panel's model (panel/model.js, run in node): rows and their states, loops,
the thread as Markdown. And the page: no inline script, files referred to relatively."""
import json
import re
import shutil
import subprocess
import unittest

import fixture

PANEL = fixture.PLUGIN / "panel"


def node(script: str):
    exe = shutil.which("node")
    if not exe:
        raise unittest.SkipTest("node isn't installed")
    src = (PANEL / "model.js").read_text() + "\n" + script
    r = subprocess.run([exe, "-e", src], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def rec(kind, t, frm="claude", to="gemini", **kw):
    return {"id": f"{int(t):08x}", "kind": kind, "t": t, "from": frm, "to": to, "ask": kw.pop("ask", ""), **kw}


class ModelTests(unittest.TestCase):
    def states(self, recs, now):
        return node(f"console.log(JSON.stringify(rows({json.dumps(recs)}, {now}).map((r) => [r.rec.id, r.state.text, r.answer && r.answer.id])))")

    def test_states(self):
        recs = [rec("ask", 100, ask="a1", deadline=700, text="q1"),
                rec("reply", 104.4, "gemini", "claude", ask="a1", text="ans"),
                rec("ask", 200, ask="a2", deadline=800, text="q2"),
                rec("ask", 300, ask="a3", deadline=310, text="q3"),
                rec("timeout", 311, ask="a3"),
                rec("late", 400, "gemini", "claude", ask="a3", text="late one"),
                rec("ask", 320, ask="a4", deadline=330, text="q4"),
                rec("timeout", 331, ask="a4"),
                rec("refused", 500, why="rate"),
                rec("refused", 501, why="machine-paused"),
                rec("tell", 502, text="hi"),
                rec("reply", 503, "gemini", "claude", ask="zz", text="orphan")]
        got = self.states(recs, 275)
        self.assertEqual([g[1] for g in got], ["answered in 4s", "waiting 1:15", "late", "unanswered",
                                               "refused (rate limit)", "refused (paused on this machine)", "sent", "answer"])
        self.assertEqual(got[0][2], recs[1]["id"])            # the answer folded under its ask
        self.assertEqual(self.states([rec("ask", 0, ask="b", deadline=10)], 16)[0][1], "unanswered")
        self.assertEqual(node("console.log(JSON.stringify([clock(0), clock(75), clock(3600)]))"), ["0:00", "1:15", "60:00"])

    def test_pending(self):
        recs = [rec("ask", 0, ask="a", deadline=600), rec("ask", 1, ask="b", deadline=600), rec("reply", 2, ask="b")]
        self.assertEqual(node(f"console.log(pendingCount({json.dumps(recs)}, 100))"), 1)

    def test_loops(self):
        recs = [rec("tell" if i % 2 else "ask", 1000 + i * 10, *(("claude", "gemini") if i % 2 else ("gemini", "claude")), ask="x")
                for i in range(7)]
        got = node(f"console.log(JSON.stringify(loops({json.dumps(recs)}, 1070)))")
        self.assertEqual(got, [{"agents": ["claude", "gemini"], "count": 7}])
        self.assertEqual(node(f"console.log(JSON.stringify(loops({json.dumps(recs[:6])}, 1070)))"), [])      # six is no loop
        self.assertEqual(node(f"console.log(JSON.stringify(loops({json.dumps(recs)}, 1200)))"), [])          # older than 2 minutes
        refused = [rec("refused", 1000 + i, why="rate") for i in range(10)]
        self.assertEqual(node(f"console.log(JSON.stringify(loops({json.dumps(refused)}, 1010)))"), [])

    def test_markdown(self):
        recs = [rec("ask", 100, ask="a1", deadline=700, text="which port?\nweb"), rec("reply", 103, "gemini", "claude", ask="a1", text="8080")]
        md = node(f"console.log(JSON.stringify(markdown({json.dumps(recs)}, 200, 'Messages: web')))")
        self.assertTrue(md.startswith("# Messages: web\n"))
        self.assertIn("claude → gemini (ask a1): answered in 3s", md)
        self.assertIn("  > which port?\n  > web", md)
        self.assertIn("Answer from gemini", md)
        self.assertIn("  > 8080", md)

    def test_folded(self):
        self.assertEqual(node("console.log(JSON.stringify([folded('x'), folded('x'.repeat(401)), folded('a\\n'.repeat(9))]))"),
                         [False, True, True])


class PageTests(unittest.TestCase):
    def test_no_inline_script_and_relative_files(self):
        html = (PANEL / "index.html").read_text()
        for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S):
            self.assertIn("src=", m[1])
            self.assertEqual(m[2].strip(), "")
        self.assertNotRegex(html, r"\son[a-z]+=")                     # no inline event handlers
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertNotRegex(ref, r"^(?:/|[a-z]+:)", ref)
            self.assertTrue((PANEL / ref).is_file(), ref)

    def test_no_network_use(self):
        for f in PANEL.glob("*.js"):
            text = f.read_text()
            for word in ("fetch(", "XMLHttpRequest", "WebSocket", "innerHTML", "eval(", "new Function"):
                self.assertNotIn(word, text, f"{f.name} uses {word}")

    def test_messages_from_the_parent_only(self):
        self.assertIn("e.source !== window.parent", (PANEL / "tg.js").read_text())


if __name__ == "__main__":
    unittest.main()
