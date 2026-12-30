"""Installing apps from the TV: desktop apps from Flathub for this user only, and server apps through apps.sh's fixed list."""
import hashlib, json, re, subprocess, threading, time

from system import log

FLATHUB = "https://flathub.org/api/v2"
APP_ID = re.compile(r"[A-Za-z_][\w-]*(\.[A-Za-z_0-9][\w-]*){2,}")
TOOL = "/usr/local/sbin/duskbox-apps"
PICKS = ("org.videolan.VLC", "tv.kodi.Kodi", "com.discordapp.Discord", "org.prismlauncher.PrismLauncher", "com.moonlight_stream.Moonlight",
         "org.DolphinEmu.dolphin-emu", "org.ppsspp.PPSSPP", "com.obsproject.Studio", "org.mozilla.firefox", "org.gimp.GIMP", "org.libreoffice.LibreOffice", "com.stremio.Stremio")
COLORS = ("#355c9c,#6f9bd8", "#7a3b8f,#b06fc4", "#1f7a63,#52b896", "#a34a2a,#dd8a5c", "#37424f,#66788c", "#8a2f4c,#cc6484")


def fetch(*args, **kw):
    import extras  # here, because extras itself imports this module
    return extras.fetch(*args, **kw)


def tile(app_id, name, sub):
    n = hashlib.sha256(app_id.encode()).digest()[0]
    return {"id": "flat-" + app_id, "name": name, "sub": sub, "more": True, "icon": "", "bg": f"linear-gradient(135deg,{COLORS[n % len(COLORS)]})",
            "cmd": ["flatpak", "run", app_id], "match": re.escape(app_id), "pad": "mouse", "games": True}


class Store:
    def __init__(self, hub, settings):
        self.hub, self.settings, self.lock = hub, settings, threading.Lock()
        self.job = None  # {"id", "name", "action", "state": "working" | "done" | "failed", "message"}
        self.known, self.kept = {}, {}  # what searches found; answers worth keeping for a while
        for app_id, a in (settings.get("installed") or {}).items():
            hub.apps["flat-" + app_id] = tile(app_id, a["name"], a["sub"])

    # ---------- desktop apps ----------
    def look(self, text):
        installed = self.settings.get("installed") or {}
        if self.hub.demo and not text:
            out = [{"id": i, "name": n, "sub": s, "official": o} for i, n, s, o in (("org.videolan.VLC", "VLC", "Plays any video or music file", True),
                   ("com.discordapp.Discord", "Discord", "Voice and text chat", False), ("org.prismlauncher.PrismLauncher", "Prism Launcher", "Minecraft launcher", True),
                   ("com.moonlight_stream.Moonlight", "Moonlight", "Play games from another PC", True))]
        else:
            out = self.search(text) if text else self.picks()
        if isinstance(out, dict):
            return out
        for a in out:
            self.known[a["id"]] = a
        return [{**a, "installed": a["id"] in installed} for a in out]

    @staticmethod
    def clean(h):
        app_id = h.get("app_id") or h.get("id") or ""
        if not APP_ID.fullmatch(app_id) or "x86_64" not in (h.get("arches") or ["x86_64"]):
            return None
        return {"id": app_id, "name": str(h.get("name") or app_id)[:50], "sub": str(h.get("summary") or "")[:90], "official": bool(h.get("verification_verified"))}

    def search(self, text):
        try:
            hits = fetch(f"{FLATHUB}/search", {"query": text[:60]}).get("hits", [])
        except (OSError, ValueError, AttributeError):
            return {"error": "Can't reach the app store. Check the internet connection."}
        return [a for a in map(self.clean, hits) if a][:12]

    def picks(self):
        at, was = self.kept.get("picks", (-1e9, None))
        if not was or time.monotonic() - at > 6 * 3600:
            try:
                found = {}
                for app_id in PICKS:
                    hit = next((h for h in fetch(f"{FLATHUB}/search", {"query": app_id}).get("hits", []) if h.get("app_id") == app_id), None)
                    if hit and self.clean(hit):
                        found[app_id] = self.clean(hit)
                was = list(found.values())
                self.kept["picks"] = time.monotonic(), was
            except (OSError, ValueError, AttributeError):
                return was or {"error": "Can't reach the app store. Check the internet connection."}
        return was

    # ---------- server apps ----------
    def server_apps(self):
        if self.hub.demo:
            up = self.settings.get("demo_server") or ["homeassistant"]
            return [{"id": i, "name": n, "sub": s, "port": p, "installed": i in up} for i, n, s, p in (
                ("homeassistant", "Home Assistant", "Controls smart home things", 8123), ("navidrome", "Navidrome", "Streams your own music", 4533),
                ("audiobookshelf", "Audiobookshelf", "Audiobooks and podcasts", 13378), ("uptimekuma", "Uptime Kuma", "Tells you when a website is down", 3001))]
        try:
            r = subprocess.run(["sudo", "-n", TOOL, "json"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
            return json.loads(r.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return {"error": "Server apps aren't set up. Run the installer again."}

    # ---------- doing it ----------
    def status(self):
        return self.job or {"state": "idle"}

    def act(self, action, kind, app_id):
        if action not in ("install", "remove") or kind not in ("app", "server"):
            return {"error": "Unknown action."}
        if kind == "app":
            a = self.known.get(app_id) or (self.settings.get("installed") or {}).get(app_id)
        else:
            listed = self.server_apps()
            a = next((x for x in listed if x["id"] == app_id), None) if isinstance(listed, list) else None
        if not a:
            return {"error": "That app isn't available."}
        with self.lock:
            if self.job and self.job["state"] == "working":
                return {"error": f"Wait until {self.job['name']} is finished."}
            self.job = {"id": app_id, "name": a["name"], "action": action, "state": "working", "message": ""}
        threading.Thread(target=self.work, args=(self.job, kind, a), daemon=True).start()
        return {"ok": True}

    def work(self, job, kind, a):
        try:
            if self.hub.demo:
                time.sleep(2.5)
                good = True
            elif kind == "server":
                good = self.run("sudo", "-n", TOOL, "add" if job["action"] == "install" else "remove", job["id"])
            elif job["action"] == "install":
                good = self.run("flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo") and \
                    self.run("flatpak", "install", "--user", "--noninteractive", "--or-update", "flathub", job["id"])
            else:
                self.hub.close("flat-" + job["id"])
                good = self.run("flatpak", "uninstall", "--user", "--noninteractive", job["id"])
            if good:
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
            installed[job["id"]] = {"name": a["name"], "sub": a["sub"]}
            apps["flat-" + job["id"]] = tile(job["id"], a["name"], a["sub"])
        else:
            installed.pop(job["id"], None)
            apps.pop("flat-" + job["id"], None)
        self.settings.set("installed", installed or None)
        with self.hub.lock:
            self.hub.apps = apps
