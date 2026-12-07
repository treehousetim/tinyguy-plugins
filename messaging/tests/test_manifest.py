"""plugin.toml against Tiny Guy's own check (plugin API v1), and the agent files it writes."""
import os
import unittest

import fixture

from tinyguy import pluginapply, plugins  # noqa: E402  (core's checks; the plugin's code never imports these)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.m = plugins.parse_manifest((fixture.PLUGIN / "plugin.toml").read_text(), "messaging")

    def test_parses(self):
        m = self.m
        self.assertEqual((m.id, m.version, m.requires_tinyguy, m.plugin_api), ("messaging", "1.0.0", "0.18.0", 1))
        self.assertEqual(m.commands, ("tg-tell", "tg-ask", "tg-reply", "tg-read"))
        self.assertEqual([(f.kind, f.name) for f in m.agent_files], [("skill", "tinyguy-messaging"), ("command", "tell"), ("command", "ask")])
        self.assertEqual([(p.location, p.page, p.badge_action) for p in m.panels], [("agent-terminal", "panel/index.html", "badge")])
        self.assertTrue(m.handle)
        self.assertEqual([(s.key, s.type, s.default) for s in m.settings], [("paused", "bool", False)])

    def test_every_file_is_there(self):
        for rel, exe in self.m.files_needed():
            p = fixture.PLUGIN / rel
            self.assertTrue(p.is_file(), rel)
            if exe:
                self.assertTrue(os.stat(p).st_mode & 0o100, f"{rel} isn't executable")

    def test_agent_files_render(self):
        pluginapply.check_templates(self.m, fixture.PLUGIN)
        files = pluginapply.render_files(self.m, fixture.PLUGIN, ["claude", "codex", "grok", "agy"],
                                         "pat@example.com", {"paused": False})
        self.assertIn("allowed-tools: Bash(tg-ask:*)", files[".claude/commands/ask.md"])
        self.assertIn("$ARGUMENTS", files[".claude/commands/tell.md"])
        # Antigravity CLI: /ask and /tell are skills in the CLI's own folder; the skill in ~/.gemini/config
        ask = files[".gemini/antigravity-cli/skills/ask/SKILL.md"]
        self.assertTrue(ask.startswith("---\nname: ask\n"), ask)
        self.assertIn("Arguments: " + pluginapply.ARGS_TEXT, ask)
        self.assertIn(".gemini/antigravity-cli/skills/tell/SKILL.md", files)
        self.assertIn(".gemini/config/skills/tinyguy-messaging/SKILL.md", files)
        self.assertFalse(any(p.startswith(".gemini/commands/") for p in files))
        for text in files.values():
            self.assertIn("tinyguy:messaging", text)
            self.assertIn("claude, codex, grok, agy", text)
        skill = files[".claude/skills/tinyguy-messaging/SKILL.md"]
        for words in ("[from <agent>", "tg-ask", "tg-tell", "tg-reply <id> '<answer>'", "tg-reply <id> - <<'EOF'",
                      "Messages panel"):
            self.assertIn(words, skill)


    def test_only_the_plugin_api_is_imported(self):
        """The plugin's own code uses Tiny Guy's plugin API v1 (tinyguy.pluginapi) and nothing else of it."""
        import re
        for f in (fixture.PLUGIN / "lib").rglob("*.py"):
            for line in f.read_text().splitlines():
                if re.match(r"\s*(from|import)\s+tinyguy\b", line):
                    self.assertRegex(line, r"^\s*from tinyguy import pluginapi( as \w+)?$", f"{f.name}: {line}")


if __name__ == "__main__":
    unittest.main()
