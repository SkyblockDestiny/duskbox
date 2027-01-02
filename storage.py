"""Drives, mirrors and people from the TV. nas-tool does the work as root and checks everything itself; this only passes it on."""
import json, os, re, subprocess, threading, time
from pathlib import Path

from system import backup, disks, failing_drives, log, offsite, pool, quiet

TOOL = "/usr/local/sbin/duskbox-storage"
REPORT, PEOPLE = Path("/run/duskbox/mirror.json"), Path("/etc/samba/duskbox-people")
# What the TV may ask for: which of its answers become arguments, and whether a password goes along
ACTIONS = {"add": (("drive", "name"), False), "prepare": (("name", "drive"), False), "mirror": (("name", "drive", "second"), False), "replace": (("name", "drive"), False),
           "continue": ((), False), "share": ((), True), "password": (("name",), True), "add-person": (("name",), True), "remove-person": (("name",), False), "backup": ((), False),
           "backup-setup": (("drive", "media", "games", "others"), True), "backup-restore": (("day", "part"), False)}
FITS = {"media": "yes|no", "games": "yes|no", "others": r"-|[A-Za-z0-9_-]+(,[A-Za-z0-9_-]+)*", "day": "[0-9a-f]{64}", "part": r"all|[A-Za-z]+(/[A-Za-z0-9_-]{1,16})?"}
RESTORE = Path("/run/duskbox/restore.json")
SETUP = "The TV isn't allowed to do this yet. Run the installer again."


