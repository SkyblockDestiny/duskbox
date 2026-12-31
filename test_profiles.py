"""Profiles and kids mode: old settings stay as they are, people stay apart, and nothing gets round the limits. Run with: python3 -m unittest"""
import json, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
import extras, pad, profiles, remote, server

OLD = {"welcomed": True, "layout": {"home": ["steam", "netflix"], "more": [], "hidden": ["tubi"]}, "weather": {"name": "Denver", "lat": 39.7, "lon": -105, "f": True},
       "jellyfin": {"token": "t1", "user": "u1", "name": "sam"}, "autoupdate": False}
PIN = "2580"


class Case(unittest.TestCase):
    """A Duskbox that isn't a demo, with pretend programs, windows and clocks"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.file = Path(d.name), Path(d.name) / "settings.json"
        self.file.write_text(json.dumps(OLD))
        self.clock, self.wall, self.date = 1000.0, 1.8e9, "2026-12-30"
        self.kwin, self.told, self.keys, self.ended = [], [], [], []
        for p in (mock.patch.object(server, "kwin", lambda mode, *a, **k: self.kwin.append(mode)), mock.patch.object(server, "pause_media"),
                  mock.patch.object(server, "process_table", lambda: {p.pid: (1, p.pid) for p in self.procs if p.alive}), mock.patch.object(server.os, "kill", self.kill),
                  mock.patch.object(server.threading, "Timer"), mock.patch.object(pad, "inject", self.keys.extend), mock.patch.object(extras, "quiet", return_value=""), mock.patch.object(server, "quiet", return_value=""),
                  mock.patch.object(profiles.time, "monotonic", lambda: self.clock), mock.patch.object(profiles.time, "time", lambda: self.wall),
                  mock.patch.object(profiles.Profiles, "today", lambda *_: self.date), mock.patch.object(profiles.Profiles, "tell", lambda _, *a: self.told.append(a)),
                  mock.patch.object(profiles, "DATA", self.dir / "data"), mock.patch.object(server.subprocess, "run", side_effect=AssertionError("a real command"))):
            p.start()
            self.addCleanup(p.stop)
        self.procs, self.cmds = [], []
        self.boot()

    def boot(self):
        """Also what a restart of the PC does: everything in memory is gone, the file stays"""
        self.procs.clear()
        self.hub = server.Hub(server.load_apps())
        self.hub.spawn = self.spawn
        self.x = server.Extras(self.hub, self.dir, lambda keep: None)
        self.p = self.x.profiles

    def spawn(self, cmd, env=None):
        proc = mock.Mock(pid=500 + len(self.cmds), alive=True, returncode=None)
        proc.poll = lambda: None if proc.alive else 0
        self.procs.append(proc)
        self.cmds.append(cmd)
        return proc

    def kill(self, pid, sig):
        for p in self.procs:
            if p.pid == pid:
                p.alive = False
                self.ended.append(pid)

    def act(self, action, **body):
        return self.x.post("profiles", {"action": action, **body})

    def kid(self, *apps, minutes=0, go=True):
        self.act("pin", pin=PIN)
        who = self.act("add", name="Robin")["id"]
        self.assertEqual(self.act("edit", id=who, kid=True, minutes=minutes), {"ok": True})
        for a in apps:
            self.assertEqual(self.act("edit", id=who, app=a, on=True), {"ok": True})
        if go:
            self.assertEqual(self.act("switch", id=who), {"ok": True})
        return who

    def watch(self, seconds, step=1):
        """An app is in front for this long"""
        for _ in range(int(seconds / step)):
            self.clock += step
            self.hub.check()


class OnePersonTest(Case):
    def test_existing_settings_stay_exactly_as_they_are(self):
        before = self.file.read_bytes()
        self.assertEqual([a["id"] for a in self.x.apps()][:2], ["steam", "netflix"])
        self.assertNotIn("tubi", [a["id"] for a in self.x.apps()])
        o = self.x.get("options", {})
        self.assertEqual((o["weather"], o["jellyfin"], o["hidden"]), ("Denver", "sam", 1))
        self.assertEqual(self.x.jellyfin.login["token"], "t1")
        self.assertEqual(self.p.state(), {"who": "first", "name": "Me", "many": False, "kid": False, "locked": False, "left": None, "bed": False, "language": ""})
        self.x.get("profiles", {})
        self.act("leave")
        self.assertEqual(self.file.read_bytes(), before)

    def test_web_apps_stay_in_the_folder_they_had(self):
        self.hub.open("netflix")
        self.assertIn(f"--user-data-dir={profiles.DATA / 'web' / 'netflix'}", self.cmds[0])

    def test_nothing_is_limited(self):
        for path in ("options", "hidden", "store-status"):
            self.assertNotIn("error", str(self.x.get(path, {})))
        self.assertEqual(self.hub.open("desktop"), {"ok": True})
        self.assertTrue(self.p.allows("anything", True))

    def test_the_first_profile_keeps_its_place_when_others_come(self):
        self.act("add", name="Kim")
        now = json.loads(self.file.read_text())
        self.assertEqual({k: now[k] for k in OLD}, OLD)


class ApartTest(Case):
    def test_language(self):
        """Each profile has its own, a new one starts with the language of whoever made it, and kids can't change it"""
        said = lambda: self.p.state()["language"]
        self.assertEqual(said(), "")
        self.assertEqual(self.x.post("language", {"language": "de"}), {"ok": True})
        self.assertIn("error", self.x.post("language", {"language": "../de"}))
        self.assertIn("error", self.x.post("language", {"language": "es", "who": "nobody"}))
        kid = self.kid("netflix", go=False)
        self.x.post("language", {"language": "es", "who": kid})
        self.assertEqual([p["language"] for p in self.p.look()["list"]], ["de", "es"])
        self.act("switch", id=kid)
        self.assertEqual(said(), "es")
        self.assertIn("error", self.x.post("language", {"language": "en"}))
        self.act("switch", id="first", pin=PIN)
        self.boot()
        self.assertEqual(said(), "de")

    def test_layout_weather_and_jellyfin(self):
        kim = self.act("add", name="  Kim   Lee ", color=2, face="cat")["id"]
        self.assertEqual(self.p.find(kim)["name"], "Kim Lee")
        self.act("switch", id=kim)
        self.assertNotEqual(self.x.apps()[0]["id"], "steam")
        self.assertIsNone(self.x.jellyfin.login)
        self.assertEqual(self.x.own.get("weather")["name"], "Denver")  # to begin with
        self.x.post("layout", {"layout": {"home": ["disney"], "hidden": ["steam"]}})
        self.x.post("weather", {"town": {"name": "Oslo", "lat": 60, "lon": 11, "f": False}})
        self.x.jellyfin.settings.set("jellyfin", {"token": "t2", "user": "u2", "name": "kim"})
        self.boot()
        self.assertEqual((self.p.who, self.x.apps()[0]["id"], self.x.own.get("weather")["name"], self.x.jellyfin.login["name"]), (kim, "disney", "Oslo", "kim"))
        self.act("switch", id="first")
        self.assertEqual((self.x.apps()[0]["id"], self.x.own.get("weather")["name"], self.x.jellyfin.login["name"]), ("steam", "Denver", "sam"))
        now = json.loads(self.file.read_text())
        self.assertEqual({k: now[k] for k in OLD}, OLD)

    def test_a_slow_sign_in_goes_to_the_one_who_started_it(self):
        kim = self.act("add", name="Kim")["id"]
        self.act("switch", id=kim)
        j = self.x.jellyfin
        j.secret = "s"
        answers = iter([{"Authenticated": True}, {"AccessToken": "t2", "User": {"Id": "u2", "Name": "kim"}}])

        def call(*a, **k):
            self.act("switch", id="first")
            return next(answers)
        j.call = call
        j.finish()
        self.assertEqual(self.x.jellyfin.login["name"], "sam")
        self.act("switch", id=kim)
        self.assertEqual(self.x.jellyfin.login["name"], "kim")

    def test_sign_ins_of_web_apps(self):
        kim = self.act("add", name="Kim")["id"]
        self.hub.open("netflix")
        self.act("switch", id=kim, sure=True)
        self.hub.check()
        self.hub.open("netflix")
        mine, kims = (next(a for a in c if "user-data-dir" in a) for c in self.cmds)
        self.assertTrue(mine.endswith("/web/netflix"))
        self.assertTrue(kims.endswith(f"/web-{kim}/netflix"))

    def test_switching_asks_first_and_then_closes(self):
        kim = self.act("add", name="Kim")["id"]
        self.hub.open("netflix")
        self.hub.open("jellyfin")
        self.assertEqual(self.act("switch", id=kim), {"open": ["Netflix", "Jellyfin"]})
        self.assertEqual((self.p.who, self.ended), ("first", []))
        self.assertEqual(self.act("switch", id="first"), {"ok": True})  # staying closes nothing
        self.assertEqual(self.ended, [])
        self.assertEqual(self.act("switch", id=kim, sure=True), {"ok": True})
        self.assertEqual((self.p.who, sorted(self.ended), self.hub.front), (kim, [500, 501], None))

    def test_removing(self):
        kim = self.act("add", name="Kim")["id"]
        folder = profiles.DATA / f"web-{kim}" / "netflix"
        folder.mkdir(parents=True)
        (profiles.DATA / "web" / "netflix").mkdir(parents=True)
        self.act("switch", id=kim)
        self.assertIn("error", self.act("remove", id=kim))
        self.act("switch", id="first")
        self.assertIn("error", self.act("remove", id="first"))
        late = self.x.of(kim)[0]
        self.assertEqual(self.act("remove", id=kim), {"ok": True})
        for t in threading.enumerate():
            if t.name.endswith("(rmtree)"):
                t.join()
        self.assertFalse(folder.parent.exists())
        self.assertTrue((profiles.DATA / "web" / "netflix").exists())
        late.set("jellyfin", {"token": "x"})
        self.assertNotIn(kim, self.file.read_text())
        self.assertIn("error", self.act("switch", id=kim))

    def test_there_is_always_a_grown_up(self):
        self.act("pin", pin=PIN)
        self.assertIn("error", self.act("edit", id="first", kid=True))
        who = self.act("add", name="Robin")["id"]
        self.act("switch", id=who)
        self.assertIn("error", self.act("edit", id=who, kid=True))


