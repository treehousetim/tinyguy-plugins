"""The tests' Tiny Guy: imported by every test module before the plugin's code.

The plugin's code reads Tiny Guy's machine files through tinyguy.pluginapi. This points each
of them at a temporary folder (removed when the tests end): a config with the screenshots
plugin on, plugins.json with screenshots 1.0.0 installed, and
/opt/tinyguy/plugins/screenshots/1.0.0 as a link to this plugin. HOME is a temporary folder
too, so screenshots are saved there.

Tiny Guy's checkout: $TINYGUY_CORE, else ../tinyguy beside this repository. Without one,
every test module is skipped.
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = Path(os.environ.get("TINYGUY_CORE") or REPO.parent / "tinyguy").resolve()
if not (CORE / "lib" / "tinyguy" / "pluginapi.py").is_file():
    raise unittest.SkipTest(f"no Tiny Guy checkout with plugin API 1 at {CORE} (set TINYGUY_CORE)")

TMP = Path(tempfile.mkdtemp(prefix="tinyguy-screenshots-tests-"))
atexit.register(shutil.rmtree, TMP, True)
CONFIG = TMP / "config.toml"
STATE = TMP / "plugins.json"
PLUGINS = TMP / "plugins"
HOME = TMP / "home"
for sub in ("projects.d", "groups.d"):
    (TMP / sub).mkdir()
HOME.mkdir()
(PLUGINS / "screenshots").mkdir(parents=True)
(PLUGINS / "screenshots" / "1.0.0").symlink_to(PLUGIN)
(PLUGINS / "screenshots" / "current").symlink_to("1.0.0")

ENV = {"TINYGUY_CORE": str(CORE), "TINYGUY_CONFIG": str(CONFIG), "TINYGUY_PLUGINS_STATE": str(STATE),
       "TINYGUY_PLUGINS_DIR": str(PLUGINS), "TINYGUY_PROJECTS_D": str(TMP / "projects.d"),
       "TINYGUY_GROUPS_D": str(TMP / "groups.d"), "TINYGUY_MACHINE_CONFIG": str(TMP / "none.toml")}
os.environ.update(ENV)
os.environ.pop("XDG_STATE_HOME", None)
sys.path[:0] = [str(PLUGIN / "lib"), str(CORE / "lib")]

CONFIG.write_text('domain = "example.com"\n\n[[project]]\nname = "web"\nrepo = "acme/web"\n\n'
                  '[agents]\nagy = true\n\n[plugins]\non = ["screenshots"]\n')
STATE.write_text(json.dumps({"installed": {"screenshots": {"version": "1.0.0", "commit": "0" * 40,
                                                           "source": "file:///tests", "path": "screenshots"}},
                             "settings": {}}))


def copy(name: str, home: Path = HOME) -> Path:
    """A copy's folder, ~/projects/<name>, with a .git folder."""
    d = home / "projects" / name
    (d / ".git").mkdir(parents=True, exist_ok=True)
    return d
