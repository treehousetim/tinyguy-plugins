"""plugin.toml against Tiny Guy's own check (plugin API v1), and the plugin's imports."""
import os
import re
import unittest

import fixture

from tinyguy import plugins  # noqa: E402  (core's checks; the plugin's code never imports this)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.m = plugins.parse_manifest((fixture.PLUGIN / "plugin.toml").read_text(), "design-system")

    def test_parses(self):
        m = self.m
        self.assertEqual((m.id, m.version, m.requires_tinyguy, m.plugin_api), ("design-system", "1.0.0", "0.18.38", 1))
        self.assertEqual([(p.location, p.label, p.page) for p in m.panels],
                         [("card", "Design", "panel/index.html"), ("agent-terminal", "Design", "panel/index.html")])
        self.assertTrue(m.handle)
        self.assertEqual(m.commands, ())
        self.assertEqual(m.agent_files, ())
        self.assertEqual((m.files_serve, m.google_fonts), (True, True))

    def test_every_file_is_there(self):
        for rel, exe in self.m.files_needed():
            p = fixture.PLUGIN / rel
            self.assertTrue(p.is_file(), rel)
            if exe:
                self.assertTrue(os.stat(p).st_mode & 0o100, f"{rel} isn't executable")

    def test_only_the_plugin_api_is_imported(self):
        """The plugin's own code uses Tiny Guy's plugin API v1 (tinyguy.pluginapi) and nothing else of it."""
        for f in (fixture.PLUGIN / "lib").rglob("*.py"):
            for line in f.read_text().splitlines():
                if re.match(r"\s*(from|import)\s+tinyguy\b", line):
                    self.assertRegex(line, r"^\s*from tinyguy import pluginapi( as \w+)?$", f"{f.name}: {line}")


if __name__ == "__main__":
    unittest.main()
