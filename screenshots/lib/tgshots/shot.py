"""tg-shot: a screenshot of a page on a copy's own site, for the person and their coding agents.

    tg-shot [<copy>] <path> [--width N]... [--full] [--console] [--wait SECONDS] [--out file.png]

Prints the path of each screenshot it saved, one per line: by default two, 1280 and 390
pixels wide (a phone's width at 390, with touch and the mobile viewport). --full takes the
whole page instead of the first screen. --console then prints the page's console errors and
failed requests for each width. The page is opened at the copy's own address
(https://<copy>-<person>.<domain><path>) in headless Chrome in the person's own Docker
(browser.py); its requests to the site are answered from 127.0.0.1:<port> (upstream.py).

Exit status: 0 saved, 1 failed (no site, no Docker, the page didn't load), 2 a mistake in
the arguments.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from tinyguy import pluginapi as api

from . import browser, files
from .site import Site, SiteError, answering, page_url, resolve
from .upstream import Upstream

PLUGIN = "screenshots"
WIDTHS = [1280, 390]
MIN_WIDTH, MAX_WIDTH = 240, 3840


class Usage(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Usage(message)


def parser() -> Parser:
    p = Parser(prog="tg-shot", add_help=True, description=(
        "A screenshot of a page on a copy's own site. Prints each file's path."))
    p.add_argument("where", nargs="+", metavar="[copy] path",
                   help="the copy (default: the one whose folder or terminal this is) and the page's path, e.g. /login")
    p.add_argument("--width", type=int, action="append", metavar="N",
                   help=f"the viewport's width in pixels (repeat for several; default {' and '.join(map(str, WIDTHS))})")
    p.add_argument("--full", action="store_true", help="the whole page, not only the first screen")
    p.add_argument("--console", action="store_true", help="also print the page's console errors and failed requests")
    p.add_argument("--wait", type=float, default=15, metavar="SECONDS",
                   help="how long to wait for the page to load and its requests to finish (default 15, at most 120)")
    p.add_argument("--out", metavar="FILE.png", help="save here instead (with several widths: FILE-<width>.png)")
    return p


def args_of(argv: list[str]) -> argparse.Namespace:
    a = parser().parse_args(argv)
    if len(a.where) > 2:
        raise Usage("give at most a copy and a path")
    if len(a.where) == 2:
        a.copy, a.page = a.where
    elif a.where[0].startswith(("/", "http://", "https://")):
        a.copy, a.page = "", a.where[0]
    else:   # only a copy: its home page
        a.copy, a.page = a.where[0], "/"
    a.widths = list(dict.fromkeys(a.width or WIDTHS))
    for w in a.widths:
        if not MIN_WIDTH <= w <= MAX_WIDTH:
            raise Usage(f"--width is {MIN_WIDTH} to {MAX_WIDTH} pixels")
    if not 1 <= a.wait <= 120:
        raise Usage("--wait is 1 to 120 seconds")
    return a


def docker_ready() -> None:
    """The person's Docker answers, and has the browser image (pulled once, on first use)."""
    try:
        r = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True,
                           timeout=30, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise browser.ShotError("there's no docker command on this machine") from None
    except subprocess.TimeoutExpired:
        raise browser.ShotError("your Docker didn't answer (docker version)") from None
    if r.returncode:
        raise browser.ShotError("your Docker isn't answering (an admin can set it up: dev users docker <login>):\n  "
                                + (r.stderr.strip().splitlines() or ["docker version failed"])[-1])
    r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", browser.IMAGE], capture_output=True,
                       timeout=30, stdin=subprocess.DEVNULL)
    if r.returncode:
        print(f"tg-shot: getting the browser image once ({browser.IMAGE.split('@')[0]}, about 230 MB)...",
              file=sys.stderr, flush=True)
        r = subprocess.run(["docker", "pull", "-q", browser.IMAGE], stdout=sys.stderr, stderr=sys.stderr,
                           timeout=1800, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise browser.ShotError("the browser image couldn't be pulled (above)")


def folder(site: Site) -> Path:
    root = api.state_dir(PLUGIN)
    files.clean(root)
    return api.private_dir(root / (site.copy or site.host.split(".")[0]))


def report(width: int, rep: browser.Report) -> list[str]:
    out = [f"console errors ({width}px):" + ("" if rep.errors else " none")]
    out += [f"  {e}" for e in dict.fromkeys(rep.errors)]
    out.append(f"failed requests ({width}px):" + ("" if rep.failed else " none"))
    out += [f"  {f}" for f in dict.fromkeys(rep.failed)]
    return out


def main(argv: list[str]) -> int:
    try:
        a = args_of(argv)
    except Usage as e:
        print(f"tg-shot: {e}\n{parser().format_usage().rstrip()}", file=sys.stderr)
        return 2
    try:
        site = resolve(a.copy, dict(os.environ), Path.cwd(), Path.home())
        url = page_url(site, a.page)
        if not answering(site.port):
            name = site.copy or "the copy"
            raise SiteError(f"{name}'s site isn't answering on 127.0.0.1:{site.port}: start it "
                            f"(dev up {site.copy or '<copy>'}, or Start on the dashboard), then try again")
        if a.out:
            paths = files.out_paths(a.out, a.widths)
            mode = 0o644
        else:
            d = folder(site)
            paths = [d / files.name(url[len(site.url):], w, a.full) for w in a.widths]
            mode = 0o600
        docker_ready()
        notes: list[str] = []
        lines: list[str] = []
        with browser.Browser(Upstream(site.host, site.port, site.proxy_host, site.others),
                             log=notes.append) as b:
            for w, path in zip(a.widths, paths):
                png, rep = b.shoot(url, w, a.full, a.wait)
                files.write(path, png, mode)
                print(path, flush=True)
                if rep.status and rep.status >= 400 and w == a.widths[0]:
                    print(f"tg-shot: {url} answered {rep.status}; the screenshot shows the page it sent",
                          file=sys.stderr)
                if a.console:
                    lines += report(w, rep)
        if a.console:
            print("\n".join(lines))
            for n in dict.fromkeys(notes):
                print(f"tg-shot: couldn't answer {n}", file=sys.stderr)
        return 0
    except (SiteError, browser.ShotError, api.Refused) as e:
        print(f"tg-shot: {e}", file=sys.stderr)
        return 1
    except browser.CDPError as e:
        print(f"tg-shot: the browser failed: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"tg-shot: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
