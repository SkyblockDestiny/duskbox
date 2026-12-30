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
        self.hits = [HIT]
        p = mock.patch.object(store, "fetch", lambda *a, **k: {"hits": self.hits})
        p.start()
        self.addCleanup(p.stop)

    def test_install_and_remove(self):
        self.assertEqual(self.s.look("vlc"), [{"id": "org.videolan.VLC", "name": "VLC", "sub": "Plays video", "official": True, "installed": False}])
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

    def test_report_reaches_the_tv(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "drives.json"
            self.assertEqual(system.care(f), [])
            f.write_text(json.dumps([{"name": "Films", "mirror": True, "drives": 2, "missing": True, "errors": 0, "snapshots": 3, "newest": 5}]))
            self.assertTrue(system.care(f)[0]["missing"])


if __name__ == "__main__":
    unittest.main()
