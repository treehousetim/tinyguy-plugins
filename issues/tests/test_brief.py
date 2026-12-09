"""The brief and the branch name."""
import unittest

import fixture

from tgissues import brief as br


class BranchNameTests(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(br.branch_name(12, "Fix the login page"), "issue-12-fix-the-login-page")

    def test_punctuation_and_case(self):
        self.assertEqual(br.branch_name(3, "  `--allow-forking=false` NOT read!! (v2.0) "),
                         "issue-3-allow-forking-false-not-read-v2-0")

    def test_accents_dropped(self):
        self.assertEqual(br.branch_name(5, "Café crème: résumé"), "issue-5-cafe-creme-resume")

    def test_no_words(self):
        self.assertEqual(br.branch_name(9, ""), "issue-9")
        self.assertEqual(br.branch_name(9, "🚀 ✨"), "issue-9")

    def test_at_most_50_cut_at_a_word(self):
        name = br.branch_name(10000, "`--allow-forking=false` not interpreted correctly if forking disabled")
        self.assertEqual(name, "issue-10000-allow-forking-false-not-interpreted")
        self.assertLessEqual(len(name), 50)
        for title in ("a" * 80, "word " * 30, "x-" * 40, "ab cdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz"):
            name = br.branch_name(123, title)
            self.assertLessEqual(len(name), 50, name)
            self.assertRegex(name, r"^issue-123(-[a-z0-9]+)*$")

    def test_exactly_at_a_word_end(self):
        title = "abcd " * 20                       # issue-1- is 8; words of 4 and a hyphen
        name = br.branch_name(1, title)
        self.assertEqual(len(name), 47)
        self.assertFalse(name.endswith("-"))


class BriefTests(unittest.TestCase):
    def test_header_and_body(self):
        text = br.brief("acme/web", fixture.issue(assignees=["alice"], milestone={"title": "v2"}), [])
        self.assertTrue(text.startswith("GitHub issue acme/web#7: Fix the login page\n"))
        for line in ("State: open. Opened by bob on 2026-12-01.", "Labels: bug", "Assignees: alice",
                     "Milestone: v2", "Address: https://github.com/acme/web/issues/7",
                     "Suggested branch: issue-7-fix-the-login-page", "## Description\n\nIt breaks.",
                     "## Comments: none"):
            self.assertIn(line, text)

    def test_closed_not_planned(self):
        text = br.brief("acme/web", fixture.issue(state="closed", state_reason="not_planned",
                                                  closed_at="2026-12-05T00:00:00Z", labels=[], body=None), [])
        self.assertIn("State: closed (not planned). Opened by bob on 2026-12-01, closed on 2026-12-05.", text)
        self.assertIn("Labels: none", text)
        self.assertIn("(no description)", text)

    def test_long_body_is_cut_with_the_address(self):
        text = br.brief("acme/web", fixture.issue(body="x" * (br.BODY_MAX + 10)), [])
        self.assertIn("[... 10 more characters: https://github.com/acme/web/issues/7]", text)

    def test_comments_numbered_and_earlier_ones_counted(self):
        comments = [{"user": {"login": f"u{i}"}, "created_at": f"2026-12-0{i}T00:00:00Z", "body": f"c{i}\r\nmore"}
                    for i in range(1, 4)]
        text = br.brief("acme/web", fixture.issue(comments=25), comments)
        self.assertIn("## Comments (25)", text)
        self.assertIn("(The 22 earliest comments are not shown: https://github.com/acme/web/issues/7)", text)
        self.assertIn("### Comment 23 of 25: u1, 2026-12-01\n\nc1\nmore", text)
        self.assertIn("### Comment 25 of 25: u3, 2026-12-03", text)
        self.assertLess(text.index("u1,"), text.index("u3,"))

    def test_comments_budget(self):
        comments = [{"user": {"login": "u"}, "created_at": "2026-12-01", "body": "y" * 5000} for _ in range(20)]
        text = br.brief("acme/web", fixture.issue(comments=20), comments)
        shown = text.count("### Comment ")
        self.assertLess(shown, 20)
        self.assertIn(f"(The {20 - shown} earliest comments are not shown", text)
        self.assertIn("### Comment 20 of 20", text)
        self.assertLessEqual(shown * br.COMMENT_MAX, br.COMMENTS_BUDGET + br.COMMENT_MAX)

    def test_one_line(self):
        self.assertEqual(br.one_line(fixture.issue(assignees=["al", "bo"])), "#7  Fix the login page  [bug]  (al, bo)")
        self.assertEqual(br.one_line(fixture.issue(labels=[])), "#7  Fix the login page")


if __name__ == "__main__":
    unittest.main()
