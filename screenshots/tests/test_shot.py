"""tg-shot: its arguments, its refusals, and screenshots taken in Docker.

The tests in ShotInDockerTests run headless Chrome in this machine's Docker (they pull the
browser image, about 230 MB, the first time) and are skipped when Docker isn't answering, or
when TG_SHOT_DOCKER=0.
"""
import contextlib
import io
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

import fixture

from stub_site import Site
from tgshots import browser, shot


def run(argv, env=None, cwd=None):
    """shot.main with HOME at the tests' home: (exit status, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    env = {"HOME": str(fixture.HOME), **(env or {})}
    old = os.getcwd()
    os.chdir(cwd or fixture.HOME)
    try:
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = shot.main(argv)
    finally:
        os.chdir(old)
    return code, out.getvalue(), err.getvalue()


def png_size(path):
    data = Path(path).read_bytes()[:24]
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


class ArgsTests(unittest.TestCase):
    def test_copy_and_path(self):
        a = shot.args_of(["/login"])
        self.assertEqual((a.copy, a.page, a.widths, a.full, a.console), ("", "/login", [1280, 390], False, False))
        a = shot.args_of(["web", "/x", "--width", "768", "--full", "--console", "--wait", "5"])
        self.assertEqual((a.copy, a.page, a.widths, a.full, a.console, a.wait), ("web", "/x", [768], True, True, 5))
        a = shot.args_of(["web"])
        self.assertEqual((a.copy, a.page), ("web", "/"))
        a = shot.args_of(["https://web-pat.example.com/a", "--width", "390", "--width", "390", "--width", "1440"])
        self.assertEqual((a.copy, a.page, a.widths), ("", "https://web-pat.example.com/a", [390, 1440]))

    def test_mistakes(self):
        for argv in (["web", "/a", "/b"], ["/", "--width", "100"], ["/", "--width", "x"], ["/", "--wait", "0"], [],
                     ["/", "--bogus"]):
            code, _, err = run(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("usage: tg-shot", err)


class RefusalTests(unittest.TestCase):
    def test_no_copy(self):
        code, out, err = run(["/"], cwd=Path("/"))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("which copy?", err)

    def test_site_not_running(self):
        fixture.copy("web")
        site = Site()
        port = site.port
        site.close()
        code, _, err = run(["/"], {"COPY_WEB_PORT": str(port), "COPY_WEB_URL": "https://web-pat.example.com"},
                           cwd=fixture.HOME / "projects" / "web")
        self.assertEqual(code, 1)
        self.assertIn(f"web's site isn't answering on 127.0.0.1:{port}: start it (dev up web", err)

    def test_no_docker(self):
        fixture.copy("web")
        site = Site()
        self.addCleanup(site.close)
        with mock.patch.object(shot.subprocess, "run", side_effect=FileNotFoundError("docker")):
            code, _, err = run(["web", "/"], {"COPY_WEB_PORT": str(site.port), "COPY_WEB_URL": "https://web-pat.example.com"})
        self.assertEqual(code, 1)
        self.assertIn("there's no docker command", err)

    def test_docker_run_arguments(self):
        args = browser.docker_run_args("tg-shot-1-abc")
        self.assertEqual(args[:4], ["docker", "run", "-i", "--rm"])
        for flag in ("--memory", "--pids-limit", "--cap-drop", "--label"):
            self.assertIn(flag, args)
        self.assertIn(browser.IMAGE, args)
        self.assertNotIn("-p", args)            # Chrome opens no port: the protocol is on stdin and stdout
        self.assertIn("--remote-debugging-pipe", args[-1])
        self.assertTrue(args[-1].endswith("3<&0 4>&1 1>&2"))
        self.assertRegex(browser.IMAGE, r"^chromedp/headless-shell:[0-9.]+@sha256:[0-9a-f]{64}$")


def docker_answers() -> bool:
    if os.environ.get("TG_SHOT_DOCKER") == "0":
        return False
    try:
        return subprocess.run(["docker", "version"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@unittest.skipUnless(docker_answers(), "Docker isn't answering (or TG_SHOT_DOCKER=0)")
class ShotInDockerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["docker", "pull", "-q", browser.IMAGE], capture_output=True, timeout=1800)

    def setUp(self):
        self.site = Site()
        self.addCleanup(self.site.close)
        self.web = fixture.copy("web")
        self.env = {"COPY_WEB_PORT": str(self.site.port), "COPY_WEB_URL": "https://web-pat.example.com"}

    def shoot(self, *argv):
        return run(list(argv), self.env, cwd=self.web)

    def test_two_widths_cookies_scripts_and_console(self):
        code, out, err = self.shoot("/login", "--console")
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        p1280, p390 = lines[:2]
        folder = fixture.HOME / ".local" / "state" / "tinyguy" / "plugins" / "screenshots" / "web"
        self.assertEqual(Path(p1280).parent, folder)
        self.assertTrue(p1280.endswith("-login-1280.png") and p390.endswith("-login-390.png"), lines)
        self.assertEqual(png_size(p1280), (1280, 800))
        self.assertEqual(png_size(p390), (390, 844))
        self.assertEqual(os.stat(p1280).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)
        # the redirect's cookie came back, the script ran and posted, the gzip stylesheet loaded
        home = [r for r in self.site.requests if r["path"] == "/"]
        self.assertTrue(home and all(r["headers"].get("Cookie") == "sid=abc" for r in home), home)
        self.assertEqual(home[0]["headers"]["Host"], "web-pat.example.com")
        self.assertIn(b"posted-from-js", [r["body"] for r in self.site.requests if r["path"] == "/echo"])
        self.assertIn("/style.css", self.site.paths())
        report = "\n".join(lines[2:])
        self.assertIn("console errors (1280px):\n  deliberate console error (https://web-pat.example.com/app.js:1)", report)
        self.assertIn("failed requests (390px):\n  404 GET https://web-pat.example.com/missing.css", report)

    def test_full_page_one_width_and_out(self):
        out_file = fixture.TMP / "tall.png"
        code, out, err = self.shoot("/tall", "--width", "800", "--full", "--out", str(out_file))
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), str(out_file))
        self.assertEqual(png_size(out_file), (800, 3000))
        code, out, err = self.shoot("/tall", "--width", "800")
        self.assertEqual(png_size(out.strip()), (800, 800))

    def test_an_error_page_and_an_event_stream(self):
        code, out, err = self.shoot("/broken", "--width", "1024")
        self.assertEqual(code, 0, err)
        self.assertIn("answered 500", err)
        t = time.monotonic()
        code, out, err = self.shoot("/sse", "--width", "1024", "--wait", "5")
        self.assertEqual(code, 0, err)
        self.assertLess(time.monotonic() - t, 20)

    def test_wait_is_the_most_it_waits(self):
        t = time.monotonic()
        code, out, err = self.shoot("/busy", "--width", "1024", "--wait", "3")
        self.assertEqual(code, 0, err)
        self.assertLess(time.monotonic() - t, 15)
        self.assertGreater(self.site.paths().count("/echo"), 5)

    def test_a_dev_server_that_refuses_the_sites_host(self):
        self.site.vite = True
        code, out, err = self.shoot("/", "--width", "390")
        self.assertEqual(code, 0, err)
        self.assertIn("/echo", self.site.paths())      # its script loaded and ran
        hosts = {r["headers"]["Host"] for r in self.site.requests if r["path"] == "/echo"}
        self.assertEqual(hosts, {f"127.0.0.1:{self.site.port}"})


if __name__ == "__main__":
    unittest.main()
