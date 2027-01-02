"""The state of this PC: temperatures, disks, controller batteries, things worth telling the owner, and updating Duskbox itself."""
import ctypes, errno, json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "duskbox-data"
REPO = "https://github.com/SkyblockDestiny/duskbox.git"
SERVICE = "duskbox.service"
RELEASES = "https://api.github.com/repos/SkyblockDestiny/duskbox/releases?per_page=30"
TESTED = "https://api.github.com/repos/SkyblockDestiny/duskbox/actions/workflows/check.yml/runs?branch=main&event=push&status=success&per_page=1&head_sha="
ROOT_UPDATE = "/usr/local/sbin/duskbox-root-update"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def quiet(*cmd, timeout=5):
    """Run a helper and return its output, or '' if it is missing or fails."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


FULL = "The system drive is full. Delete something you don't need, then try again."


def full(err):
    return isinstance(err, OSError) and err.errno in (errno.ENOSPC, errno.EDQUOT)


def text(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return ""


# ---------- temperatures and disks ----------

class Nvidia:
    """Asks the driver's own library. Starting nvidia-smi every few seconds would cost far more."""
    lib = None

    @classmethod
    def temp(cls):
        try:
            if cls.lib is None:
                lib = ctypes.CDLL("libnvidia-ml.so.1")
                if lib.nvmlInit_v2():
                    return None  # the driver isn't loaded, or was just updated; ask again next time
                cls.lib = lib
            card, temp = ctypes.c_void_p(), ctypes.c_uint()
            if cls.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(card)) or cls.lib.nvmlDeviceGetTemperature(card, 0, ctypes.byref(temp)):
                return None
            return temp.value
        except (OSError, AttributeError):
            return None


def temps(root=Path("/sys/class/hwmon")):
    t, amd = {}, None
    for h in root.glob("hwmon*"):
        name, value = text(h / "name"), text(h / "temp1_input")
        if value.isdigit():
            if name in ("k10temp", "coretemp"):
                t["CPU"] = int(value) // 1000
            elif name == "amdgpu":
                amd = int(value) // 1000
    gpu = Nvidia.temp()
    if gpu is None:
        gpu = amd
    return t if gpu is None else {**t, "GPU": gpu}


class Room:
    """How full each drive is. A dying drive can leave that question hanging for good, so each one is asked in its own thread,
    never twice at once, and nobody waits longer than a second: until it answers, what it last said will do for ten minutes."""

    def __init__(self, wait=1, keep=600):
        self.wait, self.keep, self.lock, self.asked, self.said = wait, keep, threading.Lock(), {}, {}

    def of(self, drives):
        """The room on each (device, folder). One that is gone or stays silent is left out"""
        with self.lock:
            for d in drives:
                if d not in self.asked:
                    t = threading.Thread(target=self.ask, args=(d,), daemon=True)
                    t.start()
                    self.asked[d] = t, time.monotonic()
            asked = [self.asked[d] for d in drives]
        for t, since in asked:
            t.join(max(0, since + self.wait - time.monotonic()))
        with self.lock:
            now = time.monotonic()
            return {d: self.said[d][0] for d in drives if d in self.said and now - self.said[d][1] < self.keep}

    def ask(self, drive):
        try:
            got = shutil.disk_usage(drive[1])
        except OSError:
            got = None
        with self.lock:
            self.said.pop(drive, None)
            if got:
                self.said[drive] = got, time.monotonic()
            del self.asked[drive]


ROOM = Room()


def disks(mounts="/proc/mounts"):
    """name, device, bytes free, bytes in total, whether it is read-only"""
    found, seen = [], set()
    for line in text(mounts).splitlines():
        dev, mount, _, options = line.split()[:4]
        mount = mount.replace("\\040", " ")
        if not dev.startswith("/dev/") or dev.startswith("/dev/loop") or dev in seen or mount.startswith("/boot"):
            continue
        seen.add(dev)
        found.append((dev, mount, "ro" in options.split(",")))
    room = ROOM.of([f[:2] for f in found])
    return [{"name": "System" if mount == "/" else Path(mount).name, "dev": dev, "used": u.used, "free": u.free, "total": u.total, "fixed": fixed}
            for dev, mount, fixed in found if (u := room.get((dev, mount)))]


