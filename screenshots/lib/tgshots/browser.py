"""Headless Chrome in the person's own Docker, driven over a pipe (cdp.py).

`docker run -i` starts the pinned browser image (IMAGE) with Chrome's
--remote-debugging-pipe on the container's stdin and stdout: Chrome opens no port, so no one
else on the machine can reach it. The container has the person's own Docker network (pages
can load fonts and scripts from the internet), a memory and process limit, no capabilities
and a label (LABEL) by which a leftover one is found and removed.

Requests for the copy's site are paused (the DevTools Fetch domain) and answered from this
machine by upstream.Upstream, so the container needs no route to this machine's 127.0.0.1.
"""
from __future__ import annotations

import base64
import os
import secrets
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .cdp import CDPError, Pipe
from .upstream import Upstream

# chromedp/headless-shell: Chrome's headless shell on Debian 13, for amd64 and arm64. The
# digest pins the multi-platform index; Docker checks it on pull.
IMAGE = ("chromedp/headless-shell:159.0.8154.59"
         "@sha256:fe9b51771f64909f53ecc9386f2b459ffc671a829f780d8d55ae2b898ab2291f")
LABEL = "tinyguy.plugin=screenshots"
CHROME = "/headless-shell/headless-shell"
CHROME_FLAGS = ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--no-first-run",
                "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
                "--disable-sync", "--disable-features=Translate,MediaRouter,OptimizationHints",
                "--force-color-profile=srgb", "--lang=en-US", "--user-data-dir=/tmp/profile",
                "--remote-debugging-pipe"]
MOBILE_BELOW = 600      # px: narrower viewports are a phone's (touch, mobile layout)
MAX_FULL = 16000        # px: the tallest full-page screenshot
NOISE = ("favicon.ico",)


class ShotError(Exception):
    pass


def docker_run_args(name: str) -> list[str]:
    """`docker run` for one browser. Chrome's fd 3 is the container's stdin and its fd 4 the
    container's stdout; Chrome's own output goes to stderr."""
    chrome = " ".join([CHROME, *CHROME_FLAGS, "about:blank"])
    return ["docker", "run", "-i", "--rm", "--name", name, "--label", LABEL,
            "--memory", "1g", "--pids-limit", "512", "--shm-size", "256m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--entrypoint", "/bin/sh", IMAGE, "-c", f"exec {chrome} 3<&0 4>&1 1>&2"]


@dataclass
class Report:
    """What happened while one page loaded."""
    status: int | None = None                  # the page's own HTTP status
    errors: list[str] = field(default_factory=list)      # console errors and uncaught exceptions
    failed: list[str] = field(default_factory=list)      # failed requests: "<status or error> <METHOD> <url>"


