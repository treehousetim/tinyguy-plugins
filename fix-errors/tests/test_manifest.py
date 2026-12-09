"""plugin.toml against Tiny Guy's own check (plugin API v1), and the agent files it writes."""
import os
import re
import unittest

import fixture

from tinyguy import pluginapply, plugins  # noqa: E402  (core's checks; the plugin's code never imports these)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.m = plugins.parse_manifest((fixture.PLUGIN / "plugin.toml").read_text(), "fix-errors")

    def test_parses(self):
        m = self.m
        self.assertEqual((m.id, m.version, m.requires_tinyguy, m.plugin_api), ("fix-errors", "1.0.0", "0.18.25", 1))
        self.assertEqual(m.commands, ("tg-errors-brief",))
        self.assertEqual([(f.kind, f.name) for f in m.agent_files], [("skill", "tinyguy-fix-errors"), ("command", "fix-errors")])
        self.assertEqual([(p.location, p.page, p.badge_action) for p in m.panels], [("card", "panel/index.html", "")])
        self.assertTrue(m.handle)
        self.assertEqual(m.settings, ())

    def test_every_file_is_there(self):
        for rel, exe in self.m.files_needed():
            p = fixture.PLUGIN / rel
            self.assertTrue(p.is_file(), rel)
            if exe:
                self.assertTrue(os.stat(p).st_mode & 0o100, f"{rel} isn't executable")

    def test_agent_files_render(self):
        pluginapply.check_templates(self.m, fixture.PLUGIN)
        files = pluginapply.render_files(self.m, fixture.PLUGIN, ["claude", "codex", "grok", "agy"], "pat@example.com", {})
        cmd = files[".claude/commands/fix-errors.md"]
        self.assertIn("allowed-tools: Bash(tg-errors-brief:*)", cmd)
        self.assertIn("Arguments: $ARGUMENTS", cmd)
        self.assertIn(".codex/prompts/fix-errors.md", files)
        self.assertIn(".grok/skills/fix-errors/SKILL.md", files)
        agy = files[".gemini/antigravity-cli/skills/fix-errors/SKILL.md"]
        self.assertIn("Arguments: " + pluginapply.ARGS_TEXT, agy)
        for path in (".claude/skills/tinyguy-fix-errors/SKILL.md", ".agents/skills/tinyguy-fix-errors/SKILL.md",
                     ".gemini/config/skills/tinyguy-fix-errors/SKILL.md"):
            self.assertIn(path, files)
        for text in files.values():
            self.assertIn("tinyguy:fix-errors", text)
            for words in ("tg-errors-brief --pick", "dev check <copy>", "production", "commit"):
                self.assertIn(words, text)

    def test_only_the_plugin_api_is_imported(self):
        """The plugin's own code uses Tiny Guy's plugin API v1 (tinyguy.pluginapi) and nothing else of it."""
        for f in (fixture.PLUGIN / "lib").rglob("*.py"):
            for line in f.read_text().splitlines():
                if re.match(r"\s*(from|import)\s+tinyguy\b", line):
                    self.assertRegex(line, r"^\s*from tinyguy import pluginapi( as \w+)?$", f"{f.name}: {line}")
