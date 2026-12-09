"""tg-issue: start (with a real git repository), list, comment, and the command end to end."""
import io
import json
import os
import subprocess
import unittest

import fixture

from tgissues import cli
from tgissues.github import GitHub, Refused, Token

ASSIGN = {"GET user": {"body": {"login": "pat"}},
          "GET repos/acme/web/assignees/pat": {"status": 204},
          "POST repos/acme/web/issues/7/assignees": {"status": 201, "body": fixture.issue(assignees=["pat"])}}


def hub(routes):
    fake = fixture.FakeGh(routes)
    return GitHub("acme/web", Token("own", {"GH_TOKEN": "t"}), run=fake), fake


def branch(cwd):
    return fixture.git("branch", "--show-current", cwd=cwd).stdout.strip()


class StartTests(unittest.TestCase):
    def setUp(self):
        self.bare, self.work = fixture.repo_pair(self._testMethodName)
        self.cwd = os.getcwd()
        os.chdir(self.work)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_new_branch_from_the_default_branch_assigned_and_brief(self):
        # origin gets a commit the clone hasn't fetched: the branch starts from it
        other = self.work.parent / "other"
        fixture.git("clone", "-q", str(self.bare), str(other))
        (other / "NEW").write_text("x")
        fixture.git("add", "NEW", cwd=other)
        fixture.git("commit", "-q", "-m", "second", cwd=other)
        fixture.git("push", "-q", "origin", "main", cwd=other)
        gh, fake = hub({"GET repos/acme/web/issues/7": {"body": fixture.issue()}, **ASSIGN})
        out = cli.start(gh, str(self.work), 7)
        self.assertEqual(branch(self.work), "issue-7-fix-the-login-page")
        self.assertTrue((self.work / "NEW").exists())
        self.assertIn("Switched to a branch made from origin/main: issue-7-fix-the-login-page.", out)
        self.assertIn("Assigned #7 to pat.", out)
        self.assertIn("GitHub issue acme/web#7: Fix the login page", out)
        upstream = subprocess.run(["git", "rev-parse", "--abbrev-ref", "@{u}"], cwd=self.work,
                                  capture_output=True, text=True)
        self.assertNotEqual(upstream.returncode, 0)          # no upstream: the first push sets it

    def test_uncommitted_changes_refused(self):
        (self.work / "README").write_text("changed\n")
        gh, fake = hub({})
        with self.assertRaisesRegex(Refused, r"uncommitted changes \(README\): commit or stash them"):
            cli.start(gh, str(self.work), 7)
        self.assertEqual(fake.calls, [])
        self.assertEqual(branch(self.work), "main")

    def test_untracked_files_dont_count(self):
        (self.work / "notes.txt").write_text("mine\n")
        gh, _ = hub({"GET repos/acme/web/issues/7": {"body": fixture.issue(assignees=["pat"])},
                     "GET user": {"body": {"login": "pat"}}})
        out = cli.start(gh, str(self.work), 7)
        self.assertIn("#7 is already assigned to pat.", out)
        self.assertTrue((self.work / "notes.txt").exists())

    def test_existing_local_branch(self):
        fixture.git("switch", "-q", "-c", "issue-7-fix-the-login-page", cwd=self.work)
        fixture.git("switch", "-q", "main", cwd=self.work)
        gh, _ = hub({"GET repos/acme/web/issues/7": {"body": fixture.issue()}, **ASSIGN})
        out = cli.start(gh, str(self.work), 7)
        self.assertIn("Switched to issue-7-fix-the-login-page (it already existed here).", out)
        out = cli.start(gh, str(self.work), 7)
        self.assertIn("Already on issue-7-fix-the-login-page.", out)

    def test_branch_already_on_github(self):
        fixture.git("push", "-q", "origin", "main:issue-7-fix-the-login-page", cwd=self.work)
        gh, _ = hub({"GET repos/acme/web/issues/7": {"body": fixture.issue()}, **ASSIGN})
        out = cli.start(gh, str(self.work), 7)
        self.assertIn("following origin/issue-7-fix-the-login-page", out)
        upstream = fixture.git("rev-parse", "--abbrev-ref", "@{u}", cwd=self.work).stdout.strip()
        self.assertEqual(upstream, "origin/issue-7-fix-the-login-page")

    def test_closed_issue_noted_and_shared_token_not_assigned(self):
        gh = GitHub("acme/web", Token("shared", {"GH_TOKEN": "t"}), run=fixture.FakeGh(
            {"GET repos/acme/web/issues/7": {"body": fixture.issue(state="closed", state_reason="completed")}}))
        out = cli.start(gh, str(self.work), 7)
        self.assertTrue(out.startswith("#7 is closed (completed).\n"), out)
        self.assertIn("Not assigned: your copies of acme/web use a shared token", out)

    def test_missing_issue_changes_nothing(self):
        gh, _ = hub({"GET repos/acme/web/issues/7": {"status": 404, "body": {"message": "Not Found"}},
                     "GET repos/acme/web": {"body": {}}})
        with self.assertRaisesRegex(Refused, "no issue #7"):
            cli.start(gh, str(self.work), 7)
        self.assertEqual(branch(self.work), "main")


