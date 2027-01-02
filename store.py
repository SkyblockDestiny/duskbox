"""Installing apps from the TV: desktop apps from Flathub for this user only, and server apps through apps.sh's fixed list."""
import hashlib, html, json, os, re, socket, subprocess, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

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
# TV and streaming sites from many places. They wait in the library, so that nobody's More apps fills up with another country's channels
SITES = {"web-" + i: {"id": "web-" + i, "name": n, "sub": s, "url": u} for i, n, s, u in (
    ("arte", "ARTE", "Films and culture, free. Europe", "https://www.arte.tv/"),
    ("archive", "Internet Archive", "Old films, free. Anywhere", "https://archive.org/details/movies"),
    ("nasa", "NASA+", "Launches and space, free. Anywhere", "https://plus.nasa.gov/"),
    ("ted", "TED", "Short talks, free. Anywhere", "https://www.ted.com/talks"),
    ("dailymotion", "Dailymotion", "News and music videos, free. Anywhere", "https://www.dailymotion.com/"),
    ("viki", "Viki", "Shows and films from Asia", "https://www.viki.com/"),
    ("mubi", "MUBI", "Hand-picked films", "https://mubi.com/"),
    ("nebula", "Nebula", "Videos by independent makers", "https://nebula.tv/"),
    ("dazn", "DAZN", "Live sport", "https://www.dazn.com/"),
    ("kanopy", "Kanopy", "Films with a library card", "https://www.kanopy.com/"),
    ("deezer", "Deezer", "Music and podcasts", "https://www.deezer.com/"),
    ("pbs", "PBS", "Public TV. United States", "https://www.pbs.org/"),
    ("cbcgem", "CBC Gem", "Public TV. Canada", "https://gem.cbc.ca/"),
    ("iplayer", "BBC iPlayer", "Public TV. United Kingdom", "https://www.bbc.co.uk/iplayer"),
    ("channel4", "Channel 4", "Free TV. United Kingdom", "https://www.channel4.com/"),
    ("rte", "RTÉ Player", "Public TV. Ireland", "https://www.rte.ie/player/"),
    ("ard", "ARD Mediathek", "Public TV. Germany", "https://www.ardmediathek.de/"),
    ("zdf", "ZDF", "Public TV. Germany", "https://www.zdf.de/"),
    ("joyn", "Joyn", "Live TV and shows. Germany", "https://www.joyn.de/"),
    ("orf", "ORF ON", "Public TV. Austria", "https://on.orf.at/"),
    ("srf", "Play SRF", "Public TV. Switzerland", "https://www.srf.ch/play/tv"),
    ("rtve", "RTVE Play", "Public TV. Spain", "https://www.rtve.es/play/"),
    ("atresplayer", "atresplayer", "Antena 3, laSexta and more. Spain", "https://www.atresplayer.com/"),
    ("francetv", "france.tv", "Public TV. France", "https://www.france.tv/"),
    ("tf1", "TF1+", "Free TV. France", "https://www.tf1.fr/"),
    ("raiplay", "RaiPlay", "Public TV. Italy", "https://www.raiplay.it/"),
    ("npo", "NPO Start", "Public TV. Netherlands", "https://npo.nl/start"),
    ("vrtmax", "VRT MAX", "Public TV. Belgium", "https://www.vrt.be/vrtmax/"),
    ("svt", "SVT Play", "Public TV. Sweden", "https://www.svtplay.se/"),
    ("nrk", "NRK TV", "Public TV. Norway", "https://tv.nrk.no/"),
    ("dr", "DRTV", "Public TV. Denmark", "https://www.dr.dk/drtv/"),
    ("yle", "Yle Areena", "Public TV. Finland", "https://areena.yle.fi/"),
    ("iview", "ABC iview", "Public TV. Australia", "https://iview.abc.net.au/"),
    ("sbs", "SBS On Demand", "Public TV. Australia", "https://www.sbs.com.au/ondemand/"),
    ("globoplay", "Globoplay", "Globo shows and live TV. Brazil", "https://globoplay.globo.com/"),
    ("hotstar", "JioHotstar", "Shows, films and cricket. India", "https://www.hotstar.com/"))}
