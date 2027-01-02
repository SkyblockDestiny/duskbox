"""The home page for phones and computers: who gets an answer, what is in it, its limits, and turning it on and off.
Run with: python3 -m unittest"""
import html.parser, json, re, socket, subprocess, tempfile, threading, time, types, unittest
from pathlib import Path
from unittest import mock
import extras, homepage, server

HERE = Path(__file__).resolve().parent
NAME = "quietfox"  # what this PC is called in here


def setUpModule():
    p = mock.patch("socket.gethostname", return_value=NAME + ".example")
    p.start()
    unittest.addModuleCleanup(p.stop)


class SiteCase(unittest.TestCase):
    def setUp(self):
        self.asked = []
        self.site = homepage.Site(socket.create_server(("127.0.0.1", 0)), lambda at: self.asked.append(at) or homepage.pretend(at))
        self.port = self.site.server_port
        threading.Thread(target=self.site.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)

    def raw(self, data, timeout=8):
        """Everything that comes back until the connection closes"""
        with socket.create_connection(("127.0.0.1", self.port), timeout) as s:
            out = b""
            try:
                s.sendall(data)
                while more := s.recv(65536):
                    out += more
            except ConnectionError:
                pass
            return out

    def ask(self, path="/", method="GET", host=None, extra=""):
        head, _, body = self.raw(f"{method} {path} HTTP/1.1\r\nHost: {host or f'127.0.0.1:{self.port}'}\r\n{extra}\r\n".encode()).decode().partition("\r\n\r\n")
        first, *lines = head.split("\r\n")
        return int(first.split()[1]), dict(line.lower().split(": ", 1) for line in lines), body


