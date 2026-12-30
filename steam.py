"""The games installed in Steam, read from its own files. Nothing here talks to Steam or the internet."""
import re, time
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
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*')


def vdf(text):
    """Valve's text format as nested dicts, with keys in lower case because Steam isn't consistent about them"""
    top = {}
    stack, key = [top], None
    for m in TOKEN.finditer(text):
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


def read(path):
    try:
        return vdf(path.read_text(errors="replace"))
    except OSError:
        return {}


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

    def roots(self):
        return list(dict.fromkeys(p.resolve() for p in (self.home / r for r in ROOTS) if (p / "steamapps").is_dir()))

    def libraries(self, root):
        found = [root]
        for value in dig(read(root / "steamapps" / "libraryfolders.vdf"), "libraryfolders").values():
            path = value.get("path") if isinstance(value, dict) else value  # plain paths in older versions
            if isinstance(path, str) and path.startswith("/"):
                found.append(Path(path))
        return dict.fromkeys(p.resolve() for p in found if (p / "steamapps").is_dir())

    def played(self, root):
        """app id -> when it was last played, by anyone on this PC"""
        out = {}
        for f in root.glob("userdata/*/config/localconfig.vdf"):
            try:
                stamp = f.stat().st_mtime_ns
            except OSError:
                continue
            if self.logs.get(f, (0,))[0] != stamp:  # it can be large, so only read it again when it changed
                apps = dig(read(f), "userlocalconfigstore", "software", "valve", "steam", "apps")
                self.logs[f] = stamp, {i: number(a.get("lastplayed")) for i, a in apps.items() if isinstance(a, dict)}
            for i, at in self.logs[f][1].items():
                out[i] = max(at, out.get(i, 0))
        return out

    @staticmethod
    def picture(root, app_id):
        cache = root / "appcache" / "librarycache"
        # Three layouts so far: 220_header.jpg, then 220/header.jpg, then 220/<hash>/header.jpg
        files = [*cache.glob(f"{app_id}_*"), *(cache / app_id).glob("*.*"), *(cache / app_id).glob("*/*.*")]
        for name in ART:
            for f in files:
                if f.suffix in (".jpg", ".png") and f.stem.removeprefix(f"{app_id}_") == name:
                    return f

    def list(self):
        """The five played most recently"""
        if self.at is None or time.monotonic() - self.at > 30:
            found, art = {}, {}
            for root in self.roots():
                played = self.played(root)
                for library in self.libraries(root):
                    for f in (library / "steamapps").glob("appmanifest_*.acf"):
                        app = dig(read(f), "appstate")
                        i, name, folder = (str(app.get(k) or "") for k in ("appid", "name", "installdir"))
                        # Flag 4 is "fully installed"; Proton and the runtimes carry a tool manifest
                        if not re.fullmatch(r"\d{1,10}", i) or not name or not number(app.get("stateflags")) & 4 or TOOLS.match(name) \
                                or (library / "steamapps/common" / folder / "toolmanifest.vdf").exists():
                            continue
                        at = max(number(app.get("lastplayed")), played.get(i, 0))
                        if i not in found or at > found[i][0]:
                            found[i] = at, name, root
            now, out = time.time(), []
            for i, (at, name, root) in sorted(found.items(), key=lambda g: (-g[1][0], g[1][1].lower()))[:5]:
                art[i] = self.picture(root, i)
                out.append({"id": i, "title": name, "sub": when(at, now), "image": bool(art[i])})
            self.was, self.art, self.at = out, art, time.monotonic()
        return self.was

    def image(self, app_id):
        """Only for games that were just listed"""
        f = self.art.get(app_id)
        try:
            return (f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg") if f else None
        except OSError:
            return None
