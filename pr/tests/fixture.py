"""The tests' Tiny Guy and GitHub: imported by every test module before the plugin's code.

pluginapi reads Tiny Guy's machine files from paths it takes from the environment when it is
imported: this points them at a temporary folder (removed when the tests end), with the pr
plugin 1.0.0 installed and on. Tiny Guy's checkout: $TINYGUY_CORE, else ../tinyguy beside this
repository; without one, every test module is skipped.

GitHub is a fake `gh` (fake_gh.py, first on PATH) that keeps its pull requests in a JSON file,
and a bare repository that git reaches for https://github.com/acme/web.git (insteadOf, in
a git config of the tests' own).
"""
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = Path(os.environ.get("TINYGUY_CORE") or REPO.parent / "tinyguy").resolve()
if not (CORE / "lib" / "tinyguy" / "pluginapi.py").is_file():
    raise unittest.SkipTest(f"no Tiny Guy checkout with plugin API 1 at {CORE} (set TINYGUY_CORE)")

TMP = Path(tempfile.mkdtemp(prefix="tinyguy-pr-tests-"))
atexit.register(shutil.rmtree, TMP, True)
CONFIG = TMP / "config.toml"
STATE = TMP / "plugins.json"
PLUGINS = TMP / "plugins"
for sub in ("projects.d", "groups.d"):
    (TMP / sub).mkdir()
(PLUGINS / "pr").mkdir(parents=True)
(PLUGINS / "pr" / "1.0.0").symlink_to(PLUGIN)
(PLUGINS / "pr" / "current").symlink_to("1.0.0")

FAKE_BIN = TMP / "bin"
FAKE_BIN.mkdir()
GH_STATE = TMP / "gh.json"
GH_LOG = TMP / "gh.log"
gh = FAKE_BIN / "gh"
gh.write_text(f"#!/bin/sh\nexec {sys.executable} -I {Path(__file__).with_name('fake_gh.py')} \"$@\"\n")
gh.chmod(0o755)
py = FAKE_BIN / "python3"            # python3 as on a Tiny Guy machine (3.11 or later): this interpreter
py.write_text(f'#!/bin/sh\nexec {sys.executable} "$@"\n')
py.chmod(0o755)
GITCONFIG = TMP / "gitconfig"

ENV = {"TINYGUY_CORE": str(CORE), "TINYGUY_CONFIG": str(CONFIG), "TINYGUY_PLUGINS_STATE": str(STATE),
       "TINYGUY_PLUGINS_DIR": str(PLUGINS), "TINYGUY_PROJECTS_D": str(TMP / "projects.d"),
       "TINYGUY_GROUPS_D": str(TMP / "groups.d"), "TINYGUY_MACHINE_CONFIG": str(TMP / "none.toml"),
       "FAKE_GH_STATE": str(GH_STATE), "FAKE_GH_LOG": str(GH_LOG), "GIT_CONFIG_GLOBAL": str(GITCONFIG),
       "GIT_CONFIG_NOSYSTEM": "1", "PATH": f"{FAKE_BIN}{os.pathsep}{os.environ.get('PATH', '')}"}
os.environ.update(ENV)
os.environ.pop("GH_TOKEN", None)
os.environ.pop("GITHUB_TOKEN", None)
sys.path[:0] = [str(PLUGIN / "lib"), str(CORE / "lib")]


def machine(draft_default: bool = False) -> None:
    """The config (pr on) and plugins.json (its setting)."""
    CONFIG.write_text('domain = "example.com"\n\n[plugins]\non = ["pr"]\n')
    STATE.write_text(json.dumps({"installed": {"pr": {"version": "1.0.0", "commit": "0" * 40,
                                                      "source": "file:///tests", "path": "pr"}},
                                 "settings": {"pr": {"draft_default": draft_default}}}))


machine()


def git(cwd, *args, check=True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    if check and r.returncode:
        raise AssertionError(f"git {' '.join(args)}: {r.stderr}")
    return r.stdout.strip()


class World:
    """A fresh home with ~/projects/web cloned from a fresh 'GitHub' repository acme/web
    (main, one commit), and a fake gh with no pull requests."""

    def __init__(self, name: str = "web"):
        self.root = Path(tempfile.mkdtemp(dir=TMP))
        self.home = self.root / "home"
        self.origin = self.root / "web.git"
        GITCONFIG.write_text(f'[user]\n\tname = Pat\n\temail = pat@example.com\n[init]\n\tdefaultBranch = main\n'
                             f'[url "file://{self.origin}"]\n\tinsteadOf = https://github.com/acme/web.git\n')
        git(self.root, "init", "--quiet", "--bare", "-b", "main", str(self.origin))
        seed = self.root / "seed"
        git(self.root, "init", "--quiet", "-b", "main", str(seed))
        (seed / "README.md").write_text("web\n")
        git(seed, "add", ".")
        git(seed, "commit", "--quiet", "-m", "first")
        git(seed, "push", "--quiet", str(self.origin), "main")
        (self.home / "projects").mkdir(parents=True)
        self.copy = self.home / "projects" / name
        git(self.root, "clone", "--quiet", "https://github.com/acme/web.git", str(self.copy))
        GH_STATE.write_text(json.dumps({"prs": [], "default": "main"}))
        GH_LOG.write_text("")

    def commit(self, path: str = "a.txt", text: str = "a\n", msg: str = "Add a", where: Path | None = None):
        where = where or self.copy
        (where / path).write_text(text)
        git(where, "add", path)
        git(where, "commit", "--quiet", "-m", msg)

    def checks_file(self, checks: dict):
        lines = []
        for name, required in checks.items():
            lines += [f"[checks.{name}]", 'run = "true"', f"required = {'true' if required else 'false'}", ""]
        (self.copy / ".tinyguy.toml").write_text("\n".join(lines))

    def results(self, results: dict, name: str = "web"):
        sd = self.home / ".config" / "tinyguy" / "serve" / name
        sd.mkdir(parents=True, exist_ok=True)
        (sd / "checks.json").write_text(json.dumps({"run": {}, "results": results}))
        return sd

    def prs(self) -> list:
        return json.loads(GH_STATE.read_text())["prs"]

    def set_prs(self, prs: list):
        d = json.loads(GH_STATE.read_text())
        d["prs"] = prs
        GH_STATE.write_text(json.dumps(d))

    def gh_calls(self) -> list:
        return [json.loads(x) for x in GH_LOG.read_text().splitlines() if x.strip()]
