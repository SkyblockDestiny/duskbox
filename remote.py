"""The phone remote: a small web page for phones on the home network. Off until turned on in Duskbox settings.

A phone pairs once with a code that only the TV shows, and only while its pairing screen is open.
After that it can press keys, move the pointer, type and open apps. It can't read files or run commands."""
import hashlib, hmac, json, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pad
from extras import quiet

PORT = 8485
KEYS = {"up": "KEY_UP", "down": "KEY_DOWN", "left": "KEY_LEFT", "right": "KEY_RIGHT", "ok": "KEY_ENTER", "back": "KEY_ESC",
        "space": "KEY_SPACE", "delete": "KEY_BACKSPACE", "click": "BTN_LEFT"}


class Remote:
    def __init__(self, hub, extras, address, port=PORT):
        self.hub, self.extras, self.address, self.port = hub, extras, address, port
        self.lock, self.web = threading.Lock(), None
        self.code, self.code_ends, self.tries = None, 0, 0

    # ---------- turning it on and pairing ----------
    def start(self):
        with self.lock:
            if not self.web:
                self.web = ThreadingHTTPServer(("0.0.0.0", self.port), make_handler(self))
                self.web.daemon_threads = True
                self.port = self.web.server_port
                threading.Thread(target=self.web.serve_forever, daemon=True).start()

    def stop(self):
        with self.lock:
            web, self.web = self.web, None
            if web:
                web.shutdown()
                web.server_close()

    def control(self, action):
        phones = self.extras.settings.get("phones", [])
        if action == "pair":  # the pairing screen is open
            try:
                self.start()
            except OSError as err:
                return {"error": f"The remote couldn't start: {err.strerror}"}
            self.extras.settings.set("remote", True)
            if not self.code or time.monotonic() > self.code_ends - 30:
                self.new_code()
            url = f"http://{self.address() or 'this-pc'}:{self.port}/"
            return {"url": url, "code": self.code, "phones": len(phones), "qr": quiet("qrencode", "-t", "SVG", "-m", "1", "-o", "-", f"{url}#{self.code}")}
        self.code = None  # the pairing screen has closed
        if action == "forget":
            self.extras.settings.set("phones", None)
        elif action == "off":
            self.extras.settings.set("remote", None)
            threading.Thread(target=self.stop, daemon=True).start()
        return {"ok": True}

    def new_code(self):
        self.code, self.code_ends, self.tries = f"{secrets.randbelow(10**6):06d}", time.monotonic() + 300, 0

    def pair(self, code):
        with self.lock:
            if not self.code or time.monotonic() > self.code_ends:
                return {"error": "Open Phone remote in Duskbox settings on the TV first."}
            if not hmac.compare_digest(str(code).encode(), self.code.encode()):
                self.tries += 1
                if self.tries >= 5:
                    self.new_code()
                return {"error": "That code doesn't match. Check the TV."}
            self.new_code()  # each code works once
            token = secrets.token_urlsafe(32)
            phones = self.extras.settings.get("phones", [])
            self.extras.settings.set("phones", (phones + [self.hash(token)])[-10:])
            return {"token": token}

    @staticmethod
    def hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def known(self, header):
        token = (header or "").removeprefix("Bearer ")
        return bool(token) and any(hmac.compare_digest(self.hash(token), p) for p in self.extras.settings.get("phones", []))

    # ---------- what a paired phone may do ----------
    def do(self, body):
        kind, value = body.get("do"), body.get("value")
        if kind == "key" and value in KEYS:
            pad.inject([("tap", KEYS[value])])
        elif kind == "move":
            x, y = (max(-400, min(400, int(v))) for v in value)
            pad.inject([("rel", "REL_X", x), ("rel", "REL_Y", y)])
        elif kind == "scroll":
            pad.inject([("rel", "REL_WHEEL", max(-5, min(5, int(value))))])
        elif kind == "text":
            pad.inject(pad.typing(str(value)[:200]))
        elif kind == "home":
            self.hub.home()
        elif kind == "open":
            return self.hub.open(str(value))
        elif kind in ("volume", "media"):
            return self.extras.post(kind, {"action": value})
        else:
            return {"error": "Unknown command."}
        self.hub.wake()
        return {"ok": True}


def make_handler(remote):
    page = Path(__file__).resolve().parent / "remote.html"

    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 60

        def log_message(self, *a):
            pass

        def parse_request(self):
            # Phones keep their connection open, so turning the remote off has to cut those too
            if remote.web is None:
                self.close_connection = True
                return False
            return super().parse_request()

        def reply(self, body, code=200, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                return self.reply(page.read_bytes(), kind="text/html; charset=utf-8")
            if self.path == "/logo.svg":
                return self.reply((page.parent / "logo.svg").read_bytes(), kind="image/svg+xml")
            if self.path == "/apps":
                if not remote.known(self.headers.get("Authorization")):
                    return self.reply({"error": "pair"}, 401)
                return self.reply([{k: a.get(k, "") for k in ("id", "name", "bg", "fg")} for a in remote.extras.apps()])
            self.reply({"error": "not found"}, 404)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 9999
            if size > 4096:
                self.close_connection = True
                return self.reply({"error": "too big"}, 413)
            try:
                body = json.loads(self.rfile.read(size) or "{}")
                if self.path == "/pair":
                    return self.reply(remote.pair(body.get("code", "")))
                if self.path != "/do":
                    return self.reply({"error": "not found"}, 404)
                if not remote.known(self.headers.get("Authorization")):
                    return self.reply({"error": "pair"}, 401)
                self.reply(remote.do(body))
            except (ValueError, TypeError, AttributeError):
                self.reply({"error": "bad request"}, 400)

    return Handler
