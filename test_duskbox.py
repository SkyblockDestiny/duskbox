"""Run with: python3 -m unittest"""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
import pad, server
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
