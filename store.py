"""Installing apps from the TV: desktop apps from Flathub for this user only, and server apps through apps.sh's fixed list."""
import hashlib, html, json, re, subprocess, threading, time

from system import DATA, log

FLATHUB = "https://flathub.org/api/v2"
APP_ID = re.compile(r"[A-Za-z_][\w-]*(\.[A-Za-z_0-9][\w-]*){2,}")
ICONS = DATA / "icons"
TOOL = "/usr/local/sbin/duskbox-apps"
PICTURES = "https://dl.flathub.org/"
# What the library's categories are called at Flathub
GROUPS = {"popular": "collection/popular", "games": "collection/category/game", "video": "collection/category/audiovideo", "internet": "collection/category/network",
          "work": "collection/category/office", "art": "collection/category/graphics", "learning": "collection/category/education"}
# Duskbox sets these up itself, better suited to the TV
OURS = {"com.valvesoftware.Steam", "org.libretro.RetroArch", "org.jellyfin.JellyfinDesktop", "rocks.shy.VacuumTube", "org.fcast.Receiver", "com.google.Chrome"}
COLORS = ("#355c9c,#6f9bd8", "#7a3b8f,#b06fc4", "#1f7a63,#52b896", "#a34a2a,#dd8a5c", "#37424f,#66788c", "#8a2f4c,#cc6484")


def fetch(*args, **kw):
    import extras  # here, because extras itself imports this module
    return extras.fetch(*args, **kw)


def tile(app_id, name, sub):
    n = hashlib.sha256(app_id.encode()).digest()[0]
    return {"id": "flat-" + app_id, "name": name, "sub": sub, "more": True, "icon": "", "img": f"/api/store-icon/{app_id}", "bg": f"linear-gradient(135deg,{COLORS[n % len(COLORS)]})",
            "cmd": ["flatpak", "run", app_id], "match": re.escape(app_id), "pad": "mouse", "games": True, "fullscreen": True}


