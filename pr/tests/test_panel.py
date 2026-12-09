"""The panel's words (panel/model.js, run in node), and the page: no inline script, files
referred to relatively, text built with textContent."""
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


def pr(**kw):
    base = {"number": 4, "title": "T", "url": "u", "state": "open", "draft": False, "head": "feat", "base": "main",
            "review": "", "reviews": [], "ci": {"state": "passing", "failing": [], "pending": [], "passing": 3, "total": 3}}
    return {**base, **kw}


def rows(p):
    return node(f"console.log(JSON.stringify(prRows({json.dumps(p)})))")


class ModelTests(unittest.TestCase):
    def test_normal_states_have_no_badge(self):
        r = rows(pr(review="approved", reviews=[{"author": "bob", "state": "approved"}]))
        self.assertEqual([(x["label"], x["text"], x["bad"]) for x in r],
                         [("State", "Open, ready for review", False), ("Branch", "feat into main", False),
                          ("Review", "Approved", False), ("CI", "Passing (3)", False)])
        self.assertEqual(r[2]["detail"], "bob: approved")
        r = rows(pr(draft=True, ci={"state": "pending", "failing": [], "pending": [{"name": "e2e"}], "passing": 1, "total": 2}))
        self.assertEqual((r[0]["text"], r[2]["text"], r[3]["text"]), ("Open, draft", "No reviews", "Running: 1 of 2"))
        self.assertEqual(rows(pr(state="merged"))[0]["text"], "Merged")
        self.assertEqual(rows(pr(ci={"state": "none", "failing": [], "pending": [], "passing": 0, "total": 0}))[3]["text"],
                         "No checks reported")

    def test_failing_ci_and_changes_requested_are_marked(self):
        r = rows(pr(review="changes_requested", reviews=[{"author": "alice", "state": "changes_requested"}],
                    ci={"state": "failing", "failing": [{"name": "ci / build", "url": ""}], "pending": [], "passing": 2, "total": 3}))
        self.assertEqual((r[2]["text"], r[2]["bad"]), ("Changes requested", True))
        self.assertEqual((r[3]["text"], r[3]["bad"], r[3]["detail"], r[3]["list"]), ("Failing", True, "1 of 3 failing", ["ci / build"]))

    def test_can_open(self):
        f = lambda v: node(f"console.log(JSON.stringify(canOpen({json.dumps(v)})))")   # noqa: E731
        self.assertTrue(f({"branch": "feat", "blocked": [], "pr": None, "github_error": ""}))
        self.assertTrue(f({"branch": "feat", "blocked": [], "pr": pr(state="merged"), "github_error": ""}))
        self.assertFalse(f({"branch": "feat", "blocked": [], "pr": pr(), "github_error": ""}))
        self.assertFalse(f({"branch": "feat", "blocked": ["x"], "pr": None, "github_error": ""}))
        self.assertFalse(f({"branch": "feat", "blocked": [], "pr": None, "github_error": "gh: no"}))


class PageTests(unittest.TestCase):
    def test_page(self):
        html = (PANEL / "index.html").read_text()
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)")
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertFalse(ref.startswith(("/", "http")), ref)
            self.assertTrue((PANEL / ref).is_file(), ref)
        for f in ("panel.js", "model.js"):
            self.assertNotIn("innerHTML", (PANEL / f).read_text())


if __name__ == "__main__":
    unittest.main()
