"""Requests for the copy's site, answered from this machine.

The browser runs in a container, which can't reach this machine's 127.0.0.1, where the
copy's site listens, and the site's address (https://<copy>-<person>.<domain>) needs a
tailnet sign-in. So the browser asks for the site's address as usual and browser.py pauses
every request for it (and for 127.0.0.1 / localhost); this module sends each one to
127.0.0.1:<port> from here, as the person running tg-shot, the way Tiny Guy's edge web
server does for a browser:

- the request's method, headers and body, with `Host: <the site's host>` and
  X-Forwarded-Proto/Host/For (for a site served with proxy_host, `Host: 127.0.0.1:<port>`);
- the answer's status, headers and body, with the edge's
  `Content-Security-Policy: upgrade-insecure-requests` in place of the site's own.

A site whose dev server refuses the site's host name (Vite, Astro and others answer 403 with
"host ... not allowed") is asked again with `Host: 127.0.0.1:<port>`, and every later
request of that run uses it.
"""
from __future__ import annotations

import http.client
import re
import zlib
from urllib.parse import urlsplit

TIMEOUT = 30                     # seconds for one request
MAX_BODY = 64 * 1024 * 1024      # bytes of one answer
HOP = {"connection", "keep-alive", "proxy-connection", "transfer-encoding", "te", "trailer", "upgrade",
       "content-length", "host"}
REFUSED_HOST = re.compile(rb"(host|hostname)\b.{0,80}\b(not allowed|is not allowed|blocked|invalid)|"
                          rb"invalid host header|blocked request", re.I | re.S)


class Upstream:
    """site_host and port: the copy's; others: the person's other served copies' {host: port},
    answered the same way (a page may load from another copy's site)."""

    def __init__(self, site_host: str, port: int, proxy_host: bool = False, others: dict | None = None):
        self.site_host = site_host.lower()
        self.port = port
        self.hosts = {h.lower(): p for h, p in (others or {}).items()}
        self.hosts[self.site_host] = port
        self.local: set[str] = {self.site_host} if proxy_host else set()   # sent as Host: 127.0.0.1:<port>

    @property
    def proxy_host(self) -> bool:
        return self.site_host in self.local

    def target(self, url: str) -> tuple[int, str] | None:
        """(port, the site's host, or "" for 127.0.0.1 / localhost) for a URL this module
        answers, else None: a copy's host (any scheme, no port or 443/80), or 127.0.0.1 /
        localhost with a port."""
        u = urlsplit(url)
        host = (u.hostname or "").lower()
        try:
            port = u.port
        except ValueError:
            return None
        if host in self.hosts and port in (None, 80, 443):
            return self.hosts[host], host
        if host in ("127.0.0.1", "localhost") and port and 1 <= port <= 65535:
            return port, ""
        return None

    def fetch(self, url: str, method: str, headers: dict, body: bytes | None) -> tuple[int, list, bytes]:
        """Sends one request; (status, [(name, value), ...], body). OSError when the site
        doesn't answer."""
        t = self.target(url)
        if t is None:
            raise OSError(f"not the copy's site: {url}")
        port, edge = t
        u = urlsplit(url)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        status, hdrs, data = self._send(port, path, method, headers, body, edge, not edge or edge in self.local)
        if edge and edge not in self.local and status in (400, 403, 421) and REFUSED_HOST.search(data[:4096]):
            self.local.add(edge)
            status, hdrs, data = self._send(port, path, method, headers, body, edge, True)
        if edge:    # the edge's header, in place of the site's own
            hdrs = [(k, v) for k, v in hdrs if k.lower() != "content-security-policy"]
            hdrs.append(("Content-Security-Policy", "upgrade-insecure-requests"))
        return status, hdrs, data

    def _send(self, port: int, path: str, method: str, headers: dict, body: bytes | None, edge: str,
              local_host: bool) -> tuple[int, list, bytes]:
        out = {k: v for k, v in headers.items() if k.lower() not in HOP and k.lower() != "accept-encoding"}
        out["Host"] = f"127.0.0.1:{port}" if local_host else edge
        out["Accept-Encoding"] = "gzip, deflate"
        if edge:
            out["X-Forwarded-Proto"] = "https"
            out["X-Forwarded-Host"] = edge
            out["X-Forwarded-For"] = "127.0.0.1"
        if body is not None:
            out["Content-Length"] = str(len(body))
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=TIMEOUT)
        try:
            c.request(method, path, body=body, headers=out)
            r = c.getresponse()
            ctype = r.getheader("Content-Type", "") or ""
            if ctype.split(";")[0].strip().lower() == "text/event-stream":
                raise OSError("an event stream (the screenshot doesn't wait for one)")
            data = r.read(MAX_BODY + 1)
            if len(data) > MAX_BODY:
                raise OSError("the answer is larger than 64 MB")
            hdrs = [(k, v) for k, v in r.getheaders() if k.lower() not in HOP]
        finally:
            c.close()
        enc = (r.getheader("Content-Encoding") or "").strip().lower()
        if enc in ("gzip", "x-gzip", "deflate"):
            try:
                data = zlib.decompress(data, 47 if "gzip" in enc else zlib.MAX_WBITS) if data else data
            except zlib.error:
                try:
                    data = zlib.decompress(data, -zlib.MAX_WBITS)
                except zlib.error:
                    raise OSError("an answer that couldn't be decompressed") from None
            hdrs = [(k, v) for k, v in hdrs if k.lower() != "content-encoding"]
        return r.status, hdrs, data
