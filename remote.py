"""The phone remote: a small web page for phones on the home network. Off until turned on in Duskbox settings.

A phone pairs once with a code that only the TV shows, and only while its pairing screen is open.
After that it can press keys, move the pointer, type, open and close apps, and set the volume and sleep timer. There is no way
here to read files, run commands, change settings or restart the PC. But a paired phone is a keyboard and mouse for the TV:
it can do whatever someone could do with those on what the TV is showing."""
import base64, collections, hashlib, hmac, io, ipaddress, json, re, secrets, socket, sys, threading, time, traceback, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pad
from extras import quiet

PORT, HERE = 8485, Path(__file__).resolve().parent
KEYS = {"up": "KEY_UP", "down": "KEY_DOWN", "left": "KEY_LEFT", "right": "KEY_RIGHT", "ok": "KEY_ENTER", "back": "KEY_ESC",
        "space": "KEY_SPACE", "delete": "KEY_BACKSPACE", "click": "BTN_LEFT", "right-click": "BTN_RIGHT"}
FILES = {"/": ("remote.html", "text/html; charset=utf-8"), "/logo.svg": ("logo.svg", "image/svg+xml"),
         **{f"/icon-{n}.png": (f"icons/icon-{n}.png", "image/png") for n in (180, 192, 512)}}
