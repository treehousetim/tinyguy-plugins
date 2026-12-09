"""GitHub through gh: the repository, the token, the answers and the messages for refusals."""
import os
import unittest
from pathlib import Path
from unittest import mock

import fixture

from tgissues import github as g
from tgissues.github import GitHub, Refused, Token


def gh(routes, source="own"):
    fake = fixture.FakeGh(routes)
    return GitHub("acme/web", Token(source, {"GH_TOKEN": "t"} if source != "gh" else {}), run=fake), fake


class RepoTests(unittest.TestCase):
    def test_remote_addresses(self):
        for url in ("https://github.com/acme/web.git", "https://github.com/acme/web", "git@github.com:acme/web.git",
                    "ssh://git@github.com/acme/web.git", "https://x-access-token:abc@github.com/acme/web.git\n",
                    "https://github.com/acme/web/"):
            self.assertEqual(g.repo_of_url(url), "acme/web", url)
        self.assertEqual(g.repo_of_url("https://github.com/acme/my.site.git"), "acme/my.site")
        for url in ("https://gitlab.com/acme/web.git", "/srv/git/web.git", "https://github.com/acme", ""):
            self.assertIsNone(g.repo_of_url(url), url)


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.home = fixture.TMP / f"home-{self._testMethodName}"
        self.links = self.home / ".config" / "tinyguy" / "github" / "repo"
        self.links.mkdir(parents=True)
        (self.home / ".config" / "tinyguy" / "github" / "tokens").mkdir()

    def link(self, name, target_dir, value):
        target = Path(target_dir) / "abc123abc123"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value + "\n")
        (self.links / name).symlink_to(target)

    def test_own_link_first(self):
        self.link("acme__web.token", self.home / ".config/tinyguy/github/tokens", "own-token")
        t = g.token_for("acme/web", {"HOME": str(self.home), "GH_TOKEN": "env-token"})
        self.assertEqual((t.source, t.env["GH_TOKEN"]), ("own", "own-token"))
        self.assertEqual(t.env["GH_PROMPT_DISABLED"], "1")

    def test_link_name_ignores_case(self):
        self.link("Acme__Web.token", self.home / ".config/tinyguy/github/tokens", "own-token")
        self.assertEqual(g.token_for("acme/web", {"HOME": str(self.home)}).source, "own")

    def test_shared_link(self):
        shared = fixture.TMP / "etc-tokens" / ""
        self.link("acme__web.token", shared, "shared-token")
        with mock.patch.object(g, "SHARED_DIR", str(shared) + "/"):
            t = g.token_for("acme/web", {"HOME": str(self.home)})
        self.assertEqual((t.source, t.env["GH_TOKEN"]), ("shared", "shared-token"))
        self.assertIn("ask the admin who added it", t.fix())

    def test_env_then_gh(self):
        t = g.token_for("acme/web", {"HOME": str(self.home), "GH_TOKEN": "env-token"})
        self.assertEqual((t.source, t.env["GH_TOKEN"]), ("env", "env-token"))
        t = g.token_for("acme/web", {"HOME": str(self.home), "GITHUB_TOKEN": "x"})
        self.assertEqual(t.source, "gh")
        self.assertNotIn("GH_TOKEN", t.env)
        self.assertNotIn("GITHUB_TOKEN", t.env)

    def test_empty_link_is_skipped(self):
        self.link("acme__web.token", self.home / ".config/tinyguy/github/tokens", "")
        self.assertEqual(g.token_for("acme/web", {"HOME": str(self.home)}).source, "gh")


class ParseTests(unittest.TestCase):
    def test_answer(self):
        r = g.parse(fixture.answer(fixture.FINE_GRAINED_403))
        self.assertEqual(r.status, 403)
        self.assertEqual(r.headers["x-accepted-github-permissions"], "issues=read")
        self.assertEqual(r.message, "Resource not accessible by personal access token")
        self.assertEqual(g.parse(fixture.answer({"status": 204})).data, None)
        self.assertIsNone(g.parse("gh: something\n"))

    def test_needed_permission_prefers_issues(self):
        r = g.Response(403, {"x-accepted-github-permissions": "pull_requests=write; issues=write"}, {})
        self.assertEqual(g.needed_permission(r), ("issues", "write"))
        r = g.Response(403, {"x-accepted-github-permissions": "contents=read"}, {})
        self.assertEqual(g.needed_permission(r), ("contents", "read"))
        self.assertIsNone(g.needed_permission(g.Response(403, {}, {})))