class AnswerTest(SiteCase):
    def test_the_page_lists_what_there_is(self):
        code, _, page = self.ask()
        self.assertEqual(code, 200)
        me = "127.0.0.1"
        self.assertIn(f'<a href="http://{me}:8096/">', page)
        self.assertIn(f'<a href="http://{me}:8485/">', page)
        self.assertNotIn(":9925", page)  # doesn't answer, so no link
        self.assertNotIn(":8384", page)  # only opens on the PC itself
        self.assertIn(rf"\\{me}<", page)
        self.assertIn(f"smb://{me}<", page)
        self.assertNotRegex(page, "%(host|pc)%|<!--")

    def test_the_address_is_the_one_the_visitor_used(self):
        page = self.ask(host=f"{NAME}.local:{self.port}")[2]
        self.assertIn(f"smb://{NAME}.local<", page)
        self.assertIn(rf"\\{NAME}<", page)
        self.assertNotIn(NAME, self.ask()[2])  # someone who only has the number doesn't learn the name

    def test_headers(self):
        for path in "/", "/nothing":
            h = self.ask(path)[1]
            self.assertEqual((h["x-content-type-options"], h["x-frame-options"], h["cache-control"], h["referrer-policy"], h["cross-origin-resource-policy"], h["connection"], h["server"]),
                             ("nosniff", "deny", "no-store", "no-referrer", "same-origin", "close", "duskbox"))
            self.assertIn("default-src 'none'", h["content-security-policy"])
            self.assertIn("frame-ancestors 'none'", h["content-security-policy"])
            self.assertFalse({"set-cookie", "access-control-allow-origin"} & set(h))
        rules = self.ask()[1]["content-security-policy"]
        self.assertNotIn("unsafe", rules)
        self.assertIn("form-action 'none'", rules)

    def test_only_one_address_and_nothing_to_send(self):
        for path in ("/homepage.html", "/../server.py", "/%2e%2e/etc/passwd", "/api/state", "/index.html", "/favicon.ico", "http://evil.example/"):
            self.assertEqual(self.ask(path)[0], 404, path)
        for method in ("POST", "PUT", "DELETE", "OPTIONS", "TRACE", "CONNECT", "PATCH"):
            self.assertEqual(self.ask(method=method)[0], 501, method)
        self.assertEqual(self.asked, [])
        self.assertNotRegex((HERE / "homepage.html").read_text(), r"<(form|button|input|iframe|img)|fetch\(|cookie|Storage")

    def test_head(self):
        code, h, body = self.ask(method="HEAD")
        self.assertEqual((code, body), (200, ""))
        self.assertGreater(int(h["content-length"]), 1000)

    def test_other_websites_cannot_use_it(self):
        good = ("127.0.0.1", "192.168.1.20", "localhost", NAME, NAME.upper() + ".LOCAL", NAME + "-2.local", NAME + ".home.arpa")
        for host in good:
            self.assertEqual(self.ask(host=f"{host}:{self.port}")[0], 200, host)
            self.assertEqual(self.ask(host=host)[0], 403, host)  # another port than ours
        for host in ("evil.example", NAME + ".evil.example", "evil.local", "127.0.0.1.evil.example", "127.0.0.1\"><script>", "x@127.0.0.1", "1.2.3", "[::1]", "\u0661.1.1.1"):
            code, _, body = self.ask(host=f"{host}:{self.port}")
            self.assertEqual(code, 403, host)
            self.assertNotIn(host, body)
        self.assertTrue(self.raw(b"GET / HTTP/1.1\r\n\r\n").startswith(b"HTTP/1.0 403"))
        self.assertEqual(self.ask(extra="Origin: http://evil.example\r\n")[0], 403)
        self.site.server_port = 80
        self.assertEqual([self.site.ours(h) for h in ("10.0.0.2", "10.0.0.2:80", "10.0.0.2:81", "10.0.0.2\n")], ["10.0.0.2", "10.0.0.2", None, None])

    def test_only_home_networks(self):
        for ip, ok in (("192.168.1.5", 1), ("10.1.2.3", 1), ("172.16.0.1", 1), ("172.31.255.1", 1), ("100.100.1.1", 1), ("169.254.3.4", 1), ("127.0.0.1", 1),
                       ("172.32.0.1", 0), ("8.8.8.8", 0), ("100.128.0.1", 0), ("192.169.0.1", 0), ("203.0.113.9", 0)):
            self.assertEqual(self.site.verify_request(None, (ip, 1)), bool(ok), ip)
        with mock.patch.object(homepage, "NETS", []):
            self.assertEqual(self.raw(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"), b"")

    def test_many_visits_cost_one_look(self):
        threads = [threading.Thread(target=self.ask) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.asked, ["127.0.0.1"])


class LimitTest(SiteCase):
    def test_big_requests(self):
        self.assertEqual(self.ask(extra=f"Cookie: {'x' * 9000}\r\n")[0], 200)  # cookies of other apps on this PC come along
        for data in (b"GET / HTTP/1.1\r\n" + b"A: " + b"x" * 60000 + b"\r\n\r\n", b"GET / HTTP/1.1\r\n" + b"A: b\r\n" * 9000 + b"\r\n", b"GET /" + b"x" * 60000 + b" HTTP/1.1\r\n\r\n"):
            self.assertNotIn(b" 200 ", self.raw(data)[:20])
        self.assertEqual(self.ask()[0], 200)

    def test_nonsense(self):
        for data in (b"\r\n\r\n", b"\0\1\2\3\r\n\r\n", b"GET\r\n\r\n", b"GET / HTTP/9.9\r\n\r\n", b"GET / HTTP/1.1\r\nHost\r\n\r\n", b"\x16\x03\x01\x02\x00\x01\x00\x01\xfc\r\n", b"GET /\r\n\r\n"):
            self.assertNotIn(b" 200 ", self.raw(data)[:20], data)
        self.assertEqual(self.ask()[0], 200)

    def test_one_request_for_each_connection(self):
        one = f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nConnection: keep-alive\r\n\r\n".encode()
        self.assertEqual(self.raw(one * 3).count(b"HTTP/1.0 200"), 1)

    def hold(self, n):
        out = [socket.create_connection(("127.0.0.1", self.port), 5) for _ in range(n)]
        for s in out:
            self.addCleanup(s.close)
        return out

    def until(self, good):
        end = time.monotonic() + 5
        while not good() and time.monotonic() < end:
            time.sleep(.01)
        self.assertTrue(good())

    def closed(self, s):
        try:
            return s.recv(1) == b""
        except ConnectionError:
            return True

    def test_one_device_cannot_take_every_connection(self):
        held = self.hold(homepage.EACH)
        self.until(lambda: len(self.site.calls) == homepage.EACH)
        self.assertTrue(self.closed(self.hold(1)[0]))
        held[0].close()
        self.until(lambda: len(self.site.calls) < homepage.EACH)
        self.assertEqual(self.ask()[0], 200)

    def test_the_oldest_makes_room(self):
        with mock.patch.object(homepage, "MOST", 3):
            held = self.hold(3)
            self.until(lambda: len(self.site.calls) == 3)
            self.assertEqual(self.ask()[0], 200)
            self.assertTrue(self.closed(held[0]))

    def test_slow_senders_are_cut_off(self):
        with mock.patch.object(homepage, "LONGEST", .3):
            s, began = self.hold(1)[0], time.monotonic()
            try:
                while time.monotonic() - began < 5:  # always something new, so waiting for silence would never end it
                    s.sendall(b"G")
                    time.sleep(.02)
            except OSError:
                pass
        self.assertLess(time.monotonic() - began, 3)

    def test_it_stops_itself_when_nobody_visits(self):
        with mock.patch.object(homepage, "IDLE", .1), mock.patch.object(self.site, "shutdown") as stop:
            time.sleep(.3)
            stop.assert_not_called()  # only when systemd started it
            self.site.idle = True
            self.until(lambda: stop.called)
            stop.assert_called_once()


class LookTest(unittest.TestCase):
    def listen(self, answer):
        s = socket.create_server(("127.0.0.1", 0))
        s.settimeout(.05)
        self.addCleanup(s.close)
        done = threading.Event()

        def serve():
            while not done.is_set():
                try:
                    c, _ = s.accept()
                except TimeoutError:
                    continue
                with c:
                    c.recv(100)
                    if answer:
                        c.sendall(answer)
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)  # before the socket closes: Linux gives its number to the next one, and this would answer there
        self.addCleanup(done.set)
        return s.getsockname()[1]

    def test_what_answers(self):
        web, silent = self.listen(b"HTTP/1.1 403 No\r\n\r\n"), self.listen(b"")
        with socket.create_server(("127.0.0.1", 0)) as s:
            closed = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(homepage, SERVED=Path(d), JELLYFIN=web, FILES=closed, REMOTE=closed):
            for key, text in {"kavita": json.dumps({"name": "Sam's secrets", "port": silent}), "immich": json.dumps({"port": closed}), "mealie": "{", "linkding": '{"port": "1"}', "freshrss": '{"port": 0}', "samsthing": '{"name": "x", "port": 5}'}.items():
                (Path(d) / key).mkdir()
                (Path(d) / key / "duskbox.json").write_text(text)
                (Path(d) / key / "password").write_text("hunter22")
            seen = homepage.look("127.0.0.1")
            self.assertEqual(seen, {"apps": [("jellyfin", web, "on"), ("immich", closed, "off"), ("kavita", silent, "off")], "files": False, "remote": False})
            page = homepage.render(homepage.template(), seen, "10.0.0.2").decode()
            for private in ("Sam", "samsthing", "hunter22", "Shared folders", "Phone remote", "family", NAME):
                self.assertNotIn(private, page)
            with mock.patch.object(homepage, "opens", lambda port, at="": False):  # it answers here, but not on the network
                self.assertEqual(homepage.look("192.168.1.20")["apps"][0], ("jellyfin", web, "here"))

    def test_the_names_and_ports_are_those_of_the_installer(self):
        got = subprocess.run(["bash", "-c", 'source ./apps.sh; for n in "${names[@]}"; do about "$n"; echo "$n|$title"; done'], cwd=HERE, capture_output=True, text=True, check=True).stdout.split("\n")[:-1]
        self.assertEqual({k: v[0] for k, v in homepage.APPS.items()}, dict(line.split("|") for line in got))
        self.assertEqual(homepage.REMOTE, __import__("remote").PORT)

    def test_every_app_has_an_icon_and_a_colour(self):
        text = homepage.template()
        for key in ["jellyfin", *homepage.APPS]:
            self.assertIn(f'<symbol id="{key}"', text)
            self.assertIn(f".{key}{{--tint:", text)
        self.assertEqual(set(re.findall(r"https?://[^\s'\"<]+", text)) - {"http://www.w3.org/2000/svg", "http://%host%:8485/"}, set())


class AwayTest(unittest.TestCase):
    """Tailscale, from what it says about itself"""

    def look(self, status, unit="inactive"):
        import extras
        from types import SimpleNamespace as S
        said = lambda *a, **k: json.dumps(status) if a[0] == "tailscale" else unit if a[0] == "systemctl" else "<svg/>"
        with mock.patch.object(extras, "quiet", said), mock.patch.object(extras.shutil, "which", lambda n: "/usr/bin/" + n):
            return extras.Extras.away(S(hub=S(demo=False)))

    def test_states(self):
        url = "https://login.tailscale.com/a/123"
        self.assertEqual(self.look({"BackendState": "NeedsLogin", "AuthURL": url}, "active"), {"state": "signin", "url": url, "qr": "<svg/>"})
        self.assertEqual(self.look({"BackendState": "NeedsLogin", "AuthURL": "javascript:x"}, "active"), {"state": "starting"})
        for state, unit, want in (("NeedsLogin", "inactive", "off"), ("Stopped", "inactive", "off"), ("Starting", "inactive", "starting"), ("NeedsMachineAuth", "active", "approve"), ("", "inactive", "off")):
            self.assertEqual(self.look({"BackendState": state}, unit)["state"], want)
        on = self.look({"BackendState": "Running", "TailscaleIPs": ["fd7a::1", "100.64.1.2"], "Self": {"DNSName": "duskbox.tail1.ts.net.", "KeyExpiry": "2027-06-01T10:00:00Z"}})
        self.assertEqual((on["state"], on["address"], on["name"], on["expires"]), ("on", "100.64.1.2", "duskbox.tail1.ts.net", 1811844000))
        self.assertEqual(self.look({"BackendState": "Running", "TailscaleIPs": None, "Self": {}})["expires"], 0)


class SwitchTest(unittest.TestCase):
    """Turning it on and off, with a pretend systemctl"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.units, self.did, self.active, self.fail = Path(d.name), [], True, ()
        self.taken = set()
        for p in (mock.patch.object(homepage, "UNITS", self.units), mock.patch.object(homepage, "systemctl", self.systemctl), mock.patch.object(homepage, "free", lambda port: port not in self.taken)):
            p.start()
            self.addCleanup(p.stop)

    def systemctl(self, *args):
        self.did.append(args)
        return types.SimpleNamespace(returncode=int(args[0] == "enable" and self.port() in self.fail), stdout="active\n" if self.active else "failed\n")

    def port(self):
        return int(homepage.status().split()[1]) if args_exist(self.units) else 0

    def test_on_and_off(self):
        self.assertEqual(homepage.status(), "off")
        homepage.turn_on()
        self.assertEqual(homepage.status(), "on 80")
        self.assertIn(("enable", "--now", "duskbox-homepage.socket"), self.did)
        self.assertEqual({f.name: f.stat().st_mode & 0o777 for f in self.units.iterdir()}, {"duskbox-homepage.socket": 0o644, "duskbox-homepage.service": 0o644})
        self.active = False
        self.assertEqual(homepage.status(), "stuck 80")
        self.did.clear()
        homepage.turn_off()
        self.assertEqual((homepage.status(), list(self.units.iterdir())), ("off", []))
        self.assertEqual(self.did[:2], [("disable", "--now", "duskbox-homepage.socket"), ("stop", "duskbox-homepage.service")])  # the port closes, and visits end

    def test_another_port_when_80_is_taken(self):
        self.taken = {80}
        homepage.turn_on()
        self.assertEqual(homepage.status(), "on 8486")

    def test_another_port_when_systemd_cannot_have_80(self):
        self.fail = (80,)
        homepage.turn_on()
        self.assertEqual(homepage.status(), "on 8486")

    def test_nothing_stays_behind_when_it_cannot_start(self):
        self.taken = {80, 8486}
        self.assertRaises(SystemExit, homepage.turn_on)
        self.assertEqual(list(self.units.iterdir()), [])

    def test_it_runs_as_nobody(self):
        for line in ("DynamicUser=yes", "ProtectHome=yes", "ProtectSystem=strict", "CapabilityBoundingSet=", "NoNewPrivileges=yes", "IPAddressDeny=any"):
            self.assertIn(f"\n{line}\n", homepage.SERVICE)
        self.assertIn("\nIPAddressDeny=any\n", homepage.SOCKET)
        self.assertNotIn("User=root", homepage.SERVICE)

    def test_only_root_and_only_these_words(self):
        with mock.patch.object(homepage.os, "geteuid", return_value=1000):
            for args in (["on"], ["off"], ["on", "81"], [], ["serve"], ["x"]):
                self.assertRaises(SystemExit, homepage.main, args)
        self.assertEqual(self.did, [])


def args_exist(units):
    return (units / "duskbox-homepage.socket").exists()


class FreeTest(unittest.TestCase):
    def test_a_taken_port_is_noticed(self):
        with socket.create_server(("0.0.0.0", 0)) as s:
            port = s.getsockname()[1]
            self.assertFalse(homepage.free(port))
        self.assertTrue(homepage.free(port))


class SettingTest(unittest.TestCase):
    """What the TV shows, and asks the tool to do"""

    def make(self, demo=False, said=("off",)):
        hub = server.Hub(server.load_apps(), demo)
        with tempfile.TemporaryDirectory() as d:
            x = extras.Extras(hub, Path(d), lambda keep: None)
        x.address, self.ran, said = lambda: "192.168.1.20", [], list(said)

        def quiet(*cmd, timeout=5):
            self.ran.append(cmd)
            return "<svg/>" if cmd[0] == "qrencode" else said.pop(0) if cmd[-1] == "status" else ""
        p = mock.patch.object(extras, "quiet", quiet)
        p.start()
        self.addCleanup(p.stop)
        return x

    def test_on(self):
        x = self.make(said=["on 80", "on 8486"])
        r = x.post("homepage", {"action": "on"})
        self.assertEqual(self.ran[0], ("sudo", "-n", homepage.TOOL, "on"))
        self.assertEqual((r["name"], r["address"], r["qr"]), (f"http://{NAME}.local", "http://192.168.1.20", "<svg/>"))
        self.assertEqual(self.ran[-1][-1], "http://192.168.1.20/")
        self.assertEqual(x.get("homepage", {})["address"], "http://192.168.1.20:8486")

    def test_troubles(self):
        x = self.make(said=["", "stuck 80", "off", "on 80"])
        self.assertIn("installer", x.get("homepage", {})["error"])
        self.assertEqual(x.get("homepage", {}), {"state": "stuck"})
        self.assertIn("error", x.post("homepage", {"action": "on"}))
        self.assertIn("error", x.post("homepage", {"action": "off"}))
        self.ran.clear()
        self.assertIn("error", x.post("homepage", {"action": "serve"}))
        self.assertEqual(self.ran, [])

    def test_kids_cannot_change_it(self):
        x = self.make()
        with mock.patch.object(type(x.profiles), "limited", True):
            self.assertIn("error", x.post("homepage", {"action": "on"}))
            self.assertIn("error", x.get("homepage", {}))
        self.assertEqual(self.ran, [])

    def test_demo_changes_nothing(self):
        x = self.make(demo=True)
        self.assertEqual(x.get("homepage", {}), {"state": "off"})
        self.assertEqual(x.post("homepage", {"action": "on"})["name"], "http://duskbox.local")
        self.assertEqual(x.post("homepage", {"action": "off"}), {"state": "off"})
        self.assertFalse([c for c in self.ran if c[0] != "qrencode"])


class LanguageCase(unittest.TestCase):
    def test_every_text_is_in_german_and_spanish(self):
        template = homepage.template()
        words = json.loads(re.search(r"const words=(\{.*?\n\});", template, re.S)[1])
        apps = [(key, 1, state) for key in ("jellyfin", *homepage.APPS) for state in ("on", "off", "here")]
        page = homepage.render(template, {"apps": apps, "files": True, "remote": True}, "192.168.1.20").decode()
        texts, skip, own = set(), [], []

        class Texts(html.parser.HTMLParser):
            def handle_starttag(self, tag, attrs):
                has = dict(attrs)
                if "data-de" in has or "data-es" in has:
                    own.append((has.get("data-de"), has.get("data-es")))
                    skip.append(tag)
                elif tag in ("script", "style", "code"):
                    skip.append(tag)

            def handle_endtag(self, tag):
                if skip and skip[-1] == tag:
                    skip.pop()

            def handle_data(self, data):
                if not skip and data.strip():
                    texts.add(data)
        reader = Texts()
        reader.feed(page)
        reader.close()
        names = {"family", "Windows", "Mac", "Android", "Linux", "Jellyfin", *(name for name, _ in homepage.APPS.values())}
        self.assertEqual(texts - names, set(words))
        self.assertEqual(len(own), 3)
        for both in [*words.values(), *own]:
            self.assertTrue(len(both) == 2 and all(both), both)

    def test_script_is_sent_as_it_was_allowed(self):
        template, script = homepage.template(), r"<script>(.*?)</script>"
        page = homepage.render(template, homepage.pretend(""), "192.168.1.20").decode()
        self.assertEqual(re.search(script, page, re.S)[1], re.search(script, template, re.S)[1])
        self.assertIn('<html lang="en">', page)


if __name__ == "__main__":
    unittest.main()
