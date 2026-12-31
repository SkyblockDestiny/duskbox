"""Run with: python3 -m unittest"""
import errno, json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
import extras, pad, server
from pad import A, B, GUIDE, HATX, LX, SELECT, START, Mapper


class PadTest(unittest.TestCase):
    def mapper(self, mode):
        m = Mapper()
        m.set_mode(mode)
        return m

    def test_keys(self):
        m = self.mapper("keys")
        self.assertEqual(m.button(A, True, 0), [("key", "KEY_ENTER", 1)])
        self.assertEqual(m.button(A, False, 0), [("key", "KEY_ENTER", 0)])
        self.assertEqual(m.axis(HATX, 1), [("key", "KEY_RIGHT", 1)])
        self.assertEqual(m.axis(HATX, 0), [("key", "KEY_RIGHT", 0)])

    def test_native_sends_nothing(self):
        m = self.mapper("native")
        self.assertEqual(m.button(A, True, 0) + m.axis(LX, 1) + m.tick(1, .1), [])

    def test_button_held_across_a_switch_is_ignored(self):
        m = self.mapper("native")
        m.button(A, True, 0)
        self.assertEqual(m.set_mode("keys"), [])
        m.button(A, False, 0)
        self.assertEqual(m.button(A, True, 0), [("key", "KEY_ENTER", 1)])

    def test_stick_held_across_a_switch_is_ignored(self):
        m = self.mapper("native")
        m.axis(HATX, 1)
        self.assertEqual(m.set_mode("keys"), [])
        m.axis(HATX, 0)
        self.assertEqual(m.axis(HATX, 1), [("key", "KEY_RIGHT", 1)])

    def test_switch_releases_keys(self):
        m = self.mapper("keys")
        m.button(A, True, 0)
        self.assertEqual(m.set_mode("native"), [("key", "KEY_ENTER", 0)])

    def test_combo_goes_home_then_closes_once(self):
        m = self.mapper("native")
        m.button(SELECT, True, 0)
        m.button(START, True, 0)
        fired = [a for t in range(0, 50) for a in m.tick(t / 10, .1)]
        self.assertEqual(fired, [("home",), ("close",)])

    def test_start_alone_does_nothing(self):
        m = self.mapper("keys")
        self.assertEqual(m.button(START, True, 0) + m.tick(9, .1), [])

    def test_mouse(self):
        m = self.mapper("mouse")
        self.assertEqual(m.axis(LX, .1) + m.tick(0, .1), [])  # drift
        m.axis(LX, 1)
        self.assertTrue(m.busy)
        self.assertEqual(m.tick(0, .1), [("rel", "REL_X", 150)])
        self.assertEqual(m.button(B, True, 0), [])
        self.assertEqual(m.button(B, False, .1), [("tap", "KEY_BACK")])

    def test_guide(self):
        self.assertEqual(self.mapper("native").button(GUIDE, True, 0), [("guide",)])


    def test_web_mode(self):
        m = self.mapper("web")
        self.assertEqual(m.button(pad.Y, True, 0), [("key", "KEY_COMPOSE", 1)])
        self.assertEqual(m.axis(LX, 1), [("key", "KEY_RIGHT", 1)])
        m.axis(LX, 0)
        m.axis(pad.RX, 1)
        self.assertEqual(m.tick(0, .1), [("rel", "REL_X", 150)])


