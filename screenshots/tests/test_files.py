"""files.py: screenshot names, --out, and removing old screenshots."""
import os
import time
import unittest

import fixture

from tgshots import files


class FilesTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(files.slug("/"), "home")
        self.assertEqual(files.slug("/Admin/Users?tab=2#x"), "admin-users-tab-2")
        self.assertEqual(len(files.slug("/" + "a" * 100)), 40)
        when = time.mktime((2026, 12, 9, 14, 5, 6, 0, 0, -1))
        self.assertEqual(files.name("/login", 390, True, when), "20261209-140506-login-390-full.png")
        self.assertEqual(files.name("/", 1280, False, when), "20261209-140506-home-1280.png")

    def test_out(self):
        self.assertEqual([p.name for p in files.out_paths("/x/shot.png", [1280])], ["shot.png"])
        self.assertEqual([p.name for p in files.out_paths("/x/shot", [1280, 390])], ["shot-1280.png", "shot-390.png"])

    def test_write_never_follows_a_link(self):
        d = fixture.TMP / "write"
        d.mkdir()
        files.write(d / "a.png", b"png")
        self.assertEqual(((d / "a.png").read_bytes(), (d / "a.png").stat().st_mode & 0o777), (b"png", 0o600))
        (d / "link.png").symlink_to(d / "target")
        with self.assertRaises(OSError):
            files.write(d / "link.png", b"png")
        self.assertFalse((d / "target").exists())

    def test_clean(self):
        root = fixture.TMP / "clean"
        web, old = root / "web", root / "old"
        web.mkdir(parents=True)
        old.mkdir()
        now = time.time()
        for i in range(files.KEEP_PER_COPY + 5):
            f = web / f"{i:03}.png"
            f.write_bytes(b"x")
            os.utime(f, (now - i, now - i))
        (web / "notes.txt").write_text("kept")
        stale = old / "a.png"
        stale.write_bytes(b"x")
        os.utime(stale, (now - files.KEEP_HOURS * 3600 - 1,) * 2)
        self.assertEqual(files.clean(root, now), 6)
        kept = sorted(p.name for p in web.glob("*.png"))
        self.assertEqual(len(kept), files.KEEP_PER_COPY)
        self.assertEqual(kept[0], "000.png")        # the newest are kept
        self.assertTrue((web / "notes.txt").exists())
        self.assertFalse(old.exists())              # an emptied copy folder goes too


if __name__ == "__main__":
    unittest.main()