class Store:
    def __init__(self, hub, settings):
        self.hub, self.settings, self.lock = hub, settings, threading.Lock()
        self.job = None  # {"id", "name", "action", "state": "working" | "done" | "failed", "message"}
        self.known, self.kept = {}, {}  # what was listed; answers worth keeping for a while
        self.shots, self.pictures = {}, {}
        for app_id, a in (settings.get("installed") or {}).items():
            hub.apps["flat-" + app_id] = tile(app_id, a["name"], a["sub"])

    # ---------- desktop apps ----------
    def look(self, text="", group="popular"):
        """Apps for a search or a category, or the installed ones"""
        installed = self.settings.get("installed") or {}
        if not text and group == "installed":
            return [{"id": i, "name": a["name"], "sub": a["sub"], "official": True, "pic": not self.hub.demo or bool((self.known.get(i) or {}).get("icon")), "installed": True} for i, a in installed.items()]
        out = self.search(text) if text else self.group(group)
        if isinstance(out, dict) and self.hub.demo and not text:  # the demo also works without internet
            out = [{"id": i, "name": n, "sub": s, "official": True, "icon": ""} for i, n, s in (("org.videolan.VLC", "VLC", "Plays any video or music file"),
                   ("com.discordapp.Discord", "Discord", "Voice and text chat"), ("org.prismlauncher.PrismLauncher", "Prism Launcher", "Minecraft launcher"))]
        if isinstance(out, dict):
            return out
        for a in out:
            self.known[a["id"]] = a
        return [{**{k: a[k] for k in ("id", "name", "sub", "official")}, "pic": bool(a["icon"]), "installed": a["id"] in installed} for a in out]

    @staticmethod
    def clean(h):
        app_id = h.get("app_id") or h.get("id") or ""
        if not APP_ID.fullmatch(app_id) or app_id in OURS or "x86_64" not in (h.get("arches") or ["x86_64"]):
            return None
        icon = str(h.get("icon") or "")
        return {"id": app_id, "name": str(h.get("name") or app_id)[:50], "sub": str(h.get("summary") or "")[:90], "official": bool(h.get("verification_verified")),
                "icon": icon if icon.startswith(PICTURES) else ""}

    def ask(self, *args):
        try:
            hits = fetch(*args).get("hits", [])
        except (OSError, ValueError, AttributeError):
            return {"error": "Can't reach the app store. Check the internet connection."}
        return [a for a in map(self.clean, hits) if a]

    def search(self, text):
        found = self.ask(f"{FLATHUB}/search", {"query": text[:60]})
        return found[:12] if isinstance(found, list) else found

    def group(self, name):
        if name not in GROUPS:
            return {"error": "There is no such category."}
        at, was = self.kept.get(name, (-1e9, None))
        if not was or time.monotonic() - at > 6 * 3600:
            found = self.ask(f"{FLATHUB}/{GROUPS[name]}?page=1&per_page=48")
            if isinstance(found, dict):
                return was or found
            was = found
            self.kept[name] = time.monotonic(), was
        return was

    def details(self, app_id):
        """A little more about one app that was just listed"""
        if app_id not in self.known and app_id not in (self.settings.get("installed") or {}):
            return {"error": "That app isn't available."}
        out = {"by": "", "text": "", "size": 0, "shot": False}
        try:
            d = fetch(f"{FLATHUB}/appstream/{app_id}")
            words = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(d.get("description") or "")))).strip()
            out["text"] = words if len(words) <= 320 else words[:320].rsplit(" ", 1)[0] + "…"
            out["by"] = str(d.get("developer_name") or "")[:60]
            sizes = [s for s in ((d.get("screenshots") or [{}])[0].get("sizes") or []) if int(s["width"]) <= 1300 and s["src"].startswith(PICTURES)]
            if sizes:
                self.shots[app_id] = max(sizes, key=lambda s: int(s["width"]))["src"]
                out["shot"] = True
            out["size"] = int(fetch(f"{FLATHUB}/summary/{app_id}").get("installed_size") or 0)
        except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError):
            pass  # nice to have, no more
        return out

    def picture(self, kind, app_id):
        """An icon or screenshot of an app that was just listed. Icons of installed apps are kept, so their tiles look right offline"""
        if not APP_ID.fullmatch(app_id):
            return None
        kept = ICONS / f"{app_id}.png"
        if kind == "icon" and kept.exists():
            return kept.read_bytes(), "image/png"
        url = self.shots.get(app_id) if kind == "shot" else (self.known.get(app_id) or {}).get("icon")
        if not url:
            return None
        if url not in self.pictures:
            try:
                data = fetch(url, timeout=10, raw=True)
            except (OSError, ValueError):
                return None
            if data[1] not in ("image/png", "image/jpeg", "image/webp"):
                return None
            if len(self.pictures) > 400:
                self.pictures.clear()
            self.pictures[url] = data
        return self.pictures.get(url)

    # ---------- server apps ----------
    def server_apps(self):
        if self.hub.demo:
            up = self.settings.get("demo_server") or ["homeassistant"]
            users = {"immich": "duskbox@home.local", "mealie": "admin", **dict.fromkeys(("paperless", "kavita", "stirlingpdf", "freshrss", "linkding"), "duskbox")}
            tips = {"immich": "Get the Immich app on your phone and give it this address. Photos are kept in Media > Phone photos: look, but don’t move or delete them there. "
                              "Uses about 1 GB of memory. Finding people and things in photos is off, to leave room for games.",
                    "paperless": "Files you put in Shared > Paperless inbox are taken in and leave that folder. Uses about 1 GB of memory.",
                    "mealie": "Give it a web address, and it saves the recipe on that page.",
                    "kavita": "Put books in Media > Books and comics in Media > Comics, with a folder for each book or series.",
                    "stirlingpdf": "Uses 1 to 3 GB of memory, so remove it if games need the room."}
            return [{"id": i, "name": n, "sub": s, "port": p, "installed": i in up, **({"password": "demo1234", "address": "192.168.1.20"} if i == "adguard" else {}),
                     **({"user": users[i], "tip": tips.get(i, ""), **({"password": "demo1234"} if i in up else {})} if i in users else {}), **({"local": True} if i == "syncthing" else {})} for i, n, s, p in (
                ("adguard", "AdGuard Home", "Blocks ads on every device on your Wi-Fi", 3053), ("immich", "Immich", "Backs up the photos on your phones", 2283),
                ("homeassistant", "Home Assistant", "Controls smart home things", 8123), ("paperless", "Paperless-ngx", "Scans and letters you can search", 8010),
                ("mealie", "Mealie", "Recipes, meal plans and shopping lists", 9925), ("kavita", "Kavita", "Reads books and comics on any device", 5050),
                ("navidrome", "Navidrome", "Streams your own music", 4533), ("audiobookshelf", "Audiobookshelf", "Audiobooks and podcasts", 13378),
                ("stirlingpdf", "Stirling PDF", "Merges, splits, signs and converts PDFs", 8085), ("freshrss", "FreshRSS", "News from the sites you choose", 8086),
                ("linkding", "linkding", "Keeps your bookmarks in one place", 9091), ("syncthing", "Syncthing", "Keeps folders the same on your devices", 8384),
                ("uptimekuma", "Uptime Kuma", "Tells you when a website is down", 3001))]
        try:
            r = subprocess.run(["sudo", "-n", TOOL, "json"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
            return json.loads(r.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return {"error": "Server apps aren't set up. Run the installer again."}

    # ---------- doing it ----------
    def status(self):
        return self.job or {"state": "idle"}

    def act(self, action, kind, app_id):
        if action == "update":
            return self.start({"id": "update", "name": "the update", "action": "update"}, "app", None)
        if action not in ("install", "remove") or kind not in ("app", "server"):
            return {"error": "Unknown action."}
        if kind == "app":
            a = self.known.get(app_id) or (self.settings.get("installed") or {}).get(app_id)
        else:
            listed = self.server_apps()
            a = next((x for x in listed if x["id"] == app_id), None) if isinstance(listed, list) else None
        if not a:
            return {"error": "That app isn't available."}
        return self.start({"id": app_id, "name": a["name"], "action": action}, kind, a)

    def start(self, job, kind, a):
        with self.lock:
            if self.job and self.job["state"] == "working":
                return {"error": f"Wait until {self.job['name']} is finished."}
            self.job = {**job, "state": "working", "message": ""}
        threading.Thread(target=self.work, args=(self.job, kind, a), daemon=True).start()
        return {"ok": True}

    def work(self, job, kind, a):
        try:
            if self.hub.demo:
                time.sleep(2.5)
                good = True
            elif job["action"] == "update":
                good = self.run("flatpak", "update", "--user", "--noninteractive")
            elif kind == "server":
                good = self.run("sudo", "-n", TOOL, "add" if job["action"] == "install" else "remove", job["id"])
            elif job["action"] == "install":
                good = self.run("flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo") and \
                    self.run("flatpak", "install", "--user", "--noninteractive", "--or-update", "flathub", job["id"])
            else:
                self.hub.close("flat-" + job["id"])
                good = self.run("flatpak", "uninstall", "--user", "--noninteractive", job["id"])
            if good and a:
                self.remember(job, kind, a)
            job["message"] = "" if good else "It didn't work. Check the internet connection and the free space, then try again."
            job["state"] = "done" if good else "failed"
        except Exception as err:
            log(f"store: {err!r}")
            job["message"], job["state"] = "Something went wrong.", "failed"

    @staticmethod
    def run(*cmd):
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=3600)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"store: {err}")
            return False
        if r.returncode:
            log(f"store: {' '.join(cmd)}: {(r.stderr or r.stdout).strip()[-800:]}")
        return r.returncode == 0

    def remember(self, job, kind, a):
        add = job["action"] == "install"
        if kind == "server":
            if self.hub.demo:
                up = set(self.settings.get("demo_server") or ["homeassistant"])
                self.settings.set("demo_server", sorted(up | {job["id"]} if add else up - {job["id"]}) or ["none"])
            return
        installed = dict(self.settings.get("installed") or {})
        apps = dict(self.hub.apps)  # a new dict, because others may be going through the old one
        if add:
            icon = None if self.hub.demo else self.picture("icon", job["id"])
            if icon and icon[1] == "image/png":
                ICONS.mkdir(parents=True, exist_ok=True)
                (ICONS / f"{job['id']}.png").write_bytes(icon[0])
            installed[job["id"]] = {"name": a["name"], "sub": a["sub"]}
            apps["flat-" + job["id"]] = tile(job["id"], a["name"], a["sub"])
            if self.hub.demo and not a.get("icon"):
                apps["flat-" + job["id"]].pop("img")
        else:
            installed.pop(job["id"], None)
            apps.pop("flat-" + job["id"], None)
            if not self.hub.demo:
                (ICONS / f"{job['id']}.png").unlink(missing_ok=True)
        self.settings.set("installed", installed or None)
        with self.hub.lock:
            self.hub.apps = apps
