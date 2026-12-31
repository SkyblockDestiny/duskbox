"""The games installed in Steam, read from its own files. Nothing here talks to Steam or the internet."""
import os, re, stat, threading, time
from datetime import date
from pathlib import Path

ROOTS = (".steam/debian-installation", ".local/share/Steam", ".steam/steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam")
TOOLS = re.compile(r"proton( \d|$| -| (experimental|hotfix|next|easyanticheat|battleye|voice))|steam linux runtime|steamworks |steam controller|steamvr$", re.I)
ART = ("library_header", "header", "library_hero", "library_600x900", "library_capsule")  # the best fit for a wide card first
# The performance overlay: what a game gets to see for each choice. Steam and Epic hand it on to their games, where Vulkan loads MangoHud because of it.
# Off is nothing at all, so games then start exactly as they would without it. Like this, MangoHud also ignores its own settings files
OVERLAY = {"off": {}, "fps": {"MANGOHUD": "1", "MANGOHUD_CONFIG": "fps_only,font_size=32"},
           "details": {"MANGOHUD": "1", "MANGOHUD_CONFIG": "cpu_temp,gpu_temp,ram,vram,font_size=32"}}
LAYER = Path("/usr/share/vulkan/implicit_layer.d/MangoHud.x86_64.json")
COVER = ("library_600x900", "library_capsule", "library_header", "header")  # and for a tall one
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*+)"|([{}])|//[^\n]*|(")', re.S)
MOST = 5000  # games
SHARED = {"228980"}  # files that many games need, which Steam lists like a game


def vdf(text):
    """Valve's text format as nested dicts, with keys in lower case because Steam isn't consistent about them"""
    top = {}
    stack, key = [top], None
    for m in TOKEN.finditer(text):
        if m[3]:  # a text that never ends: the file was cut off here
            break
        if m[2] == "{":
            child = {}
            if key is not None:
                stack[-1][key] = child
            stack.append(child)
            key = None
        elif m[2]:
            if len(stack) > 1:
                stack.pop()
            key = None
        elif m[1] is not None:
            word = re.sub(r"\\(.)", lambda e: {"n": "\n", "t": "\t"}.get(e[1], e[1]), m[1])
            if key is None:
                key = word.lower()
            else:
                stack[-1][key], key = word, None
    return top


def slurp(path, most=16_000_000, folder=None):
    """A file's bytes, or None if it's missing, too big or not a plain file, which could keep us waiting forever.
    With folder, path is a list of names below it, and none of them may be a link to somewhere else."""
    at = None
    try:
        if folder is not None:
            if not path or any(n in ("", ".", "..") or "/" in n for n in path):
                return None
            at = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            for name in path[:-1]:
                deeper = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=at)
                os.close(at)
                at = deeper
        with open(os.open(path if at is None else path[-1], os.O_RDONLY | os.O_NONBLOCK | (0 if at is None else os.O_NOFOLLOW), dir_fd=at), "rb") as f:
            info = os.fstat(f.fileno())
            return f.read(most) if stat.S_ISREG(info.st_mode) and info.st_size <= most else None
    except (OSError, ValueError):
        return None
    finally:
        if at is not None:
            os.close(at)


def picture(path, folder):
    """A JPEG or PNG below folder, with its type. None if it's something else, or so large that the TV would struggle with it"""
    data = slurp(path, 15_000_000, folder) or b""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        wide, high, kind = int.from_bytes(data[16:20]), int.from_bytes(data[20:24]), "image/png"
    elif data[:2] == b"\xff\xd8":
        at, wide, high, kind = 2, 0, 0, "image/jpeg"
        while at + 9 <= len(data) and data[at] == 0xFF:
            if 0xC0 <= data[at + 1] <= 0xCF and data[at + 1] not in (0xC4, 0xC8, 0xCC):  # the part that has the size
                high, wide = int.from_bytes(data[at + 5:at + 7]), int.from_bytes(data[at + 7:at + 9])
                break
            at += 1 if data[at + 1] == 0xFF else 2 + int.from_bytes(data[at + 2:at + 4])
    else:
        return None
    return (data, kind) if 0 < wide <= 4096 and 0 < high <= 4096 else None


def names(folder):
    try:
        return os.listdir(folder)
    except (OSError, ValueError):
        return []


def tidy(text, most=120):
    """A name that is safe to show: one line, without control characters or half letters"""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text or "")[:most * 2]).split())[:most]


def read(path):
    return vdf((slurp(path) or b"").decode(errors="replace"))


def dig(tree, *keys):
    for k in keys:
        tree = tree.get(k) if isinstance(tree, dict) else None
    return tree if isinstance(tree, dict) else {}


def number(value):
    return int(value) if isinstance(value, str) and re.fullmatch(r"\d{1,12}", value) else 0


