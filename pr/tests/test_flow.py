"""tg-pr end to end, with git against a bare repository and the fake gh: its refusals, the
push, opening, updating only the Checks section, --status, and the panel's handler."""
import contextlib
import io
import json
import unittest
from unittest import mock

import fixture

from tgpr import body, cli, handle


class Flow(unittest.TestCase):
    def setUp(self):
        fixture.machine()
        self.w = fixture.World()
        p = mock.patch.object(cli, "piped_stdin", lambda: False)
        p.start()
        self.addCleanup(p.stop)

    def tg_pr(self, *args, cwd=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(args), cwd=str(cwd or self.w.copy), home=self.w.home)
        return rc, out.getvalue(), err.getvalue()

    def feature(self, required=True, passed=True):
        fixture.git(self.w.copy, "switch", "--quiet", "-c", "feat-export")
        self.w.checks_file({"test": required})
        fixture.git(self.w.copy, "add", ".tinyguy.toml")
        fixture.git(self.w.copy, "commit", "--quiet", "-m", "Add the export")
        if passed:
            self.w.results({"test": {"status": "passed", "duration": 4.2, "exit": 0, "finished": 4e9}})

    # ------------------------------------------------------------------ refusals
    def test_default_branch(self):
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 1)
        self.assertIn("web is on main, the repository's default branch", err)
        self.assertEqual(self.w.gh_calls(), [])

    def test_detached(self):
        fixture.git(self.w.copy, "switch", "--quiet", "--detach")
        rc, out, err = self.tg_pr()
        self.assertIn("HEAD is detached", err)

    def test_uncommitted_and_untracked(self):
        self.feature()
        (self.w.copy / "README.md").write_text("changed\n")
        (self.w.copy / "new.txt").write_text("new\n")
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 1)
        self.assertIn("web has uncommitted changes (2 files: README.md, new.txt). Commit them first.", err)

    def test_required_checks(self):
        self.feature(passed=False)
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 1)
        self.assertIn("Required checks that haven't passed: test (never run)", err)
        self.w.results({"test": {"status": "failed", "exit": 1}})
        self.assertIn("test (failed)", self.tg_pr()[2])
        self.assertEqual(self.w.gh_calls(), [])
        self.assertEqual(fixture.git(self.w.origin, "branch", "--list", "feat-export"), "")   # nothing pushed

    def test_optional_checks_dont_stop_it(self):
        self.feature(required=False, passed=False)
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 0, err)
        self.assertIn("- test: never run", self.w.prs()[0]["body"])

    def test_no_commits(self):
        fixture.git(self.w.copy, "switch", "--quiet", "-c", "empty")
        rc, out, err = self.tg_pr()
        self.assertIn("empty has no commits that origin/main doesn't have", err)

    def test_not_a_copy(self):
        rc, out, err = self.tg_pr(cwd=self.w.root)
        self.assertIn("This folder isn't in one of your copies", err)
        rc, out, err = self.tg_pr("nope")
        self.assertIn("You have no copy called nope", err)

    # ------------------------------------------------------------------ opening and updating
    def test_open_then_update(self):
        self.feature()
        (self.w.copy / "sub").mkdir()
        rc, out, err = self.tg_pr("--title", "Export to CSV", "--body", "Adds the export.\n", "--draft",
                                  cwd=self.w.copy / "sub")
        self.assertEqual(rc, 0, err)
        lines = out.strip().splitlines()
        self.assertEqual(lines, ["Pushed feat-export to acme/web (1 commit).",
                                 "Opened pull request #1 as a draft: feat-export into main.",
                                 "https://github.com/acme/web/pull/1"])
        self.assertEqual(fixture.git(self.w.origin, "rev-parse", "feat-export"), fixture.git(self.w.copy, "rev-parse", "HEAD"))
        self.assertEqual(fixture.git(self.w.copy, "rev-parse", "--abbrev-ref", "@{u}"), "origin/feat-export")
        pr = self.w.prs()[0]
        self.assertEqual((pr["title"], pr["isDraft"], pr["baseRefName"]), ("Export to CSV", True, "main"))
        self.assertTrue(pr["body"].startswith("Adds the export.\n\n" + body.START))
        self.assertIn("- test (required): passed in 4.2 s", pr["body"])
        create = [c for c in self.w.gh_calls() if c["args"][:2] == ["pr", "create"]][0]
        self.assertNotIn("Adds the export.", " ".join(create["args"]))      # the body went on stdin

        # someone edits the summary on GitHub; a new commit, new results; tg-pr again
        self.w.set_prs([{**pr, "body": pr["body"].replace("Adds the export.", "Adds the CSV export.")}])
        self.w.commit("b.txt", "b\n", "Fix the header")
        self.w.results({"test": {"status": "passed", "duration": 61, "exit": 0, "finished": 4e9}})
        rc, out, err = self.tg_pr("--body", "A new summary", "--ready")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip().splitlines(), [
            "Pushed feat-export to acme/web (1 commit).",
            "Rewrote the Checks section of pull request #1 (feat-export into main).",
            "The summary passed in wasn't used: on an open pull request tg-pr changes only the Checks section.",
            "It stays a draft: tg-pr doesn't change that.",
            "https://github.com/acme/web/pull/1"])
        new = self.w.prs()[0]["body"]
        self.assertTrue(new.startswith("Adds the CSV export.\n\n"))
        self.assertIn("passed in 1 min 1 s", new)
        self.assertNotIn("A new summary", new)

        # nothing changed: no push, no edit
        n = len(self.w.gh_calls())
        rc, out, err = self.tg_pr()
        self.assertIn("GitHub already has feat-export at", out)
        self.assertIn("The Checks section of pull request #1 was up to date already.", out)
        self.assertEqual([c["args"][:2] for c in self.w.gh_calls()[n:]], [["pr", "list"]])

    def test_default_title_and_setting(self):
        fixture.machine(draft_default=True)
        self.feature()
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 0, err)
        pr = self.w.prs()[0]
        self.assertEqual((pr["title"], pr["isDraft"]), ("Add the export", True))
        self.assertTrue(pr["body"].startswith(body.START))
        # a closed one doesn't count: a new one is opened, ready (--ready), titled after the branch
        self.w.set_prs([{**pr, "state": "CLOSED"}])
        self.w.commit()
        self.w.results({"test": {"status": "passed", "finished": 4e9}})
        rc, out, err = self.tg_pr("--ready")
        self.assertIn("Opened pull request #2: feat-export into main.", out)
        self.assertEqual((self.w.prs()[1]["title"], self.w.prs()[1]["isDraft"]), ("Feat export", False))

    def test_github_has_commits_this_copy_doesnt(self):
        self.feature()
        self.assertEqual(self.tg_pr()[0], 0)
        other = self.w.root / "other"
        fixture.git(self.w.root, "clone", "--quiet", "-b", "feat-export", "https://github.com/acme/web.git", str(other))
        self.w.commit("c.txt", "c\n", "From elsewhere", where=other)
        fixture.git(other, "push", "--quiet", "origin", "feat-export")
        self.w.commit("d.txt", "d\n", "Here")
        self.w.results({"test": {"status": "passed", "finished": 4e9}})
        rc, out, err = self.tg_pr()
        self.assertEqual(rc, 1)
        self.assertIn("GitHub's feat-export has commits this copy doesn't have", err)
        self.assertIn("never force-pushes", err)

    def test_status(self):
        self.feature()
        rc, out, err = self.tg_pr("--status")
        self.assertEqual(out.strip(), "No pull request for feat-export in acme/web.")
        self.tg_pr()
        pr = self.w.prs()[0]
        self.w.set_prs([{**pr, "reviewDecision": "CHANGES_REQUESTED",
                         "latestReviews": [{"author": {"login": "alice"}, "state": "CHANGES_REQUESTED"}],
                         "statusCheckRollup": [{"__typename": "CheckRun", "name": "build", "status": "COMPLETED",
                                                "conclusion": "FAILURE", "detailsUrl": "https://ci/1"},
                                               {"__typename": "CheckRun", "name": "lint", "status": "COMPLETED",
                                                "conclusion": "SUCCESS"}]}])
        rc, out, err = self.tg_pr("--status")
        self.assertEqual(out.strip().splitlines(), [
            "Pull request #1: Add the export", "https://github.com/acme/web/pull/1", "State: open, ready for review",
            "Branch: feat-export into main", "Review: changes requested (alice: changes requested)",
            "CI: failing (1 failing, 1 passing of 2)", "  failing: build  https://ci/1"])
        self.assertEqual(cli.main.__name__, "main")

    def test_run_checks(self):
        """--run-checks: Tiny Guy's own run (python3 -m tinyguy.serve check), then the pull request."""
        self.feature(passed=False)
        (self.w.copy / ".tinyguy.toml").write_text('[checks.test]\nrun = "exit 3"\nrequired = true\n')
        fixture.git(self.w.copy, "commit", "--quiet", "-am", "A failing check")
        with mock.patch.dict("os.environ", {"HOME": str(self.w.home)}):
            rc, out, err = self.tg_pr("--run-checks")
        self.assertEqual(rc, 1)
        self.assertIn("Running web's checks (dev check web):", out)
        self.assertIn("test: failed; its output: ", out)
        self.assertIn("test (failed)", err)
        (self.w.copy / ".tinyguy.toml").write_text('[checks.test]\nrun = "true"\nrequired = true\n')
        fixture.git(self.w.copy, "commit", "--quiet", "-am", "A passing check")
        with mock.patch.dict("os.environ", {"HOME": str(self.w.home)}):
            rc, out, err = self.tg_pr("--run-checks")
        self.assertEqual(rc, 0, err)
        self.assertIn("- test (required): passed in", self.w.prs()[0]["body"])

    # ------------------------------------------------------------------ the panel's handler
    def call(self, request, session="web"):
        out = io.StringIO()
        payload = {"api": 1, "plugin": {"id": "pr", "version": "1.0.0"}, "request": request,
                   "context": {"login": "pat", "unix": "pat", "role": "member",
                               "session": {"name": session, "label": session, "tmux": f"claude-{session}"} if session else None,
                               "settings": {"draft_default": False}, "agents": []}}
        handle.main(io.StringIO(json.dumps(payload)), out, handle.Actions(home=self.w.home))
        return json.loads(out.getvalue())

    def test_handler(self):
        v = self.call({"action": "view"})
        self.assertEqual((v["kind"], v["branch"], v["pr"]), ("copy", "main", None))
        self.assertIn("web is on main", v["blocked"][0])
        self.feature()
        v = self.call({"action": "view"})
        self.assertEqual((v["branch"], v["base"], v["blocked"], v["pr"]), ("feat-export", "main", [], None))
        self.assertNotIn("error", v)          # an answer with "error" is a refusal to Tiny Guy
        r = self.call({"action": "open"})
        self.assertEqual(r["lines"][-2:], ["Opened pull request #1 as a draft: feat-export into main.",
                                           "https://github.com/acme/web/pull/1"])
        self.assertTrue(self.w.prs()[0]["isDraft"])
        v = self.call({"action": "view"})
        self.assertEqual((v["pr"]["number"], v["pr"]["state"], v["pr"]["draft"]), (1, "open", True))
        self.assertIn("isn't this card's", self.call({"action": "view", "copy": "other"})["error"])
        self.assertIn("none was named", self.call({"action": "view"}, session=None)["error"])
        (self.w.copy / "x.txt").write_text("x")
        self.assertIn("uncommitted changes", self.call({"action": "view"})["blocked"][0])

    def test_handler_group(self):
        group = self.w.home / "projects" / "shop"
        group.mkdir()
        self.w.copy.rename(group / "web")
        (self.w.home / "projects" / "web").symlink_to("shop/web")
        (group / "notes.md").write_text("hand-written\n")
        v = self.call({"action": "view"}, session="shop")
        self.assertEqual(v, {"kind": "group", "group": "shop", "members": ["web"]})
        self.assertEqual(self.call({"action": "view", "copy": "web"}, session="shop")["copy"], "web")
        self.assertIn("isn't in this group", self.call({"action": "view", "copy": "api"}, session="shop")["error"])
        self.assertIn("name one of the group's copies", self.call({"action": "open"}, session="shop")["error"])


if __name__ == "__main__":
    unittest.main()