class ListAndCommentTests(unittest.TestCase):
    def test_list(self):
        gh, fake = hub({"GET repos/acme/web/issues": {"body": [fixture.issue(1), fixture.issue(2, title="Two")]},
                        "GET user": {"body": {"login": "pat"}}})
        out = cli.do_list(gh, ["--mine", "--label", "bug"])
        self.assertEqual(out, "acme/web: open issues assigned to pat labeled bug\n"
                              "#1  Fix the login page  [bug]\n#2  Two  [bug]\n")
        self.assertIn("assignee=pat&labels=bug", fake.calls[-1]["path"])

    def test_list_none(self):
        gh, _ = hub({"GET repos/acme/web/issues": {"body": []}})
        self.assertEqual(cli.do_list(gh, []), "acme/web: no open issues.\n")

    def test_list_usage(self):
        gh, _ = hub({})
        for args in (["--label"], ["--all"]):
            with self.assertRaises(cli.Usage):
                cli.do_list(gh, args)

    def test_comment_from_stdin(self):
        gh, fake = hub({"POST repos/acme/web/issues/7/comments": {"status": 201, "body": {"html_url": "https://x/7#c"}}})
        out = cli.comment(gh, 7, ["-"], io.StringIO("Done: the form\nworks.\n"))
        self.assertEqual(out, "Commented on acme/web#7: https://x/7#c\n")
        self.assertEqual(json.loads(fake.calls[0]["stdin"]), {"body": "Done: the form\nworks."})

    def test_comment_empty_or_too_long(self):
        gh, _ = hub({})
        with self.assertRaises(cli.Usage):
            cli.comment(gh, 7, ["-"], io.StringIO("  "))
        with self.assertRaisesRegex(Refused, "at most 65536"):
            cli.comment(gh, 7, ["-"], io.StringIO("x" * 70000))

    def test_numbers(self):
        self.assertEqual(cli.number("#12"), 12)
        for bad in ("0", "-1", "12a", "", "#"):
            with self.assertRaises(cli.Usage):
                cli.number(bad)


class CommandTests(unittest.TestCase):
    """bin/tg-issue, with the stand-in gh on PATH and a token link in a home folder."""

    @classmethod
    def setUpClass(cls):
        cls.home = fixture.TMP / "cmd-home"
        tokens = cls.home / ".config" / "tinyguy" / "github" / "tokens"
        links = cls.home / ".config" / "tinyguy" / "github" / "repo"
        tokens.mkdir(parents=True)
        links.mkdir()
        (tokens / "aaaaaaaaaaaa").write_text("linked-token\n")
        (links / "acme__web.token").symlink_to("../tokens/aaaaaaaaaaaa")
        cls.repo = fixture.TMP / "cmd-repo"
        cls.repo.mkdir()
        fixture.git("init", "-q", cwd=cls.repo)
        fixture.git("remote", "add", "origin", "https://github.com/acme/web.git", cwd=cls.repo)
        cls.routes = fixture.TMP / "routes.json"
        cls.log = fixture.TMP / "gh.log"

    def run_cmd(self, routes, *args, cwd=None, stdin=None):
        self.routes.write_text(json.dumps(routes))
        self.log.write_text("")
        env = {"HOME": str(self.home), "PATH": f"{fixture.fake_gh_dir()}:{os.path.dirname(fixture.sys.executable)}:/usr/bin:/bin",
               "FAKE_GH_ROUTES": str(self.routes), "FAKE_GH_LOG": str(self.log), "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "LANG": "C.UTF-8"}
        p = subprocess.run([str(fixture.PLUGIN / "bin" / "tg-issue"), *args], cwd=cwd or self.repo, env=env,
                           input=stdin, capture_output=True, text=True, timeout=60)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return p, calls

    def test_brief_with_the_linked_token(self):
        p, calls = self.run_cmd({"GET repos/acme/web/issues/7": {"body": fixture.issue(comments=1)},
                                 "GET repos/acme/web/issues/7/comments": {"body": [
                                     {"user": {"login": "al"}, "created_at": "2026-12-02T00:00:00Z", "body": "Same here."}]}},
                                "#7")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Suggested branch: issue-7-fix-the-login-page", p.stdout)
        self.assertIn("### Comment 1 of 1: al, 2026-12-02\n\nSame here.", p.stdout)
        self.assertEqual({c["token"] for c in calls}, {"linked-token"})

    def test_missing_permission_exit_1(self):
        p, _ = self.run_cmd({"GET repos/acme/web/issues/7": fixture.FINE_GRAINED_403}, "7")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, "")
        self.assertIn('tg-issue: Your GitHub token for acme/web can\'t read the issues of acme/web: a fine-grained '
                      'token needs the "Issues" repository permission set to "Read-only"', p.stderr)

    def test_comment_on_stdin(self):
        p, calls = self.run_cmd({"POST repos/acme/web/issues/7/comments": {"status": 201, "body": {"html_url": "u"}}},
                                "comment", "7", "-", stdin="Progress: done.\n")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(calls[0]["stdin"]), {"body": "Progress: done."})

    def test_usage(self):
        p, _ = self.run_cmd({})
        self.assertEqual(p.returncode, 2)
        self.assertIn("usage:", p.stderr)
        p, _ = self.run_cmd({}, "pr", "3")
        self.assertEqual(p.returncode, 2)
        self.assertIn("'pr' isn't an issue number, list, start or comment", p.stderr)
        p, _ = self.run_cmd({}, "--help")
        self.assertEqual(p.returncode, 0)

    def test_outside_a_repository(self):
        outside = fixture.TMP / "not-a-repo"
        outside.mkdir(exist_ok=True)
        p, _ = self.run_cmd({}, "7", cwd=outside)
        self.assertEqual(p.returncode, 1)
        self.assertIn("isn't in a git repository", p.stderr)


if __name__ == "__main__":
    unittest.main()