def when(at, now):
    if not at:
        return "Installed"
    then, today = date.fromtimestamp(at), date.fromtimestamp(now)
    days = (today - then).days
    if days < 2:
        return "Played yesterday" if days == 1 else "Played today"
    if days < 31:
        return f"Played {days} days ago"
    return "Played in " + then.strftime("%B" if then.year == today.year else "%B %Y")


class Games:
    def __init__(self, home=None):
        self.home = home or Path.home()
        self.was, self.at, self.art, self.logs = [], None, {}, {}
        self.missing, self.away = set(), 0  # games on drives that aren't connected
        self.lock = threading.Lock()  # one look at a time

    def roots(self):
        return list(dict.fromkeys(p.resolve() for p in (self.home / r for r in ROOTS) if os.path.isdir(p / "steamapps")))

    def libraries(self, root):
        found = [root]  # os.path.isdir also says no for a drive that is failing or a network folder that is gone, where Path.is_dir can raise an error
        for value in dig(read(root / "steamapps" / "libraryfolders.vdf"), "libraryfolders").values():
            path = value.get("path") if isinstance(value, dict) else value  # plain paths in older versions
            if isinstance(path, str) and path.startswith("/") and "\0" not in path:
                if os.path.isdir(os.path.join(path, "steamapps")):
                    found.append(Path(path))
                else:  # its drive isn't connected. Steam notes which games are in there
                    self.missing.update(i for i in dig(value, "apps") if i not in SHARED)
        return dict.fromkeys(p.resolve() for p in found if os.path.isdir(p / "steamapps"))

    def played(self, root):
        """app id -> when it was last played and for how many minutes in all, by anyone on this PC"""
        out = {}
        for f in root.glob("userdata/*/config/localconfig.vdf"):
            try:
                stamp = f.stat().st_mtime_ns
            except OSError:
                continue
            if self.logs.get(f, (0,))[0] != stamp:  # it can be large, so only read it again when it changed
                apps = dig(read(f), "userlocalconfigstore", "software", "valve", "steam", "apps")
                self.logs[f] = stamp, {i: (number(a.get("lastplayed")), number(a.get("playtime"))) for i, a in apps.items() if isinstance(a, dict)}
            for i, (at, minutes) in self.logs[f][1].items():
                before = out.get(i, (0, 0))
                out[i] = max(at, before[0]), minutes + before[1]
        return out

    @staticmethod
    def pictures(cache, app_id, flat):
        """What Steam keeps for a game, by name. Three layouts so far: 220_header.jpg, then 220/header.jpg, then 220/<hash>/header.jpg"""
        files = [[n] for n in flat.get(app_id, ())]
        for n in names(cache / app_id)[:200]:
            files += [[app_id, n]] if "." in n else [[app_id, n, m] for m in names(cache / app_id / n)[:50]]
        return {f[-1].rsplit(".", 1)[0].removeprefix(f"{app_id}_"): f for f in files if f[-1].endswith((".jpg", ".png"))}

    def all(self):
        """Every installed game, the last played first"""
        with self.lock:
            if self.at is None or time.monotonic() - self.at > 30:
                self.was, self.at = self.look(), time.monotonic()
            return self.was

    def look(self):
        found, art, now, self.missing = {}, {}, time.time(), set()
        for root in self.roots():
            played, cache, flat = self.played(root), root / "appcache" / "librarycache", {}
            for n in names(cache):
                if "_" in n:
                    flat.setdefault(n.split("_")[0], []).append(n)
            for library in self.libraries(root):
                for f in list((library / "steamapps").glob("appmanifest_*.acf"))[:MOST]:
                    app = dig(read(f), "appstate")
                    i, name, folder = (str(app.get(k) or "") for k in ("appid", "name", "installdir"))
                    # Flag 4 is "fully installed"; Proton and the runtimes carry a tool manifest
                    if not re.fullmatch(r"[0-9]{1,10}", i) or not tidy(name) or not number(app.get("stateflags")) & 4 or TOOLS.match(name) \
                            or os.path.exists(library / "steamapps/common" / folder / "toolmanifest.vdf"):
                        continue
                    last, minutes = played.get(i, (0, 0))
                    at = min(max(number(app.get("lastplayed")), last), int(now))
                    if i not in found or at > found[i]["at"]:
                        art[i] = cache, self.pictures(cache, i, flat)
                        found[i] = {"id": i, "title": tidy(name), "at": at, "minutes": minutes, "size": number(app.get("sizeondisk")), "image": any(n in art[i][1] for n in ART), "cover": any(n in art[i][1] for n in COVER)}
        self.art, self.away = art, len(self.missing - set(found))
        return sorted(found.values(), key=lambda g: (-g["at"], g["title"].lower()))

    def list(self):
        """The five played most recently"""
        now = time.time()
        return [{"id": g["id"], "title": g["title"], "sub": when(g["at"], now), "image": g["image"]} for g in self.all()[:5]]

    def image(self, app_id, best=ART):
        """Only for games that were just listed"""
        cache, files = self.art.get(app_id, (None, {}))
        return next((got for n in best if n in files and (got := picture(files[n], cache))), None)