class KidsTest(Case):
    def handler(self):
        web = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.r = remote.Remote(self.hub, self.x, lambda: "127.0.0.1", 0, host="127.0.0.1")
        web.RequestHandlerClass = server.make_handler(self.hub, server.Stats(True), web.server_port, self.x, self.r)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        self.addCleanup(self.r.stop)

        def call(path, body=None):
            req = urllib.request.Request(f"http://127.0.0.1:{web.server_port}/api/{path}", json.dumps(body).encode() if body is not None else None, {"X-Duskbox": "1"})
            try:
                with urllib.request.urlopen(req) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as err:
                with err:
                    return json.loads(err.read())
        return call

    def test_a_pin_comes_first(self):
        who = self.act("add", name="Robin")["id"]
        self.assertEqual(self.act("edit", id=who, kid=True), {"needs": "new-pin"})
        self.assertFalse(self.p.find(who)["kid"])
        for bad in ("123", "12345", "abcd", "١٢٣٤", None):
            self.assertIn("error", self.act("pin", pin=bad))

    def test_opening(self):
        call = self.handler()
        self.kid("netflix", "youtube")
        self.assertEqual([a["id"] for a in call("apps")], ["youtube", "netflix"])
        for app in [a for a in self.hub.apps if a not in ("youtube", "netflix")]:
            self.assertIn("error", call("open", {"id": app}), app)
            self.assertIn("error", self.hub.open(app, "x"), app)
        self.assertEqual(self.cmds, [])
        self.assertEqual(call("open", {"id": "netflix"}), {"ok": True})
        for path, body in (("game", {"id": "220"}), ("play", {"id": "a"}), ("machines", {"action": "open", "id": "x"})):
            self.assertIn("error", call(path, body), path)
        self.assertEqual(len(self.cmds), 1)

    def test_some_apps_can_never_be_chosen(self):
        who = self.kid(go=False)
        for app in ("desktop", "browser", "files", "settings", "store", "machine", "nope"):
            self.assertIn("error", self.act("edit", id=who, app=app, on=True), app)
            self.assertNotIn(app, [a["id"] for a in self.act("apps")])
        with self.p.change() as d:  # not even by someone who wrote it in the file
            d["list"][1]["apps"] = ["desktop", "browser", "files", "settings", "store", "machine"]
        self.act("switch", id=who)
        self.assertEqual(self.x.apps(), [])
        for app in ("desktop", "browser", "files", "settings", "store", "machine"):
            self.assertIn("error", self.hub.open(app), app)

    def test_settings_library_layout_and_power(self):
        call = self.handler()
        self.kid("netflix")
        before = self.file.read_text()
        for path, body in (("store", {"action": "install", "kind": "app", "id": "org.videolan.VLC"}), ("store", {"action": "remove", "kind": "app", "id": "x"}), ("layout", {"layout": None}),
                           ("weather", {"town": None}), ("jellyfin", {"action": "disconnect", "who": "first"}), ("jellyfin", {"action": "connect"}), ("adblock", {"action": "off"}), ("homepage", {"action": "on"}),
                           ("bluetooth", {"action": "scan"}), ("update", {"action": "restart"}), ("update", {"action": "auto-on"}), ("recover", {"place": "x", "at": 0, "path": "y"}), ("welcome", {}),
                           ("machines", {"action": "stop", "id": "x"}), ("remote", {"action": "pair"}), ("remote", {"action": "off"}), ("power", {"action": "restart"}), ("power", {"action": "shutdown"}),
                           ("something-new", {}), ("profiles", {"action": "pin", "pin": "1111"}), ("profiles", {"action": "add", "name": "x"}), ("profiles", {"action": "remove", "id": "first"}),
                           ("profiles", {"action": "edit", "id": self.p.who, "minutes": 0}), ("profiles", {"action": "edit", "id": self.p.who, "app": "steam", "on": True}), ("profiles", {"action": "apps"})):
            self.assertIn("error", call(path, body), (path, body))
        for path in ("store", "store-server", "store-status", "store-details?q=x", "bluetooth", "update", "sharing", "recover", "machines", "adblock", "homepage", "towns?q=oslo", "stats", "something-new"):
            self.assertIn("error", call(path), path)
        self.assertEqual(self.file.read_text(), before)
        self.assertEqual(call("search?q=night"), [])
        self.assertEqual((call("shelf"), call("games")), ([], []))
        self.x.health.notices = [{"id": "x", "title": "Drive", "text": "bad"}]
        self.assertEqual(call("glance")["notices"], [])
        self.assertEqual(call("power", {"action": "screen-off"}), {"ok": True})
        self.assertEqual(call("sleep", {"minutes": 15}), {"left": 15})
        self.assertNotIn("apps", call("profiles")["list"][0])

    def test_library_search_needs_jellyfin(self):
        self.kid("jellyfin")
        self.x.jellyfin.search = lambda q: [q]
        self.assertEqual(self.x.get("search", {"q": ["night"]}), ["night"])

    def test_the_phone(self):
        self.r = remote.Remote(self.hub, self.x, lambda: "127.0.0.1", 0, host="127.0.0.1")
        self.x.settings.set("phones", [self.r.hash(b"token")])
        do = lambda **body: self.r.route("/do", "token", body)[1]
        self.kid("netflix")
        self.assertEqual([a["id"] for a in self.r.route("/apps", "token", None)[1]], ["netflix"])
        for app in ("desktop", "browser", "steam", "store", "machine"):
            self.assertIn("error", do(do="open", value=app), app)
        self.assertEqual(self.cmds, [])
        self.assertEqual(do(do="open", value="netflix"), {"ok": True})
        self.assertEqual(do(do="home"), {"ok": True})
        self.assertIn("error", self.r.control("pair"))
        self.assertIsNone(self.r.code)

    def test_controller_shortcuts_open_nothing(self):
        self.kid("netflix")
        for name in ("home", "guide", "close", "wake"):
            self.hub.pad_action(name)
        self.assertEqual((self.cmds, self.hub.front), ([], None))
        self.hub.open("netflix")
        self.hub.pad_action("home")
        self.hub.pad_action("close")
        self.hub.check()
        self.assertEqual((self.hub.front, self.hub.running), (None, {}))

    def test_an_app_that_was_to_open_again_does_not(self):
        who = self.kid("youtube", go=False)
        self.hub.open("netflix")
        self.hub.closing["netflix"] = True
        self.act("switch", id=who, sure=True)
        self.hub.closing["netflix"], self.hub.front = True, "netflix"  # as if pressed at the very last moment
        self.procs[0].alive = False
        self.hub.check()
        self.assertEqual((len(self.cmds), self.hub.front), (1, None))

    def test_other_profiles_take_the_pin(self):
        other = self.act("add", name="Kim")["id"]
        who = self.kid("netflix")
        for to in ("first", other):
            self.assertEqual(self.act("switch", id=to)["needs"], "pin")
            self.assertEqual(self.p.who, who)
        self.assertEqual(self.act("switch", id=who), {"ok": True})
        self.boot()
        self.assertEqual(self.p.who, who)  # pulling the plug doesn't help
        self.assertEqual(self.act("switch", id="first", pin=PIN), {"ok": True})

    def test_after_a_break_only_the_kids_get_in_without(self):
        who = self.kid("netflix", go=False)
        self.act("leave")
        self.boot()
        self.assertEqual(self.x.apps(), [])
        self.assertIn("Choose", self.hub.open("netflix")["error"])
        self.assertIn("error", self.x.post("layout", {"layout": None}))
        self.assertIn("error", self.hub.power("shutdown"))
        self.assertEqual(self.act("switch", id="first")["needs"], "pin")
        self.assertEqual(self.act("switch", id=who), {"ok": True})
        self.assertEqual(self.hub.open("netflix"), {"ok": True})
        self.act("leave")
        self.assertFalse(self.p.locked)  # already limited

    def test_without_kids_nothing_locks(self):
        self.act("add", name="Kim")
        self.act("pin", pin=PIN)
        self.act("leave")
        self.assertFalse(self.p.limited)


