"""The web server: one page and a small JSON API for it. No password: for a home network only."""
import ipaddress
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

log = logging.getLogger("tuner")
WEB = Path(__file__).resolve().parent / "web"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/icon.png": ("icon.png", "image/png"),
    # iPhones also look for these two names by themselves when a page is added to the home screen.
    "/apple-touch-icon.png": ("icon-180.png", "image/png"),
    "/apple-touch-icon-precomposed.png": ("icon-180.png", "image/png"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
}
# ".fritz.box" is what a Fritz!Box router calls the devices at home. The domain itself belongs to its maker.
HOME_NAMES = (".fritz.box", ".local", ".lan", ".home", ".home.arpa", ".internal", ".localhost")
MAX_BODY = 10_000


def allowed_host(header, extra=()):
    """True for an address of this server at home: an IP, a one-word name, or a home domain ("pi.local").

    A site on the internet can point its own domain at 192.168.x.x and so reach this server from a browser at
    home; its name then stands in the Host header, and is refused here."""
    host = (header or "").strip().lower()
    host = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.rsplit(":", 1)[0]
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return "." not in host or host.endswith(HOME_NAMES) or host in extra


def make_handler(home, hosts=()):
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def reply(self, code, body, kind="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            # The phone's own "add to home screen" may reuse only an icon it was allowed to keep.
            self.send_header("Cache-Control", "max-age=86400" if kind == "image/png" else "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def refuse_host(self):
            if allowed_host(self.headers.get("Host"), hosts):
                return False
            self.reply(403, {"ok": False, "error": "unknown host name; add it to \"hosts\" in data/config.json"})
            return True

        def do_GET(self):
            if self.refuse_host():
                return
            path, _, query = self.path.partition("?")
            if path in FILES:
                name, kind = FILES[path]
                return self.reply(200, (WEB / name).read_bytes(), kind)
            if path == "/api/schema":
                return self.reply(200, home.schema())
            if path == "/api/state":
                return self.answer(lambda: home.state(parse_qs(query).get("tv", [None])[0]))
            self.reply(404, {"ok": False, "error": "not found"})

        do_HEAD = do_GET

        def do_POST(self):
            if self.refuse_host():
                return
            # Another site's page can send a form here, but not JSON without asking first.
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                return self.reply(415, {"ok": False, "error": "send JSON"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= MAX_BODY:
                    raise ValueError
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"ok": False, "error": "bad request"})
            tv = body.get("tv")
            calls = {
                "/api/set": lambda: home.app(tv).set(body.get("key"), body.get("value")),
                "/api/model": lambda: home.app(tv).set_model(body.get("model")),
                "/api/name": lambda: home.set_name(tv, body.get("name")),
                "/api/action": lambda: home.app(tv).action(body.get("action")),
                "/api/recommend/apply": lambda: home.app(tv).apply_advice(),
                "/api/recommend/undo": lambda: home.app(tv).undo_advice(),
            }
            if self.path not in calls:
                return self.reply(404, {"ok": False, "error": "not found"})
            self.answer(lambda: {"ok": True, **calls[self.path]()})

        def answer(self, work):
            try:
                result = work()
            except ValueError as e:
                return self.reply(400, {"ok": False, "error": str(e)})
            except Exception as e:
                log.warning("%s %s: %r", self.command, self.path, e)
                return self.reply(502, {"ok": False, "error": str(e) or type(e).__name__})
            self.reply(200, result)

        def log_message(self, fmt, *args):
            if self.command == "POST":
                log.info(fmt, *args)

    return Handler


def serve(home, port, hosts=(), address="0.0.0.0"):
    server = ThreadingHTTPServer((address, port), make_handler(home, hosts))
    server.daemon_threads = True
    return server