class HubTest(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps())
        self.hub.home_pid = 10
        self.table = {10: (1, 10)}
        self.modes = []
        self.proc = mock.Mock(pid=50)
        self.proc.poll.return_value = 0
        for target, new in (("process_table", lambda: self.table), ("pause_media", mock.Mock()),
                            ("kwin", lambda mode, *a, **k: self.modes.append(mode))):
            p = mock.patch.object(server, target, new)
            p.start()
            self.addCleanup(p.stop)
        self.hub.spawn = mock.Mock(return_value=self.proc)

    def start(self, app="jellyfin"):
        self.table.update({50: (10, 50), 51: (50, 50), 52: (1, 50), 53: (51, 53)})
        return self.hub.open(app)

    def test_open_home_resume(self):
        self.assertEqual(self.start(), {"ok": True})
        self.assertEqual(self.hub.pad_mode(), "keys")
        self.hub.home()
        self.assertEqual(self.hub.pad_mode(), "native")
        self.hub.open("jellyfin")
        self.assertEqual(self.hub.spawn.call_count, 1)  # resumed, not started twice
        self.assertEqual(self.modes, ["app", "home", "app"])

    def test_family_finds_children_and_orphans(self):
        self.start()
        self.assertEqual(self.hub.pids("jellyfin"), {50, 51, 52, 53})

    def test_app_exit_returns_home(self):
        self.start()
        self.hub.check()
        self.assertEqual(self.hub.front, "jellyfin")
        self.table = {10: (1, 10)}
        self.proc.poll.return_value = 1
        self.hub.check()
        self.assertIsNone(self.hub.front)
        self.assertIn("Jellyfin", self.hub.state()["error"])

    def test_missing_program_and_unknown_app(self):
        self.hub.spawn.side_effect = FileNotFoundError
        self.assertIn("installed", self.hub.open("steam")["error"])
        self.assertIsNone(self.hub.front)
        self.assertIn("error", self.hub.open("nope"))

    def test_guide_is_left_to_steam(self):
        self.start("steam")
        self.hub.pad_action("guide")
        self.assertEqual(self.hub.front, "steam")
        self.hub.pad_action("home")
        self.assertIsNone(self.hub.front)

    def test_close_only_signals_the_app(self):
        self.start()
        with mock.patch.object(server.os, "kill") as kill, mock.patch.object(server.threading, "Timer"):
            self.hub.close("jellyfin")
        self.assertEqual({c.args[0] for c in kill.call_args_list}, {50, 51, 52, 53})


class SpawnTest(unittest.TestCase):
    def test_apps_start_without_a_log_and_the_log_stays_small(self):
        with tempfile.TemporaryDirectory() as d:
            hub, data = server.Hub(server.load_apps()), Path(d) / "data"
            with mock.patch.object(server, "DATA", data):
                data.write_text("in the way")  # stands in for a full or read-only disk
                with mock.patch.object(server, "log"):
                    self.assertEqual(hub.spawn([sys.executable, "-c", ""]).wait(20), 0)
                data.unlink()
                hub.spawn([sys.executable, "-c", "print('hi')"]).wait(20)
                self.assertIn("hi", (data / "apps.log").read_text())
                (data / "apps.log").write_bytes(b"x" * 10_000_001)
                hub.trim_log()
                self.assertEqual((data / "apps.log").stat().st_size, 0)


@unittest.skipUnless(shutil.which("node"), "needs node")
class WindowScriptTest(unittest.TestCase):
    def run_js(self, mode, new=None, **kw):
        args = {"home": 10, "pids": [50], "match": json.dumps("jelly"), "full": "true", "mode": json.dumps(mode), **kw}
        fake = """
let added; const W=(n,pid,c)=>({n,pid,resourceClass:c,normalWindow:true,minimized:false,fullScreenable:true,fullScreen:false});
const workspace={activeWindow:null,stackingOrder:[W('app',50,'x'),W('other',70,'y'),W('home',10,'chrome')],windowAdded:{connect:f=>added=f}};
""" + server.KWIN_JS % args + f"""
const extra={json.dumps(new)}; if(extra&&added)added(W(...extra));
console.log(JSON.stringify([workspace.activeWindow&&workspace.activeWindow.n,workspace.activeWindow&&workspace.activeWindow.fullScreen,workspace.stackingOrder.map(w=>w.minimized)]))"""
        return json.loads(subprocess.run(["node", "-e", fake], capture_output=True, text=True, check=True).stdout)

    def test_modes(self):
        self.assertEqual(self.run_js("home")[0], "home")
        self.assertEqual(self.run_js("app")[:2], ["app", True])
        self.assertEqual(self.run_js("desktop")[2], [True, True, True])
        self.assertEqual(self.run_js("app", pids=[99], match='""')[0], None)
        self.assertEqual(self.run_js("app", new=["late", 99, "z"], pids=[98], match='""')[:2], ["late", True])