class PinTest(Case):
    def test_it_is_kept_hashed(self):
        self.act("pin", pin=PIN)
        kept = self.x.settings.get("profiles")["pin"]
        self.assertEqual(set(kept), {"salt", "hash"})
        self.assertNotIn(PIN, json.dumps(kept["salt"]))
        self.act("pin", pin=PIN)
        self.assertNotEqual(self.x.settings.get("profiles")["pin"]["hash"], kept["hash"])  # another salt

    def test_a_full_drive_keeps_nobody_in_or_out(self):
        self.kid("netflix", minutes=1)
        self.hub.open("netflix")
        with mock.patch.object(self.x.settings, "save", side_effect=OSError(28, "No space left on device")), mock.patch.object(profiles, "log"):
            with mock.patch.object(self.hub, "close_all") as closed:
                for _ in range(70):
                    self.clock += 1
                    self.p.tick()
            self.assertTrue(closed.called)
            self.assertEqual(self.act("switch", id="first", pin="0000")["error"], "That PIN isn't right.")
            self.assertTrue(self.act("switch", id="first", pin=PIN, sure=True).get("ok"))
        self.assertEqual(self.p.who, "first")

    def test_the_second_copy_of_the_settings(self):
        self.act("pin", pin=PIN)
        self.file.unlink()
        self.boot()
        self.assertTrue(self.x.settings.get("profiles")["pin"])

    def test_waiting_grows_and_survives_a_restart(self):
        self.kid("netflix")
        guess = lambda pin="0000": self.act("switch", id="first", pin=pin)
        self.assertEqual([guess()["wait"] for _ in range(3)], [0, 0, 30])
        self.assertIn("Too many", guess(PIN)["error"])  # not even the right one, and it doesn't count
        self.boot()
        self.assertEqual(guess(PIN)["wait"], 30)
        waits = []
        for _ in range(8):
            self.wall += self.p.wait() + 1
            waits.append(guess()["wait"])
            self.boot()
        self.assertEqual(waits, [60, 120, 240, 480, 960, 1800, 1800, 1800])
        self.wall -= 1e6  # a clock that was set back doesn't make it longer
        self.assertLessEqual(self.p.wait(), 1800)
        self.wall += 1e6 + 1801
        self.assertEqual(guess(PIN), {"ok": True})
        self.assertEqual(self.p.wait(), 0)

    def test_a_try_counts_before_it_is_checked(self):
        self.kid("netflix")
        with mock.patch.object(profiles, "scrypt", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.act("switch", id="first", pin="0000")
        self.assertEqual(json.loads(self.file.read_text())["profiles"]["tries"]["wrong"], 1)

    def test_more_time_and_switching_share_the_count(self):
        self.kid("netflix", minutes=60)
        self.act("more", pin="0000")
        self.act("switch", id="first", pin="0000")
        self.assertEqual(self.act("more", pin="0000")["wait"], 30)

    def test_forgetting_it(self):
        self.kid("netflix")
        with mock.patch.object(server, "CONFIG", self.dir / "apps.json"), mock.patch.object(server.sys, "argv", ["server.py", "forget-pin"]):
            server.main()
        self.boot()
        self.assertEqual((self.p.who, self.p.limited, self.p.look()["pin"]), ("first", False, False))
        self.assertIn("PIN", self.act("switch", id=self.p.all()[1]["id"])["error"])


class TimeTest(Case):
    def test_a_warning_and_then_the_end(self):
        self.kid("netflix", minutes=30)
        self.watch(100)
        self.assertEqual(self.p.left(), 1800)  # the home screen is free
        self.hub.open("netflix")
        self.hub.check()
        self.watch(1499)
        self.assertEqual(self.told, [])
        self.watch(1)
        time.sleep(.05)
        self.assertEqual([t[0] for t in self.told], ["Almost time to stop"])
        self.watch(299)
        self.assertEqual((len(self.told), self.hub.front, self.ended), (1, "netflix", []))
        self.watch(1)
        self.assertEqual((self.hub.front, self.ended, self.p.left()), (None, [500], 0))
        self.watch(2)
        self.assertIn("Time is up", self.hub.open("netflix")["error"])
        self.boot()
        self.assertIn("Time is up", self.hub.open("netflix")["error"])

    def test_the_warning_speaks_the_language_of_the_profile(self):
        finish = {"": "Finish what you're watching, or save your game.", "de": "Schau zu Ende oder speichere dein Spiel.", "es": "Termina lo que estás viendo o guarda tu partida."}
        for language, bed, seconds, title, text in (
                ("", False, 300, "Almost time to stop", "Time left for today: 5 minutes."), ("", True, 60, "Almost time to stop", "Bedtime is in a minute."), ("", True, 1, "Almost time to stop", "Bedtime is in 1 second."),
                ("de", False, 300, "Gleich ist Schluss", "Zeit übrig für heute: 5 Minuten."), ("de", True, 60, "Gleich ist Schluss", "Schlafenszeit ist in 1 Minute."), ("de", True, 59.7, "Gleich ist Schluss", "Schlafenszeit ist in 1 Minute."),
                ("de", True, 45, "Gleich ist Schluss", "Schlafenszeit ist in 45 Sekunden."), ("de", True, .2, "Gleich ist Schluss", "Schlafenszeit ist in 1 Sekunde."),
                ("es", False, 300, "Ya casi es hora de parar", "Tiempo que te queda hoy: 5 minutos."), ("es", True, 60, "Ya casi es hora de parar", "Hora de dormir en 1 minuto."), ("es", True, 1, "Ya casi es hora de parar", "Hora de dormir en 1 segundo.")):
            self.assertEqual(profiles.message(language, bed, seconds), (title, f"{text} {finish[language]}"))
        self.assertEqual(profiles.message("fr", True, 300), profiles.message("", True, 300))
        self.assertEqual(profiles.message(None, True, 300), profiles.message("", True, 300))
        who = self.kid("netflix", minutes=30)
        profiles.Own(self.x.settings, who).set("language", "de")  # only the child's, the first profile stays English
        self.hub.open("netflix")
        self.hub.check()
        self.watch(1500)
        time.sleep(.05)
        self.assertEqual(self.told, [("Gleich ist Schluss", "Zeit übrig für heute: 5 Minuten. Schau zu Ende oder speichere dein Spiel.")])

    def test_more_time_takes_the_pin(self):
        self.kid("netflix", minutes=30)
        self.p.spend(5400)  # the limit was longer when this was used up
        self.assertEqual(self.act("more")["needs"], "pin")
        self.assertEqual(self.p.left(), 0)
        self.assertEqual(self.act("more", pin=PIN), {"ok": True})
        self.assertEqual(self.p.left(), 1800)
        self.assertEqual(self.hub.open("netflix"), {"ok": True})

    def test_a_restart_keeps_the_count(self):
        self.kid("netflix", minutes=60)
        self.hub.open("netflix")
        self.hub.check()
        self.watch(1000)
        self.boot()
        self.assertLessEqual(self.p.left(), 3600 - 970)

    def test_midnight(self):
        who = self.kid("netflix", minutes=30)
        self.hub.open("netflix")
        self.hub.check()
        self.watch(1010)
        self.date = "2026-12-31"
        self.watch(1)
        kept = self.x.settings.get("profiles")["time"][who]
        self.assertAlmostEqual(kept["2026-12-30"], 1011, delta=1)
        self.assertEqual(self.p.left(), 1800)
        self.watch(1800)
        self.assertEqual(self.p.left(), 0)
        self.date = "2026-12-30"  # a clock that is wrong finds that day's own count
        self.assertLess(self.p.left(), 800)
        for day in range(1, 9):
            self.date = f"2027-01-0{day}"
            self.p.spend(1)
        self.assertEqual(len(self.x.settings.get("profiles")["time"][who]), 3)

    def test_only_what_is_on_the_screen_counts(self):
        self.kid("spotify", minutes=30)
        self.hub.open("spotify")
        self.hub.check()
        self.watch(60)
        self.hub.home()
        self.watch(600)
        self.assertAlmostEqual(self.p.left(), 1740, delta=1)
        self.hub.open("spotify")
        self.hub.screen_off = True
        self.watch(600)
        self.assertAlmostEqual(self.p.left(), 1740, delta=2)

    def test_how_much_more(self):
        who = self.kid("netflix", minutes=30)
        self.p.spend(1800)
        for asked, given in ((15, 15), (60, 60), (9999, 30), ("x", 30), (-5, 30)):
            before = self.p.left()
            self.assertEqual(self.act("more", pin=PIN, minutes=asked), {"ok": True})
            self.assertEqual(self.p.left() - before, given * 60)
        self.assertEqual(self.p.used(who), 1800)  # what was used stays what it is
        self.boot()
        self.assertEqual(self.p.left(), 165 * 60)
        self.date = "2026-12-31"
        self.assertEqual(self.p.left(), 1800)

    def test_time_from_an_older_version(self):
        """It took what the PIN added off the time that was used"""
        who = self.kid("netflix", minutes=30)
        with self.p.change() as d:
            d["time"] = {who: {self.date: -600}}
        self.assertEqual(self.p.left(), 2400)
        self.act("switch", id="first", pin=PIN)
        self.assertEqual(self.p.look()["list"][1]["used"], 0)

    def test_weekends(self):
        who = self.kid("netflix", minutes=30, go=False)
        self.act("edit", id=who, weekend=120)
        self.act("switch", id=who)
        for day, minutes in (("2027-01-01", 30), ("2027-01-02", 120), ("2027-01-03", 120), ("2027-01-04", 30)):
            self.date = day
            self.assertEqual(self.p.left(), minutes * 60)
        self.act("switch", id="first", pin=PIN)
        self.act("edit", id=who, weekend=0)
        self.act("switch", id=who)
        self.date = "2027-01-02"
        self.assertIsNone(self.p.left())  # no limit then
        self.act("switch", id="first", pin=PIN)
        self.act("edit", id=who, weekend=None)
        self.assertEqual(self.p.left(self.p.find(who)), 1800)

    def test_a_grown_up_sees_the_time_also_without_a_limit(self):
        who = self.kid("netflix")
        self.hub.open("netflix")
        self.hub.check()
        self.watch(600)
        self.assertIsNone(self.p.left())
        self.assertNotIn("used", self.p.look()["list"][1])
        self.act("switch", id="first", pin=PIN, sure=True)
        self.assertEqual([p["used"] for p in self.p.look()["list"] if p["id"] == who], [10])

    def test_grown_ups_have_no_limit(self):
        self.kid("netflix", minutes=30, go=False)
        self.hub.open("netflix")
        self.watch(5000, 10)
        self.assertEqual((self.p.left(), self.hub.front, self.told), (None, "netflix", []))

    def test_the_message_goes_on_top_and_away_again(self):
        mock.patch.stopall()
        said = []
        with mock.patch.object(profiles, "quiet", lambda *a: said.append(a) or "u 7"), mock.patch.object(profiles.time, "sleep"):
            profiles.Profiles.tell("Title", "Text")
        self.assertIn("susssasa{sv}i", said[0])
        self.assertEqual(said[1][-3:], ("CloseNotification", "u", "7"))


class BedtimeTest(Case):
    def at(self, hour, minute=0, day=30):
        self.wall, self.date = time.mktime((2026, 12, day, hour, minute, 0, 0, 0, -1)), f"2026-12-{day}"

    def bed(self, *bed, **more):
        self.at(15)
        who = self.kid("netflix", go=False, **more)
        self.assertEqual(self.act("edit", id=who, bed=list(bed)), {"ok": True})
        self.act("switch", id=who)
        return who

    def test_nothing_opens_at_night(self):
        self.bed(20 * 60, 7 * 60)
        for hour, minute, free in ((15, 0, True), (19, 59, True), (20, 0, False), (23, 59, False), (0, 0, False), (6, 59, False), (7, 0, True)):
            self.at(hour, minute)
            self.assertEqual(self.p.refuse("netflix"), "" if free else "It's bedtime.", (hour, minute))
        self.at(15)
        self.assertIsNone(self.p.state()["left"])  # hours away, so nobody has to hear about it
        self.at(21)
        self.boot()
        self.assertEqual(self.hub.open("netflix")["error"], "It's bedtime.")
        self.assertEqual((self.p.state()["left"], self.p.state()["bed"]), (0, True))

    def test_after_midnight(self):
        self.bed(30, 6 * 60)
        for hour, minute, free in ((23, 59, True), (0, 29, True), (0, 30, False), (5, 59, False), (6, 0, True)):
            self.at(hour, minute)
            self.assertEqual(self.p.refuse("netflix") == "", free, (hour, minute))

    def test_a_message_and_then_the_end(self):
        self.bed(20 * 60, 7 * 60, minutes=240)
        self.at(19, 54)
        self.hub.open("netflix")
        self.hub.check()
        for _ in range(61):
            self.wall += 1
            self.watch(1)
        time.sleep(.05)
        self.assertEqual(len(self.told), 1)
        self.assertIn("Bedtime is in", self.told[0][1])
        self.assertEqual(self.hub.front, "netflix")
        self.at(20)
        self.watch(1)
        self.assertEqual((self.hub.front, self.ended), (None, [500]))

    def test_the_pin_moves_it_for_one_night(self):
        self.bed(20 * 60, 7 * 60)
        self.at(21)
        self.assertEqual(self.act("more", minutes=15)["needs"], "pin")
        self.assertEqual(self.p.refuse("netflix"), "It's bedtime.")
        self.assertEqual(self.act("more", minutes=15, pin=PIN), {"ok": True})
        self.assertEqual((self.p.left(), self.p.refuse("netflix")), (900, ""))
        self.boot()
        self.at(21, 14)
        self.assertEqual(self.p.left(), 60)
        self.at(21, 15)
        self.assertEqual(self.p.left(), 0)
        self.at(9)  # the clock was set back by hours: the extra time doesn't become the whole night
        self.at(5)
        self.assertEqual(self.p.left(), 0)
        self.at(20, 0, 31)
        self.assertEqual(self.p.left(), 0)

    def test_the_pin_before_bedtime_counts_from_bedtime(self):
        self.bed(20 * 60, 7 * 60, minutes=30)
        self.at(19, 50)
        self.p.spend(1800)
        self.act("more", minutes=30, pin=PIN)
        self.assertEqual(self.p.left(), 1800)
        self.at(20, 5)
        self.assertEqual(self.p.refuse("netflix"), "")
        self.at(20, 30)
        self.assertEqual(self.p.refuse("netflix"), "It's bedtime.")

    def test_choices(self):
        self.act("pin", pin=PIN)
        who = self.act("add", name="Robin")["id"]
        self.act("edit", id=who, kid=True)
        for wrong in ([60], [60, 60], [1, 2, 3], [0, 1440]):
            self.assertIn("error", self.act("edit", id=who, bed=wrong))
        self.act("edit", id=who, bed=[1200, 420])
        self.assertEqual(self.p.look()["list"][1]["bed"], [1200, 420])
        self.act("edit", id=who, bed=None)
        self.assertIsNone(self.p.to_bed(self.p.find(who)))
        self.act("edit", id=who, bed=[1200, 420])
        self.act("switch", id=who)
        self.assertIn("error", self.act("edit", id=who, bed=None))  # not from the kids profile itself


if __name__ == "__main__":
    unittest.main()
