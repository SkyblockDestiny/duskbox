import importlib.machinery, importlib.util, io, json, os, subprocess, sys, tempfile, threading, time, types, unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import storage

loader = importlib.machinery.SourceFileLoader("nas_tool", str(Path(__file__).parent / "nas-tool"))
tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("nas_tool", loader))
loader.exec_module(tool)
MIB = 1 << 20


def node(path, kind="disk", fs=None, uuid=None, at=(), kids=(), pt=None, ro=False, size=4 * 10**12, **more):
    return {"path": path, "type": kind, "size": size, "fstype": fs, "label": more.get("label"), "uuid": uuid, "mountpoints": list(at) or [None], "pttype": pt, "ro": ro,
            "model": more.get("model", "Disk"), "serial": path[-1], "tran": more.get("tran", "sata"), "children": list(kids)}


def said(code=0, out="", err=""):
    return mock.Mock(returncode=code, stdout=out, stderr=err)


class Patched(unittest.TestCase):
    def patch(self, where, name, new):
        p = mock.patch.object(where, name, new)
        p.start()
        self.addCleanup(p.stop)
        return new

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(os.path.realpath(d.name))
        self.home = self.dir / "home"
        for f in ("etc/samba", "proc", "sys/sdz/holders", "home/Drives"):
            (self.dir / f).mkdir(parents=True)
        self.patch(tool, "ETC", self.dir / "etc")
        self.patch(tool, "PROC", self.dir / "proc")
        self.patch(tool, "SYS", self.dir / "sys")
        self.patch(tool, "PRIVATE", self.dir / "private")
        self.patch(tool, "owner", types.SimpleNamespace(pw_name="me", pw_dir=str(self.home), pw_uid=os.getuid(), pw_gid=os.getgid()))
        self.ran = []
        self.patch(tool, "run", lambda *cmd, **kw: self.ran.append((cmd, kw)) or said())

    def no(self, f, *args):
        with self.assertRaises(tool.No) as got:
            f(*args)
        return str(got.exception)


