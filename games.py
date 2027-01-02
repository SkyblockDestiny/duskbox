"""All installed games on one page: from Steam, Epic's own Linux launcher, RetroArch's playlists, and the folder for Windows games.
Only files that are already on this PC are read, nothing is asked from the internet, and nothing is changed.
The files belong to other programs, so any of them may be missing, broken, huge or strange."""
import hashlib, json, os, re, stat, threading, time
from pathlib import Path

from profiles import Own
from steam import COVER, MOST, names, picture, slurp, tidy, when
from system import log

APPS = ("steam", "epic", "retroarch", "windows")
FRESH = 30  # seconds
# What a pretend TV shows. Made-up names, and a few old enough to belong to everyone
DEMO = {"steam": (("Lanterns of Marrow Bay", 2, 1290, 14.2), ("Orbit Gardener", 26, 340, 3.1), ("The Clockmaker's Heist", 75, 655, 22.8), ("Tiny Harbor", 200, 2210, 1.4),
                  ("Moss & Thunder", 420, 95, 8.6), ("Paper Comets", 900, 48, 0.9), ("Saltwind", 1500, 730, 41.5), ("Night Bus to Nowhere", 2100, 180, 6.3), ("Kettle Knights", 3300, 415, 5.2),
                  ("Fathom Nine", 0, 0, 63.7), ("Rust & Rosemary", 5200, 27, 2.2), ("A Quiet Avalanche", 0, 0, 11.9), ("Beekeeper Zero", 7100, 510, 4.4)),
        "epic": (("Rally of the Dunes", 0, 0, 38.0), ("Copper Sky", 0, 0, 27.3), ("Voltage Alley", 0, 0, 12.5), ("Glasswing", 0, 0, 7.7), ("Umbra Station", 0, 0, 55.1), ("Hopscotch Heroes", 0, 0, 2.9)),
        "retroarch": (("Chess", 48, 320, 0), ("Checkers", 0, 0, 0), ("Snake in the Garden", 130, 75, 0), ("Brick Yard", 1100, 40, 0), ("Star Ferry", 0, 0, 0), ("Pixel Pinball", 310, 150, 0),
                      ("Zeppelin Run", 0, 0, 0), ("Jackstraws", 0, 0, 0), ("Echo Cave", 2600, 15, 0), ("Wizard's Backgammon", 0, 0, 0), ("Lunar Mail", 4000, 22, 0)),
        "windows": (("Gravel & Glory", 0, 0, 18.2), ("Install Harbor Lights", 0, 0, 1.1), ("The Last Lighthouse", 0, 0, 6.4))}


def parse(data):
    try:
        got = json.loads(data or b"")
        return got if isinstance(got, dict) else {}
    except (ValueError, RecursionError):
        return {}


def unplugged(path, seen):
    """Whether something is gone together with the folder it was in, as when its drive isn't connected. An empty folder is what a drive leaves behind"""
    folder = os.path.dirname(path.rstrip("/"))
    if folder not in seen:
        seen[folder] = not names(folder)
    return seen[folder]


