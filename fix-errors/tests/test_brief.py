"""tg-errors-brief (lib/tgfixerrors/brief.py) and reading `dev errors` (errors.py): the brief,
library frames left out, picking one, the copy from the folder it runs in."""
import io
import os
import subprocess
import unittest

import fixture

from tinyguy import pluginapi as api  # noqa: E402
from tgfixerrors import brief, errors  # noqa: E402


def run(*argv, cwd=None):
    out = io.StringIO()
    code = brief.run(list(argv), out, cwd=cwd or str(fixture.HOME / "projects" / "web"))
    return code, out.getvalue()


class FramesTests(unittest.TestCase):
    def test_php_library_frames_are_left_out(self):
        lines, library, hidden = brief.frames(fixture.PHP["groups"][1]["detail"], 4)
        self.assertEqual(lines, ["#1 /var/www/html/app/Payments.php(3): GuzzleHttp\\Client->post()",
                                 "#4 /var/www/html/app/Checkout.php(41): App\\Payments->charge()",
                                 "#5 /var/www/html/app/Http/Controllers/CheckoutController.php(18): App\\Checkout->run()",
                                 "#6 /var/www/html/app/Http/Kernel.php(9): handle()"])
        self.assertEqual((library, hidden), (3, 3))            # vendor x2, [internal function]; #7, #8, thrown in

    def test_all_kept_with_runs_of_library_frames_folded(self):
        lines, _, hidden = brief.frames(fixture.PHP["groups"][1]["detail"], None)
        self.assertEqual(lines[0], "… 1 library frame")
        self.assertEqual(lines[2], "… 2 library frames")
        self.assertEqual(lines[-1], "thrown in /var/www/html/app/Payments.php on line 3")
        self.assertEqual(hidden, 0)

    def test_python_frames_keep_their_source_line(self):
        lines, library, _ = brief.frames(fixture.PY["groups"][0]["detail"], 1)
        self.assertEqual(lines, ['File "/app/api/views.py", line 31, in order', "  item = lookup(payload)"])
        self.assertEqual(library, 1)

    def test_node_and_java_frames(self):
        detail = ["Error: boom", "    at Object.handler (/srv/app/src/routes/orders.js:14:11)",
                  "    at Layer.handle (/srv/app/node_modules/express/lib/router/layer.js:95:5)",
                  "    at process.processTicksAndRejections (node:internal/process/task_queues:95:5)",
                  "\tat java.base/java.lang.Thread.run(Thread.java:833)", "\tat com.acme.Orders.place(Orders.java:40)"]
        lines, library, _ = brief.frames(detail, 10)
        self.assertEqual(lines, ["Error: boom", "at Object.handler (/srv/app/src/routes/orders.js:14:11)",
                                 "at com.acme.Orders.place(Orders.java:40)"])
        self.assertEqual(library, 3)


class PickTests(unittest.TestCase):
    def groups(self):
        return errors.read("web")["groups"]

    def setUp(self):
        fixture.errors("web", fixture.PHP)

    def test_default_is_the_most_frequent_fatal_then_error(self):
        g = self.groups()
        self.assertEqual(errors.pick(g, ""), (1, "the most frequent fatal error"))
        no_fatal = [x for x in g if x["level"] != "fatal"]
        self.assertEqual(errors.pick(no_fatal, "")[0], 1)                     # the error, though the warning is newer
        self.assertIn("warning", errors.pick([g[0]], "")[1])

    def test_by_number_and_text(self):
        g = self.groups()
        self.assertEqual(errors.pick(g, "3")[0], 2)
        self.assertEqual(errors.pick(g, "payment GATEWAY")[0], 1)
        self.assertEqual(errors.pick(g, "service php"), (0, "the newest one matching 'service php'; 1 more match it"))
        for bad in ("0", "4", "nothing like it"):
            with self.subTest(bad), self.assertRaises(api.Refused):
                errors.pick(g, bad)

    def test_same_error_ignores_numbers(self):
        a = {"source": "s", "message": "timeout for order 1042 at 0xdeadbeef"}
        self.assertTrue(errors.same_error(a, {"source": "s", "message": "timeout for order 7 at 0x1"}))
        self.assertFalse(errors.same_error(a, {"source": "t", "message": "timeout for order 7 at 0x1"}))