def pretend():
    tb = 10**12
    drive = lambda i, use, size, model, link, **more: {"id": i, "use": use, "size": size, "model": model, "link": link, "fs": "", "label": "", "why": "", **more}
    mine = lambda name, size, free, models, **more: {"name": name, "fs": "btrfs", "open": True, "size": size, "free": free, "mirror": len(models) > 1, "missing": False, "errors": 0, "failing": False, "readonly": False, "models": models, **more}
    now = int(time.time())
    days = [{"id": f"{n:064x}", "time": now - 5 * 3600 - n * 86400, "parts": ["Shared", "People", "Media/Phone photos", "Drives/Photos"]} for n in (0, 1, 2, 3, 10, 17, 45)]
    return {"choices": [{"name": "Backup", "kind": "new", "free": 36 * tb // 10, "used": 0}, {"name": "Films", "kind": "new", "free": 31 * tb // 10, "used": 49 * tb // 10}, {"name": "Photos", "kind": "old", "free": 18 * tb // 10, "used": 22 * tb // 10}],
            "days": days, "restore": None, "offsite": None, "pool": {"ok": True, "message": "", "last": now - 4 * 3600}, "on": True, "backup": {"to": "Backup", "ok": True, "message": "", "last": now - 5 * 3600, "since": now - 90 * 86400, "damaged": False, "running": False}, "people": ["sam"], "unfinished": "", "copy": None,
            "mine": [mine("Films", 8 * tb, 31 * tb // 10, ["WD Red Plus", "WD Red Plus"]), mine("Photos", 4 * tb, 18 * tb // 10, ["Seagate IronWolf"], mirror=True, missing=True)],
            "found": [drive("a1", "files", 1 * tb, "Samsung T7", "USB", fs="exfat", label="Holiday"), drive("b2", "empty", 4 * tb, "Seagate IronWolf", "SATA"), drive("c3", "empty", 4 * tb, "Toshiba N300", "SATA"),
                      drive("d4", "no", 64 * 10**9, "SanDisk Ultra", "USB", why="It has partitions, so it isn't empty.")]}


class Storage:
    def __init__(self, demo=False):
        self.demo, self.lock = pretend() if demo else None, threading.Lock()
        self.job = {"state": "idle"}

    # ---------- what there is ----------
    def look(self):
        if self.demo:
            return {k: v for k, v in self.demo.items() if k not in ("choices", "days", "restore")}
        r = self.run("drives", timeout=90)
        if isinstance(r, str):
            return {"error": r}
        try:
            out = json.loads(r.stdout)
            bad = [plain(n) for n in failing_drives(disks())]
            for d in out["mine"]:
                d["failing"] = any(plain(n) in bad for n in (d["name"], *d["models"]))
                d["readonly"] = d["open"] and only_read(Path.home() / "Drives" / d["name"])
            out["found"] = [{k: d[k] for k in ("id", "use", "size", "model", "link", "fs", "label", "why")} for d in out["found"] if d["use"] != "busy"]
        except (ValueError, KeyError, TypeError):
            return {"error": "The drives couldn't be read. Try again."}
        try:
            people = PEOPLE.read_text().split()
        except OSError:
            people = []
        return {**out, "on": quiet("systemctl", "is-active", "smbd") == "active", "people": people, "copy": self.copy(), "backup": self.backup(), "offsite": offsite(), "pool": pool()}

    @staticmethod
    def backup():
        """Where the backups go and how the last one went, or nothing while they are off"""
        b = backup()
        return b and {**b, "running": quiet("systemctl", "show", "-P", "ActiveState", "duskbox-backup.service") == "activating"}

    def choices(self):
        """The drives that backups could go to"""
        return {"drives": self.demo["choices"]} if self.demo else self.told("backup-choices", "drives", 90)

    def days(self):
        """The backups there are, newest first"""
        return {"days": self.demo["days"]} if self.demo else self.told("backup-days", "days", 300)

    def told(self, action, name, timeout):
        r = self.run(action, timeout=timeout)
        if isinstance(r, str):
            return {"error": r}
        try:
            return {name: json.loads(r.stdout)}
        except ValueError:
            return {"error": "Something went wrong. Try again, or look at the messages with: duskbox logs"}

    def restoring(self):
        """How far getting files back from a backup is, or nothing when that never happened since the PC started"""
        if self.demo:
            return self.demo["restore"]
        busy = quiet("systemctl", "is-active", "duskbox-restore") in ("active", "activating")
        try:
            r = json.loads(RESTORE.read_text())
            r = {"state": str(r["state"]), "message": str(r["message"]), "percent": float(r["percent"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {"state": "working", "message": "", "percent": 0} if busy else None
        if r["state"] == "working" and not busy:
            # It writes its last word just before it stops, so look once more
            time.sleep(1)
            try:
                r = {**r, **json.loads(RESTORE.read_text())}
            except (OSError, ValueError, TypeError):
                pass
            if r["state"] == "working":
                r["state"], r["message"] = "failed", "It stopped halfway. Try again."
        return r

    def copy(self):
        """How far the replacement of a mirror's drive is"""
        if self.demo:
            return self.demo["copy"]
        try:
            c = json.loads(REPORT.read_text())
            c = {"name": str(c["name"]), "state": str(c["state"]), "percent": float(c["percent"]), "message": str(c["message"])}
            if c["state"] == "working" and time.time() - REPORT.stat().st_mtime > 120:
                c["state"], c["message"] = "failed", "It stopped halfway. Your files are still on the other drive. Try again."
            return c
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def status(self):
        return {**self.job, "copy": self.copy(), "restore": self.restoring()}

    # ---------- doing it ----------
    @staticmethod
    def run(*args, word=None, timeout=3600):
        """The tool's answer, or in words why it refused. The password only goes through a pipe, and is never logged"""
        try:
            r = subprocess.run(["sudo", "-n", TOOL, *args], input=word + "\n" if word else "", capture_output=True, text=True, errors="replace", timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"storage: {type(err).__name__}")
            return "It took too long. Try again." if isinstance(err, subprocess.TimeoutExpired) else SETUP
        if not r.returncode:
            return r
        said = r.stderr.strip().splitlines() or [""]
        if r.returncode == 2:  # the tool's own way to say no
            return SETUP if TOOL in said[0] else said[-1]  # an older tool answers a word it doesn't know with its instructions
        log(f"storage: {args[0]}: {r.stderr.strip()[-800:]}")
        return SETUP if any(line.startswith("sudo:") for line in said) else "Something went wrong. Try again, or look at the messages with: duskbox logs"

    def act(self, action, body):
        if action not in ACTIONS:
            return {"error": "Unknown action."}
        wants, secret = ACTIONS[action]
        args, word = [body.get(k) for k in wants], body.get("password") if secret else None
        if action == "password" and not args[0]:
            args = []  # the one for the shared folders
        if not all(isinstance(a, str) and re.fullmatch(FITS.get(k, r"[A-Za-z0-9_][A-Za-z0-9_-]{0,15}"), a) for k, a in zip(wants, args)):
            return {"error": "Use 1 to 16 letters and numbers for the name."}
        if secret and not (isinstance(word, str) and 8 <= len(word) <= 100 and word.strip() and word.isprintable()):
            return {"error": "Use a password of 8 characters or more."}
        with self.lock:
            if self.job["state"] == "working":
                return {"error": "Wait until the last change is finished."}
            self.job = {"state": "working", "message": ""}
        threading.Thread(target=self.work, args=(self.job, action, args, word), daemon=True).start()
        return {"ok": True}

    def work(self, job, action, args, word):
        try:
            if self.demo:
                r = self.play(action, args, word)
            else:
                r = self.run("prepare" if action == "mirror" else action, *args, word=word)
            job["message"] = r if isinstance(r, str) else ""
        except Exception as err:
            log(f"storage: {type(err).__name__}")  # no more than that, because a password may be in there
            job["message"] = "Something went wrong."
        job["state"] = "failed" if job["message"] else "done"

    def play(self, action, args, word=None):
        """The demo: the same steps with pretend drives"""
        time.sleep(1)
        d = self.demo
        used = [f for f in d["found"] if f["id"] in args]
        if action in ("add", "prepare", "mirror"):
            name = args[1] if action == "add" else args[0]
            if any(m["name"].lower() == name.lower() for m in d["mine"]):
                return f"There already is something called {name}. Choose another name."
            d["mine"].append({"name": name, "fs": used[0]["fs"] or "btrfs", "open": True, "size": used[0]["size"], "free": used[0]["size"] * (4 if action == "add" else 9) // 10,
                              "mirror": action == "mirror", "missing": False, "errors": 0, "failing": False, "readonly": False, "models": [u["model"] for u in used]})
        elif action == "replace":
            m = next(m for m in d["mine"] if m["name"] == args[0])
            m["models"].append(used[0]["model"])
            threading.Thread(target=self.fill, args=(m,), daemon=True).start()
            d["copy"] = {"name": m["name"], "state": "working", "percent": 0, "message": ""}
        elif action == "add-person":
            if args[0] in d["people"]:
                return f"There already is a {args[0]} on this PC."
            d["people"].append(args[0])
        elif action == "remove-person":
            d["people"].remove(args[0])
        elif action == "backup-setup":
            now = int(time.time())
            if next(c for c in d["choices"] if c["name"] == args[0])["kind"] == "old" and word != "demo2-demo2-demo2-demo2-demo2":
                return f"That key doesn't fit the backup on {args[0]}."
            d["backup"] = {"to": args[0], "ok": True, "message": "", "last": 0, "since": now, "damaged": False, "running": True}
            threading.Thread(target=self.finish, args=(d["backup"],), daemon=True).start()
        elif action == "backup-restore":
            d["restore"] = {"state": "working", "message": "", "percent": 0}
            threading.Thread(target=self.bring, args=(), daemon=True).start()
        elif action == "backup":
            d["backup"]["running"] = True
            threading.Thread(target=self.finish, args=(d["backup"],), daemon=True).start()
        d["found"] = [f for f in d["found"] if f not in used]

    @staticmethod
    def finish(b):
        time.sleep(5)
        b.update(running=False, last=int(time.time()))

    def bring(self):
        for n in range(0, 100, 9):
            self.demo["restore"] = {"state": "working", "message": "", "percent": n}
            time.sleep(.4)
        self.demo["restore"] = {"state": "done", "message": time.strftime("Restored %Y-%m-%d %H%M%S"), "percent": 100}

    def fill(self, m):
        for n in range(0, 100, 7):
            self.demo["copy"] = {"name": m["name"], "state": "working", "percent": n, "message": ""}
            time.sleep(.4)
        m["missing"] = False
        self.demo["copy"] = {"name": m["name"], "state": "done", "percent": 100, "message": ""}


def only_read(folder):
    try:
        return bool(os.statvfs(folder).f_flag & os.ST_RDONLY)
    except OSError:
        return False


def plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())
