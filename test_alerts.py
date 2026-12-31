"""Tests for phone alerts, against a pretend ntfy server on this computer, and for the performance overlay. Run with: python3 -m unittest"""
import json, re, socket, tempfile, threading, time, types, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
import alerts, extras, server, steam, system
from alerts import WEEK, Alerts, clean_server

NOON, HOUR = time.mktime((2026, 3, 2, 12, 0, 0, 0, 0, -1)), 3600
ALL = [f"{start}Anna's films" if start.endswith("-") else start for k in alerts.KINDS for start in k[0]]


def notice(i):
    return {"id": i, "title": "Storage on Anna's films", "text": "Anna's films on 192.168.1.20 has /home/anna/secret.txt"}


class Ntfy:
    """Answers like ntfy, or the way a test asks it to"""

    def __init__(self, test):
        self.got, self.answer = [], None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fake.got.append((self.path, json.loads(body)))
                code, headers, out = fake.answer or (200, {}, json.dumps({"id": "x", "event": "message", "topic": json.loads(body)["topic"]}).encode())
                self.send_response(code)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(out)

            def do_GET(self):
                fake.got.append((self.path, None))
                self.send_response(200)
                self.end_headers()

        self.web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        test.addCleanup(self.web.server_close)
        test.addCleanup(self.web.shutdown)
        self.url = f"http://127.0.0.1:{self.web.server_port}"

    def titles(self):
        out = [b["title"] for _, b in self.got]
        self.got.clear()
        return out


class AlertsTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file, self.ntfy = Path(d.name) / "settings.json", Ntfy(self)
        p = mock.patch.object(alerts, "log")
        p.start()
        self.addCleanup(p.stop)
        self.health = types.SimpleNamespace(notices=[])
        self.start()
        self.a.settings.set("alerts", {"on": True, "server": self.ntfy.url, "topic": "a-secret-name"})
        self.now, self.up = NOON, 1000

    def start(self):
        """As after a restart: only the settings file is left"""
        self.a = Alerts(extras.Settings(self.file), self.health)

    def after(self, seconds, *ids):
        """What arrives when so much later these notices are there"""
        self.now, self.up = self.now + seconds, self.up + seconds
        self.health.notices = [notice(i) for i in ids]
        self.a.step(self.now, self.up)
        return self.ntfy.titles()

    def test_off_until_turned_on(self):
        self.a.settings.set("alerts", None)
        self.assertEqual(self.after(0, *ALL), [])
        self.assertEqual((self.a.status()["on"], self.a.status()["topic"]), (False, ""))
        self.assertIn("error", self.a.act("test"))
        self.assertEqual(self.ntfy.got, [])

    def test_in_the_language_of_the_first_profile(self):
        for k in alerts.KINDS:
            self.assertLessEqual({k[1], k[2]}, set(alerts.TEXTS))
        self.a.settings.set("language", "de")
        self.assertEqual(self.after(0, "disk-System"), ["Der Speicher ist fast voll"])
        self.after(WEEK, "disk-System")
        self.a.settings.set("language", "es")
        self.after(WEEK, "disk-System")
        self.a.act("test")
        self.assertEqual([(b["title"], b["message"]) for _, b in self.ntfy.got], [("Duskbox llega a tu móvil", "Esto es una prueba. Aquí te llega un aviso cuando algo necesita atención.")])
        self.ntfy.got.clear()
        self.a.settings.set("language", "fr")
        self.assertEqual(self.after(60, "disk-System", "jellyfin"), ["Jellyfin isn't answering"])

    def test_late_and_again_in_german(self):
        self.a.settings.set("language", "de")
        self.ntfy.answer = 500, {}, "{}".encode()
        self.after(0, "disk-System")
        self.ntfy.answer = None
        self.ntfy.got.clear()
        self.health.notices = []
        self.a.step(self.now + 2 * HOUR, self.up + 2 * HOUR)
        self.assertRegex(self.ntfy.got[0][1]["message"], r"^Der TV zeigt, welches Laufwerk es ist\. Bemerkt am \d\d\.\d\d\. um \d\d:\d\d\. Es scheint jetzt vorbei zu sein\.$")
        self.ntfy.got.clear()
        for days in (0, 7):
            self.health.notices = [notice("jellyfin")]
            self.a.step(self.now + 2 * HOUR + days * 24 * HOUR, self.up + 2 * HOUR + days * 24 * HOUR)
        self.assertTrue(self.ntfy.got[-1][1]["message"].startswith("Noch nicht gelöst. Deine Mediathek"))

    def test_each_problem_once(self):
        self.assertEqual(self.after(0, "disk-System"), ["Storage is almost full"])
        for _ in range(100):
            self.assertEqual(self.after(60, "disk-System"), [])
        self.assertEqual(self.after(60, "disk-System", "jellyfin"), ["Jellyfin isn't answering"])
        self.start()
        self.assertEqual(self.after(60, "disk-System", "jellyfin"), [])

    def test_two_signs_of_one_problem_are_one_message(self):
        self.assertEqual(self.after(0, "drive-X", "care-Films", "backup", "backup-damaged"), ["A drive is reporting errors", "The backup needs a look"])
        self.assertEqual(self.after(60, "drive-X", "care-Films", "care-Photos"), ["A drive is reporting errors"])

    def test_again_after_a_week_or_when_it_returns(self):
        self.after(0, "jellyfin")
        self.assertEqual(self.after(WEEK - 60, "jellyfin"), [])
        self.assertEqual(self.after(60, "jellyfin"), ["Jellyfin isn't answering"])
        self.assertEqual(self.after(60, "jellyfin"), [])
        self.after(60), self.after(600)
        self.assertEqual(self.after(60, "jellyfin"), [])  # only away for a moment
        self.after(60), self.after(25 * HOUR)
        self.assertEqual(self.after(60, "jellyfin"), ["Jellyfin isn't answering"])

    def test_what_comes_and_goes_is_told_once_a_day(self):
        sent = self.after(0, "heat-cpu")
        for _ in range(11):  # hot for a while, then two hours fine, for almost a day
            sent += self.after(300, "heat-cpu") + self.after(60) + self.after(2 * HOUR)
        self.assertEqual(sent, ["The PC is running very hot"])
        self.now, self.up = self.now + 2 * HOUR, self.up + 2 * HOUR
        self.health.notices = [notice("heat-cpu")]
        self.a.step(self.now, self.up)
        self.assertIn("It happened again. ", self.ntfy.got[-1][1]["message"])
        self.assertEqual(self.ntfy.titles(), ["The PC is running very hot"])
        self.assertEqual(self.after(600, "heat-cpu"), [])
        self.after(60)
        self.after(25 * HOUR)
        self.assertEqual(self.a.settings.get("alerts-told"), {})
        self.after(0, "closed-Films"), self.after(60), self.after(HOUR)
        self.assertEqual(self.after(60, "closed-Films"), ["A drive is missing or broken"])  # a drive is never held back

    def test_a_restart_is_not_a_solution(self):
        self.after(0, "drive-X")
        for _ in range(3):  # drives are only looked at ten minutes after the start
            self.start()
            self.up = 0
            self.assertEqual(self.after(60) + self.after(600) + self.after(60, "drive-X"), [])
        self.assertEqual(self.after(60) + self.after(7 * HOUR) + self.after(60, "drive-X"), [])  # one look that failed
        self.after(60), self.after(13 * HOUR)
        self.assertEqual(self.after(60, "drive-X"), ["A drive is reporting errors"])

    def test_the_internet_is_away(self):
        real = self.ntfy.url
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]  # closed again, so nobody listens there
        self.a.settings.set("alerts", {"on": True, "server": f"http://127.0.0.1:{port}", "topic": "a-secret-name"})
        with mock.patch.object(alerts, "send", side_effect=alerts.send) as send:
            for _ in range(120):
                self.after(60, "disk-System", "backup")
            self.assertLess(send.call_count, 12)  # less and less often
        self.assertIn("internet", self.a.status()["problem"])
        self.after(60)  # one is even solved by then
        self.after(2 * HOUR, "backup")
        self.start()
        self.assertEqual(self.a.status()["waiting"], 2)
        self.a.settings.set("alerts", {"on": True, "server": real, "topic": "a-secret-name"})
        self.a.step(self.now, self.up)
        texts = {b["title"]: b["message"] for _, b in self.ntfy.got}
        self.assertEqual(set(texts), {"The backup needs a look", "Storage is almost full"})
        self.assertIn("02 Mar at 12:01, and it seems to be over", texts["Storage is almost full"])
        self.assertNotIn("over now", texts["The backup needs a look"])
        self.ntfy.titles()
        self.assertEqual(self.after(60, "backup"), [])
        self.assertEqual((self.a.status()["waiting"], self.a.status()["problem"]), (0, ""))

    def test_quiet_at_night(self):
        self.assertEqual(self.after(11 * HOUR, "disk-System", "heat-CPU", "backup"), [])  # 23:00
        self.assertEqual(self.after(60, "disk-System", "closed-Films", "drive-X", "backup"), ["A drive is reporting errors", "A drive is missing or broken"])
        self.assertEqual(self.after(8 * HOUR, "disk-System"), [])
        self.assertEqual(self.after(HOUR, "disk-System"), ["The backup needs a look", "Storage is almost full", "The PC is running very hot"])
        self.assertEqual([alerts.night(NOON + h * HOUR) for h in (9, 10, 19, 20)], [False, True, True, False])

    def test_no_personal_details(self):
        self.after(0)
        self.health.notices = [notice(i) for i in ALL]
        self.a.step(self.now, self.up)
        self.assertEqual(len(self.ntfy.got), len(alerts.KINDS))
        self.a.step(self.now + WEEK, self.up + WEEK)
        self.a.act("test")
        self.assertEqual(len(self.ntfy.got), 2 * len(alerts.KINDS) + 1)
        for path, body in self.ntfy.got:
            self.assertEqual(path, "/")  # the secret name isn't in the address
            self.assertEqual(set(body), {"topic", "title", "message", "priority", "tags"})
            self.assertNotRegex(json.dumps(body), re.compile(r"anna|films|secret\.txt|/home|\d+\.\d+\.\d+|" + re.escape(socket.gethostname()), re.I))
            self.assertLess(len(body["message"]), 300)

    def test_only_the_important_ones(self):
        self.assertEqual(self.after(0, "restart", "update", "something-new"), [])
        u = system.Updates(Path("/nonexistent"), auto=lambda: True)
        u.checked, u.wait_until = 0, 100
        self.assertEqual(alerts.kind(u.news(10)["id"])[1], "Duskbox couldn't update itself")

    def test_every_kind_exists_in_the_notices(self):
        source = (server.HERE / "system.py").read_text()
        for start in (s for k in alerts.KINDS for s in k[0]):
            self.assertRegex(source, f'"id": f?"{start}')

    def test_not_followed_elsewhere(self):
        other = Ntfy(self)
        for code in (301, 302, 303, 307, 308):
            self.ntfy.answer = code, {"Location": other.url + "/"}, b""
            self.assertIn("another address", self.a.act("test")["error"])
            self.a.retry()
            self.after(60, "jellyfin")
        self.assertEqual(other.got, [])
        self.assertEqual(self.a.status()["waiting"], 1)  # and it isn't taken for sent
        self.ntfy.answer = None
        self.a.retry()
        self.assertEqual(self.after(60, "jellyfin"), ["Jellyfin isn't answering"])

    def test_answers_that_are_no_answer(self):
        for answer, word in (((200, {}, b"<html>Welcome to the hotel"), "ntfy server"), ((200, {}, b"[]"), "ntfy server"), ((200, {}, b'{"event":"message","topic":"other"}'), "ntfy server"),
                             ((403, {}, b""), "sign in"), ((429, {}, b""), "later"), ((500, {}, b""), "500")):
            self.ntfy.answer = answer
            self.assertIn(word, self.a.act("test")["error"])
        self.a.retry()
        self.after(0, "jellyfin")
        self.assertEqual(self.a.status()["waiting"], 1)

    def test_server_addresses(self):
        for typed, want in (("ntfy.example.com", "https://ntfy.example.com"), (" HTTPS://Ntfy.Example.com:8443/ ", "https://ntfy.example.com:8443"), ("192.168.1.20:8080", "http://192.168.1.20:8080"),
                            ("nas.local", "http://nas.local"), ("http://nas", "http://nas"), ("100.100.1.2", "http://100.100.1.2"), ("https://10.0.0.2", "https://10.0.0.2")):
            self.assertEqual(clean_server(typed), want)
        for typed in ("", "http://ntfy.sh", "http://8.8.8.8", "file:///etc/passwd", "ftp://example.com", "https://me:pw@example.com", "example.com/topic", "example.com?x=1", "example.com#x", "a b.com",
                      "exa\nmple.com", "example.com:0", "example.com:99999", "example.com:", "a..b", "-a.com", "localhost", "x.localhost", "127.0.0.1:8484", "127.1", "0x7f.0.0.1", "2130706433", "0.0.0.0", "169.254.169.254",
                      "224.0.0.1", "[::1]", "::1", "https://https://a.com", "x" * 300, None, {}, []):
            with self.assertRaises(ValueError, msg=repr(typed)):
                clean_server(typed)
        before = dict(self.a.settings.get("alerts"))
        self.assertIn("https", self.a.act("server", "http://example.com")["error"])
        self.assertEqual(self.a.settings.get("alerts"), before)

    def test_turning_on_and_changing(self):
        self.a.settings.set("alerts", None)
        first = self.a.act("on")
        self.assertRegex(first["topic"], r"^[a-z2-9]{5}(-[a-z2-9]{5}){3}$")
        self.assertEqual((first["host"], first["own"]), ("ntfy.sh", False))
        second = self.a.act("new")
        self.assertNotEqual(first["topic"], second["topic"])
        own = self.a.act("server", "nas.local:8080")
        self.assertEqual((own["host"], own["own"]), ("http://nas.local:8080", True))
        self.assertNotEqual(own["topic"], second["topic"])  # the public server knew that one
        self.assertEqual(self.a.act("off")["topic"], "")
        self.assertEqual(self.a.act("on")["topic"], own["topic"])  # phones that had it still work
        self.assertEqual(self.a.act("server", "")["host"], "ntfy.sh")
        self.assertIn("error", self.a.act("nonsense"))
        self.assertEqual(self.ntfy.got, [])

    def test_the_link_in_the_code(self):
        with mock.patch.object(alerts, "quiet", side_effect=lambda *a: a[-1]):
            self.assertTrue(self.a.status()["qr"].endswith("/a-secret-name?display=Duskbox&secure=false"))
            self.a.settings.set("alerts", {"on": True, "topic": "x"})
            self.assertEqual(self.a.status()["qr"], "ntfy://ntfy.sh/x?display=Duskbox")

    def test_turned_off_while_sending(self):
        with mock.patch.object(alerts, "send", side_effect=lambda *a: self.a.act("off") and ""):
            self.after(0, "jellyfin")
        self.assertIsNone(self.a.settings.get("alerts-told"))

    def test_a_full_drive_or_a_mistake_stops_nothing(self):
        with mock.patch.object(Path, "replace", side_effect=OSError("No space left")):
            self.assertEqual(self.after(0, "disk-System"), ["Storage is almost full"])
            self.assertEqual(self.after(60, "disk-System"), [])
        turns = []

        def step(*a):
            turns.append(a)
            self.a.wake.set()
            if len(turns) == 3:
                raise SystemExit  # ends the thread
            raise RuntimeError
        self.a.step = step
        self.a.wake.set()
        t = threading.Thread(target=self.a.run, daemon=True)
        t.start()
        t.join(5)
        self.assertEqual(len(turns), 3)

    def test_a_slow_server_doesnt_hold_up_the_page(self):
        hold, asked = threading.Event(), threading.Event()
        self.addCleanup(hold.set)
        self.health.notices = [notice("jellyfin")]
        with mock.patch.object(alerts, "send", side_effect=lambda *a: asked.set() or hold.wait(10) and ""):
            t = threading.Thread(target=self.a.step, args=(self.now, self.up))
            t.start()
            self.assertTrue(asked.wait(5))
            began = time.monotonic()
            self.a.status(), self.a.act("new")
            self.assertLess(time.monotonic() - began, 1)
            hold.set()
            t.join(5)