class BriefTests(unittest.TestCase):
    def setUp(self):
        fixture.errors("web", fixture.PHP)
        fixture.errors("api", fixture.PY)
        fixture.errors("docs", None)

    def test_brief(self):
        text = brief.brief(errors.read("web"), now=fixture.NOW)
        self.assertTrue(text.startswith("web: 14 errors in 3 groups, newest first, from the last 2 MB of "
                                        "storage/logs/laravel.log, service php.\n"), text)
        self.assertIn("\n2. fatal, 9 times, last 2025-12-09 17:02:40 UTC (4 min ago), service php\n"
                      "   Fatal error: Uncaught RuntimeException: Payment gateway timeout for order 1042 in "
                      "/var/www/html/app/Payments.php:3\n"
                      "     #1 /var/www/html/app/Payments.php(3): GuzzleHttp\\Client->post()\n", text)
        self.assertIn("     (3 more lines, 3 library frames left out)\n", text)
        self.assertIn("3. error, 3 times, no time in the log, storage/logs/laravel.log", text)
        self.assertIn("1. warning, 2 times, last 2025-12-09 17:05:40 UTC (60 s ago)", text)
        self.assertNotIn("vendor", text)
        self.assertTrue(text.endswith("One in full: `tg-errors-brief --pick web <n>`.\n"))

    def test_top_and_frames(self):
        text = brief.brief(errors.read("web"), top=1, keep=0, now=fixture.NOW)
        self.assertIn("Showing 1 of 3: `tg-errors-brief web --top 3` lists them all.", text)
        self.assertNotIn("#1 ", text)

    def test_the_command(self):
        code, text = run()
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith("web: 14 errors"))
        self.assertEqual(fixture.args("web"), "errors web --json")
        code, text = run("api", "--since-start")
        self.assertTrue(text.startswith("api: 1 error in 1 group"), text)
        self.assertIn("note: service worker: the site hasn't been started yet", text)
        self.assertEqual(fixture.args("api"), "errors api --json --since-start")

    def test_a_group_folder_gives_each_copy(self):
        _, text = run(cwd=str(fixture.HOME / "projects" / "shop"))
        self.assertIn("api: 1 error", text)
        self.assertIn("docs: its .tinyguy.toml has no [errors] table", text)

    def test_pick(self):
        _, text = run("--pick")
        self.assertIn("Picked the most frequent fatal error:\n\n2. fatal, 9 times", text)
        self.assertIn("     … 2 library frames\n", text)
        self.assertIn("thrown in /var/www/html/app/Payments.php on line 3", text)
        _, text = run("--pick", "web", "3")
        self.assertIn("Picked number 3:\n\n3. error", text)
        _, text = run("--pick", "Undefined", "array", "key")
        self.assertIn("Picked the newest one matching 'Undefined array key':", text)

    def test_pick_in_a_group_folder(self):
        shop = str(fixture.HOME / "projects" / "shop")
        _, text = run("--pick", cwd=shop)
        self.assertIn("api: 1 error", text)
        self.assertIn("Picked the most frequent error (no fatal ones)", text)
        with self.assertRaisesRegex(api.Refused, "name the copy with the number"):
            run("--pick", "1", cwd=shop)
        _, text = run("--pick", "api", "1", cwd=shop)
        self.assertIn("KeyError: 'sku'", text)

    def test_nothing_to_pick(self):
        fixture.errors("web", {**fixture.PHP, "groups": [], "count": 0})
        _, text = run("--pick")
        self.assertIn("No errors.", text)
        self.assertTrue(text.endswith("Nothing to fix.\n"))
        _, text = run("--pick", "docs")
        self.assertIn("no [errors] table", text)
        self.assertNotIn("Nothing to fix", text)

    def test_refusals(self):
        fixture.errors("web", fixture.PHP)
        for argv, cwd, words in ((["nope"], None, "no copy called nope"), ([], "/", "isn't inside ~/projects"),
                                 (["--pick", "9"], None, "there is no error 9")):
            with self.subTest(argv), self.assertRaisesRegex(api.Refused, words):
                run(*argv, cwd=cwd)

    def test_dev_failing_and_printing_something_else(self):
        (fixture.ERRORS / "web.json").write_text("[1, 2]")
        with self.assertRaisesRegex(api.Refused, "something other than its error list"):
            errors.read("web")
        with self.assertRaisesRegex(api.Refused, "dev errors gone: no copy called 'gone'"):
            errors.read("gone")
        with self.assertRaisesRegex(api.Refused, "isn't a copy's name"):
            errors.read("../x")

    def test_the_program(self):
        """bin/tg-errors-brief, as a person runs it: python3 -I, exit 1 and a line on stderr when it refuses."""
        fixture.errors("web", fixture.PHP)
        exe = str(fixture.PLUGIN / "bin" / "tg-errors-brief")
        p = subprocess.run([exe, "web", "--top", "2"], capture_output=True, text=True, env=os.environ, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Showing 2 of 3", p.stdout)
        p = subprocess.run([exe, "nope"], capture_output=True, text=True, env=os.environ, timeout=60)
        self.assertEqual((p.returncode, p.stdout), (1, ""))
        self.assertIn("tg-errors-brief: there is no copy called nope", p.stderr)
