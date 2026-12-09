"""The copy's checks: [checks] in .tinyguy.toml, and their last results in checks.json."""
import fcntl
import os
import unittest

import fixture

from tinyguy import pluginapi as api
from tgpr import checks


class ChecksTests(unittest.TestCase):
    def setUp(self):
        self.w = fixture.World()

    def state(self):
        return checks.state(self.w.home, "web", self.w.copy)

    def test_declared(self):
        self.assertEqual(checks.declared(self.w.copy), [])
        (self.w.copy / ".tinyguy.toml").write_text(
            '[checks.test]\nrun = "./t"\nrequired = true\n\n[checks.lint]\nrun = "l"\n\n[checks.x-ci]\nrun = "x"\n')
        self.assertEqual(checks.declared(self.w.copy), [{"name": "test", "required": True}, {"name": "lint", "required": False}])
        (self.w.copy / ".tinyguy.toml").write_text("[checks\n")
        with self.assertRaisesRegex(api.Refused, r"\.tinyguy\.toml can't be read"):
            checks.declared(self.w.copy)

    def test_results_and_refusal(self):
        self.w.checks_file({"test": True, "lint": False, "e2e": True})
        self.assertEqual([c["status"] for c in self.state()["checks"]], ["never run"] * 3)
        self.assertIn("test (never run), e2e (never run)", checks.refusal(self.state(), "web"))
        self.w.results({"test": {"status": "passed", "duration": 3.5, "exit": 0, "finished": 10},
                        "lint": {"status": "failed", "exit": 1},
                        "e2e": {"status": "running"}})
        s = self.state()
        self.assertEqual([c["status"] for c in s["checks"]], ["passed", "failed", "stopped"])
        self.assertEqual(checks.blocking(s), ["e2e (stopped)"])            # lint isn't required
        self.w.results({"test": {"status": "passed"}, "e2e": {"status": "passed"}})
        self.assertEqual(checks.refusal(self.state(), "web"), "")

    def test_a_run_in_progress(self):
        self.w.checks_file({"test": True})
        sd = self.w.results({"test": {"status": "running"}})
        fd = os.open(sd / "checks.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            s = self.state()
            self.assertTrue(s["running"])
            self.assertEqual(s["checks"][0]["status"], "running")
            self.assertIn("Checks are running for web", checks.refusal(s, "web"))
        finally:
            os.close(fd)
        self.assertFalse(self.state()["running"])


if __name__ == "__main__":
    unittest.main()