class OverlayTest(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps(), True)
        self.x = server.Extras(self.hub, Path("/nonexistent"), lambda keep: None)
        self.hub.demo = False
        for target, name, new in ((self.x.settings, "path", None), (extras, "LAYER", Path(__file__)), (server, "process_table", lambda: {}), (server, "kwin", mock.Mock()), (server, "DATA", Path(tempfile.gettempdir()) / "duskbox-test")):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.started = []

        def popen(cmd, **how):
            self.started.append((cmd[0], how["env"]))
            return mock.Mock(pid=50, poll=lambda: None)
        p = mock.patch.object(server.subprocess, "Popen", popen)
        p.start()
        self.addCleanup(p.stop)

    def env(self, app):
        self.hub.running.clear()
        self.hub.open(app)
        return self.started[-1][1]

    def test_off_changes_nothing(self):
        self.assertIsNone(self.env("steam"))  # None: exactly the environment Duskbox has itself
        self.x.overlay("fps"), self.x.overlay("off")
        self.assertIsNone(self.env("steam"))
        self.assertIsNone(self.x.settings.get("overlay"))

    def test_choices(self):
        for choice, word in (("fps", "fps_only"), ("details", "gpu_temp")):
            self.assertEqual(self.x.overlay(choice)["now"], choice)
            for app in ("steam", "epic"):
                env = self.env(app)
                self.assertEqual(env["MANGOHUD"], "1")
                self.assertIn(word, env["MANGOHUD_CONFIG"])
                self.assertEqual({k: v for k, v in env.items() if not k.startswith("MANGOHUD")}, dict(server.os.environ))
            for app in ("jellyfin", "retroarch", "browser"):
                self.assertIsNone(self.env(app))
        self.assertIn("error", self.x.overlay("nonsense"))

    def test_what_is_open_has_to_restart(self):
        self.hub.open("steam")
        self.assertEqual(self.x.overlay()["late"], [])
        self.assertEqual(self.x.overlay("fps")["late"], [{"id": "steam", "name": "Steam"}])
        self.assertEqual(self.x.overlay("off")["late"], [])  # it never had it
        self.x.overlay("fps")
        self.env("steam")
        self.assertEqual(self.x.overlay()["late"], [])

    def test_not_installed(self):
        with mock.patch.object(extras, "LAYER", Path("/nonexistent")):
            self.assertIn("mangohud:i386", self.x.overlay("fps")["error"])
            self.assertEqual(self.x.overlay("off")["now"], "off")
        self.assertEqual(steam.OVERLAY["off"], {})


if __name__ == "__main__":
    unittest.main()
