import os, shutil, subprocess, tempfile, time, unittest
from pathlib import Path
from unittest import mock

import recover

REAL = subprocess.run


def cp(cmd, **kw):  # macOS has no --reflink
    return REAL([c for c in cmd if not c.startswith("--reflink")] if os.uname().sysname == "Darwin" else cmd, **kw)


class RecoverTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.at = 1_798_000_000
        self.live = self.home / "Drives/Films"
        self.old = self.live / ".snapshots" / time.strftime(recover.STAMP, time.gmtime(self.at))
        (self.old / "Trips/2026").mkdir(parents=True)
        (self.old / "Trips/2026/beach.jpg").write_text("beach")
        (self.old / "notes.txt").write_text("old notes")
        (self.old / "secret").symlink_to("/etc")
        (self.live / "notes.txt").write_text("new notes")
        (self.home / "Shared/Deleted files/work").mkdir(parents=True)
        (self.home / "Shared/Deleted files/work/plan.txt").write_text("plan")
        self.r = recover.Recover(home=self.home)
        for name, new in (("log", lambda *a: None), ("subprocess", mock.Mock(run=cp, DEVNULL=subprocess.DEVNULL))):
            p = mock.patch.object(recover, name, new)
            p.start()
            self.addCleanup(p.stop)

    def put(self, *what):
        got = self.r.put(*what)
        end = time.time() + 10
        while self.r.status()["state"] == "working" and time.time() < end:
            time.sleep(.01)
        return got

    def test_finding(self):
        self.assertEqual([p["id"] for p in self.r.places()], ["drive:Films", "bin:Shared"])
        got = self.r.look("drive:Films", self.at, "")["items"]
        self.assertEqual([(i["name"], i["gone"]) for i in got], [("Trips", True), ("notes.txt", False)])  # and not the link

    def test_putting_back(self):
        self.assertEqual(self.put("drive:Films", self.at, "Trips/2026/beach.jpg"), {"ok": True})
        self.assertEqual(self.r.status()["where"], "Drives/Films/Trips/2026")
        self.assertEqual((self.live / "Trips/2026/beach.jpg").read_text(), "beach")
        self.put("bin:Shared", 0, "work")
        self.assertEqual((self.home / "Shared/work/plan.txt").read_text(), "plan")
        self.assertTrue((self.home / "Shared/Deleted files/work/plan.txt").exists())

    def test_never_replaces(self):
        for _ in range(2):
            self.put("drive:Films", self.at, "notes.txt")
            self.assertEqual(self.r.status()["state"], "done")
        self.assertEqual((self.live / "notes.txt").read_text(), "new notes")
        others = sorted(self.live.glob("notes (*.txt"))
        self.assertEqual([f.read_text() for f in others], ["old notes"] * 2)

    def test_stays_inside(self):
        for place, path in (("drive:Films", "../../x"), ("drive:Films", "secret"), ("drive:Films", "secret/passwd"), ("drive:..", ""), ("drive:Films", "Trips/.."), ("bin:Private", ""), ("x", "")):
            self.assertIn("error", self.r.look(place, self.at, path), (place, path))
            self.assertIn("error", self.r.put(place, self.at, path), (place, path))
        self.assertIn("error", self.r.look("drive:Films", "nonsense", ""))
        self.assertIn("error", self.r.put("drive:Films", self.at, ""))

    def test_a_full_drive_changes_nothing(self):
        with mock.patch.object(recover.shutil, "disk_usage", lambda d: mock.Mock(free=10, total=1000)):
            self.put("drive:Films", self.at, "Trips")
        self.assertEqual(self.r.status()["state"], "failed")
        self.assertIn("space", self.r.status()["message"])
        self.assertFalse((self.live / "Trips").exists())

    def test_a_drive_that_can_only_be_read(self):
        real = os.statvfs(self.home)
        with mock.patch.object(recover.os, "statvfs", lambda d: mock.Mock(wraps=real, f_flag=os.ST_RDONLY)):
            self.put("drive:Films", self.at, "Trips")
        self.assertEqual(self.r.status()["state"], "failed")
        self.assertIn("only read", self.r.status()["message"])
        self.assertFalse((self.live / "Trips").exists())

    def test_half_a_copy_from_before_a_power_cut(self):
        half = self.live / ".Trips.recovering"
        (half / "2026").mkdir(parents=True)
        (half / "2026/beach.jpg").write_text("be")
        self.put("drive:Films", self.at, "Trips")
        self.assertEqual(self.r.status()["state"], "done")
        self.assertEqual([str(f.relative_to(self.live / "Trips")) for f in sorted((self.live / "Trips").rglob("*"))], ["2026", "2026/beach.jpg"])
        self.assertEqual((self.live / "Trips/2026/beach.jpg").read_text(), "beach")
        self.assertEqual((half / "2026/beach.jpg").read_text(), "be")

    def test_after_a_restart_it_says_so(self):
        self.assertIn("restarted", self.r.status()["message"])


if __name__ == "__main__":
    unittest.main()