class Browser:
    def __init__(self, upstream: Upstream, log=None):
        self.up = upstream
        self.log = log or (lambda text: None)
        self.name = f"tg-shot-{os.getpid()}-{secrets.token_hex(3)}"
        self.proc: subprocess.Popen | None = None
        self.pipe: Pipe | None = None
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.session = ""
        self._stderr: list[bytes] = []

    # ------------------------------------------------------------------ start and stop
    def __enter__(self) -> "Browser":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def start(self) -> None:
        self.proc = subprocess.Popen(docker_run_args(self.name), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
        threading.Thread(target=self._drain, daemon=True).start()
        self.pipe = Pipe(self.proc.stdout, self.proc.stdin)
        deadline = time.monotonic() + 60
        while True:
            try:
                self.pipe.call("Browser.getVersion", timeout=5)
                break
            except CDPError:
                if self.pipe.closed.is_set() or time.monotonic() > deadline:
                    self.close()
                    tail = b"".join(self._stderr).decode(errors="replace").strip().splitlines()[-5:]
                    raise ShotError("the browser didn't start" + (":\n  " + "\n  ".join(tail) if tail else "")) from None
        t = self.pipe.call("Target.createTarget", {"url": "about:blank"})
        self.session = self.pipe.call("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})["sessionId"]
        patterns = [{"urlPattern": f"*://{h}{end}"} for h in self.up.hosts for end in ("/*", ":*")]
        patterns += [{"urlPattern": "*://127.0.0.1:*"}, {"urlPattern": "*://localhost:*"}]
        self.pipe.on("Fetch.requestPaused", self._paused)
        for m in ("Page.enable", "Runtime.enable", "Log.enable", "Network.enable"):
            self.call(m)
        self.call("Fetch.enable", {"patterns": patterns})

    def _drain(self) -> None:
        try:
            for line in self.proc.stderr:
                self._stderr.append(line)
                del self._stderr[:-50]
        except (OSError, ValueError):
            pass

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                subprocess.run(["docker", "rm", "-f", self.name], capture_output=True, timeout=30)
                self.proc.kill()
                self.proc.wait(10)
        if self.pipe:
            self.pipe.closed.wait(5)
        if self.proc:
            for f in (self.proc.stdout, self.proc.stderr):
                try:
                    f.close()
                except OSError:
                    pass
        self.pool.shutdown(wait=False, cancel_futures=True)

    def call(self, method: str, params: dict | None = None, timeout: float = 30) -> dict:
        return self.pipe.call(method, params, self.session, timeout)

    # ------------------------------------------------------------------ the site's requests
    def _paused(self, p: dict, session: str | None) -> None:
        self.pool.submit(self._answer, p, session)

    def _answer(self, p: dict, session: str | None) -> None:
        rid = p["requestId"]
        req = p.get("request") or {}
        try:
            body = None
            if req.get("hasPostData"):
                entries = req.get("postDataEntries")
                if entries:
                    body = b"".join(base64.b64decode(e.get("bytes", "")) for e in entries)
                else:
                    body = (req.get("postData") or "").encode()
            headers = dict(req.get("headers") or {})
            cookies = self.pipe.call("Network.getCookies", {"urls": [req["url"]]}, session, timeout=10).get("cookies")
            if cookies and not any(k.lower() == "cookie" for k in headers):
                headers["Cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
            status, hdrs, data = self.up.fetch(req["url"], req.get("method", "GET"), headers, body)
            self.pipe.send("Fetch.fulfillRequest", {
                "requestId": rid, "responseCode": status,
                "responseHeaders": [{"name": k, "value": v} for k, v in hdrs],
                "body": base64.b64encode(data).decode()}, session)
        except (OSError, CDPError, ValueError) as e:
            self.log(f"{req.get('url', '?')}: {e}")
            try:
                self.pipe.send("Fetch.failRequest", {"requestId": rid, "errorReason": "ConnectionRefused"}, session)
            except CDPError:
                pass

    # ------------------------------------------------------------------ one screenshot
    def shoot(self, url: str, width: int, full: bool, wait: float) -> tuple[bytes, Report]:
        """Loads url in a viewport `width` pixels wide and returns (PNG, Report)."""
        mobile = width < MOBILE_BELOW
        height = 844 if mobile else 800
        rep = Report()
        reqs: dict[str, dict] = {}
        inflight: set[str] = set()
        last = [time.monotonic()]
        loaded = threading.Event()
        main = {"id": None}
        lock = threading.Lock()

        def sent(p, s):
            if s != self.session:
                return
            with lock:
                reqs[p["requestId"]] = {"url": p["request"]["url"], "method": p["request"].get("method", "GET")}
                if p.get("type") != "WebSocket":
                    inflight.add(p["requestId"])
                if main["id"] is None and p.get("type") == "Document":
                    main["id"] = p["requestId"]
                last[0] = time.monotonic()

        def done(p, s):
            if s != self.session:
                return
            with lock:
                inflight.discard(p["requestId"])
                last[0] = time.monotonic()

        def response(p, s):
            if s != self.session:
                return
            st = p["response"].get("status")
            r = reqs.get(p["requestId"], {})
            if p["requestId"] == main["id"]:
                rep.status = st
            elif st and st >= 400 and not r.get("url", "").endswith(NOISE):
                rep.failed.append(f"{st} {r.get('method', 'GET')} {p['response'].get('url') or r.get('url')}")

        def failed(p, s):
            if s != self.session:
                return
            done(p, s)
            r = reqs.get(p["requestId"], {})
            if p.get("canceled") or r.get("url", "").endswith(NOISE):
                return
            why = p.get("blockedReason") or p.get("corsErrorStatus", {}).get("corsError") or p.get("errorText", "failed")
            rep.failed.append(f"{why} {r.get('method', 'GET')} {r.get('url', '?')}")

        def console(p, s):
            if s == self.session and p.get("type") in ("error", "assert"):
                text = " ".join(_remote(a) for a in p.get("args", []))
                frame = ((p.get("stackTrace") or {}).get("callFrames") or [{}])[0]
                rep.errors.append(text + _where(frame))

        def exception(p, s):
            if s == self.session:
                d = p.get("exceptionDetails") or {}
                text = (d.get("exception") or {}).get("description") or d.get("text", "exception")
                rep.errors.append("uncaught " + text.splitlines()[0] + _where(d))

        def entry(p, s):
            e = p.get("entry") or {}
            if s == self.session and e.get("level") == "error" and e.get("source") not in ("network", "console-api", "javascript"):
                rep.errors.append(e.get("text", "") + (f" ({e['url']})" if e.get("url") else ""))

        handlers = {"Network.requestWillBeSent": sent, "Network.loadingFinished": done,
                    "Network.responseReceived": response, "Network.loadingFailed": failed,
                    "Runtime.consoleAPICalled": console, "Runtime.exceptionThrown": exception,
                    "Log.entryAdded": entry, "Page.loadEventFired": lambda p, s: s == self.session and loaded.set()}
        for m, fn in handlers.items():
            self.pipe.on(m, fn)
        try:
            self.call("Emulation.setDeviceMetricsOverride",
                      {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile})
            self.call("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 5} if mobile else {"enabled": False})
            nav = self.call("Page.navigate", {"url": url}, timeout=wait + 10)
            if nav.get("errorText"):
                raise ShotError(f"the page didn't load: {nav['errorText']}")
            end = time.monotonic() + wait
            loaded.wait(max(0.0, end - time.monotonic()))
            # then until no request has been waiting for half a second (or the time is up)
            while time.monotonic() < end:
                with lock:
                    quiet = not inflight and time.monotonic() - last[0] > 0.5
                if quiet:
                    break
                time.sleep(0.1)
            try:
                self.call("Runtime.evaluate", {"expression": "document.fonts.ready.then(() => true)",
                                               "awaitPromise": True}, timeout=5)
            except CDPError:
                pass
            time.sleep(0.2)
            params: dict = {"format": "png"}
            if full:
                m = self.call("Page.getLayoutMetrics")
                size = m.get("cssContentSize") or m.get("contentSize") or {}
                h = min(int(size.get("height") or height), MAX_FULL)
                params.update(captureBeyondViewport=True,
                              clip={"x": 0, "y": 0, "width": width, "height": max(h, height), "scale": 1})
            shot = self.call("Page.captureScreenshot", params, timeout=60)
            return base64.b64decode(shot["data"]), rep
        finally:
            for m, fn in handlers.items():
                self.pipe._handlers.get(m, []).remove(fn)


def _remote(a: dict) -> str:
    if "value" in a:
        return str(a["value"])
    return a.get("description") or a.get("unserializableValue") or a.get("type", "")


def _where(frame: dict) -> str:
    url = frame.get("url")
    if not url:
        return ""
    return f" ({url}:{frame.get('lineNumber', 0) + 1})"