class RefusalTests(unittest.TestCase):
    def test_fine_grained_without_issues_read(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": fixture.FINE_GRAINED_403})
        with self.assertRaises(Refused) as e:
            hub.issue(7)
        msg = str(e.exception)
        self.assertTrue(msg.startswith("Your GitHub token for acme/web can't read the issues of acme/web: "
                                       'a fine-grained token needs the "Issues" repository permission set to '
                                       '"Read-only" for acme/web.'), msg)
        self.assertIn("Fine-grained tokens → the token → Edit → Repository permissions", msg)

    def test_fine_grained_without_issues_write(self):
        hub, _ = gh({"POST repos/acme/web/issues/7/comments": {
            "status": 403, "headers": {"X-Accepted-GitHub-Permissions": "issues=write; pull_requests=write"},
            "body": {"message": "Resource not accessible by personal access token"}}}, source="shared")
        with mock.patch.object(g, "SHARED_DIR", "/nowhere/"):
            with self.assertRaises(Refused) as e:
                hub.comment(7, "hi")
        msg = str(e.exception)
        self.assertIn("The shared GitHub token your copies of acme/web use can't comment on the issues", msg)
        self.assertIn('"Issues" repository permission set to "Read and write"', msg)
        self.assertIn("ask the admin who added it", msg)

    def test_no_header_still_names_issues(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 403, "body": {
            "message": "Resource not accessible by personal access token"}}})
        with self.assertRaises(Refused) as e:
            hub.issue(7)
        self.assertIn('needs the "Issues" repository permission', str(e.exception))

    def test_classic_token_scope(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 403, "headers": {
            "X-OAuth-Scopes": "read:org", "X-Accepted-OAuth-Scopes": "repo"}, "body": {"message": "Forbidden"}}})
        with self.assertRaises(Refused) as e:
            hub.issue(7)
        self.assertIn('a classic token needs the "repo" scope', str(e.exception))

    def test_expired(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 401, "body": {"message": "Bad credentials"}}})
        with self.assertRaisesRegex(Refused, "expired or was revoked"):
            hub.issue(7)

    def test_issues_turned_off(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 410, "body": {"message": "Issues are disabled for this repo"}}})
        with self.assertRaisesRegex(Refused, "Issues are turned off for acme/web"):
            hub.issue(7)

    def test_no_such_issue_or_repo(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 404, "body": {"message": "Not Found"}},
                     "GET repos/acme/web": {"status": 200, "body": {"full_name": "acme/web"}}})
        with self.assertRaisesRegex(Refused, r"^acme/web has no issue #7\.$"):
            hub.issue(7)
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 404, "body": {"message": "Not Found"}},
                     "GET repos/acme/web": {"status": 404, "body": {"message": "Not Found"}}})
        with self.assertRaisesRegex(Refused, "can't see acme/web: the token doesn't cover it"):
            hub.issue(7)

    def test_pull_request(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"body": fixture.issue(pull_request={"url": "x"})}})
        with self.assertRaisesRegex(Refused, "is a pull request, not an issue"):
            hub.issue(7)

    def test_rate_limit(self):
        hub, _ = gh({"GET repos/acme/web/issues/7": {"status": 403, "headers": {"X-RateLimit-Remaining": "0"},
                                                     "body": {"message": "API rate limit exceeded"}}})
        with self.assertRaisesRegex(Refused, "rate limit"):
            hub.issue(7)

    def test_gh_not_signed_in(self):
        hub, _ = gh({}, source="gh")
        with self.assertRaisesRegex(Refused, "no GitHub token for acme/web here, and gh isn't signed in"):
            hub.issue(7)

    def test_gh_missing(self):
        def run(*a, **k):
            raise FileNotFoundError("gh")
        hub = GitHub("acme/web", Token("gh", {}), run=run)
        with self.assertRaisesRegex(Refused, "gh .* isn't installed"):
            hub.issue(7)


