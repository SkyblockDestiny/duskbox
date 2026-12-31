"""Getting deleted and older files back from the TV: from the snapshots nas-care makes, and from the "Deleted files" folders.
Runs as the owner, only ever copies, and never replaces a file that is there."""
import calendar, os, re, shutil, stat, subprocess, threading, time
from pathlib import Path

from system import log

STAMP = "@GMT-%Y.%m.%d-%H.%M.%S"
SNAPSHOT = re.compile(r"@GMT-\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d")
BINS = ("Shared", "Media")
MOST = 400  # entries shown for one folder


class Wrong(Exception):
    """A reason to stop, in words for the person at the TV"""


class Recover:
    def __init__(self, demo=False, home=None):
        self.demo, self.home, self.lock = demo, home or Path.home(), threading.Lock()
        # Only shown when the server restarted while the page was waiting for a file
        self.job = {"state": "idle", "message": "Duskbox restarted in the meantime. Check whether it is back, and try again if it isn't."}

    # ---------- where things are ----------
    def times(self, drive):
        try:
            names = [s.name for s in os.scandir(drive / ".snapshots") if SNAPSHOT.fullmatch(s.name) and s.is_dir(follow_symlinks=False)]
        except OSError:
            return []
        return sorted((calendar.timegm(time.strptime(n, STAMP)) for n in names), reverse=True)

    def places(self):
        if self.demo:
            now = int(time.time())
            return [{"id": "drive:Films", "name": "Films", "times": [now - h * 3600 for h in (1, 2, 3, 26, 50, 170)]}, {"id": "bin:Shared", "name": "Shared", "times": []}]
        out = []
        try:
            drives = sorted(d for d in (self.home / "Drives").iterdir() if d.is_dir() and not d.is_symlink())
        except OSError:
            drives = []
        for d in drives:
            times = self.times(d)
            if times:
                out.append({"id": f"drive:{d.name}", "name": d.name, "times": times})
        for b in BINS:
            try:
                if any(os.scandir(self.home / b / "Deleted files")):
                    out.append({"id": f"bin:{b}", "name": b, "times": []})
            except OSError:
                pass
        return out

    def find(self, place, at, path):
        """The old copy, and where it belongs. Goes down one step at a time and through no links, so it can't leave the folder it started in"""
        kind, _, name = str(place).partition(":")
        if kind == "bin" and name in BINS:
            live = self.home / name
            old = live / "Deleted files"
        elif kind == "drive" and re.fullmatch(r"[A-Za-z0-9_-]{1,16}", name):
            live = self.home / "Drives" / name
            old = live / ".snapshots" / time.strftime(STAMP, time.gmtime(int(at)))
        else:
            raise Wrong("That place isn't there any more.")
        parts = [p for p in str(path or "").split("/") if p]
        for n, p in enumerate(["", *parts]):
            if p in (".", "..") or "\0" in p:
                raise Wrong("That file isn't there any more.")
            old = old / p if p else old
            live = live / p if p else live
            try:
                mode = old.lstat().st_mode
            except OSError:
                raise Wrong("That file isn't there any more.") from None
            if stat.S_ISLNK(mode) or n < len(parts) and not stat.S_ISDIR(mode):
                raise Wrong("That can't be opened from here.")
        return old, live, parts

    def look(self, place, at, path):
        if self.demo:
            return {"items": [{"name": "Holiday 2026", "dir": True, "size": 0, "gone": True}, {"name": "Wedding.mp4", "dir": False, "size": 4_200_000_000, "gone": True},
                              {"name": "Home videos", "dir": True, "size": 0, "gone": False}] if not path else [{"name": "Beach.jpg", "dir": False, "size": 3_400_000, "gone": True}], "more": False}
        try:
            old, live, _ = self.find(place, at, path)
            if not old.is_dir():
                raise Wrong("That file isn't there any more.")
            items = []
            for e in os.scandir(old):
                if e.name.startswith(".") or e.is_symlink() or not (e.is_dir() or e.is_file()):
                    continue
                try:
                    size = 0 if e.is_dir() else e.stat().st_size
                except OSError:  # one damaged file shouldn't hide the others
                    continue
                items.append({"name": e.name, "dir": e.is_dir(), "size": size, "gone": not os.path.lexists(live / e.name)})
        except Wrong as err:
            return {"error": str(err)}
        except (OSError, ValueError, OverflowError):
            return {"error": "That folder can't be opened."}
        # What was deleted comes first, because that is what people look for
        items.sort(key=lambda i: (not i["gone"], not i["dir"], i["name"].lower()))
        return {"items": items[:MOST], "more": len(items) > MOST}

    # ---------- putting something back ----------
    def put(self, place, at, path):
        if self.demo:
            name = str(path).split("/")[-1]
            self.job = {"state": "done", "name": name, "where": "Films", "message": ""}
            return {"ok": True}
        try:
            old, live, parts = self.find(place, at, path)
            if not parts:
                raise Wrong("Choose a file or folder first.")
        except (Wrong, ValueError, OverflowError) as err:
            return {"error": str(err) if isinstance(err, Wrong) else "That file isn't there any more."}
        with self.lock:
            if self.job["state"] == "working":
                return {"error": f"Wait until {self.job['name']} is back."}
            self.job = {"state": "working", "name": parts[-1], "where": "", "message": ""}
        threading.Thread(target=self.work, args=(self.job, old, live, int(at or 0)), daemon=True).start()
        return {"ok": True}

    def free_name(self, live, at):
        """Its own name if that is free, otherwise one that says from when it is"""
        if not os.path.lexists(live):
            return live
        when = time.strftime("%d %b %H.%M", time.localtime(at)).lstrip("0") if at else "recovered"
        for n in range(1, 100):
            other = live.with_name(f"{live.stem} ({when}{f', {n}' if n > 1 else ''}){live.suffix}" if not live.is_dir() else f"{live.name} ({when}{f', {n}' if n > 1 else ''})")
            if not os.path.lexists(other):
                return other
        raise Wrong("There are too many copies of it already.")

    def work(self, job, old, live, at):
        part = None
        try:
            size = sum(f.lstat().st_size for f in old.rglob("*")) if old.is_dir() else old.stat().st_size
            above = live.parent
            while not above.exists():
                above = above.parent
            if os.statvfs(above).f_flag & os.ST_RDONLY:
                raise Wrong("Nothing can be saved on this drive right now, only read. Restart the PC and try again. If that doesn't help, the drive may be breaking.")
            room = shutil.disk_usage(above)
            if room.free < size + min(10**9, room.total // 50):  # and a little to spare
                raise Wrong("There isn't enough free space to put it back.")
            live.parent.mkdir(parents=True, exist_ok=True)
            to = self.free_name(live, at)
            # Never one that is there, such as half a folder from before a power cut: cp would put the new copy inside it
            part = next(p for n in range(1, 1000) if not os.path.lexists(p := to.with_name(f".{to.name[:200]}{f'.{n}' if n > 1 else ''}.recovering")))
            # Copies without using extra space where the drive can do that, and keeps dates
            r = subprocess.run(["cp", "-a", "--reflink=auto", "--", str(old), str(part)], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
            if r.returncode:
                log(f"recover: {r.stderr.strip()[-400:]}")
                raise Wrong("It couldn't be copied. The drive may be full.")
            to = self.free_name(live, at)
            os.rename(part, to)
            job["name"], job["where"], job["state"] = to.name, str(to.parent.relative_to(self.home)), "done"
        except Exception as err:
            if part:
                shutil.rmtree(part, ignore_errors=True) if part.is_dir() and not part.is_symlink() else part.unlink(missing_ok=True)
            if not isinstance(err, Wrong):
                log(f"recover: {err!r}")
            job["message"], job["state"] = str(err) if isinstance(err, Wrong) else "Something went wrong. Nothing was changed.", "failed"

    def status(self):
        return self.job
