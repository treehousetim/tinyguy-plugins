"""gh's side: the token, finding the branch's pull request, CI and reviews."""
import os
import unittest

import fixture

from tinyguy import pluginapi as api
from tgpr import github


def pr(n, state="OPEN", head="feat", cross=False, owner="acme", **kw):
    return {"number": n, "title": f"PR {n}", "url": f"https://github.com/acme/web/pull/{n}", "state": state,
            "isDraft": False, "headRefName": head, "baseRefName": "main", "isCrossRepository": cross,
            "headRepositoryOwner": {"login": owner}, "body": "", **kw}


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.w = fixture.World()
        self.gh = github.GitHub("acme/web", github.env_for(self.w.home, "acme/web"), self.w.copy)

    def test_token(self):
        self.assertNotIn("GH_TOKEN", github.env_for(self.w.home, "acme/web", {}))
        f = github.token_file(self.w.home, "acme/web")
        f.parent.mkdir(parents=True)
        f.write_text("ghp_secret\n")
        env = github.env_for(self.w.home, "acme/web", {**os.environ, "GITHUB_TOKEN": "other"})
        self.assertEqual(env["GH_TOKEN"], "ghp_secret")
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["GH_PROMPT_DISABLED"], "1")
        gh = github.GitHub("acme/web", env, self.w.copy)
        gh.find("feat")
        call = self.w.gh_calls()[-1]
        self.assertEqual(call["token"], "ghp_secret")
        self.assertNotIn("ghp_secret", " ".join(call["args"]))

    def test_find(self):
        self.assertIsNone(self.gh.find("feat"))
        self.w.set_prs([pr(1, "MERGED"), pr(2, "CLOSED"), pr(3, cross=True), pr(4, owner="someone")])
        self.assertEqual(self.gh.find("feat")["number"], 2)        # the newest of this repository's own
        self.w.set_prs([pr(1, "MERGED"), pr(5), pr(6, "CLOSED")])
        self.assertEqual(self.gh.find("feat")["number"], 5)        # the open one first

    def test_refusals(self):
        self.w.set_prs([])
        import json
        d = json.loads(fixture.GH_STATE.read_text())
        d["fail"] = "To get started with GitHub CLI, please run:  gh auth login"
        fixture.GH_STATE.write_text(json.dumps(d))
        with self.assertRaisesRegex(api.Refused, "didn't accept a login for acme/web"):
            self.gh.find("feat")

    def test_rollup(self):
        items = [{"__typename": "CheckRun", "name": "build", "workflowName": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"},
                 {"__typename": "CheckRun", "name": "lint", "workflowName": "ci", "status": "COMPLETED",
                  "conclusion": "FAILURE", "detailsUrl": "https://x/1"},
                 {"__typename": "CheckRun", "name": "e2e", "status": "IN_PROGRESS", "conclusion": ""},
                 {"__typename": "StatusContext", "context": "deploy", "state": "SUCCESS"},
                 {"__typename": "CheckRun", "name": "skip", "status": "COMPLETED", "conclusion": "SKIPPED"}]
        r = github.rollup(items)
        self.assertEqual(r["state"], "failing")
        self.assertEqual(r["failing"], [{"name": "ci / lint", "url": "https://x/1"}])
        self.assertEqual([x["name"] for x in r["pending"]], ["e2e"])
        self.assertEqual((r["passing"], r["total"]), (3, 5))
        self.assertEqual(github.rollup([items[2], items[0]])["state"], "pending")
        self.assertEqual(github.rollup([items[0]])["state"], "passing")
        self.assertEqual(github.rollup(None)["state"], "none")
        self.assertEqual(github.rollup([{"context": "x", "state": "ERROR"}])["state"], "failing")

    def test_summary(self):
        s = github.summary(pr(7, isDraft=True, reviewDecision="CHANGES_REQUESTED",
                              latestReviews=[{"author": {"login": "alice"}, "state": "CHANGES_REQUESTED"}]))
        self.assertEqual((s["state"], s["draft"], s["review"]), ("open", True, "changes_requested"))
        self.assertEqual(s["reviews"], [{"author": "alice", "state": "changes_requested"}])
        self.assertEqual(github.summary(pr(8, "MERGED"))["state"], "merged")


if __name__ == "__main__":
    unittest.main()