class CallTests(unittest.TestCase):
    def test_comment_text_goes_on_stdin(self):
        hub, fake = gh({"POST repos/acme/web/issues/7/comments": {"status": 201, "body": {"html_url": "u"}}})
        hub.comment(7, "secret-looking 'text'\nline 2")
        call = fake.calls[0]
        self.assertEqual(call["args"][-2:], ["--input", "-"])
        self.assertNotIn("line 2", " ".join(call["args"]))
        self.assertIn('"body": "secret-looking \'text\'\\nline 2"', call["stdin"])

    def test_token_reaches_gh_in_its_environment_only(self):
        hub, fake = gh({"GET repos/acme/web/issues/7": {"body": fixture.issue()}})
        hub.issue(7)
        self.assertEqual(fake.calls[0]["token"], "t")
        self.assertNotIn("t", fake.calls[0]["args"])

    def test_comments_last_pages(self):
        routes = {f"GET repos/acme/web/issues/7/comments?per_page=20&page={p}":
                  {"body": [{"id": i} for i in range((p - 1) * 20, min(p * 20, 45))]} for p in (1, 2, 3)}
        hub, fake = gh(routes)
        got = hub.comments(7, 45, 20)
        self.assertEqual([c["id"] for c in got], list(range(25, 45)))
        self.assertEqual([c["path"] for c in fake.calls], ["repos/acme/web/issues/7/comments?per_page=20&page=2",
                                                          "repos/acme/web/issues/7/comments?per_page=20&page=3"])
        hub, fake = gh(routes)
        self.assertEqual(len(hub.comments(7, 5, 20)), 20)        # page 1 only
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(hub.comments(7, 0, 20), [])

    def test_open_issues_leaves_out_pull_requests(self):
        hub, fake = gh({"GET repos/acme/web/issues": {"body": [fixture.issue(1), fixture.issue(2, pull_request={})]}})
        self.assertEqual([i["number"] for i in hub.open_issues("al ice", "good first")], [1])
        self.assertEqual(fake.calls[0]["path"],
                         "repos/acme/web/issues?state=open&per_page=100&assignee=al%20ice&labels=good%20first")


class LoginAndAssignTests(unittest.TestCase):
    def test_own_token_login(self):
        hub, _ = gh({"GET user": {"body": {"login": "pat"}}})
        self.assertEqual(hub.own_login(), ("pat", ""))

    def test_shared_token_uses_gh_login(self):
        hub, fake = gh({"GET user": {"body": {"login": "pat"}}}, source="shared")
        self.assertEqual(hub.own_login(), ("pat", ""))
        self.assertEqual([c["token"] for c in fake.calls], [None])       # never the shared token's account

    def test_shared_token_without_gh_login(self):
        hub, _ = gh({}, source="shared")
        login, why = hub.own_login()
        self.assertEqual(login, "")
        self.assertIn("shared token", why)

    def test_assign(self):
        hub, fake = gh({"GET repos/acme/web/assignees/pat": {"status": 204},
                        "POST repos/acme/web/issues/7/assignees": {"status": 201, "body": fixture.issue(assignees=["pat"])}})
        self.assertEqual(hub.assign(7, "pat"), "Assigned #7 to pat.")
        self.assertEqual(fake.calls[1]["stdin"], '{"assignees": ["pat"]}')

    def test_not_assignable(self):
        hub, fake = gh({"GET repos/acme/web/assignees/pat": {"status": 404, "body": {"message": "Not Found"}}})
        self.assertEqual(hub.assign(7, "pat"), "Not assigned: pat can't be assigned issues in acme/web.")
        self.assertEqual(len(fake.calls), 1)

    def test_assign_without_write_permission(self):
        hub, _ = gh({"GET repos/acme/web/assignees/pat": {"status": 204},
                     "POST repos/acme/web/issues/7/assignees": {"status": 403, "headers": {
                         "X-Accepted-GitHub-Permissions": "issues=write"}, "body": {
                         "message": "Resource not accessible by personal access token"}}})
        out = hub.assign(7, "pat")
        self.assertTrue(out.startswith("Not assigned: Your GitHub token for acme/web can't assign"), out)
        self.assertIn('"Read and write"', out)

    def test_github_ignored_the_assignee(self):
        hub, _ = gh({"GET repos/acme/web/assignees/pat": {"status": 204},
                     "POST repos/acme/web/issues/7/assignees": {"status": 201, "body": fixture.issue()}})
        self.assertEqual(hub.assign(7, "pat"), "Not assigned: GitHub didn't add pat to #7's assignees.")


if __name__ == "__main__":
    unittest.main()
