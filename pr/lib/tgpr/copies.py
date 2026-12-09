"""A person's copies (~/projects/<copy>, Tiny Guy's layout) and the git work tg-pr does in one.

Every program runs as the person running tg-pr (or using the panel), in the copy's folder.
git reaches GitHub with Tiny Guy's credential helper (the token linked for the repository,
else gh's own login); tg-pr never force-pushes.
"""
from __future__ import annotations

import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from tinyguy import pluginapi as api

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")         # a copy's or group's name
# origin on GitHub: https://github.com/o/r(.git), git@github.com:o/r.git, ssh://git@github.com/o/r.git
GITHUB_RE = re.compile(r"^(?:https://(?:[^@/\s]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
                       r"([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$")
SHA_RE = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")


class Budget:
    """The time a run may take (None: no limit). The panel's handler has 20 seconds."""

    def __init__(self, seconds: float | None = None, clock=time.monotonic):
        self.clock = clock
        self.end = None if seconds is None else clock() + seconds

    def timeout(self, want: float | None) -> float | None:
        if self.end is None:
            return want
        left = self.end - self.clock()
        if left < 1:
            raise api.Refused("GitHub didn't answer in time; try again, or run tg-pr in the copy's terminal")
        return left if want is None else min(want, left)


def run(args: list[str], cwd: Path | str, env: dict | None = None, timeout: float | None = 30,
        stdin: str | None = None, budget: Budget | None = None) -> subprocess.CompletedProcess:
    """<args> in <cwd>, text in and out; Refused when the program is missing or out of time."""
    t = (budget or Budget()).timeout(timeout)
    try:
        return subprocess.run(args, cwd=cwd, env=env, input=stdin, capture_output=True, text=True,
                              timeout=t, check=False, stdin=None if stdin is not None else subprocess.DEVNULL)
    except FileNotFoundError:
        raise api.Refused(f"{args[0]} isn't installed here") from None
    except subprocess.TimeoutExpired:
        raise api.Refused(f"{' '.join(args[:2])} didn't finish within {int(t or 0)} seconds") from None


def last_lines(text: str, n: int = 3) -> str:
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    return " ".join(lines[-n:])[:500]


def projects(home: Path) -> Path:
    return home / "projects"


