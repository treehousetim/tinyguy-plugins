"""Which copy's site tg-shot looks at: its port on 127.0.0.1 and its address.

A copy's terminal and its agents have the copy's PORT, SITE_URL and SITE_HOST, and every
served copy of the same person's as COPY_<COPY>_PORT / COPY_<COPY>_URL (Tiny Guy's
REPO-CONFIG.md, "What a copy gets"). Elsewhere (a group's terminal, a plain shell),
`dev env <copy>` prints the same.

The copy is the one named on the command line, else the copy whose folder
(~/projects/<copy>) the command runs in, else the copy of the terminal (PORT and SITE_URL).
"""
from __future__ import annotations

import re
import shutil
import socket
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

COPY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")


class SiteError(Exception):
    pass


@dataclass
class Site:
    copy: str          # the copy's name ("" when only the terminal's PORT and SITE_URL are known)
    port: int
    url: str           # https://<copy>-<person>.<domain>
    host: str          # <copy>-<person>.<domain>
    proxy_host: bool   # its .tinyguy.toml's [serve] proxy_host
    others: dict = field(default_factory=dict)   # the person's other served copies: {host: port}


def copy_key(name: str) -> str:
    """web-PROJ-116 -> WEB_PROJ_116, as in COPY_<KEY>_URL."""
    return re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")


def projects(home: Path) -> Path:
    return home / "projects"


def copy_of_folder(cwd: Path, home: Path) -> str:
    """The copy whose folder cwd is in, else ""."""
    try:
        rel = cwd.resolve().relative_to(projects(home).resolve())
    except ValueError:
        return ""
    name = rel.parts[0] if rel.parts else ""
    return name if COPY_RE.fullmatch(name) and (projects(home) / name / ".git").exists() else ""


def dev_env(copy: str) -> dict:
    """`dev env <copy>`: the copy's PORT, SITE_URL and SITE_HOST, and every served copy's
    COPY_<COPY>_PORT / _URL (nothing else is kept)."""
    dev = shutil.which("dev") or "/usr/local/bin/dev"
    try:
        r = subprocess.run([dev, "env", copy], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for line in r.stdout.splitlines():
        k, _, v = line.partition("=")
        if k in ("PORT", "SITE_URL", "SITE_HOST") or re.fullmatch(r"COPY_[A-Z0-9_]+_(PORT|URL)", k):
            out[k] = v.strip()
    return out


def other_copies(env: dict) -> dict:
    """{host: port} from COPY_<COPY>_URL and COPY_<COPY>_PORT pairs."""
    out = {}
    for k, url in env.items():
        m = re.fullmatch(r"COPY_([A-Z0-9_]+)_URL", k)
        port = env.get(f"COPY_{m[1]}_PORT", "") if m else ""
        host = urlsplit(url).hostname if m else None
        if host and port.isdigit() and 0 < int(port) < 65536:
            out[host.lower()] = int(port)
    return out


def proxy_host(copy: str, home: Path) -> bool:
    f = projects(home) / copy / ".tinyguy.toml" if copy else None
    try:
        doc = tomllib.loads(f.read_text()) if f and f.is_file() else {}
    except (OSError, ValueError):
        return False
    serve = doc.get("serve")
    return bool(isinstance(serve, dict) and serve.get("proxy_host") is True)


def resolve(copy: str, env: dict, cwd: Path, home: Path, dev=dev_env) -> Site:
    if copy and not COPY_RE.fullmatch(copy):
        raise SiteError(f"{copy!r} isn't a copy's name")
    if not copy:
        copy = copy_of_folder(cwd, home)
    if copy:
        key = copy_key(copy)
        port, url = env.get(f"COPY_{key}_PORT", ""), env.get(f"COPY_{key}_URL", "")
        if not (port and url) and env.get("PORT") and env.get("SITE_URL") and copy_of_folder(cwd, home) == copy:
            port, url = env["PORT"], env["SITE_URL"]
        if not (port and url):
            d = dev(copy)
            port, url = d.get("PORT", ""), d.get("SITE_URL", "")
            env = {**d, **env}
        if not (port and url):
            if not (projects(home) / copy / ".git").exists():
                raise SiteError(f"no copy called {copy!r} in {projects(home)}")
            raise SiteError(f"{copy}'s site hasn't been turned on yet: Start it once on the dashboard.")
    elif env.get("PORT") and env.get("SITE_URL"):
        port, url = env["PORT"], env["SITE_URL"]
    else:
        raise SiteError("which copy? Run tg-shot in a copy's folder or terminal, or name it: tg-shot <copy> <path>")
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise SiteError(f"the copy's port isn't a port: {port!r}")
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise SiteError(f"the copy's address isn't one: {url!r}")
    host = u.hostname.lower()
    others = {h: p for h, p in other_copies(env).items() if h != host}
    return Site(copy=copy, port=int(port), url=f"{u.scheme}://{u.netloc}", host=host,
                proxy_host=proxy_host(copy, home), others=others)


def page_url(site: Site, page: str) -> str:
    """The address the browser opens for a path ("/", "/login?next=/") or a full address
    on the copy's site (its own address, or 127.0.0.1 / localhost on its port)."""
    page = page.strip() or "/"
    if page.startswith(("http://", "https://")):
        u = urlsplit(page)
        if not ((u.hostname or "").lower() == site.host or
                ((u.hostname or "") in ("127.0.0.1", "localhost") and u.port == site.port)):
            raise SiteError(f"{page} isn't on the copy's site ({site.url})")
        page = (u.path or "/") + (f"?{u.query}" if u.query else "") + (f"#{u.fragment}" if u.fragment else "")
    if not page.startswith("/"):
        raise SiteError(f"a page's path starts with /: {page!r}")
    if any(ord(c) < 33 for c in page):
        raise SiteError("a page's path has no spaces or control characters (encode them: %20)")
    return site.url + page


def answering(port: int, timeout: float = 3) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False

