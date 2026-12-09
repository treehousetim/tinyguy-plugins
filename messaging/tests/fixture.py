"""The tests' Tiny Guy: imported by every test module before the plugin's code.

The plugin's code reads Tiny Guy's machine files through tinyguy.pluginapi: the config
(/etc/tinyguy/config.toml), plugins.json and the installed plugins' folder. This points
each of them at a temporary folder (removed when the tests end): a config with two projects
and a group, Antigravity CLI turned on and the messaging plugin on; plugins.json with messaging
1.0.0 installed; and /opt/tinyguy/plugins/messaging/1.0.0 as a link to this plugin.

Tiny Guy's checkout: $TINYGUY_CORE, else ../tinyguy beside this repository. Without one,
every test module is skipped.
"""
import atexit
import json
import os
import pwd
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

TMP = Path(tempfile.mkdtemp(prefix="tinyguy-messaging-tests-"))
atexit.register(shutil.rmtree, TMP, True)
CONFIG = TMP / "config.toml"
STATE = TMP / "plugins.json"
PLUGINS = TMP / "plugins"
for sub in ("projects.d", "groups.d", "lists"):
    (TMP / sub).mkdir()
(PLUGINS / "messaging").mkdir(parents=True)
(PLUGINS / "messaging" / "1.0.0").symlink_to(PLUGIN)
(PLUGINS / "messaging" / "current").symlink_to("1.0.0")

ENV = {"TINYGUY_CORE": str(CORE), "TINYGUY_CONFIG": str(CONFIG), "TINYGUY_PLUGINS_STATE": str(STATE),
       "TINYGUY_PLUGINS_DIR": str(PLUGINS), "TINYGUY_PROJECTS_D": str(TMP / "projects.d"),
       "TINYGUY_GROUPS_D": str(TMP / "groups.d"), "TINYGUY_MACHINE_CONFIG": str(TMP / "none.toml"),
       "TINYGUY_LISTS_DIR": str(TMP / "lists")}
os.environ.update(ENV)
sys.path[:0] = [str(PLUGIN / "lib"), str(CORE / "lib")]

BASE = ('domain = "example.com"\n\n[[project]]\nname = "web"\nrepo = "acme/web"\n\n'
        '[[project]]\nname = "api"\nrepo = "acme/api"\n\n[[project]]\nname = "docs"\nrepo = "acme/docs"\n\n'
        '[[workspace]]\nname = "shop"\nprojects = ["api", "docs"]\n')
AGENTS = "\n[agents]\nagy = true\n"
ON = AGENTS + '\n[plugins]\non = ["messaging"]\n'


# The person's own list (Tiny Guy 0.18.x keeps one per account: the agent terminals are its
# copies and groups): the same three copies and the group as the config's.
LIST = {"version": 1,
        "copies": [{"name": n, "repo": f"acme/{n}", "branch": "", "label": n, "origin": "catalog", "added": 0}
                   for n in ("web", "api", "docs")],
        "groups": [{"name": "shop", "label": "shop", "copies": ["api", "docs"], "catalog": "shop", "formerly": []}]}
(TMP / "lists" / f"{pwd.getpwuid(os.getuid()).pw_name}.json").write_text(json.dumps(LIST))


def machine(on: bool = True, paused: bool = False, agents: str = AGENTS) -> None:
    """Write the config (messaging on or off) and plugins.json (the machine's pause setting)."""
    CONFIG.write_text(BASE + agents + ('\n[plugins]\non = ["messaging"]\n' if on else ""))
    STATE.write_text(json.dumps({"installed": {"messaging": {"version": "1.0.0", "commit": "0" * 40,
                                                             "source": "file:///tests", "path": "messaging"}},
                                 "settings": {"messaging": {"paused": paused}}}))


machine()