class Epic:
    """The launcher writes a line to installations.jsonl for every change to a game, so reading it from the top gives what is installed now.
    Names are in its copy of the catalog. It keeps no pictures there, only links to them, and not when a game was played, so neither is shown."""
    WORD = re.compile(r"[A-Za-z0-9_.-]{1,128}")
    OTHER = {"engines", "addons", "plugins", "software"}  # what else its store has

    def __init__(self, home):
        self.home, self.titles, self.stamp, self.away = home, {}, None, 0

    def catalog(self, f):
        """item id -> name, or "" for things that aren't games. It can be large, so it is only read again when it changed"""
        try:
            info = f.stat()
        except OSError:
            return {}
        if self.stamp != (info.st_mtime_ns, info.st_size):
            out, items = {}, parse(slurp(f, 60_000_000)).get("items")
            for i, entry in items.items() if isinstance(items, dict) else ():
                item = entry.get("item") if isinstance(entry, dict) else None
                if isinstance(item, dict):
                    kinds = {str(c.get("path")).split("/")[0] for c in item.get("categories") or () if isinstance(c, dict)} if isinstance(item.get("categories"), list) else set()
                    out[i] = "" if kinds & self.OTHER and "games" not in kinds else tidy(item.get("title")) or None
            self.titles, self.stamp = out, (info.st_mtime_ns, info.st_size)
        return self.titles

    def look(self):
        data, now = self.home / ".local/share/com.epicgames.eglv2", {}
        for line in (slurp(data / "installations.jsonl") or b"").splitlines():
            got = parse(line)
            i = got.get("installationId")
            if not isinstance(i, str):
                continue
            if got.get("deleted"):
                now.pop(i, None)
            elif got.get("complete") is True:  # while it updates, a game that was complete stays installed
                now[i] = got
        titles, out, away, seen = self.catalog(data / "cache/prod/catalog-cache.json"), {}, 0, {}
        for got in now.values():
            ids = [got.get(k) for k in ("namespace", "itemId", "artifactId")]
            folder = got.get("dir")
            if got.get("parentInstallationId") or not all(isinstance(i, str) and self.WORD.fullmatch(i) for i in ids) or titles.get(ids[1]) == "":
                continue  # an addition to a game, something that can't be started, or not a game
            if not isinstance(folder, str) or not folder.startswith("/") or "\0" in folder:
                continue
            if not os.path.isdir(folder):
                away += unplugged(folder, seen)
            else:
                out[ids[2]] = {"id": ids[2], "title": titles.get(ids[1]) or tidy(Path(folder).name) or ids[2], "at": 0, "minutes": 0, "size": 0, "cover": False,
                               "start": f"com.epicgames.launcher://apps/{'%3A'.join(ids)}?action=launch&silent=true", "folder": folder}
        self.away = away
        return list(out.values())[:MOST]


class RetroArch:
    """The games in the playlists that RetroArch made, which are the ones it shows itself. Games it doesn't know are left alone."""
    ARCHIVE = re.compile(r"(.+?\.(?:zip|7z|zst|apk|rar|bz2))#(.+)", re.I | re.S)
    KINDS = ("Named_Boxarts", "Named_Titles", "Named_Snaps")

    def __init__(self, home):
        self.base, self.away = home / ".var/app/org.libretro.RetroArch/config/retroarch", 0

    def lists(self, folder, wanted):
        for n in sorted(names(self.base / folder))[:300]:
            if n.endswith(".lpl") and wanted(n):
                got = parse(slurp(self.base / folder / n, 8_000_000))
                items = got.get("items")
                yield n[:-4], got, [i for i in items[:MOST] if isinstance(i, dict) and isinstance(i.get("path"), str)] if isinstance(items, list) else []

    def times(self):
        """What RetroArch noted about how long and when, by the game's file name"""
        out, logs = {}, self.base / "playlists/logs"
        for folder in (logs, *(logs / n for n in names(logs)[:200] if not n.endswith(".lrtl"))):
            for n in names(folder)[:MOST]:
                got = parse(slurp(folder / n, 10_000)) if n.endswith(".lrtl") else {}
                spent = re.fullmatch(r"([0-9]{1,6}):([0-9]{1,2}):[0-9]{1,2}", str(got.get("runtime")))
                try:
                    at = int(time.mktime(time.strptime(str(got.get("last_played")), "%Y-%m-%d %H:%M:%S")))
                except (ValueError, OverflowError):
                    at = 0
                before = out.get(n[:-5], (0, 0))
                out[n[:-5]] = max(at, before[0]), max(int(spent[1]) * 60 + int(spent[2]) if spent else 0, before[1])
        return out

    def look(self):
        cores = {n for n in names(self.base / "cores") if n.endswith("_libretro.so")}
        # A playlist can name any file, so only the core's name counts, and only when it is one that RetroArch installed
        core = lambda *paths: next((n for n in (str(p or "").replace("\\", "/").rsplit("/", 1)[-1] for p in paths) if n in cores), None)
        used, times, found, shelves, away, seen = {}, self.times(), {}, {}, set(), {}
        for folder in (".", "playlists/builtin"):
            for _, _, items in self.lists(folder, lambda n: n == "content_history.lpl"):
                for i in items:
                    if core(i.get("core_path")):
                        used.setdefault(i["path"], i["core_path"])
        for name, top, items in self.lists("playlists", lambda n: not n.startswith("content_")):
            for i in items:
                path, inside = i["path"], self.ARCHIVE.fullmatch(i["path"])
                if len(found) >= MOST or not path.startswith("/") or "\0" in path or path in found:
                    continue
                try:
                    info = os.stat(inside[1] if inside else path)
                except (OSError, ValueError):  # not there any more, or its drive isn't connected
                    if unplugged(inside[1] if inside else path, seen):
                        away.add(path)
                    continue
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    continue
                file = (inside[2] if inside else path).rsplit("/", 1)[-1]
                stem, label = file.rsplit(".", 1)[0], str(i.get("label") or "")[:300]
                at, spent = times.get(stem, (0, 0))
                system = str(i.get("db_name") or "").removesuffix(".lpl") or name
                cover, runs = self.cover(system, name, stem, label, shelves), core(i.get("core_path"), top.get("default_core_path"), used.get(path))
                small = file.lower().endswith((".cue", ".m3u", ".gdi", ".ccd", ".toc")) or stat.S_ISDIR(info.st_mode)  # a list of other files, so its size says nothing
                found[path] = {"id": hashlib.sha256(path.encode(errors="surrogatepass")).hexdigest()[:16], "title": tidy(label) or tidy(stem) or "Unnamed", "system": tidy(name, 60), "at": min(at, int(time.time())),
                               "minutes": spent, "size": 0 if small else info.st_size, "cover": bool(cover), "picture": cover,
                               "start": ["-L", str(self.base / "cores" / runs), path] if runs else None}
        self.away = len(away)
        return list(found.values())

    def cover(self, system, playlist, stem, label, shelves):
        """Its picture, found the way RetroArch finds it: by file name, by title, then by the title without what is in brackets"""
        clean = lambda t: re.sub(r'[&*/:`<>?\\|"]', "_", t)
        for folder in dict.fromkeys((system, playlist)):
            for kind in self.KINDS:
                place = folder, kind
                if place not in shelves:
                    shelves[place] = set() if "/" in folder or folder in ("", ".", "..") else set(names(self.base / "thumbnails" / folder / kind))
                for n in (stem, clean(label), clean(label.split("(")[0].strip())):
                    for end in (".png", ".jpg"):
                        if n and n + end in shelves[place]:
                            return [folder, kind, n + end]


