import importlib.machinery, importlib.util, json, tempfile, threading, unittest
from pathlib import Path
from unittest import mock

import store, system

loader = importlib.machinery.SourceFileLoader("nas_care", str(Path(__file__).parent / "nas-care"))
care = importlib.util.module_from_spec(importlib.util.spec_from_loader("nas_care", loader))
loader.exec_module(care)


class Hub:
    demo = False

    def __init__(self):
        self.apps, self.lock, self.closed = {"youtube": {}}, threading.RLock(), []

    def close(self, app_id):
        self.closed.append(app_id)


class Settings(dict):
    lock, data = threading.RLock(), property(lambda self: self)

    def set(self, k, v):
        self[k] = v


HIT = {"app_id": "org.videolan.VLC", "name": "VLC", "summary": "Plays video", "arches": ["x86_64"], "verification_verified": True}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.hub, self.settings, self.ran, self.works = Hub(), Settings(), [], True
        self.s = store.Store(self.hub, self.settings)
        self.s.run = lambda *cmd: self.ran.append(cmd) or self.works
        p = mock.patch.object(store.threading, "Thread", lambda target, args, daemon: mock.Mock(start=lambda: target(*args)))
        p.start()
        self.addCleanup(p.stop)
        self.hits, self.dir = [HIT], tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(store, "ICONS", Path(self.dir.name) / "icons")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(store, "fetch", lambda url, *a, raw=False, **k: (b"png", "image/png") if raw else {"hits": self.hits})
        p.start()
        self.addCleanup(p.stop)

    def test_install_and_remove(self):
        self.assertEqual(self.s.look("vlc"), [{"id": "org.videolan.VLC", "name": "VLC", "sub": "Plays video", "official": True, "pic": False, "installed": False}])
        self.assertEqual(self.s.act("install", "app", "org.videolan.VLC"), {"ok": True})
        self.assertEqual(self.s.status()["state"], "done")
        self.assertIn("--user", self.ran[-1])
        self.assertEqual(self.hub.apps["flat-org.videolan.VLC"]["cmd"], ["flatpak", "run", "org.videolan.VLC"])
        self.assertTrue(self.s.look("vlc")[0]["installed"])
        again = Hub()
        store.Store(again, self.settings)
        self.assertIn("flat-org.videolan.VLC", again.apps)  # still there after a restart
        self.s.act("remove", "app", "org.videolan.VLC")
        self.assertNotIn("flat-org.videolan.VLC", self.hub.apps)
        self.assertEqual(self.hub.closed, ["flat-org.videolan.VLC"])

    def test_failure_changes_nothing(self):
        self.works = False
        self.s.look("vlc")
        self.s.act("install", "app", "org.videolan.VLC")
        self.assertEqual(self.s.status()["state"], "failed")
        self.assertEqual(list(self.hub.apps), ["youtube"])

    def test_only_apps_the_store_showed(self):
        self.assertIn("error", self.s.act("install", "app", "org.videolan.VLC"))
        self.assertIn("error", self.s.act("run", "app", "org.videolan.VLC"))
        self.hits = [{**HIT, "app_id": x} for x in ("--help", "a b.c.d", "one.two", "../x.y.z", "")] + [{**HIT, "arches": ["aarch64"]}]
        self.assertEqual(self.s.look("x"), [])
        self.s.server_apps = lambda: [{"id": "navidrome", "name": "Navidrome"}]
        self.assertIn("error", self.s.act("install", "server", "--x"))
        self.assertEqual(self.ran, [])
        self.s.act("install", "server", "navidrome")
        self.assertEqual(self.ran, [("sudo", "-n", store.TOOL, "add", "navidrome")])

    def test_server_app_with_a_tile(self):
        self.s.server_apps = lambda: [{"id": "navidrome", "name": "Navidrome"}, {"id": "mealie", "name": "Mealie"}]
        self.settings["layout"] = {"hidden": ["navidrome", "youtube"]}
        for app in "navidrome", "mealie":
            self.s.act("install", "server", app)
        self.assertEqual(list(self.hub.apps), ["youtube", "navidrome"])
        self.assertEqual(self.settings["layout"]["hidden"], ["youtube"])
        served = Path(self.dir.name) / "served"
        (served / "navidrome").mkdir(parents=True)
        with mock.patch.object(store, "SERVED", served):
            self.assertNotIn("navidrome", store.Store(Hub(), self.settings).hub.apps)  # its data is there, but it was removed
            (served / "navidrome" / "duskbox.json").write_text("{}")
            self.assertIn("navidrome", store.Store(Hub(), self.settings).hub.apps)  # also when it was added in the setup or a terminal
        self.hub.apps = {"youtube": {}}
        self.s.server_apps = lambda: [{"id": "newfoundland", "name": "Newfoundland"}, {"id": "navidrome", "name": "Navidrome"}]
        self.s.act("install", "server", "newfoundland")  # brings Navidrome along
        self.assertEqual(list(self.hub.apps), ["youtube", "navidrome", "newfoundland"])
        self.s.act("remove", "server", "newfoundland")
        self.assertEqual(list(self.hub.apps), ["youtube", "navidrome"])
        self.works = False
        self.s.act("remove", "server", "navidrome")
        self.assertIn("navidrome", self.hub.apps)
        self.works = True
        self.s.act("remove", "server", "navidrome")
        self.assertEqual(list(self.hub.apps), ["youtube"])

    def test_server_app_on_the_tv(self):
        opened = []
        self.hub.open = lambda *a: opened.append(a) or {"ok": True}
        self.s.server_apps = lambda: [{"id": "mealie", "port": 9925, "installed": True}, {"id": "cockpit", "port": 9090, "installed": True}, {"id": "kavita", "port": 5050, "installed": False}]
        self.assertEqual([self.s.act("show", "server", i) for i in ("mealie", "cockpit")], [{"ok": True}] * 2)
        self.assertEqual(opened, [("browser", "http://127.0.0.1:9925/"), ("browser", "https://127.0.0.1:9090/")])
        for i in "kavita", "nope", "", "../x":
            self.assertIn("error", self.s.act("show", "server", i))
        self.assertEqual((len(opened), self.ran), (2, []))

    def test_library(self):
        self.hits = [{**HIT, "icon": store.PICTURES + "a.png"}, {**HIT, "app_id": "com.valvesoftware.Steam"}]
        self.assertEqual([a["id"] for a in self.s.look(group="games")], ["org.videolan.VLC"])  # Steam is already here
        self.assertIn("error", self.s.look(group="../../search"))
        self.assertEqual(self.s.look(group="installed"), [])
        self.s.act("install", "app", "org.videolan.VLC")
        self.assertEqual([a["id"] for a in self.s.look(group="installed")], ["org.videolan.VLC"])
        later = store.Store(Hub(), self.settings)  # offline, after a restart
        self.assertEqual(later.picture("icon", "org.videolan.VLC"), (b"png", "image/png"))
        self.s.server_apps = lambda: {"error": "Server apps aren't set up."}
        self.s.act("update", None, None)
        self.assertEqual(self.ran[-1][:2], ("flatpak", "update"))
        self.assertEqual(self.s.status()["state"], "done")

    def test_update_includes_server_apps(self):
        self.s.server_apps = lambda: [{"id": "immich", "installed": True}, {"id": "mealie", "installed": False}, {"id": "kavita", "installed": True}]
        self.s.act("update", None, None)
        self.assertEqual([c[-2:] for c in self.ran[1:]], [("update", "immich"), ("update", "kavita")])  # not the removed one: that would start it again
        self.assertEqual(self.s.status()["state"], "done")
        self.s.run = lambda *cmd: self.ran.append(cmd) or "immich" not in cmd
        self.s.act("update", None, None)
        self.assertEqual(self.ran[-1][-1], "kavita")  # one that fails doesn't hold up the rest
        self.assertEqual(self.s.status()["state"], "failed")

    def test_added_again_after_hiding(self):
        app, tile = "org.videolan.VLC", "flat-org.videolan.VLC"
        self.s.look("vlc")
        self.s.act("install", "app", app)
        layout = {"home": ["youtube"], "more": [], "hidden": ["tubi", tile]}
        self.settings.update(layout=layout, profiles={"own": {"p2": {"layout": layout}, "p3": {}}})
        self.s.act("remove", "app", app)
        self.s.act("install", "app", app)
        for own in (self.settings, self.settings["profiles"]["own"]["p2"]):
            self.assertEqual(own["layout"], {"home": ["youtube"], "more": [], "hidden": ["tubi"]})

    def test_sites(self):
        listed = self.s.look(group="tv")
        self.assertEqual(len({a["id"] for a in listed}), len(store.SITES))
        for a in store.SITES.values():
            self.assertRegex(a["url"], r"^https://[\w.-]+/[\w./-]*$")
            self.assertNotIn("&", a["name"] + a["sub"])
        self.assertEqual([a["id"] for a in self.s.look("public ger")][:2], ["web-ard", "web-zdf"])
        with mock.patch.object(store, "fetch", side_effect=OSError):  # adding one needs no download
            self.assertEqual([a["name"] for a in self.s.look("arte")], ["ARTE"])
            self.assertIn("error", self.s.look("vlc"))
            self.assertEqual(self.s.act("install", "app", "web-arte"), {"ok": True})
        self.assertEqual((self.s.status()["state"], self.ran), ("done", []))
        tile = self.hub.apps["web-arte"]
        self.assertEqual((tile["url"], tile["more"], tile["pad"]), ("https://www.arte.tv/", True, "web"))
        self.assertEqual([(a["id"], a["pic"], a["tile"]) for a in self.s.look(group="installed")], [("web-arte", False, "web-arte")])
        self.settings["installed"]["web-gone"] = {"name": "Gone", "sub": ""}  # from a list that has changed since
        again = Hub()
        store.Store(again, self.settings)
        self.assertEqual(list(again.apps), ["youtube", "web-arte"])
        self.s.act("remove", "app", "web-arte")
        self.assertNotIn("web-arte", self.hub.apps)
        self.assertEqual((self.hub.closed, self.ran), (["web-arte"], []))

    def test_says_what_went_wrong(self):
        del self.s.run
        self.s.look("vlc")
        for said, word in (("error: Not enough disk space to complete this operation", "free space on this PC"), ("write /x: no space left on device", "free space on this PC"),
                           ("While fetching: [6] Could not resolve hostname (Could not resolve host: dl.flathub.org)", "internet"), ("something else", "It didn't work")):
            with mock.patch.object(store.subprocess, "run", lambda *a, said=said, **k: mock.Mock(returncode=1, stderr=said, stdout="")):
                self.s.act("install", "app", "org.videolan.VLC")
            self.assertEqual(self.s.status()["state"], "failed")
            self.assertIn(word, self.s.status()["message"])

    def test_remove_what_is_already_gone(self):
        self.s.look("vlc")
        self.s.act("install", "app", "org.videolan.VLC")
        del self.s.run
        with mock.patch.object(store.subprocess, "run", lambda *a, **k: mock.Mock(returncode=1, stderr="error: org.videolan.VLC/*unspecified*/*unspecified* not installed", stdout="")):
            self.s.act("remove", "app", "org.videolan.VLC")
        self.assertEqual(self.s.status()["state"], "done")
        self.assertNotIn("flat-org.videolan.VLC", self.hub.apps)

    def test_server_apps_say_how_they_are(self):
        apps = [{"id": "mealie", "port": 9925, "installed": True}, {"id": "immich", "port": 2283, "installed": True}, {"id": "kavita", "port": 5050, "installed": False}]
        mock.patch.stopall()  # it asks them all at once, with real threads
        with mock.patch.object(store.subprocess, "run", lambda *a, **k: mock.Mock(stdout=json.dumps(apps))), mock.patch.object(store, "running", lambda p: p == 9925), \
                mock.patch.object(store, "address", lambda: "192.168.1.20"):
            got = self.s.server_apps()
        self.assertEqual([a.get("running") for a in got], [True, False, None])
        self.assertEqual([a.get("address") for a in got], ["192.168.1.20", "192.168.1.20", None])

    def test_pictures_only_from_the_store(self):
        self.hits = [{**HIT, "icon": "http://127.0.0.1:8096/secret"}]
        self.s.look("vlc")
        self.assertIsNone(self.s.picture("icon", "org.videolan.VLC"))
        self.assertIsNone(self.s.picture("icon", "../../../etc/passwd"))
        self.assertIsNone(self.s.picture("shot", "org.videolan.VLC"))

    def test_one_at_a_time(self):
        self.s.look("vlc")
        self.s.job = {"id": "x", "name": "Big game", "state": "working"}
        self.assertIn("Big game", self.s.act("install", "app", "org.videolan.VLC")["error"])