@unittest.skipUnless(sys.platform == "linux", "needs Linux")
class LinuxTest(unittest.TestCase):
    def test_stats(self):
        s = server.Stats(False)
        s.read()
        got = s.read()
        self.assertGreater(got["mem_total"], 0)
        self.assertGreater(got["uptime"], 0)

    def test_family_of_a_real_process(self):
        p = subprocess.Popen(["sh", "-c", "sleep 30 & sleep 30"], start_new_session=True)
        self.addCleanup(p.wait)
        time.sleep(.3)
        pids = server.family(p.pid, server.process_table())
        self.assertGreaterEqual(len(pids), 2)
        for pid in pids:
            os.kill(pid, 9)


class WebTest(unittest.TestCase):
    def setUp(self):
        self.web = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.web.server_port
        self.web.RequestHandlerClass = self.handler()
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)

    def handler(self):
        hub = server.Hub(server.load_apps(), True)
        self.extras = server.Extras(hub, Path("/nonexistent"), lambda keep: None)
        return server.make_handler(hub, server.Stats(True), self.port, self.extras, server.Remote(hub, self.extras, lambda: "127.0.0.1", 0))

    def call(self, path, body=None, **headers):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", body, {k.replace("_", "-"): v for k, v in headers.items()})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_pages(self):
        for p in ("/", "/logo.svg", "/features.js", "/api/glance?full=1", "/api/shelf", "/api/options", "/api/photos", "/api/apps", "/api/state", "/api/stats"):
            self.assertEqual(self.call(p), 200)
        self.assertEqual(self.call("/../server.py"), 404)

    def test_other_websites_are_refused(self):
        body = b'{"action":"shutdown"}'
        self.assertEqual(self.call("/api/power", body, X_Duskbox="1"), 200)
        self.assertEqual(self.call("/api/power", body), 403)
        self.assertEqual(self.call("/api/power", body, X_Duskbox="1", Origin="https://evil.example"), 403)
        self.assertEqual(self.call("/api/state", Host="evil.example"), 403)
        self.assertEqual(self.call("/api/open", b"[]", X_Duskbox="1"), 400)
        for host in (f"192.168.1.20:{self.port}", f"127.0.0.1.evil.example:{self.port}", "127.0.0.1", ""):
            self.assertEqual(self.call("/api/state", Host=host), 403)
        for origin in ("null", "https://127.0.0.1", f"http://127.0.0.1:{self.port}.evil.example"):
            self.assertEqual(self.call("/api/state", Origin=origin), 403)
        for site, want in (("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)):
            self.assertEqual(self.call("/api/state", Sec_Fetch_Site=site), want)
        self.assertEqual(self.web.server_address[0], "127.0.0.1")

    def test_trouble_gets_an_answer_in_plain_words(self):
        for err, word in ((OSError(errno.ENOSPC, "No space left on device"), "full"), (RuntimeError("boom"), "went wrong")):
            with mock.patch.object(self.extras, "post", side_effect=err), mock.patch.object(server, "log"):
                req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/layout", b"{}", {"X-Duskbox": "1"})
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(req)
                said = json.load(e.exception)["error"]
                self.assertIn(word, said)
                self.assertNotIn("boom", said)
            with mock.patch.object(self.extras, "get", side_effect=err), mock.patch.object(server, "log"):
                self.assertEqual(self.call("/api/glance"), 500)


class ExtrasTest(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps(), True)
        self.x = server.Extras(self.hub, Path("/nonexistent"), lambda keep: None)

    def test_layout(self):
        self.x.set_layout({"home": ["steam", "jellyfin", "nope"], "more": ["netflix"], "hidden": ["tubi"]})
        apps = self.x.apps()
        self.assertEqual([a["id"] for a in apps[:3]], ["steam", "jellyfin", "netflix"])
        self.assertTrue(apps[2]["more"])
        self.assertNotIn("tubi", [a["id"] for a in apps])
        tiles = [i for i, a in self.hub.apps.items() if not a.get("internal")]
        self.assertEqual(len(apps), len(tiles) - 1)
        self.x.set_layout(None)
        self.assertEqual([a["id"] for a in self.x.apps()], tiles)

    def test_settings_file_is_private(self):
        import extras
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "duskbox" / "settings.json"
            extras.Settings(p).set("a", 1)
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual(extras.Settings(p).get("a"), 1)

    def test_damaged_settings_come_back_from_the_copy(self):
        import extras
        with tempfile.TemporaryDirectory() as d, mock.patch.object(extras, "log", create=True):
            p = Path(d) / "settings.json"
            s = extras.Settings(p)
            s.set("pin", "x"), s.set("a", 1)
            for damage in (b"", b'{"pin": "x', b"\0" * 40, b"\xff\xfe"):
                p.write_bytes(damage)
                again = extras.Settings(p)
                self.assertEqual(again.get("pin"), "x")
                again.set("a", 1)
                self.assertEqual(json.loads(p.read_text())["pin"], "x")
            self.assertEqual({f.stat().st_mode & 0o777 for f in Path(d).iterdir()}, {0o600})

    def test_jellyfin_items(self):
        j = self.x.jellyfin
        movie = j.item({"Id": "a", "Type": "Movie", "Name": "M", "ProductionYear": 1931, "RunTimeTicks": 60 * 6e8, "ImageTags": {"Thumb": "x"},
                        "UserData": {"PlaybackPositionTicks": 20 * 6e8, "PlayedPercentage": 33.3}})
        self.assertEqual((movie["sub"], movie["progress"]), ("1931 · 40 min left", 33))
        ep = j.item({"Id": "b", "Type": "Episode", "Name": "Pilot", "SeriesName": "Show", "ParentIndexNumber": 1, "IndexNumber": 2, "ImageTags": {}})
        self.assertEqual((ep["title"], ep["sub"], ep["image"]), ("Show", "S1 E2 · Pilot", False))
        self.assertIsNone(j.image("unknown", "card"))

    def test_plays_only_on_this_pc(self):
        j = self.x.jellyfin
        self.x.settings.set("jellyfin", {"token": "t", "user": "u", "name": "n"})
        s = lambda i, name, client="Jellyfin Desktop": {"Id": i, "DeviceName": name, "Client": client, "SupportsRemoteControl": True}
        with mock.patch("extras.socket.gethostname", return_value="duskbox"):
            for sessions, want in (([s(1, "duskbox"), s(2, "bedroom")], 1), ([s(2, "bedroom"), s(3, "office")], None),
                                   ([s(4, "x", "Jellyfin Web")], None), ([], None)):
                j.call = lambda *a, **k: sessions
                self.assertEqual(j.find_player(), want)

    def test_typing(self):
        self.assertEqual(pad.typing("a!é"), [("tap", "KEY_A"), ("key", "KEY_LEFTSHIFT", 1), ("tap", "KEY_1"), ("key", "KEY_LEFTSHIFT", 0)])
        self.assertEqual(len(pad.typing('~_+{}|:"<>?')), 33)

    def test_sleep_timer(self):
        self.assertEqual(self.x.sleep_in(30), {"left": 30})
        self.assertEqual(self.x.glance(False)["sleep"], 30)
        self.x.sleep_in(0)
        self.assertEqual(self.x.glance(False)["sleep"], 0)


class WeatherTest(unittest.TestCase):
    OSLO = {"name": "Oslo", "lat": 59.9, "lon": 10.7, "f": False}
    GOT = {"current": {"temperature_2m": 3.6, "weather_code": 61, "is_day": 1},
           "daily": {"time": ["2026-12-30", "2026-12-31", "2027-01-01"], "weather_code": [61, 0, None], "temperature_2m_max": [5.4, 1.2, None], "temperature_2m_min": [-0.6, -4, None], "precipitation_probability_max": [80, None, None]}}

    def setUp(self):
        self.w, self.clock = extras.Weather(extras.Settings()), 5000
        self.fetch = mock.Mock(side_effect=lambda url: self.GOT)
        for p in (mock.patch.object(extras, "fetch", self.fetch), mock.patch.object(extras.time, "monotonic", lambda: self.clock)):
            p.start()
            self.addCleanup(p.stop)

    def test_nothing_is_asked_before_a_town_is_picked(self):
        self.assertEqual((self.w.now(), self.w.forecast()), (None, {}))
        self.w.degrees(True)
        self.assertEqual((self.w.now(), self.fetch.call_count), (None, 0))

    def test_forecast(self):
        self.w.pick(self.OSLO)
        self.assertEqual(self.w.now(), {"town": "Oslo", "temp": 4, "sky": "rain"})
        got = self.w.forecast()
        self.assertEqual((got["town"], got["f"], got["now"]["temp"], self.fetch.call_count), ("Oslo", False, 4, 1))
        self.assertEqual(got["days"], [{"date": "2026-12-30", "sky": "rain", "high": 5, "low": -1, "rain": 80}, {"date": "2026-12-31", "sky": "sun", "high": 1, "low": -4, "rain": 0}])

    def test_degrees(self):
        self.w.pick(self.OSLO)
        self.w.now()
        self.w.degrees(True)
        self.w.now()
        self.assertEqual([("unit=" + u) in c.args[0] for c, u in zip(self.fetch.call_args_list, ("celsius", "fahrenheit"))], [True, True])
        self.assertEqual(self.w.settings.get("weather"), {**self.OSLO, "f": True})

    def test_two_questions_at_once(self):
        """The second one waits for the answer, instead of saying there is none"""
        self.w.pick(self.OSLO)
        asked, go, got = threading.Event(), threading.Event(), []
        self.fetch.side_effect = lambda url: (asked.set(), go.wait(5), self.GOT)[2]
        both = [threading.Thread(target=lambda: got.append(self.w.now())) for _ in range(2)]
        both[0].start()
        asked.wait(5)
        both[1].start()
        go.set()
        for t in both:
            t.join(5)
        self.assertEqual(([g and g["temp"] for g in got], self.fetch.call_count), ([4, 4], 1))

    def test_the_home_screen_never_waits(self):
        """It shows the last weather at once, while one question at a time runs behind it"""
        x = extras.Extras(server.Hub({}, demo=True), Path("/nowhere"), lambda *a: None)
        self.w, go = x.weather, threading.Event()
        self.addCleanup(go.set)
        self.w.pick(self.OSLO)
        self.assertEqual(self.w.now()["temp"], 4)
        self.fetch.side_effect = lambda url: (go.wait(20), {**self.GOT, "current": {**self.GOT["current"], "temperature_2m": 9}})[1]
        self.clock += 1300
        self.assertEqual([x.get("glance", {})["weather"]["temp"] for _ in range(5)], [4] * 5)
        self.assertFalse(go.is_set())
        go.set()
        with self.w.fetching:  # the one behind it is done
            self.assertEqual((self.w.last()["temp"], self.fetch.call_count), (9, 2))
        self.fetch.side_effect = OSError("no network")
        self.clock += 4 * 3600
        self.assertIsNone(self.w.last())

    def test_another_town_while_asking(self):
        """An answer about the old town doesn't end up under the new one"""
        self.w.pick(self.OSLO)
        self.fetch.side_effect = lambda url: (self.w.pick({**self.OSLO, "name": "Bergen"}), self.GOT)[1]
        self.assertIsNone(self.w.now())
        self.fetch.side_effect = lambda url: self.GOT
        self.assertEqual(self.w.now()["town"], "Bergen")

    def test_without_internet(self):
        """It keeps the last temperature for a while, but not all day, and says why no town is found"""
        self.w.pick(self.OSLO)
        self.w.now()
        self.fetch.side_effect = OSError("no network")
        self.clock += 3600
        self.assertEqual(self.w.now()["temp"], 4)
        self.clock += 3 * 3600
        self.assertEqual((self.w.now(), self.w.forecast()), (None, {"town": "Oslo", "f": False, "now": None, "days": []}))
        self.assertIn("internet", self.w.towns("Oslo")["error"])
        self.fetch.side_effect = lambda url: self.GOT
        self.clock += 130
        self.assertEqual(self.w.now()["temp"], 4)

    def test_demo(self):
        x = extras.Extras(server.Hub({}, demo=True), Path("/nowhere"), lambda *a: None)
        warm = x.get("forecast", {})
        x.post("weather", {"f": False})
        self.assertEqual((warm["now"]["temp"], x.get("forecast", {})["now"]["temp"], x.get("glance", {})["weather"]["temp"], len(warm["days"])), (64, 18, 18, 5))
        x.post("weather", {"town": None})
        self.assertEqual((x.get("forecast", {}), x.get("glance", {})["weather"]), ({}, None))


class RemoteTest(unittest.TestCase):
    def setUp(self):
        hub = server.Hub(server.load_apps(), True)
        self.x = server.Extras(hub, Path("/nonexistent"), lambda keep: None)
        self.r = server.Remote(hub, self.x, lambda: "127.0.0.1", 0)
        self.code = self.r.control("pair")["code"]
        self.addCleanup(self.r.stop)
        p = mock.patch.object(pad, "inject")
        self.inject = p.start()
        self.addCleanup(p.stop)

    def call(self, path, body=None, token=""):
        req = urllib.request.Request(f"http://127.0.0.1:{self.r.port}{path}", json.dumps(body).encode() if body is not None else None,
                                     {"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req) as r:
                got = r.read()
                return r.status, json.loads(got) if path != "/" else got
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_pair_and_control(self):
        self.assertEqual(self.call("/do", {"do": "home"})[0], 401)
        self.assertEqual(self.call("/apps")[0], 401)
        token = self.call("/pair", {"code": self.code})[1]["token"]
        self.assertEqual(self.call("/do", {"do": "key", "value": "up"}, token)[0], 200)
        self.inject.assert_called_once_with([("tap", "KEY_UP")])
        self.assertIn("error", self.call("/do", {"do": "key", "value": "KEY_POWER"}, token)[1])
        self.assertEqual(self.call("/do", {"do": "move", "value": "x"}, token)[0], 400)
        self.assertEqual(self.call("/apps", token="wrong")[0], 401)
        self.assertNotIn(token, json.dumps(self.x.settings.data))  # only a hash is kept
        self.assertIn("error", self.call("/pair", {"code": self.code})[1])  # used once
        self.r.control("forget")
        self.assertEqual(self.call("/apps", token=token)[0], 401)

    def test_turning_off_cuts_open_connections(self):
        import http.client
        token = self.call("/pair", {"code": self.code})[1]["token"]
        c = http.client.HTTPConnection("127.0.0.1", self.r.port, timeout=5)
        ask = lambda: (c.request("GET", "/apps", headers={"Authorization": f"Bearer {token}"}), c.getresponse().read())[1]
        self.assertIn(b"jellyfin", ask())
        self.r.stop()
        c.auto_open = 0
        with self.assertRaises((http.client.HTTPException, OSError)):
            ask()

    def test_guessing_changes_the_code(self):
        wrong = "000000" if self.code != "000000" else "111111"
        for _ in range(5):
            self.assertIn("error", self.call("/pair", {"code": wrong})[1])
        self.assertIn("error", self.call("/pair", {"code": self.code})[1] if self.r.code != self.code else {"error": 1})

    def test_no_pairing_when_the_screen_is_closed(self):
        self.r.control("close")
        self.assertIn("error", self.call("/pair", {"code": self.code})[1])

    def test_tv_controls_are_not_exposed(self):
        for path in ("/api/power", "/api/open", "/api/state", "/server.py", "/settings.json"):
            self.assertEqual(self.call(path)[0], 404)


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class ExtensionTest(unittest.TestCase):
    def test_build_is_signed_and_keeps_its_id(self):
        sys.path.insert(0, str(server.HERE / "controller"))
        self.addCleanup(sys.path.pop, 0)
        import build
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            first, second = build.build(out), build.build(out)
            self.assertEqual(first, second)
            self.assertRegex(first, "^[a-p]{32}$")
            self.assertEqual((out / "duskbox.crx").read_bytes()[:8], b"Cr24\x03\0\0\0")
            self.assertIn(first, (out / "policy.json").read_text())


class ConfigTest(unittest.TestCase):
    def test_apps(self):
        icons = re.search(r"const ICONS=\{(.*?)\n\};", (server.HERE / "index.html").read_text(), re.S)[1]
        for a in server.load_apps().values():
            self.assertTrue("cmd" in a or "url" in a or "action" in a or "via" in a, a["id"])
            self.assertIn(a.get("pad", "native"), ("native", "keys", "web", "mouse"))
            if a["icon"]:
                self.assertIn(f" {a['icon']}:", icons)


if __name__ == "__main__":
    unittest.main()