# ---------- controllers ----------

LEVELS = {"Critical": 5, "Low": 15, "Normal": 50, "High": 75, "Full": 100}


def pads(root=Path("/sys/class/power_supply")):
    """Controllers that report a battery. hid-playstation and the generic HID driver (Xbox over plain Bluetooth) give a percentage;
    xpadneo, xone and hid-nintendo only a rough level."""
    out = []
    for p in sorted(root.glob("*")):
        info = dict(l.split("=", 1) for l in text(p / "uevent").splitlines() if "=" in l)
        get = lambda k: info.get("POWER_SUPPLY_" + k, "")
        if get("TYPE") != "Battery" or get("SCOPE") != "Device" or get("PRESENT") == "0":
            continue
        name = ""
        for i in (p / "device" / "input").glob("input*"):
            words = text(i / "capabilities/key").split()
            if len(words) > 4 and int(words[-5], 16) >> 48 & 1:  # has BTN_SOUTH (304), so not a mouse, headset or touchpad
                name = text(i / "name")
        level = int(get("CAPACITY")) if get("CAPACITY").isdigit() else LEVELS.get(get("CAPACITY_LEVEL"))
        if name and level is not None and get("STATUS") != "Unknown":  # unknown until the controller's first report
            out.append({"name": name, "battery": min(level, 100), "charging": get("STATUS") in ("Charging", "Full")})
    return out


# ---------- things worth telling the owner ----------

def version(name):
    return tuple(int(n) for n in re.findall(r"\d+", name))


def restart_pending(root=Path("/"), running=None):
    if (root / "run/reboot-required").exists():
        return True
    running = running or os.uname().release
    kind = "-" + running.rsplit("-", 1)[-1]
    kernels = [version(f.name) for f in (root / "boot").glob("vmlinuz-*") if f.name.endswith(kind)]
    if kernels and max(kernels) > version(running):
        return True
    # New games can't start after an NVIDIA update until the matching kernel module is loaded
    loaded, lib = text(root / "sys/module/nvidia/version"), root / "usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1"
    installed = lib.resolve().name.partition(".so.")[2] if lib.exists() else ""
    return bool(loaded and installed.count(".") and installed != loaded)


