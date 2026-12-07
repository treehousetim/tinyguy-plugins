"""Check this repository the way Tiny Guy will read it: catalog.toml, and each plugin's
folder against its plugin.toml (validated by Tiny Guy's own lib/tinyguy/plugins.py, from the
checkout named by $TINYGUY_CORE).

For each plugin listed in the catalog:
  - its folder exists and holds plugin.toml, README.md and CHANGELOG.md;
  - plugin.toml is valid plugin API (the id matches the catalog's);
  - every file the manifest names exists, as a plain file, executable where it must be;
  - nothing in the folder is a link (Tiny Guy refuses a plugin with one);
  - CHANGELOG.md has a heading for the manifest's version;
  - every tag <path>/vX.Y.Z in this repository names the version its plugin.toml says.
A plugin folder the catalog doesn't list is an error too.

    python3 tools/check.py            check; exit 1 with a line per problem
    python3 tools/check.py --paths    print each plugin's folder (for running its tests)
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
CORE = Path(os.environ.get("TINYGUY_CORE") or HERE.parent / "tinyguy")
sys.path.insert(0, str(CORE / "lib"))
try:
    from tinyguy import plugins as pl  # noqa: E402
except ImportError:
    sys.exit(f"Tiny Guy's lib/ isn't at {CORE}: set TINYGUY_CORE to a Tiny Guy checkout (0.18.0 or later)")


def git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True, check=False)
    return r.stdout if r.returncode == 0 else ""


def check_plugin(entry, problems: list[str]) -> None:
    d = HERE / entry.path
    say = lambda text: problems.append(f"{entry.path}: {text}")      # noqa: E731
    if not d.is_dir():
        say("the catalog lists it, but there is no such folder")
        return
    for f in ("plugin.toml", "README.md", "CHANGELOG.md"):
        if not (d / f).is_file():
            say(f"no {f}")
    try:
        m = pl.parse_manifest((d / "plugin.toml").read_text(), entry.id)
    except (OSError, pl.PluginError) as e:
        say(str(e))
        return
    for rel, exe in m.files_needed():
        p = d / rel
        if not p.is_file() or p.is_symlink():
            say(f"plugin.toml names {rel}, which isn't a plain file here")
        elif exe and not os.access(p, os.X_OK):
            say(f"{rel} must be executable (chmod 755, and git add again)")
    for p in d.rglob("*"):
        if p.is_symlink():
            say(f"{p.relative_to(d)} is a link; Tiny Guy refuses a plugin with one")
    try:
        if not re.search(rf"^#+\s*{re.escape(m.version)}\b", (d / "CHANGELOG.md").read_text(), re.M):
            say(f"CHANGELOG.md has no heading for {m.version}")
    except OSError:
        pass
    for tag in git("tag", "--list", f"{entry.path}/v*").split():
        v = pl.version_of_tag(entry.path, tag)
        if not v:
            say(f"the tag {tag} isn't <path>/vX.Y.Z")
            continue
        text = git("show", f"{tag}:{entry.path}/plugin.toml")
        try:
            if pl.parse_manifest(text, entry.id).version != v:
                say(f"the tag {tag} holds a plugin.toml with another version")
        except pl.PluginError as e:
            say(f"the tag {tag}: {e}")


def main(argv: list[str]) -> int:
    try:
        catalog = pl.parse_catalog((HERE / "catalog.toml").read_text())
    except (OSError, pl.PluginError) as e:
        print(f"catalog.toml: {e}")
        return 1
    if argv == ["--paths"]:
        print("\n".join(e.path for e in catalog))
        return 0
    problems: list[str] = []
    for entry in catalog:
        check_plugin(entry, problems)
    listed = {e.path for e in catalog}
    for d in sorted(HERE.iterdir()):
        if (d / "plugin.toml").is_file() and d.name not in listed:
            problems.append(f"{d.name}: has a plugin.toml, but catalog.toml doesn't list it")
    for p in problems:
        print(p)
    if not problems:
        print(f"ok: {len(catalog)} plugin(s), checked against Tiny Guy's plugin API {pl.API} ({CORE})")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