class CareTest(unittest.TestCase):
    def test_what_stays(self):
        now, hour, day = 1_800_000_000, 3600, 86400
        stay, t = set(), now - 90 * day
        while t <= now:  # as it goes in real life: a new one every hour, clearing out each time
            stay = care.keep(stay | {t}, t)
            t += hour
        ages = sorted(now - t for t in stay)
        self.assertEqual(sum(a <= day for a in ages), 25)
        self.assertTrue(35 <= len(ages) <= 50, len(ages))
        self.assertTrue(50 * day < ages[-1] <= 60 * day)
        for want in range(1, 14):
            self.assertTrue(any(abs(a - want * day) <= day for a in ages))

    def test_full_drive_or_wrong_clock_keeps_a_day(self):
        now, had = 1_800_000_000, {}
        def btrfs(*args, **kw):
            if args[1] == "delete":
                had.pop(next(t for t, p in had.items() if p == args[-1]), None)
        with mock.patch.object(care, "folder", lambda d: Path("/x")), mock.patch.object(care, "snapshots", lambda f: dict(had)), mock.patch.object(care, "btrfs", btrfs):
            for free, jump in ((1, 0), (90, 5 * 365 * 86400)):
                had.clear()
                had.update({now - h * 3600: Path(f"/x/{h}") for h in range(2, 60)})
                with mock.patch.object(care.shutil, "disk_usage", lambda d: mock.Mock(free=free, total=100)):
                    self.assertGreaterEqual(len(care.snapshot(Path("/d"), now + jump)), 24)
            had[now + 10**8] = Path("/x/future")
            with mock.patch.object(care.shutil, "disk_usage", lambda d: mock.Mock(free=90, total=100)):
                self.assertIn(now, care.snapshot(Path("/d"), now))  # one from the future doesn't stop new ones

    def test_drives_that_did_not_open(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "fstab"
            f.write_text("# x\nUUID=1 / ext4 defaults 0 1\nUUID=2 /home/me/Drives/Photos btrfs nofail 0 0\nUUID=3 /home/me/Drives/Old ext4 nofail 0 0\n")
            self.assertEqual(care.absent(Path("/home/me"), f), [Path("/home/me/Drives/Photos")])

    def test_finds_only_its_drives(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "mounts"
            f.write_text("/dev/a / btrfs rw 0 0\n/dev/b /home/me/Drives/My\\040Films btrfs rw 0 0\n/dev/c /home/me/Drives/Old ext4 rw 0 0\n/dev/d /home/me/Drives/x/y btrfs rw 0 0\n")
            self.assertEqual(care.drives(Path("/home/me"), f), [Path("/home/me/Drives/My Films")])

    def test_wont_use_a_planted_folder(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "drive").mkdir()
            (Path(d) / "drive/.snapshots").symlink_to(d)
            with self.assertRaises(RuntimeError):
                care.folder(Path(d) / "drive")

    def test_backup_warnings(self):
        now = int(system.time.time())
        good = {"to": "Backup", "ok": True, "message": "", "last": now, "since": 0, "damaged": False}
        for change, want in (({}, []), ({"ok": False, "message": "Full"}, ["backup"]), ({"last": now - 4 * 86400}, ["backup"]), ({"damaged": True}, ["backup-damaged"])):
            h = system.Health()
            with mock.patch.object(system, "backup", lambda: {**good, **change}), mock.patch.object(system, "disks", lambda: []), mock.patch.object(system, "temps", lambda: {}), \
                    mock.patch.object(system, "restart_pending", lambda: False), mock.patch.object(system, "failing_drives", lambda d: []), mock.patch.object(system, "care", lambda: []), mock.patch.object(system, "offsite", lambda: None), mock.patch.object(system, "pool", lambda: None), mock.patch.object(system, "programs", lambda: []):
                h.step(1000)
            self.assertEqual([n["id"] for n in h.notices], want)
            with mock.patch.object(system, "offsite", lambda: {**good, **change}), mock.patch.object(system, "backup", lambda: None), mock.patch.object(system, "disks", lambda: []), mock.patch.object(system, "temps", lambda: {}), \
                    mock.patch.object(system, "restart_pending", lambda: False), mock.patch.object(system, "failing_drives", lambda d: []), mock.patch.object(system, "care", lambda: []), \
                    mock.patch.object(system, "programs", lambda: None), mock.patch.object(system, "pool", lambda: {"ok": good["ok"], "message": "", "last": now, **change}):
                h = system.Health()
                h.step(1000)
            self.assertEqual([n["id"] for n in h.notices], [w.replace("backup", "backup-offsite") for w in want] + ["pool"] * (want == ["backup"]))

    def test_own_programs(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(system.programs(Path(d)), [])  # without any, nothing is asked
            (Path(d) / "bot").mkdir()
            (Path(d) / "bot/own").touch()
            for said, want in (('[{"id": "bot", "state": "failing", "port": 0}]', [{"id": "bot", "state": "failing", "port": 0}]), ("", None), ('[{"id": "bot"}]', None)):
                with mock.patch.object(system, "quiet", lambda *a, **k: said):
                    self.assertEqual(system.programs(Path(d)), want)
        h = system.Health()
        names = ("backup", "offsite", "pool")
        with mock.patch.multiple(system, disks=lambda: [], temps=lambda: {}, restart_pending=lambda: False, failing_drives=lambda d: [], care=lambda: [], **{n: lambda: None for n in names},
                                 programs=lambda: [{"id": "bot", "state": "failing", "port": 0}, {"id": "ok", "state": "running", "port": 0}]):
            h.step(1000)
        self.assertEqual([(n["id"], n["title"]) for n in h.notices], [("program-bot", "bot keeps stopping")])

    def test_what_the_tv_may_do_with_them(self):
        import extras
        from types import SimpleNamespace as S
        x, ran = S(hub=S(demo=False), demo_state={}, health=S(kept={"programs": 1})), []
        with mock.patch.object(extras.subprocess, "run", lambda cmd, **k: ran.append(cmd) or S(returncode=0, stdout="hello", stderr="")):
            ask = lambda *a: extras.Extras.programs(x, *a)
            self.assertEqual((ask("log", "bot"), ask("stop", "bot")), ({"text": "hello"}, {"ok": True}))
            self.assertEqual(ran[-1][3:], ["program", "stop", "bot"])
            for bad in (("remove", "bot"), ("stop", "../x"), ("stop", ""), ("stop", None), ("add", "bot"), ("log", "-f")):
                self.assertIn("error", ask(*bad))
        self.assertEqual(len(ran), 2)

    def test_report_reaches_the_tv(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "drives.json"
            self.assertEqual(system.care(f), [])
            f.write_text(json.dumps([{"name": "Films", "mirror": True, "drives": 2, "missing": True, "errors": 0, "snapshots": 3, "newest": 5}]))
            self.assertTrue(system.care(f)[0]["missing"])


if __name__ == "__main__":
    unittest.main()