class Windows:
    """Games and installers that someone put into Shared > Windows games, and what those installers put on the pretend Windows drive"""
    SKIP = re.compile(r"unins|uninst|redist|dotnet|directx|dxsetup|dxwebsetup|crash|report|helper|vc_?red|prereq|physx|oalinst|cleanup|touchup|notification|unitycrash|config|settings|benchmark|server|editor", re.I)
    SETUP = re.compile(r"(?<![a-z])(setup|install(er)?)(?![a-z])|\.msi$", re.I)
    KINDS = (".exe", ".msi")

    def __init__(self, home):
        self.folder, self.drive, self.away = home / "Shared/Windows games", home / ".local/share/duskbox-windows", 0

    @staticmethod
    def near(a, b):
        """How alike two names are, by the letters they share at the start and by containing each other"""
        a, b = (re.sub(r"[^a-z0-9]", "", x.lower()) for x in (a, b))
        return 3 if a == b else 2 if a and b and (a in b or b in a) else 1 if a and a == "".join(w[:1] for w in re.findall(r"[a-z0-9]+", b)) else 0

    def files(self, top, deep=3, most=4000):
        """Programs in a folder and a few folders further down, without following links"""
        todo, seen = [(top, 0)], 0
        while todo and seen < most:
            folder, level = todo.pop(0)
            try:
                with os.scandir(folder) as entries:
                    for e in entries:
                        seen += 1
                        if e.is_dir(follow_symlinks=False):
                            if level < deep and not e.name.startswith("."):
                                todo.append((e.path, level + 1))
                        elif e.name.lower().endswith(self.KINDS) and e.is_file(follow_symlinks=False):
                            yield e.path, level, e.stat(follow_symlinks=False).st_size
            except OSError:
                pass

    def main(self, folder):
        """The program in a folder that is most likely the game itself: named like the folder, near the top, and not something that only helps"""
        name, all_ = os.path.basename(folder), list(self.files(folder))
        good = [f for f in all_ if not self.SKIP.search(os.path.basename(f[0]))] or all_
        games = [f for f in good if not self.SETUP.search(os.path.basename(f[0]))]
        best = lambda fs: max(fs, key=lambda f: (self.near(os.path.basename(f[0]).rsplit(".", 1)[0], name), -f[1], f[2]), default=None)
        return (best(games), False) if games else (best(good), True)

    def target(self, link):
        """Where a Windows shortcut leads, as a path on this PC. Only what shortcuts to files on a drive hold: https://learn.microsoft.com/openspecs/windows_protocols/ms-shllink"""
        d = slurp(link, 100_000) or b""
        try:
            if d[:4] != b"L\0\0\0":
                return None
            flags, at = int.from_bytes(d[20:24], "little"), 76
            if flags & 1:
                at += 2 + int.from_bytes(d[at:at + 2], "little")
            if not flags & 2 or not int.from_bytes(d[at + 8:at + 12], "little") & 1:
                return None
            start = at + int.from_bytes(d[at + 16:at + 20], "little")
            path = d[start:d.index(b"\0", start)].decode("cp1252")
        except (ValueError, IndexError):
            return None
        m = re.fullmatch(r"([a-zA-Z]):\\(.+)", path)
        if not m or ".." in m[2].split("\\"):
            return None
        # Windows doesn't care about capitals, Linux does
        here = self.drive / "drive_c" if m[1].lower() == "c" else self.drive / "dosdevices" / (m[1].lower() + ":")
        for part in m[2].split("\\"):
            all_ = names(here)
            here /= part if part in all_ else next((n for n in all_ if n.lower() == part.lower()), part)
        return str(here) if here.is_file() and here.name.lower().endswith(self.KINDS) else None

    def look(self):
        found = {}

        def add(path, title, size, setup=False):
            title = tidy(title) or "Unnamed"
            found.setdefault(path, {"id": hashlib.sha256(path.encode(errors="surrogatepass")).hexdigest()[:16], "title": f"Install {title}" if setup else title, "at": 0, "minutes": 0, "size": size,
                                    "cover": False, "start": [path]})
        for n in sorted(names(self.folder))[:MOST]:
            path = str(self.folder / n)
            if os.path.isdir(path):
                best, setup = self.main(path)
                if best:
                    add(best[0], n, 0, setup)
            elif n.lower().endswith(self.KINDS) and os.path.isfile(path):
                stem = re.sub(r"[._]+", " ", n.rsplit(".", 1)[0])
                plain = re.sub(r"(?i)\b(setup|install(er)?)\b", "", stem).strip(" -")
                add(path, plain or stem, os.path.getsize(path), bool(self.SETUP.search(n)))
        menus = [self.drive / "drive_c/ProgramData/Microsoft/Windows/Start Menu"] + [self.drive / "drive_c/users" / u / "AppData/Roaming/Microsoft/Windows/Start Menu" for u in names(self.drive / "drive_c/users")[:20]]
        for menu in menus:
            for top, _, files in os.walk(menu):
                for n in sorted(files):
                    if n.lower().endswith(".lnk") and not self.SKIP.search(n) and not re.search(r"readme|manual|website|help|license", n, re.I) and len(found) < MOST:
                        path = self.target(Path(top) / n)
                        if path and not self.SKIP.search(os.path.basename(path)):
                            add(path, n[:-4], 0)
        return list(found.values())


