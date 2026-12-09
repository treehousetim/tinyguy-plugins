"""The Fix errors panel: its text (panel/model.js, run in node), and the page: no inline
script, files referred to relatively, no innerHTML."""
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


class ModelTests(unittest.TestCase):
    def test_ago(self):
        self.assertEqual(node("console.log(JSON.stringify([ago(100, 130), ago(0, 600), ago(0, 7200), ago(0, 400000), ago(null, 1)]))"),
                         ["30 s ago", "10 min ago", "2 h ago", "5 days ago", ""])

    def test_summary(self):
        base = {"declared": True, "count": 14, "total": 3, "sources": ["app.log", "service php"], "groups": [{}, {}, {}]}
        got = node(f"const b = {json.dumps(base)}; console.log(JSON.stringify([summary(b), summary({{...b, groups: [{{}}]}}), "
                   "summary({...b, total: 0, count: 0}), summary({declared: false})]))")
        self.assertEqual(got[0], "14 errors in 3 groups, newest first, from app.log, service php.")
        self.assertTrue(got[1].endswith("The newest 1 are shown."))
        self.assertEqual(got[2], "No errors in app.log, service php.")
        self.assertIn("no [errors] table", got[3])

    def test_meta_and_agent(self):
        got = node("console.log(JSON.stringify([meta({level: 'fatal', count: 9, last_seen: 0, source: 'service php'}, 240), "
                   "meta({level: 'error', count: 1, last_seen: null, source: 'app.log'}, 1), "
                   "defaultAgent([{id: 'claude'}, {id: 'codex'}], 'codex').id, defaultAgent([{id: 'claude'}], 'codex').id, "
                   "defaultAgent([], 'x')]))")
        self.assertEqual(got, ["fatal · 9 times · last 4 min ago · service php", "error · once · no time in the log · app.log",
                               "codex", "claude", None])


class PageTests(unittest.TestCase):
    def test_no_inline_script_and_relative_files(self):
        html = (PANEL / "index.html").read_text()
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        self.assertNotRegex(html, r"\son[a-z]+=")
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertNotRegex(ref, r"^(/|[a-z]+:)", ref)
            self.assertTrue((PANEL / ref).is_file(), ref)

    def test_text_is_set_with_textContent(self):
        for f in PANEL.glob("*.js"):
            self.assertNotIn("innerHTML", f.read_text(), f.name)