# No start_url: iPhones then open the address the icon was made from, which carries its pairing (see "ticket" below)
MANIFEST = {"name": "Duskbox remote", "short_name": "Duskbox", "display": "standalone", "background_color": "#141a2b", "theme_color": "#1b2550",
            "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
# The 2048-bit group from RFC 3526, for agreeing on a key in the open
PRIME = int("FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
            "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7EDEE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
            "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
            "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF", 16)


class Line:
    """A private line to one open page. Browsers offer no encryption over plain HTTP, so the two agree on a key that never
    crosses the network, then hide and sign every message with HMAC-SHA256. Someone listening on the Wi-Fi can't read what is
    typed, and can't send a message again: each number counts once, and asking again only repeats the answer."""

    def __init__(self, theirs):
        if not 1 < theirs < PRIME - 1:
            raise ValueError("bad key")
        mine = secrets.randbits(256)
        self.id, self.public = secrets.token_hex(8), pow(2, mine, PRIME)
        shared = pow(theirs, mine, PRIME).to_bytes(256, "big")
        self.keys = {k: hmac.digest(shared, k.encode(), "sha256") for k in ("phone hide", "phone sign", "tv hide", "tv sign")}
        self.lock, self.answers, self.floor, self.paired = threading.Lock(), {}, 0, False

    def hide(self, who, n, data):
        """Hides, or shows again: the data is mixed with a stream that is different for every message"""
        stream = b"".join(hmac.digest(self.keys[who + " hide"], b"%d.%d" % (n, i), "sha256") for i in range((len(data) + 31) // 32))
        return bytes(a ^ b for a, b in zip(data, stream))

    def sign(self, who, n, hidden):
        return hmac.digest(self.keys[who + " sign"], f"{n}.{hidden}".encode(), "sha256").hex()

    def seal(self, who, n, value):
        hidden = self.hide(who, n, json.dumps(value).encode()).hex()
        return {"data": hidden, "sign": self.sign(who, n, hidden)}

    def answer(self, n, hidden, sign, do):
        """(status, answer) for one message, carrying it out only once"""
        if type(n) is not int or n < 1 or not hmac.compare_digest(self.sign("phone", n, hidden), sign):
            return 409, {"error": "line"}
        with self.lock:
            if n in self.answers:
                return (200, self.answers[n]) if self.answers[n] else (425, {"error": "busy"})
            if n <= self.floor:
                return 409, {"error": "line"}
            self.answers[n] = None
            while len(self.answers) > 32:
                self.floor = max(self.floor, old := min(self.answers))
                del self.answers[old]
        out = self.seal("tv", n, do(self.hide("phone", n, bytes.fromhex(hidden))))
        with self.lock:
            if n in self.answers:
                self.answers[n] = out
        return 200, out


class Remote:
    def __init__(self, hub, extras, address, port=PORT, host="0.0.0.0"):
        self.hub, self.extras, self.address, self.port, self.host = hub, extras, address, port, host
        self.lock, self.web, self.leaving = threading.Lock(), None, False
        self.code, self.secret, self.code_ends, self.tries = None, None, 0, 0
        self.tickets, self.wrong = {}, collections.deque(maxlen=20)
        self.lines, self.dialled = collections.OrderedDict(), {}
        self.looking, self.seen, self.fresh = threading.Lock(), {}, 0

    # ---------- turning it on and pairing ----------
    def start(self):
        with self.lock:
            self.leaving = False
            if not self.web:
                self.web = Web((self.host, self.port), make_handler(self))
                self.port = self.web.server_port
                threading.Thread(target=self.web.serve_forever, daemon=True).start()

    def stop(self):
        with self.lock:
            web, self.web, self.leaving = self.web, None, False
            self.lines.clear()
            if web:
                web.shutdown()
                web.server_close()
                web.hang_up()

    def leave(self):
        if self.leaving:
            self.stop()

    def control(self, action):
        """What the TV's own settings page asks for"""
        if self.extras.profiles.limited and action != "close":
            return {"error": "That isn't part of this profile."}
        if action == "pair":  # the pairing screen is open
            try:
                self.start()
            except OSError as err:
                return {"error": f"The remote couldn't start: {err.strerror}"}
            if not self.extras.settings.get("remote"):
                self.extras.settings.set("remote", True)
            with self.lock:
                if not self.code or time.monotonic() > self.code_ends - 30:
                    self.new_code()
                code, secret = self.code, self.secret
            url = f"http://{self.address() or 'this-pc'}:{self.port}/"
            return {"url": url, "code": code, "phones": len(self.extras.settings.get("phones", [])),
                    "qr": quiet("qrencode", "-t", "SVG", "-m", "1", "-o", "-", f"{url}#{secret}")}
        with self.lock:
            self.code = self.secret = None  # the pairing screen has closed
            if action == "forget":
                self.tickets.clear()
                self.lines.clear()
                self.extras.settings.set("phones", None)
            elif action == "off":
                self.tickets.clear()
                self.extras.settings.set("remote", None)
                self.leaving = True  # nothing works from now on, but stay long enough to tell open pages why
                t = threading.Timer(4, self.leave)
                t.daemon = True
                t.start()
        return {"ok": True}

    def new_code(self):
        self.code, self.tries = f"{secrets.randbelow(10**6):06d}", 0
        # The QR code carries a secret that can't be guessed, so someone trying codes can't get in its way
        self.secret, self.code_ends = secrets.token_urlsafe(16), time.monotonic() + 300

    def pair(self, code):
        code, now = str(code).encode(), time.monotonic()
        with self.lock:
            self.tickets = {k: ends for k, ends in self.tickets.items() if ends > now}
            ticket = self.hash(code)
            if ticket not in self.tickets:
                if not self.code or now > self.code_ends:
                    return {"error": "Open Phone remote in Duskbox settings on the TV first."}
                if not hmac.compare_digest(code, self.secret.encode()):
                    # 5 tries per code and 20 in 10 minutes, so all day at a pairing screen left open finds 1 code in 350
                    if len(self.wrong) == self.wrong.maxlen and now - self.wrong[0] < 600:
                        return {"error": "Too many wrong codes. Scan the QR code instead, or wait 10 minutes."}
                    if not hmac.compare_digest(code, self.code.encode()):
                        self.wrong.append(now)
                        self.tries += 1
                        if self.tries >= 5:
                            self.code, self.tries = f"{secrets.randbelow(10**6):06d}", 0
                        return {"error": "That code doesn't match. Check the TV."}
                self.new_code()  # each code works once
            self.tickets.pop(ticket, None)
            token = secrets.token_urlsafe(32)
            self.extras.settings.set("phones", (self.extras.settings.get("phones", []) + [self.hash(token.encode())])[-10:])
            return {"token": token}

    def ticket(self):
        """Lets a paired phone pair once more by itself: on an iPhone, the home screen icon doesn't share Safari's storage"""
        with self.lock:
            ticket = secrets.token_urlsafe(16)
            self.tickets = dict([*self.tickets.items()][-4:] + [(self.hash(ticket.encode()), time.monotonic() + 600)])
            return {"ticket": ticket}

    @staticmethod
    def hash(token):
        return hashlib.sha256(token).hexdigest()

    def known(self, token):
        got = self.hash(str(token or "").encode())
        return any(hmac.compare_digest(got, p) for p in self.extras.settings.get("phones", []))

    # ---------- who is calling ----------
    def ours(self, host):
        """Only an IP address or this PC's own name. Any other name could be a website pointing itself at this PC."""
        me = re.escape(socket.gethostname().split(".")[0])
        return bool(re.fullmatch(rf"(\d+(\.\d+){{3}}|localhost|{me}(\.(local|lan|home|home\.arpa|internal|localdomain))?):{self.port}", host or "", re.I))

    def dial(self, key, who):
        """Agree on a key with a page that has just opened"""
        now = time.monotonic()
        with self.lock:
            self.dialled = {k: v for k, v in self.dialled.items() if v[-1] > now - 10}
            for name, most in ((who, 10), ("", 60)):  # each takes a few milliseconds of work
                calls = self.dialled.setdefault(name, collections.deque([now - 99] * most, most))
                if calls[0] > now - 10:
                    return 429, {"error": "busy"}
                calls.append(now)
        line = Line(int(str(key)[:600], 16))
        with self.lock:
            while len(self.lines) >= 60:
                self.lines.pop(next((i for i, l in self.lines.items() if not l.paired), next(iter(self.lines))))
            self.lines[line.id] = line
        return 200, {"id": line.id, "key": f"{line.public:x}"}

    def listen(self, body):
        """A message on a private line: which page it wants, and the token of a paired phone"""
        with self.lock:
            line = self.lines.get(body["id"])
            if line:
                self.lines.move_to_end(line.id)
        if not line:
            return 409, {"error": "line"}

        def do(text):
            try:
                ask = json.loads(text)
                got = self.route(ask["path"], ask["token"], ask["body"])
            except BAD:
                got = 400, {"error": "bad request"}
            except Exception:  # answer anyway, or the phone would keep asking
                traceback.print_exc()
                got = 500, {"error": "Something went wrong on the TV."}
            line.paired |= got[0] == 200 and ask["path"] != "/pair"
            return got
        return line.answer(body["n"], body["data"], body["sign"], do)

    def route(self, path, token, body):
        """(status, answer) for one request. Everything a phone can reach is in here."""
        act = {"/pair": lambda: self.pair(body.get("code", "")), "/apps": self.apps, "/state": self.state, "/do": lambda: self.do(body)}.get(path)
        if not act:
            return 404, {"error": "not found"}
        if path != "/pair" and not self.known(token):
            return 401, {"error": "pair"}
        if path == "/do" and body == {"do": "leave"}:
            with self.lock:
                self.extras.settings.set("phones", [p for p in self.extras.settings.get("phones", []) if p != self.hash(token.encode())] or None)
            return 200, {"ok": True}
        return 200, act()

    # ---------- what a paired phone may see and do ----------
    def apps(self):
        """What this profile may open, without the pages that only make sense on the TV"""
        return [{k: a.get(k, "") for k in ("id", "name", "bg", "fg")} for a in self.extras.apps() if a.get("action") not in ("store", "games")]

    def state(self):
        def look():
            with self.looking:  # several phones asking at once cost one look
                if time.monotonic() > self.fresh:
                    self.seen, self.fresh = self.extras.glance(True), time.monotonic() + 1.5
        t = threading.Thread(target=look, daemon=True)
        t.start()
        t.join(1)  # the weather, for one, can take a while: what was seen before will do
        s, hub = self.seen, self.hub.state()
        return {"front": hub["front"], "name": self.hub.apps.get(hub["front"], {}).get("name", ""), "running": hub["running"], "error": hub["error"], "asleep": bool(self.hub.screen_off),
                "list": zlib.crc32(json.dumps(self.apps()).encode()),  # tells an open page when to ask for the apps again, such as for another profile
                "playing": s.get("playing"), "volume": s.get("volume"), "sleep": s.get("sleep", 0)}

    def do(self, body):
        if isinstance(body, list):  # what built up while the last request was on its way
            return [self.do(b) for b in body[:32]]
        kind, value = body.get("do"), body.get("value")
        if kind in ("volume", "media"):
            if kind == "media" and self.seen and not self.seen.get("playing"):
                self.state()  # it may have started since the last look
            if kind == "media" and self.seen and not self.seen.get("playing"):
                if value != "play-pause" or self.hub.pad_mode() not in ("keys", "web"):
                    return {"error": "Nothing is playing."}
                pad.inject([("tap", "KEY_SPACE")])  # a player that Linux doesn't know about
                return {"ok": True}
            self.fresh = 0
            return self.extras.post(kind, {"action": str(value)})
        if kind == "sleep":
            self.fresh = 0
            return self.extras.post("sleep", {"minutes": value})
        if kind == "sleep-now":  # what the timer does when it ends: pause, go home, screen off
            self.fresh = 0
            self.extras.post("sleep", {"minutes": 0})
            self.extras.sleep_now()
            return {"ok": True}
        if kind == "screen-off":  # music keeps playing
            return self.hub.power("screen-off")
        if kind == "ticket":
            return self.ticket()
        if kind == "close":
            return self.hub.close(str(value))
        asleep = self.hub.screen_off
        out = self.press(kind, value, body, asleep)
        if "error" not in out:
            self.hub.wake()
        return out

    def press(self, kind, value, body, asleep):
        if asleep:
            pad.inject([("tap", "KEY_LEFTSHIFT")])  # ends the TV's screen saver without doing anything else
        if kind == "key" and value in KEYS:
            if value == "back" and self.hub.pad_mode() == "mouse":
                actions = [("tap", "KEY_BACK")]  # as on the controller: browsers and folders go back a page
            else:
                actions = [("tap", KEYS[value])]
        elif kind == "move":
            x, y = (max(-3000, min(3000, int(v))) for v in value)
            actions = [("rel", "REL_X", x), ("rel", "REL_Y", y)]
        elif kind == "scroll":
            actions = [("rel", "REL_WHEEL", max(-30, min(30, int(value))))]
        elif kind == "glide":  # two fingers: both ways, in 120ths of a notch
            x, y = (max(-3600, min(3600, int(v))) for v in value)
            actions = [("rel", name, v) for name, v in (("REL_HWHEEL_HI_RES", x), ("REL_WHEEL_HI_RES", y)) if v]
        elif kind == "text":
            return self.type(str(value)[:200], max(0, min(200, int(body.get("back") or 0))))
        elif kind == "home":
            return self.hub.home()
        elif kind == "open":
            return self.hub.open(str(value))
        elif kind == "search":
            was = self.hub.state()["front"]
            self.hub.home()
            if was:
                time.sleep(.6)  # until the home screen is in front
            pad.inject([("tap", "KEY_LEFTSHIFT"), ("tap", "KEY_ESC"), ("tap", "KEY_SLASH")])  # wake up, close what's open, search
            time.sleep(.15)
            return self.type(str(value or "")[:60])
        else:
            return {"error": "Unknown command."}
        if not asleep:  # a press in the dark only wakes the TV
            pad.inject(actions)
        return {"ok": True}

    @staticmethod
    def type(text, back=0):
        """Deletes, then types. In small bites, because Linux drops keys that arrive faster than an app reads them."""
        taps = [[("tap", "KEY_BACKSPACE")]] * back + [pad.typing(c) for c in text]
        for at in range(0, len(taps), 6):
            if at:
                time.sleep(.012)
            pad.inject([a for t in taps[at:at + 6] for a in t])
        return {"ok": True, "skipped": "".join(dict.fromkeys(c for c in text if not pad.typing(c)))}


BAD = (ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError)


class Web(ThreadingHTTPServer):
    """Keeps strangers from using up the connections that paired phones need"""
    daemon_threads, request_queue_size, MOST = True, 32, 48

    def __init__(self, *args):
        self.guard, self.calls = threading.Lock(), {}  # connection -> is it a paired phone?
        super().__init__(*args)

    def verify_request(self, request, client):
        return not ipaddress.ip_address(client[0]).is_global  # home networks and Tailscale, never the internet

    def process_request(self, request, client):
        with self.guard:
            if len(self.calls) >= self.MOST:
                self.cut(next((c for c, paired in self.calls.items() if not paired), next(iter(self.calls))))
            self.calls[request] = False
        super().process_request(request, client)

    def shutdown_request(self, request):
        with self.guard:
            self.calls.pop(request, None)
        super().shutdown_request(request)

    def cut(self, request):
        self.calls.pop(request, None)
        try:
            request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # it left by itself

    def hang_up(self):
        with self.guard:
            for request in list(self.calls):
                self.cut(request)

    def handle_error(self, request, client):
        if not isinstance(sys.exc_info()[1], OSError):  # phones come and go
            super().handle_error(request, client)


class Reader(io.BufferedReader):
    left = 0

    def readline(self, limit=-1):
        line = super().readline(min(limit, self.left) if limit >= 0 else self.left)
        self.left -= len(line)
        return line


def make_handler(remote):
    class Handler(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 60
        disable_nagle_algorithm, wbufsize = True, -1  # an answer leaves at once, in one piece

        def setup(self):
            super().setup()
            self.rfile = Reader(self.rfile.detach())

        def handle_one_request(self):
            self.rfile.left = 16000  # for all headers together
            super().handle_one_request()

        def parse_request(self):
            ok = super().parse_request()
            if ok and self.rfile.left <= 0:
                self.send_error(431, "too big")
                return False
            return ok

        def version_string(self):
            return "Duskbox"

        def log_message(self, *a):
            pass

        def send_error(self, code, message=None, explain=None):
            self.refuse({"error": str(message or "not allowed").lower()}, code)

        def reply(self, body, code=200, kind="application/json", policy="default-src 'none'"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
                         ("Cross-Origin-Resource-Policy", "same-origin"), ("Content-Security-Policy", policy + "; frame-ancestors 'none'")):
                self.send_header(k, v)
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)

        def refuse(self, body, code):
            """Close too: what is left unread of this request must not be taken for the next one"""
            self.close_connection = True
            self.reply(body, code)

        def welcome(self):
            """Not for other websites open on the phone, whichever way they come in"""
            host, origin = self.headers.get("Host"), self.headers.get("Origin")
            if not remote.ours(host) or (origin is not None and origin.lower() != f"http://{host}".lower()):
                self.refuse({"error": "Use the address shown on the TV."}, 403)
            elif remote.leaving:
                self.refuse({"error": "off"}, 410)
            else:
                return True

        def plain(self, path, body=None):
            """Codes and tokens in the open are only for this PC itself. Phones use a private line."""
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                return 404, {"error": "Reload this page."}
            return remote.route(path, (self.headers.get("Authorization") or "").removeprefix("Bearer "), body)

        def do_GET(self):
            if not self.welcome():
                return
            path = self.path.split("?")[0]
            if path == "/manifest.webmanifest":
                return self.reply(MANIFEST, kind="application/manifest+json")
            if path in FILES:
                name, kind = FILES[path]
                try:
                    data = (HERE / name).read_bytes()
                except OSError:
                    return self.reply({"error": "not found"}, 404)
                return self.reply(data, kind=kind, policy=policy(data) if path == "/" else "default-src 'none'")
            body, code = ({"error": "not found"}, 404) if path not in ("/apps", "/state") else self.plain(path)[::-1]
            self.reply(body, code)

        def do_POST(self):
            if not self.welcome():
                return
            size = self.headers.get("Content-Length", "")
            if not re.fullmatch("[0-9]{1,5}", size) or "Transfer-Encoding" in self.headers:
                return self.refuse({"error": "bad request"}, 400)
            if int(size) > 8192:
                return self.refuse({"error": "too big"}, 413)
            try:
                body = json.loads(self.rfile.read(int(size)) or "{}")
                if self.path == "/dial":
                    code, got = remote.dial(body["key"], self.client_address[0])
                elif self.path == "/line":
                    code, got = remote.listen(body)
                    line = remote.lines.get(body["id"])
                    if code == 200 and line and line.paired:
                        with self.server.guard:
                            if self.connection in self.server.calls:
                                self.server.calls[self.connection] = True
                else:
                    code, got = self.plain(self.path, body)
            except BAD:
                code, got = 400, {"error": "bad request"}
            self.reply(got, code)

    return Handler


def policy(page):
    """Only the page's own script may run, and only this PC can be reached"""
    script = re.search(rb"<script>(.*)</script>", page, re.S)
    allowed = base64.b64encode(hashlib.sha256(script[1] if script else b"").digest()).decode()
    return f"default-src 'none'; script-src 'sha256-{allowed}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'"