@dataclass
class Copy:
    name: str
    path: Path
    home: Path
    env: dict | None = None             # the environment for git (None: this process's)
    budget: Budget | None = None

    # ------------------------------------------------------------------ git
    def git(self, *args: str, timeout: float | None = 30, stdin: str | None = None) -> subprocess.CompletedProcess:
        return run(["git", *args], self.path, self.env, timeout, stdin, self.budget)

    def out(self, *args: str, timeout: float | None = 30) -> str:
        """git's output, stripped; "" when it fails."""
        r = self.git(*args, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""

    def branch(self) -> str:
        """The branch checked out; "" when HEAD is detached."""
        return self.out("symbolic-ref", "--quiet", "--short", "HEAD")

    def repo(self) -> str:
        """origin's GitHub repository, owner/name, from its address as configured (before any
        insteadOf rewriting); Refused when origin isn't on GitHub."""
        url = self.out("config", "--get", "remote.origin.url")
        m = GITHUB_RE.match(url)
        if not m:
            raise api.Refused(f"{self.name}'s origin ({url or 'none'}) isn't a GitHub repository")
        return f"{m.group(1)}/{m.group(2)}"

    def default_branch(self) -> str:
        """origin's default branch as this clone recorded it (origin/HEAD); "" when unknown."""
        ref = self.out("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        return ref[len("origin/"):] if ref.startswith("origin/") else ""

    def changes(self) -> list[str]:
        """What `git status` lists: changed, staged and untracked paths (not ignored ones)."""
        r = self.git("status", "--porcelain=v1", "--untracked-files=all")
        if r.returncode:
            raise api.Refused(f"git status failed in {self.name}: {last_lines(r.stderr)}")
        return [line[3:] for line in r.stdout.splitlines() if len(line) > 3]

    def head(self) -> str:
        return self.out("rev-parse", "HEAD")

    def head_time(self) -> float:
        """The committer time of HEAD (epoch seconds; 0 when unknown)."""
        t = self.out("log", "-1", "--format=%ct")
        return float(t) if t.isdigit() else 0.0

    def ahead(self, base: str) -> int | None:
        """How many commits HEAD has that origin/<base> doesn't; None when origin/<base> is unknown here."""
        if self.git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{base}").returncode:
            return None
        n = self.out("rev-list", "--count", f"refs/remotes/origin/{base}..HEAD")
        return int(n) if n.isdigit() else None

    def subjects(self, base: str) -> list[str]:
        """The subjects of the commits HEAD has that origin/<base> doesn't, oldest first."""
        out = self.out("log", "--reverse", "--format=%s", f"refs/remotes/origin/{base}..HEAD")
        return [s for s in out.splitlines() if s.strip()]

    def has_upstream(self) -> bool:
        return self.git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").returncode == 0

    def remote_head(self, branch: str) -> str:
        """The commit origin's <branch> points to on GitHub; "" when it has no such branch."""
        r = self.git("ls-remote", "--heads", "origin", f"refs/heads/{branch}", timeout=30)
        if r.returncode:
            raise api.Refused(f"git couldn't reach origin: {last_lines(r.stderr)}")
        for line in r.stdout.splitlines():
            sha, _, ref = line.partition("\t")
            if ref == f"refs/heads/{branch}" and SHA_RE.fullmatch(sha):
                return sha
        return ""

    def push(self, branch: str) -> int:
        """Push HEAD to origin's <branch> when GitHub doesn't have it yet: the number of commits
        pushed (0: nothing to push). Refused when GitHub's branch has commits this copy doesn't
        (never a force-push)."""
        head = self.head()
        remote = self.remote_head(branch)
        if remote == head:
            return 0
        if remote:
            if self.git("cat-file", "-e", f"{remote}^{{commit}}").returncode:
                self.git("fetch", "--quiet", "origin", f"refs/heads/{branch}", timeout=120)
            if self.git("merge-base", "--is-ancestor", remote, "HEAD").returncode:
                raise api.Refused(f"GitHub's {branch} has commits this copy doesn't have. Bring them in first "
                                  f"(git pull), then run tg-pr again: it never force-pushes.")
            n = self.out("rev-list", "--count", f"{remote}..HEAD")
        else:
            n = self.out("rev-list", "--count", "HEAD", "--not", "--remotes=origin")
        args = ["push", "--quiet", "--no-force"]
        if not self.has_upstream():
            args.append("--set-upstream")
        r = self.git(*args, "origin", f"HEAD:refs/heads/{branch}", timeout=None)
        if r.returncode:
            raise api.Refused(f"git push failed: {last_lines(r.stderr)}")
        return int(n) if n.isdigit() else 0


def by_name(name: str, home: Path, env: dict | None = None, budget: Budget | None = None) -> Copy:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise api.Refused(f"{name!r} isn't the name of a copy")
    p = projects(home) / name
    if not (p / ".git").exists():
        raise api.Refused(f"You have no copy called {name} (~/projects/{name}).")
    return Copy(name, p.resolve(), home, env, budget)


def from_folder(cwd: Path | str, home: Path, env: dict | None = None, budget: Budget | None = None) -> Copy:
    """The copy the folder <cwd> is in."""
    r = run(["git", "rev-parse", "--show-toplevel"], cwd, env, 10, None, budget)
    if r.returncode:
        raise api.Refused("This folder isn't in one of your copies. Run tg-pr in a copy's folder "
                          "(~/projects/<copy>), or name the copy: tg-pr <copy>.")
    top = Path(r.stdout.strip()).resolve()
    p = projects(home) / top.name
    if not NAME_RE.fullmatch(top.name) or not (p / ".git").exists() or p.resolve() != top:
        raise api.Refused(f"{top} isn't one of your copies (~/projects/<copy>). Name the copy: tg-pr <copy>.")
    return Copy(top.name, top, home, env, budget)


def group_members(home: Path, name: str) -> list[str] | None:
    """The copies in the group <name>'s folder (~/projects/<group>/<copy>, each also
    ~/projects/<copy>); None when <name> isn't a group's folder."""
    if not NAME_RE.fullmatch(name or ""):
        return None
    p = projects(home) / name
    if not p.is_dir() or (p / ".git").exists():
        return None
    out = []
    for c in sorted(p.iterdir()):
        if (NAME_RE.fullmatch(c.name) and c.is_dir() and not c.is_symlink() and (c / ".git").exists()
                and (projects(home) / c.name).resolve() == c.resolve()):
            out.append(c.name)
    return out
