"""The copy's Tiny Guy checks: which exist and which are required ([checks] in its
.tinyguy.toml), and their last results, which Tiny Guy keeps in
~/.config/tinyguy/serve/<copy>/checks.json ({"run": {...}, "results": {name: {status,
duration, exit, finished, note, ...}}}) while a run holds checks.lock.

Results: passed, failed, timed out, not run (Tiny Guy couldn't start it), running, waiting,
and here also "stopped" (its run ended without finishing it) and "never run".
"""
from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from tinyguy import pluginapi as api

RECIPE_FILE = ".tinyguy.toml"
CHECKS_FILE = "checks.json"
CHECKS_LOCK = "checks.lock"
MAX_FILE = 2_000_000


def state_dir(home: Path, copy_name: str) -> Path:
    return home / ".config" / "tinyguy" / "serve" / copy_name


def declared(copy_path: Path) -> list[dict]:
    """[checks] in the copy's .tinyguy.toml, in the file's order: [{name, required}]. Names
    starting with x- are another host's and are left out, as Tiny Guy does."""
    f = copy_path / RECIPE_FILE
    if not f.is_file():
        return []
    try:
        doc = tomllib.loads(f.read_text(errors="replace"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise api.Refused(f"{RECIPE_FILE} can't be read ({e}), so its checks are unknown") from None
    raw = doc.get("checks")
    if not isinstance(raw, dict):
        return []
    return [{"name": name, "required": c.get("required") is True}
            for name, c in raw.items() if isinstance(c, dict) and not name.startswith("x-")]


def running(sd: Path) -> bool:
    """Is a run holding the copy's checks lock (the dashboard's Run checks, or dev check)?"""
    try:
        fd = os.open(sd / CHECKS_LOCK, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    finally:
        os.close(fd)


def results(sd: Path) -> dict:
    try:
        with open(sd / CHECKS_FILE, "rb") as fh:
            d = json.loads(fh.read(MAX_FILE) or b"{}")
    except (OSError, ValueError):
        return {}
    r = d.get("results") if isinstance(d, dict) else None
    return r if isinstance(r, dict) else {}


def state(home: Path, copy_name: str, copy_path: Path) -> dict:
    """{"checks": [{name, required, status, duration, exit, finished, note}], "running": bool}."""
    sd = state_dir(home, copy_name)
    res, busy = results(sd), running(sd)
    out = []
    for c in declared(copy_path):
        r = res.get(c["name"])
        r = r if isinstance(r, dict) else {}
        status = r.get("status") if isinstance(r.get("status"), str) else "never run"
        if status in ("running", "waiting") and not busy:
            status = "stopped"
        num = lambda k: r.get(k) if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool) else None  # noqa: E731
        out.append({**c, "status": status, "duration": num("duration"), "exit": num("exit"),
                    "finished": num("finished"), "note": str(r.get("note") or "")[:300]})
    return {"checks": out, "running": busy}


def blocking(st: dict) -> list[str]:
    """The required checks that haven't passed, as "name (status)"."""
    return [f"{c['name']} ({c['status']})" for c in st["checks"] if c["required"] and c["status"] != "passed"]


def refusal(st: dict, copy_name: str) -> str:
    """Why the checks stop a pull request ("" when they don't)."""
    if st["running"]:
        return f"Checks are running for {copy_name}. Wait for them to finish, then run tg-pr again."
    bad = blocking(st)
    if not bad:
        return ""
    return (f"Required checks that haven't passed: {', '.join(bad)}. Run them with dev check {copy_name} "
            f"(or tg-pr --run-checks) and fix what fails.")


def log_path(home: Path, copy_name: str, check: str) -> Path:
    return state_dir(home, copy_name) / "checks" / f"{check[:100]}.log"


def run_all(copy_name: str, env: dict | None = None) -> int:
    """Tiny Guy's own run of the copy's checks (dev check <copy>), as the person, its lines
    on this program's stdout. Its exit status (0: all passed)."""
    core = os.environ.get("TINYGUY_CORE") or "/opt/tinyguy/core"
    e = dict(os.environ if env is None else env)
    e["PYTHONPATH"] = os.path.join(core, "lib")
    sys.stdout.flush()
    try:
        return subprocess.run(["python3", "-m", "tinyguy.serve", "check", copy_name, "--quiet"], env=e,
                              stdin=subprocess.DEVNULL, check=False).returncode
    except OSError as err:
        raise api.Refused(f"the checks couldn't be started: {err}") from None
