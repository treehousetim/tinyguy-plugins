"""A copy's dev site for the tests, on 127.0.0.1 and a free port. It records each request
(method, path, headers, body) in .requests.

    /            a page: its Host, X-Forwarded-Proto and Cookie headers as text; a stylesheet
                 (sent gzip-compressed), a script that POSTs to /echo and logs a console error,
                 a missing stylesheet
    /login       302 to /, setting the cookie sid=abc
    /echo        POST: answers the body
    /events      an event stream that sends nothing (tg-shot doesn't wait for it)
    /sse         a page that opens /events
    /busy        a page that fetches /echo every 100 ms, so its requests never finish
    /broken      500
    /tall        a page 3000 pixels tall
With vite=True it refuses every Host but 127.0.0.1:<port> (403, as Vite's dev server does).
"""
import gzip
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CSS = b"body{font-family:sans-serif;background:#eef} h1{color:#036} @media(max-width:600px){h1{color:#c00}}"
JS = (b"fetch('/echo',{method:'POST',body:'posted-from-js'}).then(r=>r.text())"
      b".then(t=>{document.getElementById('echo').textContent=t});console.error('deliberate console error');")


class Site:
    def __init__(self, vite: bool = False):
        self.vite = vite
        self.requests: list[dict] = []
        site = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def send(self, status, body, ctype="text/html", headers=()):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Security-Policy", "default-src 'self'")
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def handle_one(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                site.requests.append({"method": method, "path": self.path, "headers": dict(self.headers.items()),
                                      "body": body})
                host = self.headers.get("Host", "")
                if site.vite and host != f"127.0.0.1:{site.port}":
                    return self.send(403, f'Blocked request. This host ("{host}") is not allowed.'.encode(), "text/plain")
                p = self.path.split("?")[0]
                if p == "/":
                    text = (f"<!doctype html><meta name=viewport content='width=device-width'>"
                            f"<link rel=stylesheet href=/style.css><link rel=stylesheet href=/missing.css>"
                            f"<h1>Stub site</h1><p id=host>host={host}</p>"
                            f"<p>proto={self.headers.get('X-Forwarded-Proto', '')}</p>"
                            f"<p>cookie={self.headers.get('Cookie', '')}</p><p id=echo></p><script src=/app.js></script>")
                    return self.send(200, text.encode())
                if p == "/style.css":
                    return self.send(200, gzip.compress(CSS), "text/css", [("Content-Encoding", "gzip")])
                if p == "/app.js":
                    return self.send(200, JS, "text/javascript")
                if p == "/login":
                    return self.send(302, b"", headers=[("Location", "/"), ("Set-Cookie", "sid=abc; Path=/; HttpOnly")])
                if p == "/echo" and method == "POST":
                    return self.send(200, body, "text/plain")
                if p == "/events":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.flush()
                    site.stop_events.wait(60)
                    return
                if p == "/sse":
                    return self.send(200, b"<h1>SSE</h1><script src=/sse.js></script>")
                if p == "/sse.js":
                    return self.send(200, b"new EventSource('/events')", "text/javascript")
                if p == "/busy":
                    return self.send(200, b"<h1>Busy</h1><script src=/busy.js></script>")
                if p == "/busy.js":
                    return self.send(200, b"setInterval(()=>fetch('/echo',{method:'POST',body:'x'}),100)", "text/javascript")
                if p == "/broken":
                    return self.send(500, b"<h1>Server error</h1>")
                if p == "/tall":
                    return self.send(200, b"<body style='margin:0'><div style='height:3000px;background:#0a0'>tall</div>")
                return self.send(404, b"not found", "text/plain")

            def do_GET(self):
                self.handle_one("GET")

            def do_POST(self):
                self.handle_one("POST")

        self.stop_events = threading.Event()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.stop_events.set()
        self.server.shutdown()
        self.server.server_close()

    def paths(self):
        return [r["path"] for r in self.requests]
