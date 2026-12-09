"""Shared by the tests: the plugin's lib/ on sys.path, a stand-in for gh, and a Tiny Guy
checkout for the manifest's test ($TINYGUY_CORE, else ../tinyguy beside this repository;
without one, only that test is skipped).

The stand-in for gh answers `gh api -i --method M ... <path>` from a routes file
($FAKE_GH_ROUTES: {"M path": {"status", "headers", "body"}}, the path without its query, or
with it for an exact match) and records each call ($FAKE_GH_LOG: one JSON line with the
arguments, GH_TOKEN and stdin). In-process tests use FakeGh as GitHub's `run`.
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = Path(os.environ.get("TINYGUY_CORE") or REPO.parent / "tinyguy").resolve()
HAS_CORE = (CORE / "lib" / "tinyguy" / "pluginapi.py").is_file()
sys.path.insert(0, str(PLUGIN / "lib"))

# git in the tests (and in the plugin's code under test): no person's or machine's config.
os.environ.update({"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                   "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull,
                   "GIT_CONFIG_NOSYSTEM": "1"})
TMP = Path(tempfile.mkdtemp(prefix="tinyguy-issues-tests-"))
atexit.register(shutil.rmtree, TMP, True)

REASONS = {200: "OK", 201: "Created", 204: "No Content", 401: "Unauthorized", 403: "Forbidden",
           404: "Not Found", 410: "Gone", 422: "Unprocessable Entity"}
FINE_GRAINED_403 = {"status": 403,
                    "headers": {"X-Accepted-GitHub-Permissions": "issues=read",
                                "X-GitHub-Media-Type": "github.v3; format=json"},
                    "body": {"message": "Resource not accessible by personal access token",
                             "documentation_url": "https://docs.github.com/rest/issues/issues#get-an-issue",
                             "status": "403"}}


def answer(route: dict) -> str:
    """What `gh api -i` prints for one answer."""
    status = route.get("status", 200)
    head = [f"HTTP/2.0 {status} {REASONS.get(status, 'Status')}", "Content-Type: application/json; charset=utf-8"]
    head += [f"{k}: {v}" for k, v in route.get("headers", {}).items()]
    body = route.get("body")
    return "\r\n".join(head) + "\r\n\r\n" + ("" if body is None else json.dumps(body))


def pick(routes: dict, method: str, path: str) -> dict | None:
    return routes.get(f"{method} {path}") or routes.get(f"{method} {path.split('?')[0]}")


class FakeGh:
    """GitHub's run= in-process: answers from <routes>, records calls in .calls."""

    def __init__(self, routes: dict):
        self.routes, self.calls = routes, []

    def __call__(self, args, input=None, env=None, **kw):
        method, path = args[args.index("--method") + 1], args[-1] if args[-1] != "-" else args[-3]
        self.calls.append({"method": method, "path": path, "args": list(args), "stdin": input,
                           "token": (env or {}).get("GH_TOKEN")})
        route = pick(self.routes, method, path)
        if route is None:
            return subprocess.CompletedProcess(args, 4, "", "To get started with GitHub CLI, please run:  gh auth login\n")
        out = answer(route)
        return subprocess.CompletedProcess(args, 0 if 200 <= route.get("status", 200) < 300 else 1, out, "")


GH_SCRIPT = r'''#!PYTHON
import json, os, sys
sys.path.insert(0, "FIXTURE_DIR")
import fixture
args = sys.argv[1:]
stdin = sys.stdin.read() if "--input" in args else None
method = args[args.index("--method") + 1]
path = [a for a in args if not a.startswith("-") and a not in (method, "api", "X-GitHub-Api-Version: 2022-11-28")][-1]
with open(os.environ["FAKE_GH_LOG"], "a") as f:
    f.write(json.dumps({"method": method, "path": path, "args": args, "stdin": stdin,
                        "token": os.environ.get("GH_TOKEN")}) + "\n")
routes = json.load(open(os.environ["FAKE_GH_ROUTES"]))
route = fixture.pick(routes, method, path)
if route is None:
    sys.stderr.write("To get started with GitHub CLI, please run:  gh auth login\n")
    sys.exit(4)
sys.stdout.write(fixture.answer(route))
sys.exit(0 if 200 <= route.get("status", 200) < 300 else 1)
'''


def fake_gh_dir() -> Path:
    """A folder holding the stand-in `gh`, for PATH."""
    d = TMP / "fakebin"
    if not (d / "gh").exists():
        d.mkdir(exist_ok=True)
        (d / "gh").write_text(GH_SCRIPT.replace("PYTHON", sys.executable)
                              .replace("FIXTURE_DIR", str(Path(__file__).resolve().parent)))
        (d / "gh").chmod(0o755)
    return d


def issue(n=7, title="Fix the login page", state="open", comments=0, assignees=(), body="It breaks.", **more):
    d = {"number": n, "title": title, "state": state, "state_reason": None, "comments": comments,
         "user": {"login": "bob"}, "created_at": "2026-12-01T10:00:00Z", "closed_at": None,
         "labels": [{"name": "bug"}], "assignees": [{"login": a} for a in assignees], "body": body,
         "html_url": f"https://github.com/acme/web/issues/{n}", "milestone": None}
    d.update(more)
    return d


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


def repo_pair(name: str) -> tuple[Path, Path]:
    """A bare repository (origin, branch main, one commit) and a clone of it."""
    base = TMP / name
    seed, bare, clone = base / "seed", base / "origin.git", base / "work"
    seed.mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=seed)
    (seed / "README").write_text("hello\n")
    git("add", "README", cwd=seed)
    git("commit", "-q", "-m", "first", cwd=seed)
    git("clone", "-q", "--bare", str(seed), str(bare))
    git("clone", "-q", str(bare), str(clone))
    return bare, clone
