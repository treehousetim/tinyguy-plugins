"""plugin.toml against Tiny Guy's own check (plugin API v1), and the agent files it writes."""
import os
import re
import unittest

import fixture

from tinyguy import pluginapply, plugins  # noqa: E402  (core's checks; the plugin's code never imports these)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.m = plugins.parse_manifest((fixture.PLUGIN / "plugin.toml").read_text(), "screenshots")

    def test_parses(self):
        m = self.m
        self.assertEqual((m.id, m.version, m.requires_tinyguy, m.plugin_api), ("screenshots", "1.0.0", "0.18.0", 1))
        self.assertEqual(m.commands, ("tg-shot",))
        self.assertEqual([(f.kind, f.name) for f in m.agent_files], [("skill", "tinyguy-screenshots"), ("command", "shot")])
        self.assertEqual((m.panels, m.handle, m.settings), ((), False, ()))

    def test_every_file_is_there(self):
        for rel, exe in self.m.files_needed():
            p = fixture.PLUGIN / rel
            self.assertTrue(p.is_file(), rel)
            if exe:
                self.assertTrue(os.stat(p).st_mode & 0o100, f"{rel} isn't executable")

    def test_agent_files_render(self):
        pluginapply.check_templates(self.m, fixture.PLUGIN)
        files = pluginapply.render_files(self.m, fixture.PLUGIN, ["claude", "codex", "grok", "agy"], "pat@example.com", {})
        self.assertIn("allowed-tools: Bash(tg-shot:*)", files[".claude/commands/shot.md"])
        self.assertIn("$ARGUMENTS", files[".claude/commands/shot.md"])
        self.assertIn(".codex/prompts/shot.md", files)
        self.assertIn(".gemini/antigravity-cli/skills/shot/SKILL.md", files)
        self.assertIn(".agents/skills/tinyguy-screenshots/SKILL.md", files)
        for text in files.values():
            self.assertIn("tinyguy:screenshots", text)
        skill = files[".claude/skills/tinyguy-screenshots/SKILL.md"]
        for words in ("tg-shot /settings/profile", "--console", "--full", "--width", "open every image",
                      "Before you tell the person a UI change is done", "never copy"):
            self.assertIn(words, skill)

    def test_only_the_plugin_api_is_imported(self):
        """The plugin's own code uses Tiny Guy's plugin API v1 (tinyguy.pluginapi) and nothing else of it."""
        for f in (fixture.PLUGIN / "lib").rglob("*.py"):
            for line in f.read_text().splitlines():
                if re.match(r"\s*(from|import)\s+tinyguy\b", line):
                    self.assertRegex(line, r"^\s*from tinyguy import pluginapi( as \w+)?$", f"{f.name}: {line}")


if __name__ == "__main__":
    unittest.main()
