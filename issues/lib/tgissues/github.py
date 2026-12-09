"""GitHub's REST API through gh, as the person running tg-issue.

The token: the one Tiny Guy links for the repository (Settings → GitHub tokens, "Your
copies use"): ~/.config/tinyguy/github/repo/<owner>__<repo>.token, a link to the person's own
token covering it or to a shared one (/etc/tinyguy/github/tokens/<id>). Copies' agent
terminals get GH_TOKEN from the same link. Without a link: GH_TOKEN when it is set, else
gh's own login. The token reaches gh in its environment, never in its arguments.

Every call is `gh api -i`, which prints the HTTP status and headers even when GitHub refuses,
so a refusal is explained exactly: a fine-grained token's missing permission comes from
GitHub's X-Accepted-GitHub-Permissions header (such as "issues=read").
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SHARED_DIR = "/etc/tinyguy/github/tokens/"
REPO_RE = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
URL_RE = re.compile(r"(?:https?://(?:[^@/\s]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
                    r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?")
TIMEOUT = 30
LEVEL = {"read": "Read-only", "write": "Read and write"}
PERMISSION = {"issues": "Issues", "pull_requests": "Pull requests", "metadata": "Metadata",
              "contents": "Contents"}
FINE_GRAINED_EDIT = ("GitHub → Settings → Developer settings → Personal access tokens → "
                     "Fine-grained tokens → the token → Edit → Repository permissions")


class Refused(Exception):
    """Why tg-issue can't do it; the message is for the person (and their agent)."""


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def repo_of_url(url: str) -> str | None:
    """owner/repo of a github.com remote address, or None."""
    m = URL_RE.fullmatch(url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


@dataclass
class Token:
    """How gh signs in for a repository: source is "own" (the person's token Tiny Guy links
    for it), "shared" (a shared token Tiny Guy links for it), "env" (GH_TOKEN) or "gh"
    (gh's own login)."""
    source: str
    env: dict = field(repr=False)

    def describe(self, repo: str) -> str:
        return {"own": f"your GitHub token for {repo}",
                "shared": f"the shared GitHub token your copies of {repo} use",
                "env": "the token in GH_TOKEN",
                "gh": "gh's own login"}[self.source]

    def fix(self) -> str:
        """Where the token's permissions are changed."""
        if self.source == "shared":
            return ("It is a shared token: ask the admin who added it to give it that permission, "
                    "or add a token of your own that has it (Settings → GitHub tokens).")
        if self.source == "gh":
            return ("Add a GitHub token for this repository that has it (Settings → GitHub tokens), "
                    f"or change the token itself ({FINE_GRAINED_EDIT}).")
        return f"Change the token on GitHub ({FINE_GRAINED_EDIT}), then run this again."


def _link(repo: str, home: Path) -> Path | None:
    d = home / ".config" / "tinyguy" / "github" / "repo"
    want = repo.replace("/", "__") + ".token"
    if (d / want).exists():
        return d / want
    try:
        for p in d.iterdir():           # GitHub's names aren't case-sensitive; the remote's spelling may differ
            if p.name.lower() == want.lower():
                return p
    except OSError:
        pass
    return None


def token_for(repo: str, environ: dict | None = None) -> Token:
    """The token gh uses for <repo>: Tiny Guy's link for it, else GH_TOKEN, else gh's login."""
    environ = dict(os.environ if environ is None else environ)
    env = {**environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1",
           "GH_PAGER": "cat", "GH_HOST": "github.com"}
    home = Path(environ.get("HOME") or Path.home())
    link = _link(repo, home)
    if link is not None:
        try:
            value = link.read_text().strip()
        except OSError:
            value = ""
        if value:
            target = os.readlink(link) if link.is_symlink() else ""
            env["GH_TOKEN"] = value
            return Token("shared" if target.startswith(SHARED_DIR) else "own", env)
    if environ.get("GH_TOKEN"):
        return Token("env", env)
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    return Token("gh", env)


@dataclass
class Response:
    status: int
    headers: dict          # lower-case names
    data: object

    @property
    def message(self) -> str:
        return str(self.data.get("message", "")) if isinstance(self.data, dict) else ""


def parse(out: str) -> Response | None:
    """`gh api -i` output: the status line, headers, a blank line, the body. None when it
    isn't one (gh failed before GitHub answered)."""
    m = re.match(r"HTTP/[0-9.]+ (\d{3})[^\n]*\n", out)
    if not m:
        return None
    head, sep, body = out[m.end():].replace("\r\n", "\n").partition("\n\n")
    if not sep:
        head, body = head, ""
    headers = {}
    for line in head.split("\n"):
        k, colon, v = line.partition(":")
        if colon:
            headers[k.strip().lower()] = v.strip()
    try:
        data = json.loads(body) if body.strip() else None
    except ValueError:
        data = body
    return Response(int(m.group(1)), headers, data)


def needed_permission(r: Response) -> tuple[str, str] | None:
    """The fine-grained permission GitHub says a refused call needs: (name, level), the
    Issues one first when GitHub accepts several."""
    accepted = r.headers.get("x-accepted-github-permissions", "")
    pairs = re.findall(r"([a-z_]+)=(read|write|admin)", accepted)
    for name, level in pairs:
        if name == "issues":
            return name, level
    return pairs[0] if pairs else None


class GitHub:
    """One repository's REST API, through gh, with <token>."""

    def __init__(self, repo: str, token: Token, run=subprocess.run):
        if not REPO_RE.fullmatch(repo):
            raise Refused(f"{repo!r} isn't a GitHub repository (owner/name)")
        self.repo, self.token, self.run = repo, token, run

    def call(self, method: str, path: str, body: dict | None = None, token: Token | None = None) -> Response:
        """One API call (path relative to https://api.github.com/). Refused only when gh
        can't reach GitHub; GitHub's refusals come back as the Response."""
        tok = token or self.token
        args = ["gh", "api", "-i", "--method", method, "-H", "X-GitHub-Api-Version: 2022-11-28", path]
        if body is not None:
            args += ["--input", "-"]
        try:
            p = self.run(args, input=json.dumps(body) if body is not None else None, capture_output=True,
                         text=True, timeout=TIMEOUT, env=tok.env, check=False)
        except FileNotFoundError:
            raise Refused("gh (GitHub's command line) isn't installed here.") from None
        except subprocess.TimeoutExpired:
            raise Refused(f"GitHub didn't answer within {TIMEOUT} seconds; try again.") from None
        r = parse(p.stdout or "")
        if r is None:
            err = (p.stderr or "").strip()
            if tok.source == "gh" and ("auth login" in err or "GH_TOKEN" in err or p.returncode == 4):
                raise Refused(f"There is no GitHub token for {self.repo} here, and gh isn't signed in: "
                              "add a token that covers it (Settings → GitHub tokens).")
            raise Refused("gh couldn't reach GitHub: " + (err.splitlines() or ["no answer"])[-1][:300])
        return r

    def ok(self, r: Response, doing: str) -> object:
        """r's data when GitHub did it; Refused, saying exactly why, when it didn't.
        <doing> completes "... can't <doing>", such as "read the issues of owner/repo"."""
        if 200 <= r.status < 300:
            return r.data
        raise Refused(self.explain(r, doing))

    def explain(self, r: Response, doing: str) -> str:
        who = self.token.describe(self.repo)
        msg = r.message
        if r.status == 401:
            return (f"GitHub refused {who} (Bad credentials: it has expired or was revoked). "
                    "Settings → GitHub tokens shows its state.")
        if r.status == 403 and r.headers.get("x-ratelimit-remaining") == "0":
            return "GitHub's rate limit for this token is used up; it resets within the hour. Try again later."
        need = needed_permission(r)
        if r.status in (403, 404) and (need or "personal access token" in msg.lower()):
            if need:
                name, level = need
                perm = f'the "{PERMISSION.get(name, name)}" repository permission set to "{LEVEL.get(level, level)}"'
            else:
                perm = 'the "Issues" repository permission'
            return (f"{cap(who)} can't {doing}: a fine-grained token needs {perm} "
                    f"for {self.repo}. {self.token.fix()}")
        scopes = r.headers.get("x-accepted-oauth-scopes", "")
        if r.status == 403 and scopes and "x-oauth-scopes" in r.headers:
            return (f"{cap(who)} can't {doing}: a classic token needs the \"repo\" scope "
                    f"(\"public_repo\" for a public repository). {self.token.fix()}")
        if r.status == 410:
            return f"Issues are turned off for {self.repo} (its Settings on GitHub → Features → Issues)."
        detail = f": {msg}" if msg else ""
        return f"GitHub refused to let {who} {doing} (HTTP {r.status}{detail})."

    # ------------------------------------------------------------------ the calls tg-issue makes
    def issue(self, n: int) -> dict:
        r = self.call("GET", f"repos/{self.repo}/issues/{n}")
        if r.status == 404 and not needed_permission(r):
            if self.call("GET", f"repos/{self.repo}").status == 404:
                raise Refused(f"{cap(self.token.describe(self.repo))} can't see {self.repo}: the token doesn't cover it, or the repository "
                              "doesn't exist (Settings → GitHub tokens).")
            raise Refused(f"{self.repo} has no issue #{n}.")
        data = self.ok(r, f"read the issues of {self.repo}")
        if not isinstance(data, dict):
            raise Refused("GitHub's answer wasn't an issue")
        if "pull_request" in data:
            raise Refused(f"#{n} in {self.repo} is a pull request, not an issue.")
        return data

    def comments(self, n: int, total: int, keep: int) -> list[dict]:
        """The last <keep> of the issue's <total> comments, oldest first (at most two calls)."""
        if total <= 0:
            return []
        last = -(-total // keep)
        pages = [p for p in (last - 1, last) if p >= 1]
        out: list[dict] = []
        for p in pages:
            data = self.ok(self.call("GET", f"repos/{self.repo}/issues/{n}/comments?per_page={keep}&page={p}"),
                           f"read the comments of {self.repo}#{n}")
            out += [c for c in data if isinstance(c, dict)] if isinstance(data, list) else []
        return out[-keep:]

    def open_issues(self, assignee: str = "", label: str = "") -> list[dict]:
        from urllib.parse import quote
        q = "state=open&per_page=100"
        if assignee:
            q += "&assignee=" + quote(assignee, safe="")
        if label:
            q += "&labels=" + quote(label, safe="")
        data = self.ok(self.call("GET", f"repos/{self.repo}/issues?{q}"), f"read the issues of {self.repo}")
        return [i for i in data if isinstance(i, dict) and "pull_request" not in i] if isinstance(data, list) else []

    def default_branch(self) -> str:
        data = self.ok(self.call("GET", f"repos/{self.repo}"), f"read {self.repo}")
        return str(data.get("default_branch") or "") if isinstance(data, dict) else ""

    def comment(self, n: int, text: str) -> dict:
        r = self.call("POST", f"repos/{self.repo}/issues/{n}/comments", {"body": text})
        if r.status == 404 and not needed_permission(r):
            raise Refused(f"{self.repo} has no issue #{n} that {self.token.describe(self.repo)} can see.")
        data = self.ok(r, f"comment on the issues of {self.repo}")
        return data if isinstance(data, dict) else {}

    def own_login(self) -> tuple[str, str]:
        """(the person's GitHub login, "") or ("", why it isn't known). A shared token's
        account isn't the person's: then gh's own login, when gh is signed in."""
        tries = [self.token] if self.token.source in ("own", "env", "gh") else []
        if self.token.source != "gh":
            env = {k: v for k, v in self.token.env.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
            tries.append(Token("gh", env))
        for tok in tries:
            try:
                r = self.call("GET", "user", token=tok)
            except Refused:
                continue
            if r.status == 200 and isinstance(r.data, dict) and r.data.get("login"):
                return str(r.data["login"]), ""
        if self.token.source == "shared":
            return "", (f"your copies of {self.repo} use a shared token, and gh has no GitHub login "
                        "of yours to assign it to")
        return "", "GitHub didn't say which account the token is"

    def assign(self, n: int, login: str) -> str:
        """Assign issue n to <login> when GitHub allows it. What happened, in one line."""
        r = self.call("GET", f"repos/{self.repo}/assignees/{login}")
        if r.status == 404 and not needed_permission(r):
            return f"Not assigned: {login} can't be assigned issues in {self.repo}."
        if r.status not in (204, 200):
            return "Not assigned: " + self.explain(r, f"read who can be assigned in {self.repo}")
        r = self.call("POST", f"repos/{self.repo}/issues/{n}/assignees", {"assignees": [login]})
        if not 200 <= r.status < 300:
            return "Not assigned: " + self.explain(r, f"assign the issues of {self.repo}")
        got = [a.get("login") for a in (r.data or {}).get("assignees", []) if isinstance(a, dict)] \
            if isinstance(r.data, dict) else []
        if login.lower() not in (str(g).lower() for g in got):
            return f"Not assigned: GitHub didn't add {login} to #{n}'s assignees."
        return f"Assigned #{n} to {login}."