class TurnTest(Patched):
    def test_two_that_look_at_once_take_turns(self):
        at, most = [0], [0]

        def why_not(dev):
            at[0] += 1
            most[0] = max(most[0], at[0])
            time.sleep(.02)
            at[0] -= 1
            return ""
        self.patch(tool, "why_not", why_not)
        both = [threading.Thread(target=tool.trouble, args=("/dev/sdz",)) for _ in range(6)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(most, [1])


class ArgumentsTest(Patched):
    def test_only_these_actions(self):
        key = "0123456789abcdef"
        for good in (["drives"], ["add", key, "Films"], ["prepare", "Films", key], ["prepare", "Films", key, key[::-1]], ["replace", "Films", key], ["continue"], ["share"], ["password"],
                     ["password", "sam"], ["add-person", "sam"], ["remove-person", "sam"], ["settings"], ["backup"], ["backup-choices"], ["backup-days"], ["backup-setup", "Films", "no", "yes", "-"],
                     ["backup-setup", "Films", "yes", "no", "Photos,Old_1"], *(["backup-restore", "a" * 64, p] for p in ("all", "Shared", "People", "Media", "Photos", "Drives/Films"))):
            self.assertTrue(callable(tool.understand(good)), good)
        for bad in ([], [""], ["work"], ["format", key], ["drives", "x"], ["add", key], ["add", "Films", key], ["prepare", "Films"], ["prepare", "Films", key, key, key], ["prepare", "Films", "/dev/sda"], ["prepare", "Films", key + "\n"],
                    ["prepare", "Films", key.upper()], ["prepare", "Films", "--force"], ["prepare", "--force", key], ["share", "secret123"], ["password", "sam", "secret123"], ["continue", key], ["--help"], ["backup", ""], ["backup", "now"], ["backup", key], ["backup", "duskbox-backup.service"], ["backup", "--force"],
                    ["backup-setup", "Films", "no", "yes"], ["backup-setup", "../x", "no", "yes", "-"], ["backup-setup", "Films", "maybe", "yes", "-"], ["backup-setup", "Films", "no", "yes", "a,,b"], ["backup-setup", "Films", "no", "yes", "a,../b"],
                    ["backup-setup", "Films", "no", "yes", "--x"[:1] + "x"], ["backup-days", "x"], ["backup-restore", "latest", "all"], ["backup-restore", "a" * 64, "/etc"], ["backup-restore", "a" * 64, "Drives/../x"], ["backup-restore", "a" * 64, "Shared\n"], ["backup-restore", "a" * 63, "all"]):
            self.no(tool.understand, bad)

    def test_back_up_now(self):
        self.assertIn("aren't set up", self.no(tool.backup_now))
        self.assertEqual(self.ran, [])
        unit = self.dir / "etc/systemd/system/duskbox-backup.service"
        unit.parent.mkdir(parents=True)
        unit.touch()
        tool.understand(["backup"])()
        self.assertEqual([cmd for cmd, _ in self.ran], [("systemctl", "start", "--no-block", "duskbox-backup.service")])

    def test_backups_from_the_tv(self):
        self.patch(tool, "BACKUP", self.dir / "duskbox-backup")
        self.assertIn("installer again", self.no(tool.backup_choices))
        tool.BACKUP.touch()
        answers = [said(0, '[{"name": "Films", "kind": "new", "free": 1, "used": 2}]')]
        self.patch(tool, "run", lambda *cmd, **kw: self.ran.append((cmd, kw)) or answers[0])
        with mock.patch("sys.stdout", io.StringIO()) as out:
            tool.backup_choices()
        self.assertEqual(json.loads(out.getvalue())[0]["name"], "Films")
        key = "-".join(["abcde"] * 5)
        with mock.patch("sys.stdin", io.StringIO(key + "\n")):
            tool.backup_setup("Films", "no", "yes", "Photos,Old")
        cmd, kw = self.ran[-1]
        self.assertEqual((cmd[1:], kw["stdin"]), (("tv-setup", "me", "Films", "no", "yes", "Photos", "Old"), key + "\n"))  # the key never shows among the running programs
        with mock.patch("sys.stdin", io.StringIO(key + "\n")):
            tool.backup_setup("Films", "no", "yes", "-")
        self.assertEqual(self.ran[-1][0][-1], "yes")
        answers[0] = said(3, err="restic says something\nThat key doesn't fit the backup on Films.\n")
        with mock.patch("sys.stdin", io.StringIO(key + "\n")):
            self.assertEqual(self.no(tool.backup_setup, "Films", "no", "yes", "-"), "That key doesn't fit the backup on Films.")
        for f, args in ((tool.backup_days, ()), (tool.backup_restore, ("a" * 64, "all"))):
            self.assertIn("aren't set up", self.no(f, *args))
        (self.dir / "etc/duskbox-backup").mkdir()
        (self.dir / "etc/duskbox-backup/config").touch()
        answers[0] = said(0, json.dumps([{"id": "a" * 64, "time": 5, "old": "/home/me", "parts": ["Shared"]}]))
        with mock.patch("sys.stdout", io.StringIO()) as out:
            tool.backup_days()
        self.assertEqual(json.loads(out.getvalue()), [{"id": "a" * 64, "time": 5, "parts": ["Shared"]}])
        answers[0] = said(0, "active\n")
        self.assertIn("already", self.no(tool.backup_restore, "a" * 64, "all"))
        self.patch(tool, "REPORT", self.dir / "mirror.json")
        (self.dir / "restore.json").touch()
        answers[0] = said(0, "inactive\n")
        tool.backup_restore("a" * 64, "all")
        self.assertEqual(self.ran[-1][0][-3:], ("tv-restore", "a" * 64, "all"))
        self.assertFalse((self.dir / "restore.json").exists())  # what the last one said

    def test_odd_names(self):
        key = "0123456789abcdef"
        for name in ("", ".", "..", "a/b", "/etc", "-rf", "a b", "a\nb", "Films\n", "$(id)", "x" * 17, "é", "a\\040b", "a,suid"):
            self.no(tool.understand, ["prepare", name, key])
            self.no(tool.understand, ["add", key, name])
            self.no(tool.understand, ["replace", name, key])
        for who in ("", "a", "Sam", "sam smith", "-x", "../x", "sam\n", "9lives", "x" * 17, "sam;id"):
            self.no(tool.understand, ["add-person", who])
            self.no(tool.understand, ["password", who])

    def test_needs_sudo_from_a_normal_user(self):
        self.patch(tool.os, "chdir", lambda d: None)
        self.patch(tool.os, "umask", lambda m: None)
        self.patch(tool.os, "geteuid", lambda: 0)
        work = self.patch(tool, "work", mock.Mock())
        for caller, args in ((None, ["drives"]), ("root", ["drives"]), ("root", ["work"]), ("me", ["work"])):
            with mock.patch.dict(os.environ, {"SUDO_USER": caller} if caller else {}, clear=True), mock.patch.object(sys, "argv", ["x", *args]), mock.patch.object(sys, "stderr", io.StringIO()), \
                    self.assertRaises(SystemExit) as end:
                tool.main()
            self.assertEqual(end.exception.code, 2)
        work.assert_not_called()

    def test_passwords_come_from_stdin(self):
        for text, good in (("secret123\n", True), ("short\n", False), ("", False), (" " * 9 + "\n", False), ("x" * 101 + "\n", False), ("with\ttab123\n", False), ("two words ü\n", True)):
            with mock.patch.object(sys, "stdin", io.StringIO(text)):
                self.assertEqual(tool.ask(), text.rstrip("\n")) if good else self.no(tool.ask)
        tool.set_password("sam", "secret123")
        cmd, kw = self.ran[-1]
        self.assertNotIn("secret123", " ".join(cmd))
        self.assertEqual(kw["stdin"], "secret123\nsecret123\n")


class LookTest(Patched):
    def look(self, *found):
        with mock.patch.object(tool, "trouble", lambda dev: "It isn't completely blank." if dev == "/dev/sdr" else ""):
            return {d["dev"]: (d["use"], d["why"]) for d in tool.look(list(found))}

    def test_what_each_drive_may_be_used_for(self):
        (self.dir / "etc/fstab").write_text("UUID=known /home/me/Drives/Old ext4 nofail 0 0\n")
        got = self.look(
            node("/dev/sda", pt="gpt", kids=[node("/dev/sda1", "part", "vfat", "1", ["/boot/efi"]), node("/dev/sda2", "part", "ext4", "2", ["/"]), node("/dev/sda3", "part", "ntfs", "3")]),
            node("/dev/sdb"), node("/dev/sdr"), node("/dev/sdc", fs="exfat", uuid="AB-1"), node("/dev/sdd", fs="ext4", uuid="known"), node("/dev/sde", pt="gpt"), node("/dev/sdf", fs="crypto_LUKS", uuid="5"),
            node("/dev/sdg", fs="LVM2_member", uuid="6", kids=[node("/dev/mapper/x", "lvm", "ext4", "7", ["/srv"])]), node("/dev/sdh", fs="linux_raid_member", uuid="8", kids=[node("/dev/md0", "raid1", "ext4", "9")]),
            node("/dev/sdi", pt="gpt", kids=[node("/dev/sdi1", "part", "ntfs", "10"), node("/dev/sdi2", "part", "crypto_LUKS", "11")]), node("/dev/sdj", pt="dos", kids=[node("/dev/sdj1", "part")]),
            node("/dev/sdk", fs="btrfs", uuid="12", at=["/media/x"]), node("/dev/sdl", fs="btrfs", uuid="12"), node("/dev/sdm", ro=True, fs="ext4", uuid="13"), node("/dev/sdn", size=0),
            node("/dev/loop0", "loop"), node("/dev/zram0"), node("/dev/sr0", "rom"), node("/dev/mmcblk0boot0"), node("/dev/sdo", at=["[SWAP]"], fs="swap", uuid="14"))
        use = {}
        for dev, (what, _) in got.items():
            use.setdefault(what, []).append(dev.removeprefix("/dev/"))
        self.assertEqual(use, {"busy": ["sda", "sdd", "sdg", "sdi", "sdk", "sdl", "sdo"], "empty": ["sdb"], "files": ["sdc", "sdi1"], "no": ["sdr", "sde", "sdf", "sdh", "sdj", "sdm"]})
        self.assertIn("runs from it", got["/dev/sda"][1])
        self.assertTrue(all(why for what, why in got.values() if what in ("no", "busy")))

    def test_ids_and_words(self):
        with mock.patch.object(tool, "trouble", lambda dev: ""):
            a, b = tool.look([node("/dev/sdb", model='<b>"WD"\n Red|x</b>'), node("/dev/sdc")])
        self.assertTrue(tool.ID.fullmatch(a["id"]) and a["id"] != b["id"])
        self.assertEqual(a["model"], "bWD Redxb")
        with mock.patch.object(tool, "look", lambda: [{**a, "use": "busy", "why": "It is in use."}, b]):
            self.assertIn("in use", self.no(tool.pick, a["id"], "empty"))
            self.assertIn("is empty", self.no(tool.pick, b["id"], "files"))
            self.assertEqual(tool.pick(b["id"], "empty"), b)
            self.assertEqual(self.no(tool.pick, "0" * 16, "empty"), tool.GONE)


class BlankTest(Patched):
    """The last look at a drive before it is prepared, with a file in place of the drive"""
    def setUp(self):
        super().setUp()
        self.disk = self.dir / "disk"
        with open(self.disk, "wb") as f:
            f.truncate(300 * MIB)
        real_open, real_lstat = os.open, os.lstat
        self.opened = lambda path, *a, **k: real_open(self.disk if path == "/dev/sdz" else path, *a, **k)
        self.patch(tool.os, "open", lambda *a, **k: self.opened(*a, **k))
        self.patch(tool.os, "lstat", lambda path, **k: mock.Mock(st_mode=0o060660) if path == "/dev/sdz" else real_lstat(path, **k))
        self.signs, self.probe = said(), said(2)
        self.patch(tool, "run", lambda *cmd, **kw: self.signs if cmd[0] == "wipefs" else self.probe)

    def write(self, at, data):
        with open(self.disk, "r+b") as f:
            f.seek(at)
            f.write(data)

    def test_blank(self):
        self.assertEqual(tool.trouble("/dev/sdz"), "")

    def test_any_data_at_the_start_or_end(self):
        for at in (0, 512, MIB - 1, 300 * MIB - 1):
            self.write(at, b"x")
            self.assertIn("blank", tool.trouble("/dev/sdz"), at)
            self.write(at, b"\0")
        self.assertEqual(tool.trouble("/dev/sdz"), "")

    def test_any_doubt_is_a_no(self):
        for signs, probe in ((said(0, "0x438 ext4"), said(2)), (said(1), said(2)), (said(), said(0, "TYPE=ext4")), (said(), said(8)), (said(), said(0)), (said(), said(4)), (said(), said(2, "PTTYPE=gpt"))):
            self.signs, self.probe = signs, probe
            self.assertIn("empty", tool.trouble("/dev/sdz"))

    def test_in_use(self):
        (self.dir / "proc/swaps").write_text("Filename Type\n/dev/sdz partition 1 0 -2\n")
        self.assertIn("in use", tool.trouble("/dev/sdz"))
        (self.dir / "proc/swaps").unlink()
        (self.dir / "proc/self").mkdir()
        (self.dir / "proc/self/mountinfo").write_text("36 35 8:0 / /media/x rw - ext4 /dev/sdz rw\n")
        self.assertIn("in use", tool.trouble("/dev/sdz"))
        (self.dir / "proc/self/mountinfo").unlink()
        (self.dir / "sys/sdz/holders/md0").touch()
        self.assertIn("in use", tool.trouble("/dev/sdz"))
        (self.dir / "sys/sdz/holders/md0").unlink()
        (self.dir / "sys/sdz/sdz1").mkdir()
        (self.dir / "sys/sdz/sdz1/partition").touch()
        self.assertIn("partitions", tool.trouble("/dev/sdz"))
        (self.dir / "sys/sdz/sdz1/partition").unlink()
        self.assertEqual(tool.trouble("/dev/sdz"), "")

        def held(*a, **k):
            raise OSError(16, "busy")
        self.opened = held
        self.assertIn("in use", tool.trouble("/dev/sdz"))

    def test_only_whole_drives(self):
        for dev in ("/dev/sdz1", "/dev/nvme0n1p2", "/dev/../etc/passwd", "/dev/mapper/root", "/dev/md0", "/dev/sdz\n", "/etc/passwd", "sdz", ""):
            self.assertTrue(tool.trouble(dev), dev)

    def test_small(self):
        with open(self.disk, "r+b") as f:
            f.truncate(100 * MIB)
        self.assertIn("small", tool.trouble("/dev/sdz"))


class PrepareTest(Patched):
    def setUp(self):
        super().setUp()
        self.found = [{"id": c * 16, "dev": f"/dev/sd{c}", "use": u, "why": ""} for c, u in (("a", "empty"), ("b", "empty"), ("c", "files"))]
        self.patch(tool, "look", lambda: self.found)
        self.troubles = {}
        self.patch(tool, "trouble", lambda dev: self.troubles.get(dev, ""))
        self.attached = []
        self.patch(tool, "attach", lambda *a, **k: self.attached.append(a[2:]))

        @contextmanager
        def held(*a, **k):
            yield 9
        self.patch(tool, "drives", held)
        self.patch(tool, "spot", held)

    def made(self):
        return [cmd for cmd, _ in self.ran if cmd[0] == "mkfs.btrfs"]

    def test_one_and_two(self):
        tool.prepare("Films", "a" * 16)
        tool.prepare("Photos", "a" * 16, "b" * 16)
        self.assertEqual(self.made(), [("mkfs.btrfs", "-q", "-L", "Films", "/dev/sda"), ("mkfs.btrfs", "-q", "-L", "Photos", "-d", "raid1", "-m", "raid1", "/dev/sda", "/dev/sdb")])
        self.assertEqual(self.attached, [("Films", "/dev/sda"), ("Photos", "/dev/sda")])

    def test_never_with_files(self):
        for keys in (["c" * 16], ["a" * 16, "c" * 16], ["d" * 16], ["a" * 16, "a" * 16]):
            self.no(tool.prepare, "Films", *keys)
        self.troubles["/dev/sdb"] = "It isn't empty."  # something was written since it was listed
        self.no(tool.prepare, "Films", "a" * 16, "b" * 16)
        self.assertEqual(self.made(), [])

    def test_never_forces(self):
        code = (Path(__file__).parent / "nas-tool").read_text()
        self.assertNotIn("--force", code)
        self.assertNotIn('"mkfs.btrfs", "-f"', code)
        self.assertEqual(code.count('"mkfs.btrfs"'), 1)
        self.assertEqual(code.count('"wipefs", "--no-act"'), code.count('"wipefs"'))


class FoldersTest(Patched):
    def setUp(self):
        super().setUp()
        self.patch(tool, "as_owner", lambda *cmd: None)

    def test_no_links(self):
        with tool.drives() as folder:
            self.assertTrue(os.path.samestat(os.fstat(folder), (self.home / "Drives").stat()))
        (self.home / "Drives").rmdir()
        (self.home / "Drives").symlink_to(self.dir / "etc")
        self.no(tool.drives().__enter__)
        tool.owner.pw_dir = str(self.dir / "link")
        (self.dir / "link").symlink_to(self.home)
        self.no(tool.drives().__enter__)

    def test_spot(self):
        (self.home / "Drives/Taken").mkdir()
        (self.home / "Drives/Link").symlink_to(self.dir / "etc")
        with tool.drives() as folder:
            for name in ("Taken", "Link"):
                self.no(tool.spot(folder, name, new=True).__enter__)
            for name in ("Link", "Gone", "Taken"):  # the last one isn't root's here
                self.no(tool.spot(folder, name).__enter__)
            real = os.fstat
            self.patch(tool.os, "fstat", lambda fd: mock.Mock(st_uid=0, st_dev=real(fd).st_dev))
            with self.assertRaises(ValueError), tool.spot(folder, "New", new=True):
                raise ValueError  # what goes wrong halfway leaves no folder behind
            self.assertFalse((self.home / "Drives/New").exists())
            (self.home / "Drives/Taken/file").touch()
            self.assertIn("changed", self.no(tool.spot(folder, "Taken").__enter__))

    def attach(self, fs="ext4", uuid="1234-ABCD", holds=(), reload=None):
        inside = self.dir / "inside"
        inside.mkdir(exist_ok=True)
        for h in holds:
            (inside / h).parent.mkdir(parents=True, exist_ok=True)
            (inside / h).touch()
        self.mounted, self.unmounted = [], []

        @contextmanager
        def privately(dev, kind, data=""):
            yield inside
        with mock.patch.object(tool, "privately", privately), mock.patch.object(tool, "mount", lambda *a, **k: self.mounted.append(a)), mock.patch.object(tool, "umount", self.unmounted.append), \
                mock.patch.object(tool, "probe", lambda dev: (fs, uuid)), mock.patch.object(tool, "run", reload or (lambda *a, **k: said())):
            tool.attach(5, 6, "Films", "/dev/sdz")

    def test_attach(self):
        fstab = self.dir / "etc/fstab"
        fstab.write_text("UUID=1 / ext4 defaults 0 1")
        self.attach()
        self.assertEqual(self.mounted, [(self.dir / "inside", "/proc/self/fd/6", "none", tool.BIND)])
        line = fstab.read_text().splitlines()
        self.assertEqual(line[0], "UUID=1 / ext4 defaults 0 1")
        self.assertEqual(line[1], f"UUID=1234-ABCD {self.home}/Drives/Films ext4 {tool.OPTIONS} 0 0")
        self.assertTrue({"nosuid", "nodev", "nofail"} <= set(tool.OPTIONS.split(",")))
        self.assertEqual(tool.rows(), {"Films": ("1234-ABCD", "ext4")})
        self.no(self.attach)  # twice
        self.attach("ntfs", "5678")
        self.assertIn(f"ntfs3 {tool.OPTIONS},uid={os.getuid()},gid={os.getgid()} 0 0", fstab.read_text())

    def test_attach_puts_things_back(self):
        fstab = self.dir / "etc/fstab"
        fstab.write_text("UUID=1 / ext4 defaults 0 1\n")

        def broken(*cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd)
        with self.assertRaises(subprocess.CalledProcessError):
            self.attach(reload=broken)
        self.assertEqual(self.unmounted, ["/proc/self/fd/5/Films"])
        self.assertIn("Linux system", self.no(lambda: self.attach(holds=["etc/passwd"])))
        self.assertEqual(self.mounted, [])
        self.assertEqual(fstab.read_text(), "UUID=1 / ext4 defaults 0 1\n")


class PeopleTest(Patched):
    def setUp(self):
        super().setUp()
        (self.dir / "etc/samba/smb.conf.before-duskbox").touch()
        (self.dir / "etc/samba/duskbox-people").write_text("sam\n../x\n")
        self.patch(tool, "as_owner", lambda *cmd: None)
        self.users = {"me", "sam", "root"}
        self.patch(tool, "exists", lambda who: who in self.users)
        self.patch(sys, "stdin", mock.Mock(readline=lambda n: "secret123\n"))

    def ran_(self, name):
        return [cmd for cmd, _ in self.ran if cmd[0] == name]

    def test_add_and_remove(self):
        tool.add_person("anna")
        self.assertEqual(tool.people(), ["sam", "anna"])
        self.assertIn("/usr/sbin/nologin", self.ran_("useradd")[0])
        self.assertIn("[anna]", (self.dir / "etc/samba/smb.conf").read_text())
        tool.remove_person("anna")
        self.assertEqual(tool.people(), ["sam"])
        self.assertEqual(self.ran_("userdel"), [("userdel", "anna")])
        self.assertNotIn("[anna]", (self.dir / "etc/samba/smb.conf").read_text())

    def test_only_people_who_were_added(self):
        for who in ("me", "root", "family", "nobody"):
            self.no(tool.remove_person, who)
        for who in ("me", "root", "nobody"):
            self.no(tool.password, who)
        for who in ("me", "root", "sam", "family", "global", "shared"):
            self.no(tool.add_person, who)
        self.assertEqual(self.ran, [])
        tool.password("sam")
        tool.password()
        self.assertEqual([c[-1] for c in self.ran_("smbpasswd")], ["sam", "family"])

    def test_a_failed_start_leaves_nobody_behind(self):
        with mock.patch.object(tool, "settings", mock.Mock(side_effect=tool.No("x"))):
            self.no(tool.add_person, "anna")
        self.assertEqual(tool.people(), ["sam"])
        self.assertEqual(self.ran_("userdel"), [("userdel", "anna")])


class MirrorTest(Patched):
    def test_missing(self):
        good = "Label: 'missing'  uuid: 1\n\tTotal devices 2 FS bytes used 1.00MiB\n\tdevid    1 size 1.00GiB used 1.00GiB path /dev/sda\n\tdevid    2 size 1.00GiB used 1.00GiB path /dev/sdb\n"
        self.assertFalse(tool.lost(good))
        self.assertTrue(tool.lost(good.replace("path /dev/sdb", "path /dev/sdb MISSING")))
        self.assertTrue(tool.lost(good + "\t*** Some devices missing\n"))
        with mock.patch.object(tool, "run", lambda *a, **k: said(0, "/dev/sda, ID: 1\n   Device size: 1GiB\n\nmissing, ID: 2\n   Device size: 0.00B\n")):
            self.assertEqual(tool.missing_id("/x"), "2")

    def test_only_when_a_drive_is_gone(self):
        (self.dir / "etc/fstab").write_text(f"UUID=1234-AB {self.home}/Drives/Films btrfs nofail 0 0\nUUID=1234-CD {self.home}/Drives/Old ext4 nofail 0 0\n")
        start = self.patch(tool, "start", mock.Mock())
        self.patch(tool, "JOB", self.dir / "job")
        self.patch(tool, "pick", lambda key, use: {"id": key, "use": use})
        self.patch(tool, "is_open", lambda p: True)
        for name in ("Old", "Other"):
            self.no(tool.replace, name, "a" * 16)
        self.assertIn("connected", self.no(tool.replace, "Films", "a" * 16))
        start.assert_not_called()
        with mock.patch.object(tool, "lost", lambda show: True):
            tool.replace("Films", "a" * 16)
        start.assert_called_once_with({"name": "Films", "uuid": "1234-AB", "drive": "a" * 16})


class TvTest(unittest.TestCase):
    def setUp(self):
        self.s, self.calls, self.answer = storage.Storage(), [], said()
        self.logged = []
        fake = mock.Mock(run=lambda cmd, **kw: self.calls.append((cmd, kw)) or self.answer, TimeoutExpired=subprocess.TimeoutExpired)
        for name, new in (("subprocess", fake), ("log", self.logged.append), ("REPORT", Path("/nonexistent"))):
            p = mock.patch.object(storage, name, new)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(storage.threading, "Thread", lambda target, args, daemon: mock.Mock(start=lambda: target(*args)))
        p.start()
        self.addCleanup(p.stop)

    def test_passes_it_on(self):
        self.assertEqual(self.s.act("mirror", {"name": "Films", "drive": "a", "second": "b"}), {"ok": True})
        self.assertEqual(self.calls[-1][0], ["sudo", "-n", storage.TOOL, "prepare", "Films", "a", "b"])
        self.s.act("password", {"password": "secret123"})
        cmd, kw = self.calls[-1]
        self.assertEqual((cmd[3:], kw["input"]), (["password"], "secret123\n"))
        self.assertNotIn("secret123", json.dumps(self.s.status()))

    def test_refuses_nonsense(self):
        for action, body in (("work", {}), ("", {}), ("add", {"drive": "a"}), ("add", {"drive": "a", "name": ["x"]}), ("prepare", {"name": "-f", "drive": "a"}), ("prepare", {"name": "x", "drive": "/dev/sda"}),
                             ("share", {}), ("share", {"password": "short"}), ("share", {"password": "two\nlines here"}), ("add-person", {"name": "sam", "password": 12345678}), ("password", {"name": "a b", "password": "secret123"})):
            self.assertIn("error", self.s.act(action, body), (action, body))
        self.assertEqual(self.calls, [])

    def test_answers(self):
        for answer, want in ((said(2, err="apt says something\nThat name is taken."), "That name is taken."), (said(1, err="sudo: a password is required"), "installer"), (said(1, err="Traceback"), "went wrong")):
            self.answer = answer
            self.s.act("add-person", {"name": "sam", "password": "secret123"})
            self.assertEqual(self.s.status()["state"], "failed")
            self.assertIn(want, self.s.status()["message"])
        self.assertNotIn("secret123", "".join(self.logged))

    def test_look(self):
        drive = {"id": "a", "dev": "/dev/sdb", "size": 1, "model": "Disk", "link": "", "fs": "", "uuid": "", "label": "", "use": "empty", "why": ""}
        mine = {"name": "Films", "models": ["WDC_WD40"], "open": True}
        self.answer = said(0, json.dumps({"found": [drive, {**drive, "id": "b", "use": "busy"}], "mine": [mine], "unfinished": ""}))
        with mock.patch.object(storage, "failing_drives", lambda d: ["WDC WD40"]), mock.patch.object(storage, "disks", lambda: []), mock.patch.object(storage, "quiet", lambda *a: "active"):
            got = self.s.look()
        self.assertEqual([d["id"] for d in got["found"]], ["a"])
        self.assertNotIn("dev", got["found"][0])
        self.assertTrue(got["on"] and got["mine"][0]["failing"])
        self.answer = said(0, "nonsense")
        self.assertIn("error", self.s.look())

    def test_a_drive_that_can_only_be_read(self):
        mine = [{"name": n, "models": [], "open": o} for n, o in (("Films", True), ("Photos", True), ("Old", False))]
        self.answer = said(0, json.dumps({"found": [], "mine": mine, "unfinished": ""}))
        flags = lambda f: mock.Mock(f_flag=os.ST_RDONLY if f.name != "Photos" else 0)
        with mock.patch.object(storage, "failing_drives", lambda d: []), mock.patch.object(storage, "disks", lambda: []), mock.patch.object(storage, "quiet", lambda *a: ""), mock.patch.object(storage.os, "statvfs", flags):
            self.assertEqual([d["readonly"] for d in self.s.look()["mine"]], [True, False, False])
        self.assertFalse(storage.only_read("/nonexistent"))

    def test_backups(self):
        with mock.patch.object(storage, "backup", lambda: None):
            self.assertIsNone(self.s.backup())
        for state, running in (("activating", True), ("inactive", False), ("failed", False), ("", False)):
            with mock.patch.object(storage, "backup", lambda: {"to": "Backup", "ok": True}), mock.patch.object(storage, "quiet", lambda *a: state):
                self.assertEqual(self.s.backup(), {"to": "Backup", "ok": True, "running": running})
        demo = storage.Storage(demo=True).look()["backup"]
        self.assertEqual(set(demo), {"to", "ok", "message", "last", "since", "damaged", "running"})

    def test_backups_from_the_tv(self):
        key = "-".join(["abcde"] * 5)
        self.s.act("backup-setup", {"drive": "Films", "media": "no", "games": "yes", "others": "-", "password": key})
        cmd, kw = self.calls[-1]
        self.assertEqual((cmd[3:], kw["input"]), (["backup-setup", "Films", "no", "yes", "-"], key + "\n"))
        self.assertNotIn("abcde", json.dumps(self.s.status()) + "".join(self.logged))
        self.s.act("backup-restore", {"day": "a" * 64, "part": "Drives/Films"})
        self.assertEqual(self.calls[-1][0][3:], ["backup-restore", "a" * 64, "Drives/Films"])
        n = len(self.calls)
        for bad in ({"drive": "Films", "media": "x", "games": "yes", "others": "-", "password": key}, {"drive": "Films", "media": "no", "games": "yes", "others": "a b", "password": key}, {"drive": "Films", "media": "no", "games": "yes", "others": "-"}):
            self.assertIn("error", self.s.act("backup-setup", bad))
        for day, part in (("latest", "all"), ("a" * 64, "../etc"), ("a" * 64, "Drives/../x"), ("a" * 64, None)):
            self.assertIn("error", self.s.act("backup-restore", {"day": day, "part": part}))
        self.assertEqual(len(self.calls), n)
        self.answer = said(0, '[{"id": "x"}]')
        self.assertEqual((self.s.days(), self.s.choices()), ({"days": [{"id": "x"}]}, {"drives": [{"id": "x"}]}))
        self.answer = said(2, err="A backup is running. Try again when it's done.")
        self.assertEqual(self.s.days(), {"error": "A backup is running. Try again when it's done."})
        self.answer = said(0, "nonsense")
        self.assertIn("error", self.s.days())

    def test_how_far_a_restore_is(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(storage, "RESTORE", Path(d) / "restore.json"), mock.patch.object(storage.time, "sleep", lambda n: None):
            for unit, said_, want in (("inactive", None, None), ("active", None, "working"), ("active", "working", "working"), ("inactive", "working", "failed"), ("inactive", "done", "done"), ("active", "done", "done"), ("inactive", "failed", "failed")):
                storage.RESTORE.unlink(missing_ok=True)
                if said_:
                    storage.RESTORE.write_text(json.dumps({"state": said_, "message": "x", "percent": 4}))
                with mock.patch.object(storage, "quiet", lambda *a: unit):
                    got = self.s.restoring()
                self.assertEqual(got and got["state"], want, (unit, said_))

    def test_a_demo_backup_from_the_tv(self):
        s = storage.Storage(demo=True)
        self.assertEqual(set(s.look()) & {"choices", "days", "restore"}, set())
        body = {"drive": "Photos", "media": "no", "games": "yes", "others": "-", "password": "-".join(["abcde"] * 5)}
        with mock.patch.object(storage.time, "sleep", lambda n: None):
            s.act("backup-setup", body)
            self.assertIn("doesn't fit", s.status()["message"])
            s.act("backup-setup", {**body, "drive": "Backup"})
            self.assertEqual((s.status()["state"], s.look()["backup"]["to"]), ("done", "Backup"))
            s.act("backup-restore", {"day": s.days()["days"][0]["id"], "part": "all"})
            self.assertEqual(s.status()["restore"]["state"], "done")
        self.assertEqual(self.calls, [])

    def test_back_up_now(self):
        self.assertEqual(self.s.act("backup", {"name": "x", "drive": "y"}), {"ok": True})
        self.assertEqual(self.calls[-1][0], ["sudo", "-n", storage.TOOL, "backup"])
        self.assertEqual(self.s.status()["state"], "done")
        for err, want in ((tool.__doc__, "installer again"), ("Backups aren't set up on this PC yet.", "aren't set up")):  # the first is an older tool
            self.answer = said(2, err=err + "\n")
            self.s.act("backup", {})
            self.assertEqual(self.s.status()["state"], "failed")
            self.assertIn(want, self.s.status()["message"])
        s = storage.Storage(demo=True)
        s.demo["backup"]["last"] = 0
        with mock.patch.object(storage.time, "sleep", lambda n: None):
            s.act("backup", {})
        self.assertEqual((s.status()["state"], s.look()["backup"]["running"]), ("done", False))
        self.assertTrue(s.look()["backup"]["last"])

    def test_a_copy_that_stopped(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(storage, "REPORT", Path(d) / "mirror.json"):
            storage.REPORT.write_text(json.dumps({"name": "Films", "state": "working", "percent": 40, "message": ""}))
            self.assertEqual(self.s.copy()["percent"], 40)
            os.utime(storage.REPORT, (time.time() - 500,) * 2)
            self.assertEqual(self.s.copy()["state"], "failed")

    def test_demo(self):
        s = storage.Storage(demo=True)
        with mock.patch.object(storage.time, "sleep", lambda n: None):
            s.act("mirror", {"name": "Games", "drive": "b2", "second": "c3"})
            self.assertTrue(s.look()["mine"][-1]["mirror"])
            self.assertEqual([d["id"] for d in s.look()["found"]], ["a1", "d4"])
            s.act("add", {"name": "games", "drive": "a1"})
            self.assertIn("already", s.status()["message"])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
