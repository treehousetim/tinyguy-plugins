"""The message log (lib/tgmessaging/log.py)."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

import fixture  # noqa: F401

from tgmessaging import log  # noqa: E402


class LogTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.folder = Path(self.d.name)

    def test_append_and_read(self):
        log.append(self.folder, "claude-web", log.record("tell", "claude", "gemini", "hi", now=1.0))
        log.append(self.folder, "claude-web", log.record("ask", "claude", "gemini", "q", ask="abc123", deadline=601.0, now=2.0))
        recs = log.read(self.folder, "claude-web")
        self.assertEqual([(r["kind"], r["t"], r.get("deadline")) for r in recs], [("tell", 1.0, None), ("ask", 2.0, 601.0)])
        self.assertRegex(recs[0]["id"], r"^[0-9a-f]{8}$")
        f = log.log_path(self.folder, "claude-web")
        self.assertEqual(f.name, "log-claude-web.jsonl")
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertEqual(log.read(self.folder, "claude-other"), [])

    def test_a_fifo_or_a_link_in_its_place_is_refused(self):
        """The log is opened O_NONBLOCK|O_NOFOLLOW and must be a regular file: a FIFO there
        doesn't block, and neither it nor a link is read or written."""
        f = log.log_path(self.folder, "claude-web")
        os.mkfifo(f)
        rec = log.record("tell", "claude", "gemini", "hi", now=1.0)
        with self.assertRaises(OSError):
            log.append(self.folder, "claude-web", rec)
        with self.assertRaises(OSError):
            log.read(self.folder, "claude-web")
        log.safe_append(lambda: self.folder, "claude-web", rec)      # a message isn't stopped by it
        f.unlink()
        target = self.folder / "elsewhere"
        target.write_text("")
        f.symlink_to(target)
        with self.assertRaises(OSError):
            log.append(self.folder, "claude-web", rec)
        self.assertEqual(target.read_text(), "")

    def test_session_names_in_file_names(self):
        self.assertEqual(log.log_path(self.folder, "claude-a/b:c").name, "log-claude-a_b_c.jsonl")

    def test_trimmed_to_the_last_500(self):
        for i in range(510):
            log.append(self.folder, "s", log.record("tell", "claude", "gemini", f"m{i}", now=float(i)))
        recs = log.read(self.folder, "s")
        self.assertEqual(len(recs), log.KEEP)
        self.assertEqual((recs[0]["text"], recs[-1]["text"]), ("m10", "m509"))

    def test_text_cut_at_16_kb(self):
        rec = log.record("reply", "gemini", "claude", "é" * 10000, ask="x")
        self.assertTrue(rec["cut"])
        self.assertLessEqual(len(rec["text"].encode()), log.MAX_TEXT)
        self.assertEqual(rec["text"], "é" * 8192)
        self.assertNotIn("cut", log.record("tell", "a", "b", "short"))

    def test_refused_records(self):
        rec = log.record("refused", "claude", "gemini", why="rate")
        self.assertEqual((rec["why"], rec["ask"]), ("rate", ""))
        self.assertNotIn("text", rec)
        with self.assertRaises(ValueError):
            log.record("refused", "claude", "gemini", why="because")
        with self.assertRaises(ValueError):
            log.record("shout", "claude", "gemini")

    def test_bad_lines_are_skipped(self):
        f = log.log_path(self.folder, "s")
        f.write_text('not json\n{"kind": "tell"}\n' + json.dumps(log.record("tell", "a", "b", "ok")) + "\n")
        self.assertEqual([r["text"] for r in log.read(self.folder, "s")], ["ok"])

    def test_a_link_is_not_followed(self):
        target = self.folder / "elsewhere"
        target.write_text("")
        log.log_path(self.folder, "s").symlink_to(target)
        with self.assertRaises(OSError):
            log.append(self.folder, "s", log.record("tell", "a", "b", "x"))
        self.assertEqual(target.read_text(), "")
        log.safe_append(lambda: self.folder, "s", log.record("tell", "a", "b", "x"))     # ignored

    def test_the_folder_is_private(self):
        from tinyguy import pluginapi as api
        with tempfile.TemporaryDirectory() as home:
            d = api.state_dir("messaging", {"HOME": home})
            self.assertEqual(d, Path(home) / ".local" / "state" / "tinyguy" / "plugins" / "messaging")
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
