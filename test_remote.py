"""The phone remote: pairing, the private line, what a phone may do, and what a stranger on the same Wi-Fi may not.
Run with: python3 -m unittest"""
import base64, collections, hashlib, hmac, http.client, json, random, re, secrets, shutil, socket, struct, subprocess, threading, time, unittest
from pathlib import Path
from unittest import mock
import pad, remote, server

PAGE = (server.HERE / "remote.html").read_text()
SCRIPT = re.search(r"<script>(.*)</script>", PAGE, re.S)[1]


class Phone:
    """The phone's side of the private line, written from its description rather than borrowed from the page"""

    def __init__(self, port, token=""):
        self.port, self.token, self.n, self.http = port, token, 0, None

    def raw(self, method, path, body=None, **headers):
        """(status, answer) over one connection that stays open, as a browser does"""
        self.http = self.http or http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.http.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        r = self.http.getresponse()
        data, self.headers = r.read(), r.headers
        return r.status, json.loads(data) if r.headers.get_content_type() == "application/json" else data

    def dial(self):
        mine = secrets.randbits(256)
        status, r = self.raw("POST", "/dial", json.dumps({"key": f"{pow(2, mine, remote.PRIME):x}"}))
        if status != 200:
            return status
        self.id, self.n = r["id"], 0
        shared = pow(int(r["key"], 16), mine, remote.PRIME).to_bytes(256, "big")
        self.key = lambda name: hmac.new(shared, name.encode(), hashlib.sha256).digest()
        return status

    def hide(self, who, n, data):
        blocks = [hmac.new(self.key(f"{who} hide"), f"{n}.{i}".encode(), hashlib.sha256).digest() for i in range(len(data) // 32 + 1)]
        return bytes(a ^ b for a, b in zip(data, b"".join(blocks)))

    def message(self, path, body, n=None):
        n = n or self.n + 1
        self.n = max(n, self.n)
        data = self.hide("phone", n, json.dumps({"path": path, "token": self.token, "body": body}).encode()).hex()
        return {"id": self.id, "n": n, "data": data, "sign": hmac.new(self.key("phone sign"), f"{n}.{data}".encode(), hashlib.sha256).hexdigest()}

    def send(self, message):
        status, r = self.raw("POST", "/line", json.dumps(message))
        if status != 200:
            return status, r
        assert r["sign"] == hmac.new(self.key("tv sign"), f"{message['n']}.{r['data']}".encode(), hashlib.sha256).hexdigest()
        return tuple(json.loads(self.hide("tv", message["n"], bytes.fromhex(r["data"]))))

    def ask(self, path, body=None):
        if not self.n:
            self.dial()
        return self.send(self.message(path, body))

    def do(self, what, value=None, **more):
        status, got = self.ask("/do", {"do": what, "value": value, **more})
        assert status == 200, (status, got)
        return got


class RemoteCase(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps(), True)
        self.x = server.Extras(self.hub, Path("/nonexistent"), lambda keep: None)
        serve = remote.Web.serve_forever
        for p in (mock.patch.object(remote.Web, "serve_forever", lambda web: serve(web, .02)), mock.patch.object(pad, "inject", lambda actions: self.pressed.extend(actions))):
            p.start()
            self.addCleanup(p.stop)
        self.pressed = []
        self.r = remote.Remote(self.hub, self.x, lambda: "127.0.0.1", 0, host="127.0.0.1")
        self.shown = self.r.control("pair")
        self.addCleanup(self.r.stop)

    def phone(self, token=""):
        p = Phone(self.r.port, token)
        self.addCleanup(lambda: p.http and p.http.close())
        return p

    def paired(self):
        p = self.phone()
        self.r.control("pair")
        self.r.dialled.clear()
        p.token = p.ask("/pair", {"code": self.r.code})[1]["token"]
        return p

    def wrong(self):
        return "000000" if self.r.code != "000000" else "111111"

    def keys(self):
        got, self.pressed[:] = [a[1] for a in self.pressed if a[0] == "tap"], []
        return got


class PairingTest(RemoteCase):
    def test_pair_with_the_code(self):
        p = self.phone()
        self.assertEqual(p.ask("/apps")[0], 401)
        token = p.ask("/pair", {"code": self.shown["code"]})[1]["token"]
        p.token = token
        self.assertEqual(p.ask("/apps")[0], 200)
        self.assertNotIn(token, json.dumps(self.x.settings.data))  # only a hash is kept
        self.assertEqual(self.x.settings.get("phones"), [hashlib.sha256(token.encode()).hexdigest()])
        self.assertIn("error", self.phone().ask("/pair", {"code": self.shown["code"]})[1])  # each code works once
        self.assertEqual(self.r.control("pair")["phones"], 1)

    def test_the_qr_code_carries_a_long_secret(self):
        with mock.patch.object(remote, "quiet", return_value="<svg/>") as qr:
            url = self.r.control("pair")["url"]
        self.assertEqual(qr.call_args.args[-1], f"{url}#{self.r.secret}")
        self.assertGreaterEqual(len(self.r.secret), 22)
        self.assertRegex(self.r.secret, r"^[\w-]{6,64}$")  # what the page accepts
        secret = self.r.secret
        self.assertIn("token", self.phone().ask("/pair", {"code": secret})[1])
        self.assertIn("error", self.phone().ask("/pair", {"code": secret})[1])

    def test_codes_run_out(self):
        self.r.code_ends = time.monotonic() - 1
        for code in (self.r.code, self.r.secret):
            self.assertIn("TV first", self.phone().ask("/pair", {"code": code})[1]["error"])
        self.assertNotEqual(self.r.control("pair")["code"], self.shown["code"])

    def test_no_pairing_when_the_screen_is_closed(self):
        code, secret = self.r.code, self.r.secret
        self.r.control("close")
        for guess in (code, secret, "", "None", None):
            self.assertIn("error", self.phone().ask("/pair", {"code": guess})[1])

    def test_guessing(self):
        p, first = self.phone(), self.r.code
        for _ in range(5):
            self.assertIn("doesn't match", p.ask("/pair", {"code": self.wrong()})[1]["error"])
        self.assertEqual(len(self.r.wrong), 5)
        with mock.patch.object(remote.secrets, "randbelow", return_value=123456):  # 5 wrong tries: another code
            self.r.tries = 4
            p.ask("/pair", {"code": "000001"})
        self.assertEqual(self.r.code, "123456")
        self.assertNotEqual(first, "123456")
        for _ in range(20):
            p.ask("/pair", {"code": "000001"})
        # Now even the right code has to wait, whoever asks, or guessing could go on
        self.assertIn("Too many", p.ask("/pair", {"code": self.r.code})[1]["error"])
        self.assertIn("Too many", self.phone().ask("/pair", {"code": self.r.code})[1]["error"])
        # A stranger's guesses don't keep out someone who can see the TV
        self.assertIn("token", self.phone().ask("/pair", {"code": self.r.secret})[1])
        self.r.wrong = collections.deque([time.monotonic() - 601] * 20, 20)
        self.assertIn("token", self.phone().ask("/pair", {"code": self.r.code})[1])

    def test_only_ten_phones(self):
        first = self.paired()
        for _ in range(10):
            last = self.paired()
        self.assertEqual(len(self.x.settings.get("phones")), 10)
        self.assertEqual((first.ask("/apps")[0], last.ask("/apps")[0]), (401, 200))

    def test_forget(self):
        p = self.paired()
        ticket = p.do("ticket")["ticket"]
        self.r.control("forget")
        self.assertEqual(p.send(p.message("/apps", None))[0], 409)  # the line is cut too
        p.dial()
        self.assertEqual(p.ask("/apps")[0], 401)
        self.assertIn("error", p.ask("/pair", {"code": ticket})[1])

    def test_a_phone_can_disconnect_itself_only(self):
        a, b = self.paired(), self.paired()
        self.assertEqual(a.ask("/do", {"do": "leave"}), (200, {"ok": True}))
        self.assertEqual((a.ask("/apps")[0], b.ask("/apps")[0]), (401, 200))

    def test_ticket_for_the_home_screen_icon(self):
        p = self.paired()
        self.r.control("close")
        ticket = p.do("ticket")["ticket"]
        self.assertNotIn(ticket, repr(self.r.tickets))
        icon = self.phone()
        icon.token = icon.ask("/pair", {"code": ticket})[1]["token"]
        self.assertEqual((icon.ask("/apps")[0], p.ask("/apps")[0]), (200, 200))
        self.assertIn("error", self.phone().ask("/pair", {"code": ticket})[1])  # once
        ticket = p.do("ticket")["ticket"]
        self.r.tickets = {k: time.monotonic() - 1 for k in self.r.tickets}
        self.assertIn("error", self.phone().ask("/pair", {"code": ticket})[1])  # and not for long
        self.assertEqual(self.phone().ask("/do", {"do": "ticket"})[0], 401)

    def test_turned_off(self):
        p = self.paired()
        with mock.patch.object(remote.threading, "Timer") as timer:
            self.r.control("off")
        self.assertEqual(p.send(p.message("/do", {"do": "key", "value": "up"})), (410, {"error": "off"}))  # told why, but nothing works
        self.assertEqual(self.pressed, [])
        self.assertIsNone(self.x.settings.get("remote"))
        timer.call_args.args[1]()  # 4 seconds later
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", self.r.port), 1)

    def test_turned_off_and_on_again(self):
        p = self.paired()
        with mock.patch.object(remote.threading, "Timer") as timer:
            self.r.control("off")
            self.r.control("pair")
        timer.call_args.args[1]()  # too late: it is on again
        self.assertEqual(self.phone(p.token).ask("/apps")[0], 200)

    def test_settings_are_not_rewritten_while_the_code_shows(self):
        with mock.patch.object(self.x.settings, "set") as saved:
            self.r.control("pair")  # the TV asks every 3 seconds
        saved.assert_not_called()


class LineTest(RemoteCase):
    """Someone who can hear the Wi-Fi, but not the TV"""

    def test_the_prime(self):
        p = remote.PRIME
        self.assertEqual((p.bit_length(), pow(2, p - 1, p), pow(2, (p - 1) // 2, p)), (2048, 1, 1))
        self.assertEqual(hashlib.sha256(p.to_bytes(256, "big")).hexdigest()[:16], hashlib.sha256(int(re.search(r"PRIME=BigInt\('0x(\w+)'", SCRIPT)[1], 16).to_bytes(256, "big")).hexdigest()[:16])

    def test_nothing_readable_crosses_the_network(self):
        p, heard = self.phone(), []
        real = p.raw

        def listen(method, path, body=None, **k):
            got = real(method, path, body, **k)
            heard.append(f"{path} {body} {got}")
            return got
        p.raw = listen
        code = self.r.code
        p.token = p.ask("/pair", {"code": code})[1]["token"]
        p.do("text", "hunter2")
        p.do("open", "netflix")
        p.ask("/apps")
        heard = "\n".join(heard)
        for secret in (code, p.token, "hunter2", "netflix", "Netflix", "text"):
            self.assertNotIn(secret, heard)
            self.assertNotIn(secret.encode().hex(), heard)

    def test_replay(self):
        p = self.paired()
        m = p.message("/do", {"do": "key", "value": "up"})
        first = p.send(m)
        self.assertEqual(p.send(m), first)  # the phone may ask again when an answer got lost
        self.assertEqual(self.phone().raw("POST", "/line", json.dumps(m))[0], 200)  # someone else learns only what they heard
        self.assertEqual(self.keys(), ["KEY_UP"])  # and it counts once
        for _ in range(40):
            p.do("key", "down")
        self.keys()
        self.assertEqual(p.send(m)[0], 409)  # long gone
        p2 = self.phone(p.token)
        p2.dial()
        self.assertEqual(self.phone().raw("POST", "/line", json.dumps({**m, "id": p2.id}))[0], 409)  # nor on another line
        self.assertEqual(self.keys(), [])

    def test_messages_in_flight_together(self):
        p = self.paired()
        a, b = p.message("/do", {"do": "key", "value": "up"}), p.message("/do", {"do": "key", "value": "down"})
        self.assertEqual((p.send(b)[0], p.send(a)[0]), (200, 200))
        self.assertEqual(self.keys(), ["KEY_DOWN", "KEY_UP"])

    def test_still_busy(self):
        p, go = self.paired(), threading.Event()
        m = p.message("/do", {"do": "open", "value": "steam"})
        with mock.patch.object(self.hub, "open", side_effect=lambda i: go.wait(5) and {"ok": True}) as opened:
            t = threading.Thread(target=lambda: self.phone().raw("POST", "/line", json.dumps(m)))
            t.start()
            time.sleep(.2)
            self.assertEqual(p.send(m), (425, {"error": "busy"}))
            go.set()
            t.join()
            self.assertEqual(p.send(m), (200, {"ok": True}))
        opened.assert_called_once()

    def test_changed_messages(self):
        p = self.paired()
        good = p.message("/do", {"do": "key", "value": "up"})
        flip = lambda s, i: s[:i] + ("0" if s[i] != "0" else "1") + s[i + 1:]
        for bad in ({"data": flip(good["data"], 40)}, {"n": good["n"] + 1}, {"sign": flip(good["sign"], 0)}, {"sign": ""}, {"sign": None}, {"sign": "é"},
                    {"id": "0" * 16}, {"id": None}, {"id": []}, {"n": True}, {"n": -1}, {"n": "1"}, {"n": 1e999}, {"data": None}, {"data": "zz"}):
            self.assertIn(p.raw("POST", "/line", json.dumps({**good, **bad}))[0], (400, 409), bad)
        self.assertEqual(self.keys(), [])
        self.assertEqual(p.send(good)[0], 200)  # and none of that broke the line

    def test_bad_keys(self):
        for key in ("0", "1", f"{remote.PRIME - 1:x}", f"{remote.PRIME:x}", f"{remote.PRIME + 1:x}", "", "zz", "-5", None, [], "f" * 5000):
            self.assertEqual(self.phone().raw("POST", "/dial", json.dumps({"key": key}))[0], 400, str(key)[:9])
            self.r.dialled.clear()

    def test_dialling_all_day(self):
        p = self.paired()
        got = [self.phone().dial() for _ in range(15)]
        self.assertEqual((got[0], got[-1]), (200, 429))
        self.assertEqual(p.ask("/apps")[0], 200)  # an open page doesn't notice
        for n in range(200):
            self.r.dial("abcdef", f"10.0.{n // 250}.{n % 250}")
        self.assertLessEqual(len(self.r.lines), 60)
        self.assertEqual(p.ask("/apps")[0], 200)

    def test_an_error_on_the_tv_is_an_answer(self):
        p = self.paired()
        with mock.patch.object(self.hub, "open", side_effect=RuntimeError), mock.patch.object(remote.traceback, "print_exc"):
            self.assertEqual(p.ask("/do", {"do": "open", "value": "steam"}), (500, {"error": "Something went wrong on the TV."}))
        self.assertEqual(p.ask("/apps")[0], 200)


class StrangerTest(RemoteCase):
    """Someone on the same Wi-Fi who shouldn't have control"""

    def send(self, data, wait=3):
        """Raw bytes in, whatever comes back out"""
        with socket.create_connection(("127.0.0.1", self.r.port), wait) as s:
            s.sendall(data)
            out = b""
            try:
                while got := s.recv(65536):
                    out += got
            except TimeoutError:
                out += b"[still open]"
            except ConnectionError:
                pass
            return out

    def test_what_a_visitor_can_see(self):
        p = self.phone()
        for path in ("/apps", "/state"):
            self.assertEqual((p.raw("GET", path)[0], p.ask(path)), (401, (401, {"error": "pair"})))
        for body in ({"do": "home"}, {"do": "key", "value": "up"}, {"do": "leave"}, [], None, "x"):
            self.assertEqual(p.ask("/do", body)[0], 401)
        for path in ("/api/power", "/api/open", "/api/state", "/server.py", "/settings.json", "/../server.py", "/..%2fserver.py", "//etc/passwd", "/icons/", "/icon-180.png/../remote.py",
                     "/remote.html", "/apps.json", "/%2e%2e/remote.py"):
            self.assertEqual((p.raw("GET", path)[0], p.raw("POST", path, "{}")[0], p.ask(path)[0]), (404, 404, 404), path)
        seen = str([p.raw("GET", path) for path in ("/", "/manifest.webmanifest")]) + str(p.headers.items())
        host = socket.gethostname().split(".")[0]  # a short one, such as Mac, can be an ordinary word of the page
        for name in filter(None, (host if len(host) > 6 else "", "Python", "BaseHTTP", str(server.HERE))):
            self.assertNotIn(name, seen)
        self.assertEqual(self.pressed, [])

    def test_codes_and_tokens_in_the_open(self):
        """They work only from this PC itself; from the network, only on a private line"""
        token = self.paired().token
        head = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.phone().raw("GET", "/apps", **head)[0], 200)
        real = remote.Web.get_request
        with mock.patch.object(remote.Web, "get_request", lambda web: (real(web)[0], ("192.168.1.50", 5555))):
            p = self.phone(token)
            self.assertEqual(p.raw("GET", "/apps", **head), (404, {"error": "Reload this page."}))
            self.r.control("pair")
            self.assertEqual(p.raw("POST", "/pair", json.dumps({"code": self.r.code}))[0], 404)
            self.assertEqual(p.raw("POST", "/do", '{"do":"home"}', **head)[0], 404)
            self.assertEqual(p.ask("/apps")[0], 200)

    def test_only_from_the_home_network(self):
        real = remote.Web.get_request
        for address, let_in in (("192.168.1.50", 1), ("10.0.0.7", 1), ("172.20.1.1", 1), ("100.101.102.103", 1), ("169.254.3.4", 1), ("8.8.8.8", 0), ("203.0.114.9", 0)):
            with mock.patch.object(remote.Web, "get_request", lambda web: (real(web)[0], (address, 5555))):
                self.assertEqual(b"200 OK" in self.send(f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{self.r.port}\r\nConnection: close\r\n\r\n".encode()), bool(let_in), address)

    def test_other_websites(self):
        """A bad page open on a paired phone, in either disguise: its own name, or a name pointed at this PC"""
        ours, get = f"127.0.0.1:{self.r.port}", lambda method="POST", path="/pair", body='{"code":"1"}', **h: self.phone().raw(method, path, body, **h)[0]
        with mock.patch.object(remote.socket, "gethostname", return_value="tv.example"):
            for host, code in ((ours, 200), (f"localhost:{self.r.port}", 200), (f"tv:{self.r.port}", 200), (f"TV.local:{self.r.port}", 200), (f"tv.lan:{self.r.port}", 200),
                               ("evil.example", 403), (f"evil.example:{self.r.port}", 403), (f"tv.evil.example:{self.r.port}", 403), (f"127.0.0.1.evil.example:{self.r.port}", 403),
                               (f"tvxlocal:{self.r.port}", 403), ("127.0.0.1", 403), ("127.0.0.1:1", 403), ("", 403)):
                self.assertEqual((get(Host=host), get("GET", "/", None, Host=host)), (code, code), host)
        for origin, code in ((f"http://{ours}", 200), ("https://evil.example", 403), ("null", 403), (f"https://{ours}", 403), (f"http://{ours}.evil.example", 403), ("", 403), ("http://127.0.0.1:8484", 403)):
            for path in ("/pair", "/dial", "/line", "/do"):
                self.assertEqual(get(path=path, Origin=origin) == 403, code == 403, (path, origin))
        self.assertIn(b" 501 ", self.send(f"OPTIONS /do HTTP/1.1\r\nHost: {ours}\r\nOrigin: https://evil.example\r\nAccess-Control-Request-Method: POST\r\n\r\n".encode()))
        p = self.phone()
        for path in ("/", "/logo.svg", "/apps", "/nope", "/manifest.webmanifest"):
            p.raw("GET", path)
            self.assertNotIn("Access-Control-Allow-Origin", p.headers)
            self.assertEqual((p.headers["X-Frame-Options"], p.headers["Cross-Origin-Resource-Policy"], p.headers["X-Content-Type-Options"]), ("DENY", "same-origin", "nosniff"))
            self.assertIn("frame-ancestors 'none'", p.headers["Content-Security-Policy"])

    def test_a_refused_request_cannot_hide_another(self):
        ours = f"127.0.0.1:{self.r.port}"
        inner = f"GET /logo.svg HTTP/1.1\r\nHost: {ours}\r\n\r\n"
        for head in (f"Host: {ours}\r\nOrigin: https://evil.example\r\nContent-Length: {len(inner)}", "Host: evil.example", f"Host: {ours}\r\nContent-Length: 9000", f"Host: {ours}\r\nContent-Length: ²",
                     f"Host: {ours}\r\nContent-Length: -1", f"Host: {ours}", f"Host: {ours}\r\nTransfer-Encoding: chunked\r\nContent-Length: 0"):
            got = self.send(f"POST /pair HTTP/1.1\r\n{head}\r\n\r\n{inner}".encode("latin-1"))
            self.assertEqual(got.count(b"HTTP/1.1 "), 1, head)
            self.assertNotIn(b"svg", got)
            self.assertNotIn(b"still open", got)

    def test_oversized_and_broken_requests(self):
        ours = f"Host: 127.0.0.1:{self.r.port}\r\n"
        self.assertIn(b" 413 ", self.send(f"POST /line HTTP/1.1\r\n{ours}Content-Length: 99999\r\n\r\n".encode()))
        self.assertNotIn(b"200 OK", self.send(b"GET /" + b"a" * 70000))
        self.assertIn(b" 431 ", self.send(f"GET / HTTP/1.1\r\n{ours}".encode() + b"X: " + b"a" * 17000 + b"\r\n\r\n"))
        self.assertIn(b" 431 ", self.send(f"GET / HTTP/1.1\r\n{ours}".encode() + b"".join(b"X%d: %s\r\n" % (i, b"a" * 400) for i in range(60)) + b"\r\n"))
        p = self.paired()
        for body in ("[" * 4000, "nope", "[]", "null", "1", '"x"', "{}", '{"code":{}}', '{"code":"\\ud800"}', '{"key":1}', '{"id":{}}'):
            for path in ("/line", "/dial", "/pair", "/do"):
                self.assertIn(p.raw("POST", path, body)[0], (200, 400, 401, 409, 429), (path, body[:9]))
        noise = random.Random(7)
        for _ in range(40):
            self.send(noise.randbytes(noise.randrange(1, 600)) + b"\r\n\r\n", .3)
        self.assertEqual(p.ask("/apps")[0], 200)

    def test_nothing_gets_into_the_headers(self):
        got = self.send(f"GET /%0d%0aSet-Cookie:x=1 HTTP/1.1\r\nHost: 127.0.0.1:{self.r.port}\r\nX: a\r\n b\r\nConnection: close\r\n\r\n".encode())
        self.assertNotIn(b"Set-Cookie", got)

    def test_hogging_connections(self):
        p = self.paired()
        p.ask("/apps")
        hogs = []
        self.addCleanup(lambda: [h.close() for h in hogs])
        for n in range(120):  # each says a little and then waits
            s = socket.create_connection(("127.0.0.1", self.r.port), 5)
            s.sendall(b"POST /line HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: 500\r\n\r\n{" % self.r.port if n % 2 else b"GET / HT")
            hogs.append(s)
        time.sleep(.2)
        was = p.http.sock
        start = time.monotonic()
        self.assertEqual(p.ask("/apps")[0], 200)  # a paired phone keeps its place
        self.assertIs(p.http.sock, was)
        self.assertEqual(self.paired().ask("/apps")[0], 200)  # and a new one gets in
        self.assertLess(time.monotonic() - start, 5)
        self.assertLessEqual(len(self.r.web.calls), remote.Web.MOST)
        self.assertLess(threading.active_count(), remote.Web.MOST + 20)


class CommandTest(RemoteCase):
    def setUp(self):
        super().setUp()
        self.p = self.paired()

    def test_keys_and_pointer(self):
        for name, key in remote.KEYS.items():
            self.assertEqual(self.p.do("key", name), {"ok": True})
            self.assertEqual(self.keys(), [key])
        self.p.do("move", [12, -7])
        self.p.do("move", [10**9, -10**9])
        self.p.do("scroll", 10**9)
        self.assertEqual(self.pressed, [("rel", "REL_X", 12), ("rel", "REL_Y", -7), ("rel", "REL_X", 3000), ("rel", "REL_Y", -3000), ("rel", "REL_WHEEL", 30)])

    def test_two_finger_scrolling(self):
        self.p.do("glide", [0, 35]), self.p.do("glide", [-20, 0]), self.p.do("glide", [10**9, -10**9]), self.p.do("glide", [0, 0])
        self.assertEqual(self.pressed, [("rel", "REL_WHEEL_HI_RES", 35), ("rel", "REL_HWHEEL_HI_RES", -20), ("rel", "REL_HWHEEL_HI_RES", 3600), ("rel", "REL_WHEEL_HI_RES", -3600)])
        self.assertEqual(self.p.ask("/do", {"do": "glide", "value": "x"})[0], 400)

    def test_every_key_exists_on_the_virtual_keyboard(self):
        source = (server.HERE / "pad.py").read_text().split("evdev.UInput(")[1]
        for key in {*remote.KEYS.values(), "KEY_BACK", "KEY_LEFTSHIFT", "KEY_BACKSPACE", "REL_WHEEL", "REL_WHEEL_HI_RES", "REL_HWHEEL_HI_RES"} - {"KEY_" + k for k in pad.PLAIN.values()}:
            self.assertIn(key, source)

    def test_out_of_reach(self):
        """No files, commands, settings or power, whatever is asked"""
        calls = []
        real = self.x.post
        with mock.patch.object(self.x, "post", lambda path, body: (calls.append((path, body)), real(path, body))[1]), mock.patch.object(self.hub, "power", side_effect=lambda a: calls.append(("power", a)) or {"ok": True}), \
                mock.patch.object(self.hub, "spawn") as spawn, mock.patch.object(self.x, "set_layout") as layout, mock.patch.object(self.x.settings, "set") as saved:
            for kind in ("power", "restart", "shutdown", "layout", "weather", "jellyfin", "output", "welcome", "bluetooth", "update", "game", "play", "remote", "forget", "off", "pair", "run", "cmd", "", None, 5, {}, ["key"]):
                for value in ("restart", "shutdown", "install", None):
                    self.assertEqual(self.p.ask("/do", {"do": kind, "value": value, "action": value, "id": value})[1], {"error": "Unknown command."}, kind)
            self.assertEqual(self.p.do("key", "KEY_POWER"), {"error": "Unknown command."})
            for value in ("../../bin/sh", "sh -c id", {"cmd": ["id"]}):
                self.p.do("open", value), self.p.do("close", value)
            for kind in ("screen-off", "sleep-now"):
                self.p.do(kind, "shutdown", action="shutdown")
            for value in ("shutdown", "restart", None, {"a": 1}):
                self.p.do("volume", value), self.p.do("media", value)
        self.assertEqual({c[1] for c in calls if c[0] == "power"}, {"screen-off"})
        self.assertLessEqual({c[0] for c in calls}, {"power", "volume", "media", "sleep"})
        spawn.assert_not_called(), layout.assert_not_called(), saved.assert_not_called()
        self.assertNotIn("KEY_POWER", str(self.pressed))

    def test_nonsense(self):
        for body in ({"do": "move", "value": "x"}, {"do": "move", "value": [1]}, {"do": "move", "value": [1, 2, 3]}, {"do": "move"}, {"do": "scroll", "value": "x"}, {"do": "move", "value": [float("inf"), 0]},
                     {"do": "text", "value": "a", "back": "x"}, {"do": "sleep", "value": "x"}, {"do": "sleep", "value": float("nan")}, [[[1]]], [None], "home"):
            self.assertEqual(self.p.ask("/do", body)[0], 400, body)
        self.assertEqual(self.p.ask("/apps")[0], 200)

    def test_a_batch_keeps_its_order(self):
        got = self.p.ask("/do", [{"do": "move", "value": [3, 4]}, {"do": "key", "value": "click"}, {"do": "nope"}, {"do": "text", "value": "a"}, {"do": "key", "value": "ok"}])[1]
        self.assertEqual(got, [{"ok": True}, {"ok": True}, {"error": "Unknown command."}, {"ok": True, "skipped": ""}, {"ok": True}])
        self.assertEqual([a[1] for a in self.pressed], ["REL_X", "REL_Y", "BTN_LEFT", "KEY_A", "KEY_ENTER"])
        self.assertEqual(len(self.p.ask("/do", [{"do": "key", "value": "up"}] * 99)[1]), 32)

    def test_typing(self):
        self.assertEqual(self.p.do("text", "he ", back=2), {"ok": True, "skipped": ""})  # "teh" became "the "
        self.assertEqual(self.keys(), ["KEY_BACKSPACE", "KEY_BACKSPACE", "KEY_H", "KEY_E", "KEY_SPACE"])
        self.assertEqual(self.p.do("text", "aéa😀é")["skipped"], "é😀")  # said, not silently dropped
        self.assertEqual(self.keys(), ["KEY_A", "KEY_A"])

    def test_long_text_comes_in_small_bites(self):
        """Linux keeps 64 events for a reader that is busy, and drops the rest"""
        bites = []
        with mock.patch.object(pad, "inject", bites.append):
            self.p.do("text", "A" * 200, back=200)
        self.assertEqual(sum(a == ("tap", "KEY_A") for b in bites for a in b), 200)
        self.assertLessEqual(max(sum(4 if a[0] == "tap" else 2 for a in b) for b in bites), 64)

    def test_back_goes_back_in_a_browser(self):
        self.hub.front = "browser"
        self.p.do("key", "back")
        self.hub.front = "netflix"
        self.p.do("key", "back")
        self.assertEqual(self.keys(), ["KEY_BACK", "KEY_ESC"])

    def test_play_without_a_known_player(self):
        with mock.patch.object(self.x, "glance", return_value={"playing": None, "volume": None, "sleep": 0}):
            self.p.ask("/state")
            for what in ("play-pause", "next", "previous"):
                self.assertEqual(self.p.do("media", what), {"error": "Nothing is playing."})
            self.hub.front = "netflix"
            self.assertEqual(self.p.do("media", "play-pause"), {"ok": True})
            self.assertEqual(self.p.do("media", "next"), {"error": "Nothing is playing."})
        self.assertEqual(self.keys(), ["KEY_SPACE"])
        self.r.fresh = 0  # music that has started since the phone last looked
        self.assertEqual(self.p.do("media", "next"), {"ok": True})

    def test_the_first_press_in_the_dark_only_wakes(self):
        self.hub.screen_off = True
        with mock.patch.object(self.hub, "wake", side_effect=lambda: setattr(self.hub, "screen_off", False)) as wake:
            self.p.do("volume", "up"), self.p.do("media", "next")  # music with the screen off
            wake.assert_not_called()
            self.assertTrue(self.p.ask("/state")[1]["asleep"])
            self.p.do("key", "ok")
            self.assertEqual(self.keys(), ["KEY_LEFTSHIFT"])
            self.p.do("key", "ok")
            self.assertEqual(self.keys(), ["KEY_ENTER"])
            self.hub.screen_off = True
            self.p.do("text", "a")
            self.assertEqual(self.keys(), ["KEY_LEFTSHIFT", "KEY_A"])

    def test_search(self):
        self.p.do("search", "dune")
        self.assertEqual(self.keys(), ["KEY_LEFTSHIFT", "KEY_ESC", "KEY_SLASH", "KEY_D", "KEY_U", "KEY_N", "KEY_E"])

    def test_sleep(self):
        self.p.do("sleep", 30)
        self.assertEqual(self.p.ask("/state")[1]["sleep"], 30)
        with mock.patch.object(self.x, "sleep_now") as now:
            self.p.do("sleep-now")
        now.assert_called_once()
        self.assertIsNone(self.x.timer)  # or the screen would go off again later
        self.assertEqual(self.p.ask("/state")[1]["sleep"], 0)

    def test_state(self):
        self.hub.front, self.hub.running = "netflix", {"netflix": 1}
        s = self.p.ask("/state")[1]
        self.assertEqual(s["name"], "Netflix")
        self.assertEqual((s["front"], s["running"], s["playing"]["title"], s["volume"]["level"], s["asleep"]), ("netflix", ["netflix"], "Clair de Lune", 45, False))
        self.assertEqual(self.p.do("volume", "up"), {"level": 50, "muted": False})
        self.assertEqual(self.p.ask("/state")[1]["volume"]["level"], 50)
        self.assertEqual(set(self.p.ask("/apps")[1][0]), {"id", "name", "bg", "fg"})

    def test_pages_of_the_tv_are_not_offered(self):
        ids = {a["id"] for a in self.p.ask("/apps")[1]}
        self.assertLessEqual({"netflix", "steam", "desktop"}, ids)
        for page in ("store", "allgames"):
            self.assertIn(page, self.hub.apps)
            self.assertNotIn(page, ids)

    def test_a_code_the_other_device_asks_for(self):
        got = self.p.do("open", "airplay")
        self.assertRegex(got["pin"], r"^\d{4}$")
        self.assertIn("Screen Mirroring", got["tip"])

    def test_the_list_of_apps_follows_the_profile(self):
        """And a kids profile opens from the phone only what its home screen shows"""
        everything = self.p.ask("/state")[1]["list"]
        self.assertEqual(self.p.ask("/state")[1]["list"], everything)
        with self.x.profiles.change() as data:
            data["list"].append({"id": "k1", "name": "Mia", "kid": True, "apps": ["netflix"], "minutes": 0})
            data["now"] = "k1"
        self.assertTrue(self.x.profiles.limited)
        self.assertNotEqual(self.p.ask("/state")[1]["list"], everything)
        self.assertEqual([a["id"] for a in self.p.ask("/apps")[1]], ["netflix"])
        shown = {a["id"] for a in self.x.apps()}
        for app in self.hub.apps:
            alone, batch = self.p.do("open", app), self.p.ask("/do", [{"do": "open", "value": app}])[1][0]
            self.assertEqual(("error" in alone, "error" in batch), (app not in shown,) * 2, app)
        with self.x.profiles.change() as data:
            data["locked"] = True  # nobody has been chosen yet
        self.assertEqual(self.p.ask("/apps")[1], [])
        self.assertEqual(self.p.do("open", "netflix"), {"error": "Choose who's watching on the TV first."})

    def test_looking_is_cheap(self):
        with mock.patch.object(self.x, "glance", wraps=self.x.glance) as glance:
            self.r.fresh = 0
            for p in [self.p, self.paired(), self.paired()] * 3:
                p.ask("/state")
        self.assertEqual(glance.call_count, 1)

    def test_a_slow_look_holds_nothing_up(self):
        self.p.ask("/state")
        self.r.fresh, slow = 0, lambda full: time.sleep(4)
        with mock.patch.object(self.x, "glance", slow):
            start = time.monotonic()
            self.assertEqual(self.p.ask("/state")[1]["playing"]["title"], "Clair de Lune")
            self.assertLess(time.monotonic() - start, 3)

    def test_answers_leave_at_once(self):
        """Small answers held back by TCP would add up to 40 ms on Linux"""
        self.p.do("key", "up")
        for connection in list(self.r.web.calls):
            self.assertTrue(connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
        start = time.monotonic()
        for _ in range(50):
            self.p.do("key", "up")
        self.assertLess((time.monotonic() - start) / 50, .025)


class PageTest(RemoteCase):
    def test_only_its_own_script_may_run(self):
        p = self.phone()
        status, page = p.raw("GET", "/")
        self.assertEqual((status, page.decode()), (200, PAGE))
        rules = p.headers["Content-Security-Policy"]
        self.assertIn(f"script-src 'sha256-{base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()}'", rules)
        self.assertTrue(rules.startswith("default-src 'none'"))
        self.assertEqual(p.headers["Cache-Control"], "no-store")
        self.assertEqual(p.raw("GET", "/?from=icon")[0], 200)

    def test_nothing_comes_from_the_internet(self):
        self.assertEqual(re.findall(r"https?://[^\s'\"`]+", PAGE), [])
        for bad in ("innerHTML", "insertAdjacentHTML", "document.write", "eval(", " onclick=\"", "javascript:"):  # titles and names from elsewhere stay text
            self.assertNotIn(bad, PAGE)

    def test_nothing_that_needs_encryption(self):
        """Missing on pages that come over plain HTTP, so they would work on this PC and fail on every phone"""
        for missing in ("crypto.subtle", "randomUUID", "serviceWorker", "wakeLock", "navigator.clipboard"):
            self.assertNotIn(missing, SCRIPT)

    def test_installing(self):
        p = self.phone()
        status, data = p.raw("GET", "/manifest.webmanifest")
        self.assertEqual((status, p.headers["Content-Type"]), (200, "application/manifest+json"))
        manifest = json.loads(data)
        self.assertNotIn("start_url", manifest)
        icons = [(i["src"], int(i["sizes"].split("x")[0])) for i in manifest["icons"]] + [("/icon-180.png", 180)]
        for path, size in icons:
            status, data = p.raw("GET", path)
            self.assertEqual((status, p.headers["Content-Type"], data[:4], struct.unpack(">II", data[16:24])), (200, "image/png", b"\x89PNG", (size, size)))
        with mock.patch.object(remote, "HERE", Path("/nonexistent")):
            self.assertEqual(p.raw("GET", "/icon-180.png")[0], 404)  # an older install.sh doesn't copy them

    def test_ids(self):
        ids = re.findall(r'\bid="([\w-]+)"', PAGE)
        self.assertEqual(len(ids), len(set(ids)))
        for used in set(re.findall(r"\$\('#([\w-]+)", SCRIPT)) | set(re.findall(r'href="#([\w-]+)"', PAGE)):
            self.assertIn(used, ids)


@unittest.skipUnless(shutil.which("node"), "needs node")
class ScriptTest(unittest.TestCase):
    """The page's own code, run outside the page"""
    LINE = re.search(r"// -+ a private line -+\n(.*?)// -+ end of the private line", SCRIPT, re.S)[1]
    TYPING = re.search(r"\nconst change=.*?\nconst note=", SCRIPT, re.S)[0].removesuffix("const note=")

    def node(self, code):
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_it_parses(self):
        self.assertEqual(self.node(f"new Function({json.dumps(SCRIPT)});console.log(1)"), 1)

    def test_hashes(self):
        texts = [b"", b"abc", *(bytes(range(n % 256)) * (n // 256 + 1) for n in (1, 55, 56, 57, 63, 64, 65, 119, 120, 128, 1000))]
        got = self.node(self.LINE + f"console.log(JSON.stringify({json.dumps([list(t) for t in texts])}.map(t=>hex(sha256(Uint8Array.from(t))))))")
        self.assertEqual(got, [hashlib.sha256(t).hexdigest() for t in texts])
        # RFC 4231, cases 1, 2 and 6
        cases = [("0b" * 20, "Hi There"), (b"Jefe".hex(), "what do ya want for nothing?"), ("aa" * 131, "Test Using Larger Than Block-Size Key - Hash Key First")]
        got = self.node(self.LINE + f"console.log(JSON.stringify({json.dumps(cases)}.map(([k,t])=>hex(hmac(unhex(k),t)).slice(0,16))))")
        self.assertEqual(got, ["b0344c61d8db3853", "5bdcc146bf60754e", "60e431591ee0b67f"])

    def test_both_ends_understand_each_other(self):
        for _ in range(4):
            mine = secrets.randbits(256)
            line = remote.Line(pow(2, mine, remote.PRIME))
            answer = {"é": "😀 " * 90, "n": [1, None]}
            open_ = f"const l=makeLine({json.dumps(line.id)},power(BigInt({json.dumps(hex(line.public))}),BigInt({json.dumps(hex(mine))})));"
            sent = self.node(self.LINE + open_ + "console.log(JSON.stringify([seal(l,{do:'ünï',body:[1,2]}),seal(l,{do:'x'}),power(2n,5n).toString()]))")
            said = json.loads(sent[0]["text"])
            status, got = line.answer(said["n"], said["data"], said["sign"], lambda text: (json.loads(text), answer))
            self.assertEqual((status, sent[2], len(sent[0]["text"])), (200, "32", len(sent[1]["text"])))  # a letter and a button look alike
            back = self.node(self.LINE + open_ + f"console.log(JSON.stringify(unseal(l,1,{json.dumps(got)})))")
            self.assertEqual(back, [{"do": "ünï", "body": [1, 2]}, answer])
            bad = {**got, "data": got["data"][:-1] + ("0" if got["data"][-1] != "0" else "1")}
            self.assertEqual(self.node(self.LINE + open_ + f"try{{unseal(l,1,{json.dumps(bad)});console.log(0)}}catch{{console.log(1)}}"), 1)

    def test_only_the_difference_is_typed(self):
        steps = [["", "t", "te", "teh", "the "], ["", "hello wrld", "hello world"], ["abc", ""], ["same", "same"], ["", "The TV"], ["a" * 5, "a" * 9, "a" * 2], ["the quick", "The quick brown"]]
        got = self.node(self.TYPING + f"console.log(JSON.stringify({json.dumps(steps)}.map(s=>s.slice(1).map((w,i)=>change(s[i],w)))))")
        for words, changes in zip(steps, got):
            tv = words[0]
            for want, c in zip(words[1:], changes):
                tv = tv[:len(tv) - c["back"]] + c["text"]
                self.assertEqual(tv, want)
        self.assertEqual(got[0][3], {"back": 2, "text": "he "})

    def test_what_the_tv_can_type(self):
        every = "".join(map(chr, range(32, 127)))
        self.assertEqual([c for c in every if not pad.typing(c)], [])
        cases = {every: (every, {}), "“It’s” – ok…": ("\"It's\" - ok...", {}), "Amélie": ("Amelie", {"é": "e"}), "Ame\u0301lie": ("Amelie", {"é": "e"}), "Straße Øl": ("Strasse Ol", {"ß": "ss", "Ø": "O"}),
                 "ok👍🏽": ("ok", {"👍": ""}), "日本": ("", {"日": "", "本": ""}), "£5": ("5", {"£": ""}), "a\u00a0b": ("a b", {})}
        got = self.node(self.TYPING + f"console.log(JSON.stringify({json.dumps(list(cases))}.map(t=>{{const p=plain(t);return [p.text,Object.fromEntries(p.odd)]}})))")
        for (text, want), have in zip(cases.items(), got):
            self.assertEqual(tuple(have), want, text)


class Words(unittest.TestCase):
    """The page in German and Spanish"""
    TABLE = json.loads(re.search(r"const WORDS=(\{.*?\n?\});\n", SCRIPT, re.S)[1])

    def test_every_error_text_is_translated(self):
        code = (server.HERE / "remote.py").read_text()
        sent = re.findall(r'"error": "([^"]+)"', code)
        self.assertGreater(len(sent), 5)
        self.assertEqual([s for s in sent if s not in self.TABLE and not re.fullmatch("line|pair|off|busy|too big", s)], [])  # the rest are codes, which the page never shows
        self.assertEqual(re.findall(r'"error": f"([^"]+)"', code), ["The remote couldn't start: {err.strerror}"])  # only the TV's own settings show this one

    def test_what_the_tv_says_about_apps(self):
        code = (server.HERE / "server.py").read_text()
        about = code[code.index("    def open(self"):code.index("    def home(self")] + "".join(re.findall(r".*self\.error = .*", code))
        said = [re.sub(r"\{.*?\}", "{}", t) for t in re.findall(r'(?:"error": |self\.error = |else )f?"([^"]{9,})"', about)] + re.findall(r'return "([A-Z][^"]+)"', (server.HERE / "profiles.py").read_text().split("def refuse")[1].split("def allows")[0])
        self.assertGreater(len(said), 8)
        self.assertEqual([t for t in said if t not in self.TABLE], [])

    def test_the_page_is_translated(self):
        body = re.sub(r"<(style|script)>.*?</\1>", "", PAGE, flags=re.S)
        texts = {t.strip() for t in re.findall(r">([^<>]+)<", body)} | set(re.findall(r'(?:aria-label|placeholder)="([^"]+)"', body))
        self.assertEqual(sorted(t for t in texts if re.search("[a-z]{2}", t) and t not in self.TABLE and t != "Duskbox"), [])
        self.assertEqual([t for q, t in re.findall(r"""\btr\((['"])(.*?)\1[,)]""", SCRIPT) if t not in self.TABLE], [])
        for text, both in self.TABLE.items():
            self.assertEqual([w.count("{}") for w in both], [text.count("{}")] * 2, text)
            self.assertTrue(all(both), text)


if __name__ == "__main__":
    unittest.main()