class AllGames:
    def __init__(self, hub, profiles, steam):
        self.hub, self.profiles, self.steam = hub, profiles, steam
        self.epic, self.retroarch, self.windows = Epic(steam.home), RetroArch(steam.home), Windows(steam.home)
        self.lock, self.found, self.at, self.busy = threading.Condition(), {}, {}, set()

    def may(self, app):
        return app in APPS and app in self.hub.apps and self.profiles.may(app)

    def read(self, app):
        """In a thread of its own: a drive that sleeps, or a network folder that is gone, can keep it waiting for long"""
        try:
            got = self.steam.all() if app == "steam" else getattr(self, app).look()
        except Exception as err:
            log(f"the games of {app} couldn't be read: {err!r}")
            got = None
        with self.lock:
            if got is not None or app not in self.found:
                self.found[app] = {g["id"]: g for g in got or ()}
            self.at[app] = time.monotonic()
            self.busy.discard(app)
            self.lock.notify_all()

    def look(self, wait=3):
        """What is known now. busy: something is still being read, so it's worth asking again"""
        mine = [a for a in APPS if self.may(a)]
        if self.hub.demo:
            return {"games": [self.liked(g) for g in self.demo() if g["from"] in mine], "busy": False, "away": 0}
        with self.lock:
            for app in mine:
                if app not in self.busy and time.monotonic() - self.at.get(app, -FRESH) >= FRESH:
                    self.busy.add(app)
                    threading.Thread(target=self.read, args=(app,), daemon=True).start()
            self.lock.wait_for(lambda: all(a in self.found for a in mine), wait)
            games, now = [(a, g) for a in mine for g in self.found.get(a, {}).values()], time.time()
            busy = any(a in self.busy for a in mine)
        likes = set(self.likes())
        return {"games": [self.liked(self.card(a, g, now), likes) for a, g in games], "busy": busy, "away": sum((self.steam if a == "steam" else getattr(self, a)).away for a in mine)}

    # ---------- favourites, which each profile has its own of ----------
    def likes(self):
        got = Own(self.profiles.settings, self.profiles.who).get("favourites")
        return [i for i in got if isinstance(i, str)] if isinstance(got, list) else []

    def liked(self, card, likes=None):
        return {**card, "fav": True} if f"{card['from']}/{card['id']}" in (self.likes() if likes is None else likes) else card

    def like(self, app, game, on):
        """One that isn't installed any more stays in the list, so it's a favourite again when it comes back"""
        known = any((g["from"], g["id"]) == (app, game) for g in self.demo()) if self.hub.demo else self.known(app, game)
        if on and not known:
            return {"error": "That game isn't installed."}
        key = f"{app}/{game}"
        with self.profiles.settings.lock:
            rest = [i for i in self.likes() if i != key]
            Own(self.profiles.settings, self.profiles.who).set("favourites", (rest + [key] if on else rest)[-MOST:] or None)
        return {"ok": True}

    @staticmethod
    def card(app, g, now):
        return {"from": app, "id": g["id"], "title": g["title"], "at": g["at"], "sub": when(g["at"], now), "minutes": g["minutes"], "size": g["size"], "image": g["cover"],
                **({"system": g["system"]} if "system" in g else {}), **({"ready": False} if "start" in g and not g["start"] else {})}

    @staticmethod
    def demo():
        now = time.time()
        return [AllGames.card(app, {"id": str(n), "title": t, "at": int(now - hours * 3600) if hours else 0, "minutes": minutes, "size": int(size * 1e9), "cover": False,
                                    **({"system": "Homebrew"} if app == "retroarch" else {})}, now) for app in APPS for n, (t, hours, minutes, size) in enumerate(DEMO[app], 1)]

    def known(self, app, game):
        return self.found.get(app, {}).get(str(game)) if self.may(app) else None

    def image(self, app, game):
        g = self.known(app, game)
        if not g or not g["cover"]:
            return None
        return self.steam.image(g["id"], COVER) if app == "steam" else picture(g["picture"], self.retroarch.base / "thumbnails")

    def room(self, app, game):
        """How much room a game takes, for Epic, which doesn't write that down. Given up after a few seconds"""
        g, total, end = self.known(app, game), 0, time.monotonic() + 4
        if not g:
            return {"size": 0}
        if app != "epic" or g["size"]:
            return {"size": g["size"]}
        for top, _, files in os.walk(g["folder"]):
            for n in files:
                try:
                    total += os.lstat(os.path.join(top, n)).st_blocks * 512
                except OSError:
                    pass
                if time.monotonic() > end:
                    return {"size": 0}
        g["size"] = total
        return {"size": total}

    def open(self, app, game, act="", sure=False):
        """act: "manage" shows it in Steam instead of starting it. "favourite" and "unfavourite" only note it for this profile"""
        if app not in APPS or not self.may(app):
            return {"error": "That isn't part of this profile." if app in APPS else "That game isn't installed."}
        if act in ("favourite", "unfavourite"):
            return self.like(app, game, act == "favourite")
        if self.hub.demo:
            return {"demo": True}
        if app == "steam":  # also when it isn't in the list yet: Steam itself knows best
            if not re.fullmatch(r"[0-9]{1,10}", str(game)):
                return {"error": "That game isn't installed."}
            return self.hub.open("steam", f"steam://nav/games/details/{game}" if act == "manage" else f"steam://rungameid/{game}")
        g = self.known(app, game)
        if not g:
            return {"error": "That game isn't installed."}
        if not g["start"]:
            return {"error": "RetroArch doesn't know yet what to play this with. Start it once in RetroArch and choose a core there. After that it starts from here."}
        if app in ("retroarch", "windows") and app in self.hub.running and not sure:  # it can't take a second game, so the first one would be lost
            return {"error": "RetroArch is still open. Save your game and close it first." if app == "retroarch" else "A Windows game is still open. Save your game and close it first."}
        return self.hub.open(app, g["start"])
