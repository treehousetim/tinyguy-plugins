"""The description: the Checks section, and rewriting only it."""
import unittest

import fixture  # noqa: F401  (paths)

from tgpr import body


def st(*checks, running=False):
    return {"checks": [{"name": n, "required": r, "status": s, "duration": d, "exit": e, "finished": f, "note": ""}
                       for n, r, s, d, e, f in checks], "running": running}


class BodyTests(unittest.TestCase):
    def test_section(self):
        sec = body.section(st(("test", True, "passed", 12.34, 0, 200), ("lint", False, "failed", 75, 2, 200),
                              ("e2e", False, "never run", None, None, None)), "a" * 40, 100)
        self.assertTrue(sec.startswith(body.START + "\n### Checks\n"))
        self.assertTrue(sec.endswith(body.END))
        self.assertIn("- test (required): passed in 12.3 s\n", sec)
        self.assertIn("- lint: failed in 1 min 15 s (exit 2)\n", sec)
        self.assertIn("- e2e: never run\n", sec)
        self.assertIn("at commit aaaaaaaaaaaa.", sec)
        old = body.section(st(("test", True, "passed", 3, 0, 50)), "b" * 40, 100)
        self.assertIn("passed in 3.0 s, before the branch's last commit", old)
        self.assertIn("This repository has no Tiny Guy checks", body.section(st()))

    def test_replace_only_the_section(self):
        first = body.compose("Adds the export.\n\nTested by hand.", body.section(st(("test", True, "failed", 1, 1, 1))))
        edited = first.replace("Tested by hand.", "Tested by hand, twice.") + "\n\nA note added on GitHub."
        new = body.replace(edited, body.section(st(("test", True, "passed", 2, 0, 9))))
        self.assertIn("Tested by hand, twice.", new)
        self.assertIn("A note added on GitHub.", new)
        self.assertIn("- test (required): passed in 2.0 s", new)
        self.assertNotIn("failed", new)
        self.assertEqual(new.count(body.START), 1)
        # a description written by hand: the section goes at the end
        self.assertEqual(body.replace("By hand.\r\n", "SEC"), "By hand.\n\nSEC")
        self.assertEqual(body.replace("", "SEC"), "SEC")
        self.assertEqual(body.compose("  ", "SEC"), "SEC")


if __name__ == "__main__":
    unittest.main()