# What flatpak and Docker say when something is in the way
FULL = re.compile(r"no space left|(not enough|insufficient) (free |disk )*space|min-free-space", re.I)
OFFLINE = re.compile(r"resolve host|name resolution|no such host|network is unreachable|no route to host|(couldn't|could not|failed to) connect|connection (refused|timed out)|timeout was reached|i/o timeout|TLS handshake timeout", re.I)


def fetch(*args, **kw):
    import extras  # here, because extras itself imports this module
    return extras.fetch(*args, **kw)


def running(port):
    """Docker takes connections for an app that is still starting, so this waits for a real answer"""
    try:
        with socket.create_connection(("127.0.0.1", port), 1) as s:
            s.settimeout(2)
            s.sendall(b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n")
            return s.recv(4) == b"HTTP"
    except OSError:
        return False


def address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # picks a route; this sends nothing
            return s.getsockname()[0]
    except OSError:
        return ""


def tile_id(app_id):
    return app_id if app_id in SITES else "flat-" + app_id


# Server apps that also get a tile, because the TV itself is a good place for them
SERVED = Path("/srv/duskbox")
TILES = {"navidrome": {"id": "navidrome", "name": "Navidrome", "sub": "Your own music", "more": True, "icon": "note", "bg": "linear-gradient(135deg,#1d4fa8,#7a3fb5)",
                       "url": "http://127.0.0.1:4533/", "pad": "web", "background": True},
         "newfoundland": {"id": "newfoundland", "name": "Newfoundland", "sub": "Songs you don’t have yet", "more": True, "icon": "newsong", "bg": "linear-gradient(135deg,#a8501f,#d98a4e)",
                      "url": "http://127.0.0.1:8097/", "pad": "web"}}


def tile(app_id, name, sub):
    n = hashlib.sha256(app_id.encode()).digest()[0]
    if app_id in SITES:
        return {**SITES[app_id], "more": True, "icon": "", "bg": f"linear-gradient(135deg,{COLORS[n % len(COLORS)]})", "pad": "web"}
    return {"id": "flat-" + app_id, "name": name, "sub": sub, "more": True, "icon": "", "img": f"/api/store-icon/{app_id}", "bg": f"linear-gradient(135deg,{COLORS[n % len(COLORS)]})",
            "cmd": ["flatpak", "run", app_id], "match": re.escape(app_id), "pad": "mouse", "games": True, "fullscreen": True}


class Store:
    def __init__(self, hub, settings):
        self.hub, self.settings, self.lock = hub, settings, threading.Lock()
        self.job = None  # {"id", "name", "action", "state": "working" | "done" | "failed", "message"}
        self.known, self.kept = {i: {**a, "official": True, "icon": ""} for i, a in SITES.items()}, {}  # what was listed; answers worth keeping for a while
        self.shots, self.pictures, self.said = {}, {}, ""
        for app_id, a in TILES.items():
            if app_id in (settings.get("demo_server") or ()) if hub.demo else (SERVED / app_id / "duskbox.json").exists():
                hub.apps[app_id] = a
        for app_id, a in (settings.get("installed") or {}).items():
            if app_id in SITES or not app_id.startswith("web-"):  # a site that has left the list has no address any more
                hub.apps[tile_id(app_id)] = tile(app_id, a["name"], a["sub"])

    def sites(self, text=""):
        installed, words = self.settings.get("installed") or {}, text.casefold().split()
        return [{"id": i, "name": a["name"], "sub": a["sub"], "official": True, "pic": False, "installed": i in installed, "tile": i}
                for i, a in SITES.items() if all(any(x.startswith(w) for x in re.findall(r"[\w+]+", f"{a['name']} {a['sub']}".casefold())) for w in words)]

    # ---------- desktop apps ----------
    def look(self, text="", group="popular"):
        """Apps for a search or a category, or the installed ones"""
        installed = self.settings.get("installed") or {}
        if not text and group == "installed":
            return [{"id": i, "name": a["name"], "sub": a["sub"], "official": True, "pic": i not in SITES and (not self.hub.demo or bool((self.known.get(i) or {}).get("icon"))), "installed": True, "tile": tile_id(i)}
                    for i, a in installed.items()]
        if not text and group == "tv":
            return self.sites()
        sites = self.sites(text)[:6] if len(text) > 1 else []
        out = self.search(text) if text else self.group(group)
        if isinstance(out, dict) and self.hub.demo and not text:  # the demo also works without internet
            out = [{"id": i, "name": n, "sub": s, "official": True, "icon": ""} for i, n, s in (("org.videolan.VLC", "VLC", "Plays any video or music file"),
                   ("com.discordapp.Discord", "Discord", "Voice and text chat"), ("org.prismlauncher.PrismLauncher", "Prism Launcher", "Minecraft launcher"))]
        if isinstance(out, dict):
            return sites or out
        for a in out:
            self.known[a["id"]] = a
        return sites + [{**{k: a[k] for k in ("id", "name", "sub", "official")}, "pic": bool(a["icon"]), "installed": a["id"] in installed} for a in out]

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
        if app_id in SITES:
            return {"by": "", "text": "", "size": 0, "shot": False}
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
            users = {"immich": "duskbox@home.local", "mealie": "admin", **dict.fromkeys(("paperless", "kavita", "stirlingpdf", "freshrss", "linkding", "radarr", "sonarr", "prowlarr", "navidrome", "ombi", "lidarr", "qbittorrent", "newfoundland"), "duskbox")}
            tips = {"immich": "Get the Immich app on your phone and give it this address. Photos are kept in Media > Phone photos: look, but don’t move or delete them there. "
                              "Uses about 1 GB of memory. Finding people and things in photos is off, to leave room for games.",
                    "paperless": "Files you put in Shared > Paperless inbox are taken in and leave that folder. Uses about 1 GB of memory.",
                    "mealie": "Give it a web address, and it saves the recipe on that page.",
                    "kavita": "Put books in Media > Books and comics in Media > Comics, with a folder for each book or series.",
                    "stirlingpdf": "Uses 1 to 3 GB of memory, so remove it if games need the room.",
                    "navidrome": "Put your songs in Media > Music, with a folder for each album. It gets a tile under More apps, where you sign in once, and makes playlists from what you play. On your phone, get a free app such as Amperfy for iPhone or Ultrasonic for Android, and give it this address, name and password.",
                    "radarr": "Approved films arrive in Media > Movies. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads.",
                    "sonarr": "Approved shows arrive in Media > Shows. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads.",
                    "ombi": "Anyone at home can ask for an artist or album, and you approve it. In Ombi, make accounts for them or let them sign in with Jellyfin. Duskbox connects it to Lidarr by itself.",
                    "lidarr": "Approved music arrives in Media > Music, where Navidrome plays it. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads.",
                    "qbittorrent": "Radarr, Sonarr and Lidarr use it by themselves, so you rarely need to open it. It also uploads what it downloads to others, who can see your internet address. So only download what you’re allowed to share.",
                    "newfoundland": "Every day it makes a list of new songs that fit what you play, with a short preview of each. With Ombi, one press asks for the album. It brings Navidrome along if you don’t have it, and everyone signs in with their Navidrome name and password. It looks up artists at Deezer, without saying who you are.",
                    "prowlarr": "It starts with one free source, the Internet Archive, with old films and live concerts. Add others yourself, and only ones you’re allowed to download from. Radarr, Sonarr and Lidarr get them by themselves."}
            return [{"id": i, "name": n, "sub": s, "port": p, "installed": i in up, **({"address": "192.168.1.20", "running": True} if i in up else {}), **({"password": "demo1234", "address": "192.168.1.20"} if i == "adguard" else {}),
                     **({"user": users[i], "tip": tips.get(i, ""), **({"password": "demo1234"} if i in up else {})} if i in users else {}), **({"local": True} if i == "syncthing" else {})} for i, n, s, p in (
                ("adguard", "AdGuard Home", "Blocks ads on every device on your Wi-Fi", 3053), ("immich", "Immich", "Backs up the photos on your phones", 2283),
                ("homeassistant", "Home Assistant", "Controls smart home things", 8123), ("paperless", "Paperless-ngx", "Scans and letters you can search", 8010),
                ("mealie", "Mealie", "Recipes, meal plans and shopping lists", 9925), ("kavita", "Kavita", "Reads books and comics on any device", 5050),
                ("navidrome", "Navidrome", "Your own music, on the TV and your phone", 4533), ("newfoundland", "Newfoundland", "Suggests songs you don’t have yet", 8097), ("audiobookshelf", "Audiobookshelf", "Audiobooks and podcasts", 13378),
                ("stirlingpdf", "Stirling PDF", "Merges, splits, signs and converts PDFs", 8085), ("freshrss", "FreshRSS", "News from the sites you choose", 8086),
                ("linkding", "linkding", "Keeps your bookmarks in one place", 9091), ("syncthing", "Syncthing", "Keeps folders the same on your devices", 8384),
                ("uptimekuma", "Uptime Kuma", "Tells you when a website is down", 3001),
                ("plex", "Plex", "Plays your films and shows on any device", 32400),
                ("seerr", "Seerr", "Film and show requests you approve", 5055), ("radarr", "Radarr", "Finds and sorts the films you approve", 7878),
                ("sonarr", "Sonarr", "Finds and sorts the shows you approve", 8989), ("ombi", "Ombi", "Music requests you approve", 3579), ("lidarr", "Lidarr", "Finds and sorts the music you approve", 8686),
                ("prowlarr", "Prowlarr", "Download sources for films and music", 9696), ("qbittorrent", "qBittorrent", "Downloads what you approve", 8088), ("cockpit", "Cockpit", "Manages this PC from a browser", 9090))]
        try:
            r = subprocess.run(["sudo", "-n", TOOL, "json"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
            apps = json.loads(r.stdout)
            here, at = [a for a in apps if a["installed"]], address()
            with ThreadPoolExecutor(8) as pool:
                for a, up in zip(here, pool.map(running, [a["port"] for a in here])):
                    a["running"], a["address"] = up, a.get("address") or at
            return apps
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            return {"error": "Server apps aren't set up. Run the installer again."}

    # ---------- doing it ----------
    def status(self):
        return self.job or {"state": "idle"}

    def act(self, action, kind, app_id):
        if action == "update":
            return self.start({"id": "update", "name": "the update", "action": "update"}, "app", None)
        if action == "show":  # its own page, in the TV's browser
            listed = self.server_apps()
            a = next((x for x in listed if x["id"] == app_id and x["installed"]), None) if isinstance(listed, list) else None
            if not a:
                return {"error": "That app isn't available."}
            return self.hub.open("browser", f"{'https' if app_id == 'cockpit' else 'http'}://127.0.0.1:{int(a['port'])}/")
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
        self.said = ""
        try:
            if self.hub.demo:
                time.sleep(2.5)
                good = True
            elif job["id"] in SITES:  # only a tile, so there is nothing to download
                if job["action"] == "remove":
                    self.hub.close(job["id"])
                good = True
            elif job["action"] == "update":
                good = self.run("flatpak", "update", "--user", "--noninteractive")
                # One by one, because updating them all at once would also start the removed ones again
                for x in listed if isinstance(listed := self.server_apps(), list) else []:
                    if x["installed"]:
                        good = self.run("sudo", "-n", TOOL, "update", x["id"]) and good
            elif kind == "server":
                good = self.run("sudo", "-n", TOOL, "add" if job["action"] == "install" else "remove", job["id"])
            elif job["action"] == "install":
                good = self.run("flatpak", "remote-add", "--user", "--if-not-exists", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo") and \
                    self.run("flatpak", "install", "--user", "--noninteractive", "--or-update", "flathub", job["id"])
            else:
                self.hub.close("flat-" + job["id"])
                good = self.run("flatpak", "uninstall", "--user", "--noninteractive", job["id"]) or \
                    bool(re.search(r"not installed", self.said))  # someone removed it elsewhere, so only its tile is left
            if good and a:
                self.remember(job, kind, a)
            job["message"] = "" if good else self.why(job["action"])
            job["state"] = "done" if good else "failed"
        except Exception as err:
            log(f"store: {err!r}")
            job["message"], job["state"] = "Something went wrong.", "failed"

    def why(self, action):
        if action == "remove":
            return "It couldn't be removed. Restart the PC, then try again."
        if FULL.search(self.said):
            return "There isn't enough free space on this PC. Remove something you don't need, then try again."
        if OFFLINE.search(self.said):
            return "The download didn't work. Check the internet connection, then try again."
        return "It didn't work. Check the internet connection and the free space, then try again."

    def run(self, *cmd):
        try:  # in English, so that why() understands it
            r = subprocess.run(cmd, env={**os.environ, "LC_ALL": "C.UTF-8"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=3600)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"store: {err}")
            return False
        if r.returncode:
            self.said = f"{r.stderr}\n{r.stdout}"[-4000:]
            log(f"store: {' '.join(cmd)}: {(r.stderr or r.stdout).strip()[-800:]}")
        return r.returncode == 0

    def unhide(self, tile):
        """Someone who adds an app again wants to see it, also if its tile was hidden before. This is for every profile"""
        with self.settings.lock:
            top = self.settings.data
            for own in (top, *((top.get("profiles") or {}).get("own") or {}).values()):
                layout = own.get("layout") or {}
                if tile in (layout.get("hidden") or []):
                    own["layout"] = {**layout, "hidden": [i for i in layout["hidden"] if i != tile]}

    @staticmethod
    def together(app_id):
        """What apps.sh installs along with an app"""
        return ("navidrome", "newfoundland") if app_id == "newfoundland" else (app_id,)

    def remember(self, job, kind, a):
        add = job["action"] == "install"
        if kind == "server":
            if self.hub.demo:
                up = set(self.settings.get("demo_server") or ["homeassistant"])
                self.settings.set("demo_server", sorted(up | set(self.together(job["id"])) if add else up - {job["id"]}) or ["none"])
            own = [i for i in (self.together(job["id"]) if add else (job["id"],)) if i in TILES]
            if own:
                for i in own if add else ():
                    self.unhide(i)
                apps = {i: a for i, a in self.hub.apps.items() if i not in own}
                with self.hub.lock:
                    self.hub.apps = {**apps, **{i: TILES[i] for i in own}} if add else apps
            return
        installed = dict(self.settings.get("installed") or {})
        apps = dict(self.hub.apps)  # a new dict, because others may be going through the old one
        if add:
            icon = None if self.hub.demo or job["id"] in SITES else self.picture("icon", job["id"])
            if icon and icon[1] == "image/png":
                ICONS.mkdir(parents=True, exist_ok=True)
                (ICONS / f"{job['id']}.png").write_bytes(icon[0])
            installed[job["id"]] = {"name": a["name"], "sub": a["sub"]}
            self.unhide(tile_id(job["id"]))  # saved together with the line that sets "installed"
            apps[tile_id(job["id"])] = tile(job["id"], a["name"], a["sub"])
            if self.hub.demo and not a.get("icon"):
                apps[tile_id(job["id"])].pop("img", None)
        else:
            installed.pop(job["id"], None)
            apps.pop(tile_id(job["id"]), None)
            if not self.hub.demo:
                (ICONS / f"{job['id']}.png").unlink(missing_ok=True)
        self.settings.set("installed", installed or None)
        with self.hub.lock:
            self.hub.apps = apps