def care(path=Path("/run/duskbox/drives.json")):
    """What nas-care last found out about the drives added with nas.sh"""
    try:
        return [{"name": str(d["name"]), "mirror": bool(d["mirror"]), "missing": bool(d["missing"]), "closed": bool(d.get("closed")), "errors": int(d["errors"]),
                 "snapshots": int(d["snapshots"]), "newest": int(d["newest"])} for d in json.loads(path.read_text())]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def backup(path=Path("/run/duskbox/backup.json")):
    """What backup.sh last reported, or nothing while backups are off"""
    try:
        b = json.loads(path.read_text())
        return {"to": str(b["to"]), "ok": bool(b["ok"]), "message": str(b["message"]), "last": int(b["last"]), "since": int(b["since"]), "damaged": bool(b["damaged"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def offsite():
    """The same about the second backup, for which backup.sh has the word offsite"""
    return backup(Path("/run/duskbox/backup-offsite.json"))


def pool(path=Path("/var/lib/duskbox-pool/report.json")):
    """What pool.sh last reported about the recovery data of the drives that are shown as one, or nothing without a pool"""
    try:
        p = json.loads(path.read_text())
        return {"ok": bool(p["ok"]), "message": str(p["message"]), "last": int(p["last"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def programs(root=Path("/srv/duskbox")):
    """The owner's own programs from own.sh, and how they are doing. None when that couldn't be found out"""
    if not any(root.glob("*/own")):
        return []
    try:
        got = json.loads(quiet("sudo", "-n", "/usr/local/sbin/duskbox-apps", "programs", timeout=40))
        return [{"id": str(p["id"]), "state": str(p["state"]), "port": int(p["port"])} for p in got]
    except (ValueError, KeyError, TypeError):
        return None


def failing_drives(mounted, ext4=Path("/sys/fs/ext4")):
    """Names of drives with errors: from the filesystem itself, and from UDisks, which reads SMART data for us"""
    names = {os.path.basename(os.path.realpath(d["dev"])): d["name"] for d in mounted}
    bad = [names.get(f.parent.name, f.parent.name) for f in ext4.glob("*/errors_count") if text(f).isdigit() and int(text(f))]
    try:
        tree = json.loads(quiet("busctl", "--system", "--json=short", "call", "org.freedesktop.UDisks2", "/org/freedesktop/UDisks2",
                                "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", timeout=20))["data"][0]
        for o in tree.values():
            get = lambda face, key: o.get("org.freedesktop.UDisks2." + face, {}).get(key, {}).get("data")
            if get("Drive.Ata", "SmartFailing") or set(get("NVMe.Controller", "SmartCriticalWarning") or ()) & {"spare", "degraded", "readonly"}:
                bad.append(get("Drive", "Model") or "One of the drives")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        pass
    return list(dict.fromkeys(bad))


class Health:
    """Looks once a minute from its own thread, so the page always gets an answer at once. time.monotonic() is the time since boot."""
    HOT = (("CPU", "processor", 95, 15 * 60), ("GPU", "graphics card", 88, 10 * 60))  # modern Ryzens may touch 95 °C, but not for long

    def __init__(self, jellyfin="", installed=lambda: False, updates=None):
        self.jellyfin, self.installed, self.updates = jellyfin, installed, updates
        self.pads, self.notices = [], []
        self.at, self.asked, self.wake = -1e9, -1e9, threading.Event()
        self.hot, self.heat, self.down, self.kept = {}, {}, None, {}

    def look(self):
        before, self.asked = self.asked, time.monotonic()
        if self.asked - self.at > 20 or self.asked - before > 30:
            self.wake.set()
        return self.pads, self.notices

    def run(self):
        while True:
            try:
                self.step(time.monotonic())
            except Exception as err:
                log(f"health check failed: {err!r}")
            self.wake.wait(60)
            self.wake.clear()

    def every(self, name, seconds, check, now):
        if name not in self.kept or now - self.kept[name][0] >= seconds:
            self.kept[name] = now, check()
        return self.kept[name][1]

    def step(self, now):
        self.at = now
        if now - self.asked < 30:  # some controllers have to be asked over the air, so leave them alone during games
            self.pads = pads()
        out, mounted = [], disks()
        for d in mounted:
            total, free = d["total"] // 10**9, d["free"] // 10**9
            if not d["fixed"] and total >= 32 and (d["used"] > .9 * d["total"] or free < 20):
                out.append({"id": f"disk-{d['name']}", "title": "Storage is almost full", "text": f"{d['name']} has {free} GB left of {total} GB."})
        if self.every("jellyfin", 55, self.jellyfin_down, now):
            self.down = self.down or now
            if now - self.down >= 300 and now > 900:
                out.append({"id": "jellyfin", "title": "Jellyfin isn't answering", "text": "Your library may not play. If it doesn't come back soon, restart the PC."})
        else:
            self.down = None
        self.warm(temps(), now)
        for part, word, _, _ in self.HOT:
            if now - self.heat.get(part, -1e9) < 1800:
                out.append({"id": f"heat-{part}", "title": f"The {word} is running very hot", "text": "Check that the fans turn and nothing blocks the air vents."})
        if self.every("restart", 600, restart_pending, now):
            out.append({"id": "restart", "title": "Restart to finish updates", "text": "New system updates are ready. Restart whenever it suits you."})
        if now > 600:  # not while the PC is still busy starting
            for name in self.every("drives", 6 * 3600, lambda: failing_drives(mounted), now):
                out.append({"id": f"drive-{name}", "title": "A drive is reporting errors", "text": f"Copy anything important off {name} soon, and think about replacing it."})
            for d in self.every("care", 600, care, now):
                if d["closed"]:
                    out.append({"id": f"closed-{d['name']}", "title": f"{d['name']} can't be opened", "text": "Its drive is missing or broken. If it's a mirror, your files are still on the other drive: swap the broken one, then open Settings > File sharing > Drives and people."})
                elif d["missing"]:
                    out.append({"id": f"mirror-{d['name']}", "title": "A mirrored drive is missing", "text": f"{d['name']} still works, but with one drive. Replace the broken one soon, under Settings > File sharing > Drives and people."})
                elif d["errors"]:
                    out.append({"id": f"care-{d['name']}", "title": "A drive is reporting errors", "text": f"Copy anything important off {d['name']} soon, and think about replacing the drive."})
            b = self.every("backup", 600, backup, now)
            if b and b["damaged"]:
                out.append({"id": "backup-damaged", "title": "Your backup may be damaged", "text": f"The monthly check found a problem with the backup on {b['to']}. Look at it soon: bash backup.sh status"})
            if b and not b["ok"]:
                out.append({"id": "backup", "title": "The last backup didn't work", "text": b["message"]})
            elif b and time.time() - max(b["last"], b["since"]) > 3 * 86400:
                out.append({"id": "backup", "title": "No new backup for 3 days", "text": f"Check that {b['to']} is connected, then choose Back up now under Settings > File sharing > Drives and people > Backups."})
            b = self.every("offsite", 600, offsite, now)
            if b and b["damaged"]:
                out.append({"id": "backup-offsite-damaged", "title": "Your second backup may be damaged", "text": f"The monthly check found a problem with the backup on {b['to']}. Look at it soon: bash backup.sh offsite status"})
            if b and not b["ok"]:
                out.append({"id": "backup-offsite", "title": "The second backup didn't work", "text": b["message"]})
            elif b and time.time() - max(b["last"], b["since"]) > 3 * 86400:
                out.append({"id": "backup-offsite", "title": "No new second backup for 3 days", "text": f"Check that {b['to']} is on and connected. It tries again every night."})
            p = self.every("pool", 600, pool, now)
            if p and not p["ok"]:
                out.append({"id": "pool", "title": "The drive pool needs a look", "text": p["message"]})
            elif p and time.time() - p["last"] > 3 * 86400:
                out.append({"id": "pool", "title": "The drive pool needs a look", "text": "Its recovery data wasn't updated for 3 days. In a terminal, bash ~/duskbox/pool.sh status says more."})
            for p in self.every("programs", 600, programs, now) or ():
                if p["state"] == "failing":
                    out.append({"id": f"program-{p['id']}", "title": f"{p['id']} keeps stopping", "text": "It starts again each time, but doesn't stay on. Settings > Your programs shows what it says."})
            # The page asks for news every few seconds, except while the screensaver is on
            told = self.updates and self.updates.news(now, unused=now - self.asked > 180)
            if told:
                out.append({"id": "update", **told})
        self.notices = out

    def warm(self, now_temps, now):
        for part, _, limit, long in self.HOT:
            if now_temps.get(part, 0) < limit:
                self.hot.pop(part, None)
            elif now - self.hot.setdefault(part, now) >= long:
                self.heat[part] = now

    def jellyfin_down(self):
        if not self.installed():
            return False
        try:
            urllib.request.urlopen(self.jellyfin + "/health", timeout=5).close()
        except urllib.error.HTTPError:
            pass  # it answers, so it is running, perhaps still starting
        except (OSError, ValueError):
            return True
        except Exception:  # half an answer
            return True
        return False


# ---------- updates ----------

def day(stamp):
    return time.strftime("%d %b %Y", time.localtime(int(stamp))).lstrip("0")


def starts(folder):
    """Whether the Duskbox in this folder runs, tried out in demo mode on a spare port"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    try:
        p = subprocess.Popen([sys.executable, "-B", str(folder / "server.py"), "--demo"], env={**os.environ, "DUSKBOX_PORT": str(port)},
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    try:
        for _ in range(60):
            time.sleep(.25)
            if p.poll() is not None:
                return False
            try:
                for path in ("", "features.js", "api/state", "api/apps"):
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/{path}", timeout=5).close()
                return True
            except urllib.error.HTTPError:
                return False
            except OSError:
                pass  # not up yet
        return False
    finally:
        p.kill()
        p.wait()


def tested():
    """The newest version that was sent out as an update and passed every check on GitHub. None when GitHub doesn't answer, "" when there is none"""
    def ask(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Duskbox"}), timeout=20) as r:
            return json.load(r)
    try:
        sent = [r for r in ask(RELEASES) if re.fullmatch(r"v\d{4}\.\d\d\.\d\d(\.\d+)?", r["tag_name"]) and not r["draft"] and not r["prerelease"]]
        for r in sorted(sent, key=lambda r: r["created_at"], reverse=True)[:1]:
            sha = r["target_commitish"]
            if re.fullmatch(r"[0-9a-f]{40}", sha) and [w for w in ask(TESTED + sha)["workflow_runs"] if w["head_sha"] == sha]:
                return sha
        return ""
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def changes(new, old=""):
    """What CHANGELOG.md says now and didn't before, one line for each"""
    lines = lambda t: [re.sub(r"\*\*|`", "", line[2:]).strip() for line in (t or "").splitlines() if line.startswith("- ")]
    had = set(lines(old))
    return [line for line in lines(new) if line not in had]


class Updates:
    EVERY, REST = 15 * 60, 6 * 3600  # how often to look, and how long to wait after an update that didn't work

    def __init__(self, here, data=DATA, busy=lambda: False, auto=lambda: False):
        self.here, self.data, self.busy, self.auto = here, data, busy, auto
        self.target, self.wait_until = None, 0
        self.lock, self.state, self.message = threading.Lock(), "idle", ""
        self.checked, self.checking = None, None
        self.info = {"current": "", "latest": "", "available": False, "notes": []}

    def git(self, *args, timeout=30):
        """The output, or None if it failed"""
        source = text(self.here / "source")
        if not source or not Path(source).is_dir():
            return None
        try:
            r = subprocess.run(["git", "-C", source, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                               timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"git {args[0]}: {err}")
            return None
        if r.returncode:
            log(f"git {args[0]}: {r.stderr.strip()[-500:]}")
        return None if r.returncode else r.stdout.strip()

    def trouble(self, changes=True):
        """Why this copy can't update itself, or ''"""
        if self.git("rev-parse", "HEAD") is None:
            return "Duskbox can't find the folder it was installed from. Run the installer again."
        if self.git("remote", "get-url", "--all", "origin") != REPO:
            return "This copy of Duskbox came from somewhere else, so it can't update itself."
        if not changes:
            return ""
        if self.git("symbolic-ref", "--short", "HEAD") != "main":
            return "The Duskbox folder isn't on its main version, so it wasn't updated."
        if self.git("status", "--porcelain", "--untracked-files=no") != "":
            return "The files in the Duskbox folder were changed by hand, so it wasn't updated."
        return ""

    def tidy(self, all=False):
        """A power cut can stop git halfway. The locks it leaves would block every later update, and its half-changed files would look like changes by hand"""
        source, marker = text(self.here / "source"), self.data / "merging"
        if not source:
            return
        folder, half = Path(source) / ".git", all and text(marker)
        for lock in (*folder.glob("*.lock"), *folder.glob("refs/**/*.lock")):
            try:
                if half or time.time() - lock.stat().st_mtime > 600:  # longer than git ever gets, so nobody is using it
                    lock.unlink()
            except OSError:
                pass
        if half:
            if re.fullmatch(r"[0-9a-f]{40}", half) and self.git("merge-base", "--is-ancestor", "HEAD", half) is not None:
                (self.data / "before-mending.patch").write_text(self.git("diff", "HEAD") or "")  # in case someone did change something since
                self.git("reset", "--hard", "--quiet", half, timeout=180)
            marker.unlink(missing_ok=True)

    def check(self):
        """Look for a newer version. Only the project's own pages on GitHub are contacted."""
        self.checked = time.monotonic()
        self.tidy()
        problem = self.trouble(changes=False)
        if not problem:
            new = tested()
            if new is None or self.git("fetch", "--quiet", "origin", "main", timeout=60) is None:
                problem = "Couldn't look for updates. Check the internet connection."
            else:  # only what is really part of the main version
                self.target = new if new and self.git("merge-base", "--is-ancestor", new, "refs/remotes/origin/main") is not None else None
            self.compare()
        if self.state == "idle":
            self.message = problem

    def compare(self):
        new, m = self.target, re.match(r"[0-9a-f]{7,40}\b", text(self.here / "version"))
        now = self.git("rev-parse", "--verify", "--quiet", (m[0] if m else "HEAD") + "^{commit}")
        if not new:
            return
        behind = not now or now != new and self.git("rev-list", "--count", f"{now}..{new}") not in ("0", None)
        subjects = (self.git("log", "--no-merges", "--format=%s", "-20", f"{now}..{new}" if now else new) or "").splitlines() if behind else []
        if behind and now:
            subjects = changes(self.git("show", f"{new}:CHANGELOG.md"), self.git("show", f"{now}:CHANGELOG.md")) or subjects
        date = lambda c: day(self.git("log", "-1", "--format=%ct", c) or 0)
        self.info = {"current": date(now) if now else "", "latest": date(new), "available": behind,
                     "notes": list(dict.fromkeys(s.replace("[skip ci]", "").strip() for s in subjects))[:10]}

    def look(self, wait=0):
        with self.lock:
            if self.state in ("working", "done"):
                return
            if not (self.checking and self.checking.is_alive()):
                if self.state == "failed":  # it has been shown by now
                    self.state, self.message = "idle", ""
                self.checking = threading.Thread(target=self.check, daemon=True)
                self.checking.start()
            t = self.checking
        t.join(wait)

    def news(self, now, unused=False):
        """Looks for updates now and then. With automatic updates on, it also installs them while nobody uses the TV. Returns what to tell the owner"""
        if self.checked is None or now - self.checked > self.EVERY:
            self.look()
        elif self.auto() and unused and not self.busy():
            if self.state == "done":
                self.act("restart")
            elif self.info["available"] and self.state != "working" and now >= self.wait_until:
                self.act("install")
        if self.auto() and self.wait_until > now:
            return {"id": "update-failed", "title": "Duskbox couldn't update itself", "text": self.message or "The old version is still in use. It tries again later."}
        if not self.auto() and self.info["available"] and self.state != "done":
            return {"title": "A Duskbox update is ready", "text": "See what’s new and install it whenever you like, under Settings > Updates."}
        try:
            last = json.loads((self.data / "updated.json").read_text())
            if self.state != "done" and abs(time.time() - last["at"]) < 86400:
                return {"title": "Duskbox was updated", "text": ". ".join(last["notes"][:3]) + "."}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def status(self):
        if self.checked is None or time.monotonic() - self.checked > 600:
            self.look(6)  # usually long enough for the first answer to be the real one
        try:
            last = [str(n) for n in json.loads((self.data / "updated.json").read_text())["notes"]][:10]
        except (OSError, ValueError, KeyError, TypeError):
            last = []
        return {**self.info, "last": last, "state": self.state, "message": self.message, "auto": self.auto()}

    def act(self, action):
        if action == "restart":
            if self.busy():
                return {"error": "Close your open apps first, so nothing in them is lost."}
            # systemd does the restart, so it doesn't matter that this process is stopped halfway
            t = threading.Timer(.5, quiet, args=("systemctl", "--user", "--no-block", "restart", SERVICE))
            t.daemon = True
            t.start()
            return {"ok": True}
        if action != "install":
            return {"error": "Unknown action."}
        with self.lock:
            if self.state != "working":
                self.state, self.message = "working", "Installing the update…"
                threading.Thread(target=self.install, daemon=True).start()
        return {"ok": True}

    def install(self):
        notes = self.info["notes"]
        try:
            self.tidy(all=True)
            problem = self.trouble() or self.replace()
        except Exception as err:
            log(f"update failed: {err!r}")
            problem = FULL if full(err) else "The update didn't work, so the old version is still in use."
        try:
            self.compare()
        except Exception as err:
            log(f"update check failed: {err!r}")
        self.checked = time.monotonic()
        self.wait_until = self.checked + self.REST if problem else 0
        if not problem:
            try:
                (self.data / "updated.json").write_text(json.dumps({"at": time.time(), "notes": notes or ["The newest version is installed"]}))
            except OSError as err:
                log(f"update: {err}")
            if Path(ROOT_UPDATE).exists():  # the tools that run as root update themselves, from their own copy
                quiet("sudo", "-n", ROOT_UPDATE, timeout=600)
        self.message = problem or "The update is installed. Restart Duskbox to use it."
        self.state = "failed" if problem else "done"

    def replace(self):
        self.check()  # there may be a newer one by now
        source, saved = Path(text(self.here / "source")), self.data / "previous"
        merging, installing = self.data / "merging", self.data / "installing"  # still there after a power cut: see tidy() here and mend() in server.py
        self.data.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.data).free < 200 * 10**6:  # enough to put the old version back too
            return FULL
        if self.target and self.git("merge-base", "--is-ancestor", "HEAD", self.target) is not None:
            merging.write_text(self.target)
        merged = self.target and self.git("merge", "--ff-only", "--quiet", self.target, timeout=180) is not None
        if merged or not (source / ".git/index.lock").exists():  # otherwise git was stopped halfway
            merging.unlink(missing_ok=True)
        if not merged:
            return "Couldn't download the update. Check the internet connection and try again."
        shutil.rmtree(saved, ignore_errors=True)
        shutil.copytree(self.here, saved, ignore=shutil.ignore_patterns("__pycache__"))
        os.sync()
        installing.write_text(str(self.here))
        good = False
        try:
            with open(self.data / "update.log", "w") as out:
                good = subprocess.run(["bash", str(source / "install.sh"), "--ui-only", "--no-root"], cwd=source, stdin=subprocess.DEVNULL,
                                      stdout=out, stderr=out, timeout=300).returncode == 0
            good = good and starts(self.here)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"update: {err}")
        finally:
            if not good:
                log(f"update failed, putting the old version back; see {self.data / 'update.log'}")
                self.restore(saved)
            os.sync()
            installing.unlink(missing_ok=True)
        return "" if good else "The update didn't work, so the old version is still in use."

    def restore(self, saved):
        for f in self.here.iterdir():
            if not (saved / f.name).exists() or f.is_dir() and not f.is_symlink():  # folders come back whole, without what the new version added
                shutil.rmtree(f, ignore_errors=True) if f.is_dir() and not f.is_symlink() else f.unlink(missing_ok=True)
        shutil.copytree(saved, self.here, dirs_exist_ok=True)
