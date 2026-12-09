"""plugin.toml against Tiny Guy's own check (plugin API v1), and the agent files it writes."""
import os
import re
import sys
import unittest

import fixture

if not fixture.HAS_CORE:
    raise unittest.SkipTest(f"no Tiny Guy checkout with plugin API 1 at {fixture.CORE} (set TINYGUY_CORE)")
sys.path.insert(0, str(fixture.CORE / "lib"))

from tinyguy import pluginapply, plugins  # noqa: E402  (core's checks; the plugin's code never imports Tiny Guy)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.m = plugins.parse_manifest((fixture.PLUGIN / "plugin.toml").read_text(), "issues")

    def test_parses(self):
        m = self.m
        self.assertEqual((m.id, m.version, m.requires_tinyguy, m.plugin_api), ("issues", "1.0.0", "0.18.0", 1))
        self.assertEqual(m.commands, ("tg-issue",))
        self.assertEqual([(f.kind, f.name) for f in m.agent_files], [("skill", "tinyguy-issues"), ("command", "issue")])
        self.assertEqual(m.panels, ())
        self.assertFalse(m.handle)
        self.assertEqual(m.settings, ())

    def test_every_file_is_there(self):
        for rel, exe in self.m.files_needed():
            p = fixture.PLUGIN / rel
            self.assertTrue(p.is_file(), rel)
            if exe:
                self.assertTrue(os.stat(p).st_mode & 0o100, f"{rel} isn't executable")

    def test_agent_files_render(self):
        pluginapply.check_templates(self.m, fixture.PLUGIN)
        files = pluginapply.render_files(self.m, fixture.PLUGIN, ["claude", "codex", "grok", "agy"], "pat", {})
        cmd = files[".claude/commands/issue.md"]
        self.assertIn("$ARGUMENTS", cmd)
        self.assertNotIn("allowed-tools", cmd)              # start and comment act on GitHub: Claude Code asks
        self.assertIn(".codex/prompts/issue.md", files)
        self.assertIn(".gemini/antigravity-cli/skills/issue/SKILL.md", files)
        skill = files[".claude/skills/tinyguy-issues/SKILL.md"]
        for words in ("tg-issue start <n>", "Refs #<n>", "Fixes #<n>", "/pr", "only when the person asks",
                      "tg-issue comment <n> - <<'EOF'", "as the person (pat)"):
            self.assertIn(words, skill)
        for text in files.values():
            self.assertIn("tinyguy:issues", text)

    def test_the_plugin_uses_nothing_from_tiny_guy(self):
        for f in (fixture.PLUGIN / "lib").rglob("*.py"):
            for line in f.read_text().splitlines():
                self.assertNotRegex(line, r"^\s*(from|import)\s+tinyguy\b", f.name)

    def test_catalog_entry(self):
        text = (fixture.REPO / "catalog.toml").read_text()
        self.assertTrue(re.search(r'\[\[plugin\]\]\nid = "issues"\nname = "GitHub issues"\n', text))


if __name__ == "__main__":
    unittest.main()
