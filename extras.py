"""Everything beyond opening apps: Jellyfin, sound, weather, photos, the sleep timer and home screen layout."""
import json, os, re, shutil, socket, subprocess, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from alerts import Alerts
from games import AllGames
from machines import Machines
from profiles import Own, Profiles
from recover import Recover
from storage import Storage
from store import Store
from bluetooth import Bluetooth
from steam import Games, LAYER, OVERLAY
from system import backup, care, Health, log, programs, Updates, quiet


def fetch(url, body=None, headers=None, timeout=8, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data, {"Content-Type": "application/json", "User-Agent": "Duskbox", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        got = r.read(20_000_000)
        return (got, r.headers.get_content_type()) if raw else json.loads(got or "null")


class Settings:
    """A small private JSON file. With no path (demo mode) nothing is written."""

    def __init__(self, path=None):
        self.path, self.lock, self.data = path, threading.RLock(), {}
        for file in (path, path.with_suffix(".bak")) if path else ():
            try:
                self.data = dict(json.loads(file.read_text()))
                break
            except OSError:
                continue  # there are none yet, or a repair of the drive took the first away
            except (ValueError, TypeError) as err:
                log(f"{file} is damaged: {err}")

    def get(self, key, default=None):
        with self.lock:
            return self.data.get(key, default)

    def set(self, key, value):
        with self.lock:
            if value is None:
                self.data.pop(key, None)
            else:
                self.data[key] = value
            self.save()

    def save(self):
        with self.lock:
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                for file in (self.path, self.path.with_suffix(".bak")):  # the second is for when a power cut damages the first
                    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                        json.dump(self.data, f, indent=1)
                        f.flush()
                        os.fsync(f.fileno())
                    tmp.replace(file)


class Jellyfin:
    """Signs in with Quick Connect, so Duskbox never sees a password."""
    CLIENT = re.compile(r"jellyfin (desktop|media player)", re.I)
    KINDS = "Movie,Series,Episode"

    def __init__(self, settings, url=None):
        self.settings = settings
        self.url = (url or os.environ.get("DUSKBOX_JELLYFIN") or "http://127.0.0.1:8096").rstrip("/")
        self.secret, self.images, self.cache, self.shelf_at, self.shelf_was = None, {}, {}, 0, []
        self.lock = threading.Lock()  # for images and cache

    @property
    def login(self):
        return self.settings.get("jellyfin")

    def call(self, path, body=None, post=False, raw=False, **query):
        auth = f'MediaBrowser Client="Duskbox", Device="{re.sub(r"[^ -~]|\"", "", socket.gethostname())}", DeviceId="duskbox", Version="1.0"'
        login = self.login
        if login:
            auth += f', Token="{login["token"]}"'
        url = f"{self.url}/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        try:
            return fetch(url, {} if post and body is None else body, {"Authorization": auth}, raw=raw)
        except urllib.error.HTTPError as err:
            if err.code == 401 and login and self.login == login:  # signed out from Jellyfin's side
                self.settings.set("jellyfin", None)
            raise

    def connect(self):
        try:
            r = self.call("QuickConnect/Initiate", post=True)
        except urllib.error.HTTPError:
            return {"error": "Quick Connect is turned off in Jellyfin. Turn it on under Dashboard > General."}
        except OSError:
            return {"error": "Jellyfin isn't answering. Finish its setup first."}
        self.secret = r["Secret"]
        return {"code": r["Code"]}

    def finish(self):
        if self.login:
            return {"name": self.login["name"]}
        if not self.secret:
            return {"waiting": False}
        try:
            if not self.call("QuickConnect/Connect", secret=self.secret)["Authenticated"]:
                return {"waiting": True}
            r = self.call("Users/AuthenticateWithQuickConnect", {"Secret": self.secret})
        except OSError:
            self.secret = None
            return {"error": "That code ran out. Try again."}
        self.secret = None
        self.settings.set("jellyfin", {"token": r["AccessToken"], "user": r["User"]["Id"], "name": r["User"]["Name"]})
        self.shelf_at = 0
        return {"name": r["User"]["Name"]}

    def item(self, i):
        tags, episode = i.get("ImageTags") or {}, i["Type"] == "Episode"
        if episode and "Primary" in tags:
            img = (i["Id"], "Primary")
        elif "Thumb" in tags:
            img = (i["Id"], "Thumb")
        elif i.get("BackdropImageTags"):
            img = (i["Id"], "Backdrop")
        elif i.get("ParentBackdropImageTags"):
            img = (i["ParentBackdropItemId"], "Backdrop")
        else:
            img = (i["Id"], "Primary") if "Primary" in tags else None
        back = (i["Id"], "Backdrop") if i.get("BackdropImageTags") else \
            (i["ParentBackdropItemId"], "Backdrop") if i.get("ParentBackdropImageTags") else None
        with self.lock:
            self.images.pop(i["Id"], None)
            self.images[i["Id"]] = {"card": img, "back": back or img}
            while len(self.images) > 500:
                self.images.pop(next(iter(self.images)))
        seen, left = i.get("UserData") or {}, 0
        if seen.get("PlaybackPositionTicks") and i.get("RunTimeTicks"):
            left = round((i["RunTimeTicks"] - seen["PlaybackPositionTicks"]) / 6e8)
        if episode:
            number = f"S{i['ParentIndexNumber']} E{i['IndexNumber']}" if "ParentIndexNumber" in i and "IndexNumber" in i else ""
            title, sub = i.get("SeriesName") or i["Name"], " · ".join(x for x in (number, i["Name"]) if x)
        else:
            title, sub = i["Name"], str(i.get("ProductionYear") or "")
        if left > 0:
            sub = f"{sub} · {left} min left" if sub else f"{left} min left"
        return {"id": i["Id"], "title": title, "sub": sub, "progress": round(seen.get("PlayedPercentage") or 0) if left > 0 else 0,
                "image": bool(img), "at": seen.get("PlaybackPositionTicks") or 0, "kind": i["Type"]}

    def shelf(self):
        if not self.login:
            return []
        if time.monotonic() - self.shelf_at > 45 or not self.shelf_at:
            user = self.login["user"]
            try:
                found = self.call("UserItems/Resume", userId=user, limit=5, mediaTypes="Video")["Items"]
                found += self.call("Shows/NextUp", userId=user, limit=5)["Items"]
                found += self.call("Items/Latest", userId=user, limit=5, includeItemTypes="Movie,Episode")
                unique = {i["Id"]: i for i in reversed(found) if i["Type"] in ("Movie", "Episode")}
                order = [i["Id"] for i in found if i["Id"] in unique]
                self.shelf_was = [self.item(unique[i]) for i in dict.fromkeys(order)][:5]
            except (OSError, KeyError, ValueError):
                pass  # keep showing the last good list
            self.shelf_at = time.monotonic()
        return self.shelf_was

    def search(self, text):
        if not self.login or len(text) < 2:
            return []
        try:
            found = self.call("Items", userId=self.login["user"], searchTerm=text[:80], recursive="true",
                              includeItemTypes=self.KINDS, limit=8)["Items"]
            return [self.item(i) for i in found]
        except (OSError, KeyError, ValueError):
            return []

    def image(self, item_id, which):
        """Only pictures of items we have listed; the browser never gets the Jellyfin token"""
        img = (self.images.get(item_id) or {}).get(which)
        if not img:
            return None
        key = (*img, which)
        with self.lock:
            data = self.cache.get(key)
        if not data:
            try:
                data = self.call(f"Items/{img[0]}/Images/{img[1]}", raw=True, maxWidth=1920 if which == "back" else 640, quality=88)
            except OSError:
                return None
            if not data[1].startswith("image/") or data[1] == "image/svg+xml":
                return None
            with self.lock:
                while len(self.cache) > 40:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = data
        return data

    def find_player(self):
        """The Jellyfin app on this PC. Never guess: another match could be someone else's screen."""
        found = [s for s in self.call("Sessions", controllableByUserId=self.login["user"])
                 if s.get("SupportsRemoteControl") and self.CLIENT.search(s.get("Client") or "")]
        here = [s for s in found if s.get("DeviceName", "").lower() == socket.gethostname().lower()]
        return here[0]["Id"] if len(here) == 1 else found[0]["Id"] if len(found) == 1 else None

    def play(self, item_id, at=0, wait=45):
        """Tell the Jellyfin app to play, once it has started"""
        if item_id not in self.images or not self.login:
            return False
        until = time.monotonic() + wait
        while time.monotonic() < until:
            try:
                player = self.find_player()
                if player:
                    self.call(f"Sessions/{player}/Playing", post=True, playCommand="PlayNow", itemIds=item_id, startPositionTicks=int(at))
                    self.shelf_at = 0
                    return True
            except (OSError, ValueError):
                pass
            time.sleep(1)
        return False


class Sound:
    def __init__(self):
        self.was, self.at = None, None

    def playing(self, keep=None):
        """keep: how old, in seconds, the answer may be"""
        keep = keep if keep is not None else 4 if self.was else 10
        if self.at is None or time.monotonic() - self.at > keep:
            self.at = time.monotonic()
            self.was = self.find()
        return self.was

    def find(self):
        best = None
        for line in quiet("playerctl", "-a", "metadata", "--format", "{{playerInstance}}\t{{status}}\t{{title}}\t{{artist}}").splitlines():
            player, status, title, artist = (line.split("\t") + [""] * 4)[:4]
            if title and status in ("Playing", "Paused") and (not best or status == "Playing" and not best["on"]):
                best = {"player": player, "on": status == "Playing", "title": title[:120], "artist": artist[:120]}
        return best

    def media(self, action):
        now = self.playing(0)
        if now and action in ("play-pause", "next", "previous"):
            quiet("playerctl", "-p", now["player"], action)
            self.at = None

    def volume(self, change=None):
        sink = "@DEFAULT_AUDIO_SINK@"
        if change == "mute":
            quiet("wpctl", "set-mute", sink, "toggle")
        elif change in ("up", "down"):
            quiet("wpctl", "set-mute", sink, "0")
            quiet("wpctl", "set-volume", "-l", "1.0", sink, "5%+" if change == "up" else "5%-")
        m = re.match(r"Volume: ([\d.]+)(.*MUTED)?", quiet("wpctl", "get-volume", sink))
        return {"level": round(float(m[1]) * 100), "muted": bool(m[2])} if m else None

    def outputs(self):
        try:
            sinks = json.loads(quiet("pactl", "-f", "json", "list", "sinks") or "[]")
        except ValueError:
            return []
        now = quiet("pactl", "get-default-sink")
        return [{"id": s["name"], "name": s["description"], "on": s["name"] == now} for s in sinks]

    def next_output(self):
        all_ = self.outputs()
        if len(all_) > 1:
            at = next((i for i, s in enumerate(all_) if s["on"]), -1)
            quiet("pactl", "set-default-sink", all_[(at + 1) % len(all_)]["id"])


class Weather:
    """Open-Meteo, only after a town has been picked. Nothing but its coordinates is sent."""

    def __init__(self, settings):
        self.settings, self.lock, self.fetching = settings, threading.Lock(), threading.Lock()
        self.forget()

    def forget(self):
        self.was, self.days, self.at, self.good = None, [], 0, 0

    def towns(self, text):
        if len(text) < 2:
            return []
        try:
            q = urllib.parse.urlencode({"name": text[:60], "count": 6})
            found = fetch(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results", [])
        except (OSError, ValueError):
            return {"error": "Can't look up towns right now. Check the internet connection, then type again."}
        return [{"name": t["name"], "area": ", ".join(x for x in (t.get("admin1"), t.get("country")) if x),
                 "lat": t["latitude"], "lon": t["longitude"], "f": t.get("country_code") == "US"} for t in found]

    def pick(self, town):
        self.settings.set("weather", town and {"name": str(town["name"])[:80], "lat": float(town["lat"]), "lon": float(town["lon"]), "f": bool(town["f"])})
        self.forget()

    def degrees(self, f):
        """Fahrenheit or Celsius. A new town starts with what is usual there"""
        town = self.settings.get("weather")
        if town:
            self.pick({**town, "f": f})

    def forecast(self):
        now, town = self.now(), self.settings.get("weather")
        return {"town": town["name"], "f": town["f"], "now": now, "days": self.days if now else []} if town else {}

    def now(self):
        with self.lock:  # the home screen and the settings can ask at once, and both want the answer
            return self.look()

    def last(self):
        """For the home screen, which never waits: the last weather. A newer one is fetched meanwhile, for the next time it asks"""
        now = time.monotonic()
        if self.settings.get("weather") and (now - self.at > 1200 or not self.at) and self.fetching.acquire(blocking=False):
            threading.Thread(target=self.renew, daemon=True).start()
        return self.was if now - self.good <= 10800 else None

    def renew(self):
        try:
            self.now()
        finally:
            self.fetching.release()

    def look(self):
        town = self.settings.get("weather")
        if not town:
            return None
        start = time.monotonic()
        if start - self.at > 1200 or not self.at:
            self.at = start
            q = urllib.parse.urlencode({"latitude": town["lat"], "longitude": town["lon"], "current": "temperature_2m,weather_code,is_day",
                                        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max", "timezone": "auto", "forecast_days": 5,
                                        "temperature_unit": "fahrenheit" if town["f"] else "celsius"})
            try:
                got = fetch(f"https://api.open-meteo.com/v1/forecast?{q}")
                if self.settings.get("weather") != town:
                    return self.was  # another town was picked meanwhile, which is asked about next
                c, d = got["current"], got["daily"]
                days = [{"date": day, "sky": self.sky(code, 1), "high": round(high), "low": round(low), "rain": rain or 0} for day, code, high, low, rain in
                        zip(d["time"], *(d[k] for k in ("weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_probability_max"))) if None not in (code, high, low)]
                self.was = {"town": town["name"], "temp": round(c["temperature_2m"]), "sky": self.sky(c["weather_code"], c["is_day"])}
                self.days, self.good = days, start
            except (OSError, ValueError, KeyError, TypeError):
                self.at = self.at and self.at - 1080  # try again in two minutes, for example when the network came up late
        if self.was and start - self.good > 10800:
            self.was = None  # without internet for three hours, no temperature is better than an old one
        return self.was

    @staticmethod
    def sky(code, day):
        for top, name in ((1, "sun" if day else "moon"), (3, "cloud"), (48, "fog"), (67, "rain"), (77, "snow"), (82, "rain"), (86, "snow")):
            if code <= top:
                return name
        return "storm"


class Extras:
    def __init__(self, hub, config, pause):
        self.hub, self.pause = hub, pause
        self.settings = Settings(None if hub.demo else config / "settings.json")
        self.profiles, self.kept, self.sound = Profiles(hub, self.settings), {}, Sound()
        self.photos = Path.home() / "Pictures" / "Duskbox"
        self.timer, self.timer_ends = None, 0
        self.machines = Machines()
        self.store = Store(hub, self.settings)
        self.recover = Recover(hub.demo)
        self.storage = Storage(hub.demo)
        self.steam, self.bt = Games(), Bluetooth()
        self.library = AllGames(hub, self.profiles, self.steam)
        self.updates = Updates(Path(__file__).resolve().parent, busy=lambda: bool(hub.running), auto=lambda: self.settings.get("autoupdate") is True)
        has_server = lambda: bool(self.jellyfin.login) or (Path.home() / "server/jellyfin/compose.yaml").exists()
        self.health = Health(self.jellyfin.url, has_server, self.updates)
        self.alerts = Alerts(self.settings, self.health, hub.demo)
        hub.extra = lambda app_id: OVERLAY.get(self.settings.get("overlay"), {}) if app_id in ("steam", "epic") else {}
        self.address = lambda: ""  # server.py knows it
        self.demo_state = {"on": True, "level": 45, "muted": False, "out": 0, "weather": True, "f": True}

    # ---------- what belongs to one profile ----------
    def of(self, who):
        """Settings, Jellyfin and weather of a profile. Kept apart, so a slow answer can't end up with the next person"""
        if who not in self.kept:
            own = Own(self.settings, who)
            self.kept[who] = own, Jellyfin(own), Weather(own)
        return self.kept[who]

    own, jellyfin, weather = (property(lambda self, n=n: self.of(self.profiles.who)[n]) for n in range(3))

    # ---------- home screen layout ----------
    def apps(self):
        """The apps in the order, and on the page, that the person chose"""
        if self.profiles.limited:
            return [{**a, "more": False} for i, a in self.hub.apps.items() if self.profiles.may(i)]
        layout, apps = self.own.get("layout") or {}, self.hub.apps
        out, placed = [], set()
        for page in ("home", "more"):
            for i in layout.get(page, []):
                if i in apps and i not in placed and not apps[i].get("internal"):
                    placed.add(i)
                    out.append({**apps[i], "more": page == "more"})
        hidden = set(layout.get("hidden", []))
        return out + [a for i, a in apps.items() if i not in placed | hidden and not a.get("internal")]

    def set_layout(self, layout):
        clean = {k: [str(i) for i in (layout or {}).get(k, []) if i in self.hub.apps] for k in ("home", "more", "hidden")}
        self.own.set("layout", clean if any(clean.values()) else None)
        return {"ok": True}

    # ---------- sleep timer ----------
    def sleep_in(self, minutes):
        if self.timer:
            self.timer.cancel()
        self.timer, self.timer_ends = None, 0
        minutes = max(0, min(int(minutes), 600))
        if minutes:
            self.timer_ends = time.monotonic() + minutes * 60
            self.timer = threading.Timer(minutes * 60, self.sleep_now)
            self.timer.daemon = True
            self.timer.start()
        return {"left": minutes}

    def sleep_now(self):
        self.timer, self.timer_ends = None, 0
        if not self.hub.demo:
            self.pause(set())
            self.hub.home()
            self.hub.power("screen-off")

    def sample(self):
        """The weather in demo mode, until a town is picked"""
        d, today = self.demo_state, date.today()
        if not d["weather"]:
            return {}
        t = lambda f: f if d["f"] else round((f - 32) / 1.8)
        return {"town": "Denver", "f": d["f"], "now": {"town": "Denver", "temp": t(64), "sky": "sun"},
                "days": [{"date": str(today + timedelta(n)), "sky": sky, "high": t(high), "low": t(low), "rain": rain}
                         for n, (sky, high, low, rain) in enumerate((("sun", 68, 45, 0), ("cloud", 63, 43, 10), ("rain", 54, 39, 70), ("snow", 36, 27, 80), ("sun", 48, 30, 5)))]}

    # ---------- what the screen asks for ----------
    def glance(self, full):
        """The small things around the home screen. full adds what only the control panel shows."""
        left = max(0, round((self.timer_ends - time.monotonic()) / 60)) if self.timer_ends else 0
        out = {"sleep": left, "weather": self.weather.last()}
        if self.hub.demo:
            d = self.demo_state
            return {**out, "weather": out["weather"] or self.sample().get("now"),
                    "playing": {"on": d["on"], "title": "Clair de Lune", "artist": "Claude Debussy"},
                    "pads": [{"name": "Xbox Wireless Controller", "battery": 80, "charging": False}],
                    "notices": [{"id": "disk-System", "title": "Storage is almost full", "text": "System has 41 GB left of 1000 GB."}],
                    "volume": {"level": d["level"], "muted": d["muted"]}, "output": ("TV", "Headphones")[d["out"]]}
        out["playing"] = self.sound.playing(60 if self.hub.screen_off else None)
        out["pads"], out["notices"] = self.health.look()
        if full:
            outputs = self.sound.outputs()
            out["volume"] = self.sound.volume()
            out["output"] = next((s["name"] for s in outputs if s["on"]), "") if outputs else ""
        return out

    def shelf(self):
        if self.hub.demo and not self.jellyfin.login:
            return [{"id": f"demo{n}", "title": t, "sub": s, "progress": p, "image": False, "at": 0, "kind": "Movie"} for n, (t, s, p) in enumerate((
                ("Night of the Living Dead", "1968 · 38 min left", 60), ("Metropolis", "1927 · 95 min left", 36),
                ("His Girl Friday", "1940 · 12 min left", 87), ("The General", "1926", 0), ("Charade", "1963", 0)))]
        return self.jellyfin.shelf()

    # ---------- games, Bluetooth and updates ----------
    def games(self):
        if self.hub.demo:
            return [{k: g[k] for k in ("id", "title", "sub", "image")} for g in self.library.demo()[:5]]
        return self.steam.list()

    def bluetooth(self):
        if self.hub.demo:
            devices = [
                {"id": "AA:BB:CC:00:00:01", "name": "Xbox Wireless Controller", "kind": "gamepad", "paired": True, "connected": True, "battery": 80},
                {"id": "AA:BB:CC:00:00:02", "name": "Living room headphones", "kind": "audio", "paired": True, "connected": False, "battery": None},
                {"id": "AA:BB:CC:00:00:03", "name": "DualSense Wireless Controller", "kind": "gamepad", "paired": False, "connected": False, "battery": None}]
            for d in devices:
                d["paired"], d["connected"] = self.demo_state.get("bluetooth", {}).get(d["id"], (d["paired"], d["connected"]))
            return {"on": True, "scanning": self.demo_state.get("scanning", False), "devices": devices}
        return self.bt.status()

    def machines_now(self):
        """Virtual machines, which vm.sh sets up"""
        if self.hub.demo:
            state = self.demo_state.setdefault("machines", {"Home Assistant": "on", "Windows 11": "off", "Test lab": "off"})
            return {"installed": True, "panel": "https://192.168.1.20:9090", "machines": [{"name": n, "state": state[n], "memory": m, "cores": c}
                    for n, m, c in (("Home Assistant", 2.0, 2), ("Windows 11", 8.0, 6), ("Test lab", 2.0, 2))]}
        return {**self.machines.status(), "panel": f"https://{socket.gethostname()}.local:9090"}

    def sharing(self):
        """File sharing, which nas.sh sets up"""
        on = self.hub.demo or quiet("systemctl", "is-active", "smbd") == "active"
        folders = [("Shared", 420), ("Media", 420), ("Drives/Films", 3100)] if self.hub.demo else self.folders() if on else []
        return {"on": on, "host": "duskbox" if self.hub.demo else socket.gethostname(), "login": "family",
                "folders": [{"name": n, "free": f} for n, f in folders],
                "drives": [{"name": "Films", "mirror": True, "missing": False, "errors": 0, "snapshots": 31, "newest": int(time.time()) - 1500}] if self.hub.demo else care(),
                "backup": {"to": "Backup", "ok": True, "last": int(time.time()) - 5 * 3600} if self.hub.demo else backup()}

    @staticmethod
    def folders(home=None):
        """Shared folders and how many GB are free in each"""
        home, out = home or Path.home(), []
        try:
            extra = [d for d in sorted((home / "Drives").iterdir()) if d.is_mount()]
        except OSError:
            extra = []
        for d in (home / "Shared", home / "Media", *extra):
            try:
                out.append((str(d.relative_to(home)), shutil.disk_usage(d).free // 10**9))
            except OSError:
                pass
        return out

    def adblock(self, act):
        """The browser's ad blocker, which adblock.sh turns on and off"""
        if act not in ("on", "off", "status"):
            return {"error": "Unknown action."}
        if self.hub.demo:
            if act != "status":
                self.demo_state["ads"] = act
            return {"state": self.demo_state.get("ads", "on")}
        if act != "status":
            quiet("sudo", "-n", "/usr/local/sbin/duskbox-adblock", act)
        now = quiet("/usr/local/sbin/duskbox-adblock", "status")
        return {"state": now} if now and act in (now, "status") else {"error": "The ad blocker isn't set up. Run the installer again."}

    def homepage(self, act):
        """The page for phones and computers at home. homepage.py serves it, as a user of its own that can't see anything of ours"""
        if act not in ("on", "off", "status"):
            return {"error": "Unknown action."}
        tool = "/usr/local/sbin/duskbox-homepage"
        if self.hub.demo:
            if act != "status":
                self.demo_state["homepage"] = act
            now, me, ip = self.demo_state.get("homepage", "off") + " 80", "duskbox", "192.168.1.20"
        else:
            if act != "status":
                quiet("sudo", "-n", tool, act, timeout=50)
            now, me, ip = quiet(tool, "status"), socket.gethostname().split(".")[0], self.address()
        state, _, port = now.partition(" ")
        if state not in ("on", "off", "stuck"):
            return {"error": "The home page isn't set up on this PC. Run the installer again."}
        if act != "status" and state != act:
            return {"error": "That didn't work. Try again, or restart the PC first."}
        if state != "on":
            return {"state": state}
        url = lambda host: f"http://{host}" + (f":{port}" if port != "80" else "")
        # The QR code has the numbers, because older Android phones can't find names that end in .local
        return {"state": state, "port": int(port), "name": url(me + ".local"), "address": ip and url(ip), "qr": quiet("qrencode", "-t", "SVG", "-m", "1", "-o", "-", url(ip or me + ".local") + "/")}

    def away(self, act="status"):
        """Tailscale: reaching this PC from anywhere. Signing in happens on a phone, at an address that Tailscale gives"""
        if act not in ("status", "on", "off"):
            return {"error": "Unknown action."}
        if self.hub.demo:
            now = self.demo_state.get("away", "off")
            if act != "status":
                self.demo_state["away"] = now = act
            return {"state": "off"} if now == "off" else {"state": "on", "address": "100.101.102.103", "name": "duskbox.example.ts.net", "expires": int(time.time()) + 180 * 86400}
        if not shutil.which("tailscale"):
            return {"error": "Tailscale isn't installed on this PC. Run the installer again."}
        if act != "status":
            r = None
            try:
                r = subprocess.run(["sudo", "-n", "/usr/local/sbin/duskbox-apps", "tailscale", act], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=50)
            except (OSError, subprocess.TimeoutExpired) as err:
                log(f"tailscale: {type(err).__name__}")
            if not r or r.returncode:
                log(f"tailscale: {r and r.stderr.strip()[-300:]}")
                return {"error": "That didn't work. Try again, or run the installer again."}
            for _ in range(20):  # the page to sign in on takes a moment
                got = self.away()
                if act == "off" or got["state"] != "off" and (got["state"] != "starting"):
                    break
                time.sleep(.5)
            return got
        try:
            s = json.loads(quiet("tailscale", "status", "--json") or "{}")
            state, me = str(s.get("BackendState") or ""), s.get("Self") or {}
            busy = quiet("systemctl", "is-active", "duskbox-tailscale") in ("active", "activating")
            if state == "Running":
                ends = me.get("KeyExpiry")
                ends = int(datetime.fromisoformat(ends[:19] + "+00:00").timestamp()) if ends else 0
                return {"state": "on", "address": next((ip for ip in s.get("TailscaleIPs") or () if ":" not in ip), ""), "name": str(me.get("DNSName") or "").rstrip("."), "expires": ends}
            if state == "NeedsMachineAuth":
                return {"state": "approve"}
            url = str(s.get("AuthURL") or "")
            if busy and url.startswith("https://"):
                return {"state": "signin", "url": url, "qr": quiet("qrencode", "-t", "SVG", "-m", "1", "-o", "-", url)}
            return {"state": "starting" if busy or state == "Starting" else "off"}
        except (ValueError, TypeError, AttributeError):
            return {"state": "off"}

    def programs(self, act=None, name=None):
        """The owner's own programs, which own.sh added in a terminal. From here they can be looked at, stopped and started"""
        demo = self.demo_state.setdefault("programs", {"newsbot": "running", "scanner": "failing"}) if self.hub.demo else None
        if act is None:
            got = [{"id": n, "state": s, "port": 0} for n, s in demo.items()] if self.hub.demo else programs()
            return {"error": "That couldn't be found out. Run the installer again, or look in a terminal: bash ~/duskbox/own.sh list"} if got is None else {"programs": got}
        if act not in ("start", "stop", "restart", "log") or not re.fullmatch(r"[a-z][a-z0-9-]{1,19}", str(name or "")):
            return {"error": "Unknown action."}
        if self.hub.demo:
            if act == "log":
                return {"text": "Connected\n12 new stories" if demo.get(name) == "running" else 'Traceback (most recent call last):\n  File "scan.py", line 8\nKeyError: "TOKEN"'}
            demo[name] = "stopped" if act == "stop" else "running"
            return {"ok": True}
        try:
            r = subprocess.run(["sudo", "-n", "/usr/local/sbin/duskbox-apps", "program", act, name], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=90)
        except (OSError, subprocess.TimeoutExpired):
            r = None
        if not r or r.returncode:
            return {"error": "That didn't work. In a terminal, bash ~/duskbox/own.sh list says more."}
        self.health.kept.pop("programs", None)  # so that a warning about it goes at the next look
        return {"text": r.stdout} if act == "log" else {"ok": True}

    def overlay(self, choice=None):
        """The performance overlay in games. late: open launchers that still have the old choice"""
        if choice is not None:
            if choice not in OVERLAY:
                return {"error": "Unknown action."}
            if choice != "off" and not self.hub.demo and not LAYER.exists():
                return {"error": "It isn't installed yet. Open a terminal and run: sudo apt install mangohud mangohud:i386"}
            self.settings.set("overlay", None if choice == "off" else choice)
        late = [i for i in ("steam", "epic") if i in self.hub.running and self.hub.given.get(i, {}) != self.hub.extra(i)]
        return {"now": self.settings.get("overlay", "off"), "late": [{"id": i, "name": self.hub.apps[i]["name"]} for i in late]}

    def update(self):
        if self.hub.demo:
            return {"current": "29 Dec 2026", "latest": "2 Jan 2027", "available": True, "notes": ["Steam games on the home screen", "Pair controllers from the couch"],
                    "state": self.demo_state.get("update", "idle"), "message": "", "auto": self.settings.get("autoupdate") is True}
        return self.updates.status()

    def get(self, path, query):
        """Returns a JSON-able answer, (bytes, type), or None if the path isn't ours"""
        q = query.get("q", [""])[0]
        if not self.profiles.allows(path):
            return {"error": "That isn't part of this profile."}
        needs = {"shelf": "jellyfin", "search": "jellyfin", "games": "steam"}.get(path)
        if needs and not self.profiles.may(needs):
            return []
        if path == "profiles":
            return self.profiles.look()
        if path == "glance":
            got = self.glance("full" in query)
            return {**got, "notices": []} if self.profiles.limited else got  # those are for the grown-ups
        if path == "shelf":
            return self.shelf()
        if path == "search":
            return self.jellyfin.search(q)
        if path == "towns":
            return self.weather.towns(q)
        if path == "forecast":
            return self.weather.forecast() or (self.sample() if self.hub.demo else {})
        if path == "hidden":
            return (self.own.get("layout") or {}).get("hidden", [])
        if path == "games":
            return self.games()
        if path == "all-games":
            return self.library.look()
        if path == "game-room":
            return self.library.room(query.get("from", [""])[0], q)
        if path == "bluetooth":
            return self.bluetooth()
        if path == "update":
            return self.update()
        if path == "alerts":
            return self.alerts.status()
        if path == "overlay":
            return self.overlay()
        if path == "sharing":
            return self.sharing()
        if path == "recover":
            return self.recover.look(query["place"][0], query.get("at", ["0"])[0], query.get("path", [""])[0]) if "place" in query else self.recover.places()
        if path == "recover-status":
            return self.recover.status()
        if path == "storage":
            return self.storage.look()
        if path == "backup-choices":
            return self.storage.choices()
        if path == "backup-days":
            return self.storage.days()
        if path == "storage-status":
            return self.storage.status()
        if path == "store":
            return self.store.look(q.strip(), query.get("group", ["popular"])[0])
        if path == "adblock":
            return self.adblock("status")
        if path == "homepage":
            return self.homepage("status")
        if path == "away":
            return self.away()
        if path == "programs":
            return self.programs()
        if path == "store-details":
            return self.store.details(q)
        if path == "store-server":
            return self.store.server_apps()
        if path == "store-status":
            return self.store.status()
        if path == "machines":
            return self.machines_now()
        if path == "photos":
            return len(self.photo_list())
        if path == "options":
            town, login, layout = self.own.get("weather"), self.jellyfin.login, self.own.get("layout")
            return {"welcomed": bool(self.settings.get("welcomed")), "weather": town and town["name"], "jellyfin": login and login["name"], "remote": bool(self.settings.get("remote")),
                    "alerts": bool((self.settings.get("alerts") or {}).get("on")), "overlay": self.settings.get("overlay", "off"),
                    "hidden": len((layout or {}).get("hidden", [])), "layout": bool(layout)}
        m = re.fullmatch(r"image/([0-9a-f]{32})/(card|back)", path)
        if m:
            return self.jellyfin.image(m[1], m[2]) or (b"", "image/png")
        m = re.fullmatch(r"game-image/(\d{1,10})", path)
        if m:
            return self.steam.image(m[1]) or (b"", "image/png")
        m = re.fullmatch(r"game-image/(steam|retroarch)/([0-9a-f]{1,16})", path)
        if m:
            return self.library.image(m[1], m[2]) or (b"", "image/png")
        m = re.fullmatch(r"store-(icon|shot)/([\w.-]+)", path)
        if m:
            return self.store.picture(m[1], m[2]) or (b"", "image/png")
        m = re.fullmatch(r"photo/(\d+)", path)
        if m:
            files = self.photo_list()
            if files:
                f = files[int(m[1]) % len(files)]
                return f.read_bytes(), {".png": "image/png", ".webp": "image/webp"}.get(f.suffix.lower(), "image/jpeg")
            return b"", "image/png"
        return None

    def photo_list(self):
        try:
            return sorted(f for f in self.photos.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and f.is_file())
        except OSError:
            return []

    def post(self, path, body):
        act = str(body.get("action", ""))
        if not self.profiles.allows(path, True):
            return {"error": "That isn't part of this profile."}
        if path == "profiles":
            return self.profiles.act(act, body)
        if path == "layout":
            return self.set_layout(body.get("layout"))
        if path == "sleep":
            return self.sleep_in(body.get("minutes", 0))
        if path == "weather":
            if "f" in body:
                self.weather.degrees(bool(body["f"]))
                self.demo_state["f"] = bool(body["f"])
            else:
                self.weather.pick(body.get("town"))
                self.demo_state["weather"] = bool(body.get("town"))
            return {"ok": True}
        if path == "media":
            if self.hub.demo:
                self.demo_state["on"] ^= act == "play-pause"
            else:
                self.sound.media(act)
            return {"ok": True}
        if path == "volume":
            if self.hub.demo:
                d = self.demo_state
                d["muted"] = act == "mute" and not d["muted"]
                d["level"] = max(0, min(100, d["level"] + {"up": 5, "down": -5}.get(act, 0)))
                return {"level": d["level"], "muted": d["muted"]}
            return self.sound.volume(act) or {"error": "No sound output found."}
        if path == "output":
            if self.hub.demo:
                self.demo_state["out"] ^= 1
            else:
                self.sound.next_output()
            return {"ok": True}
        if path == "jellyfin":
            who = body.get("who") or self.profiles.who  # someone else's, when setting up their profile
            if not self.profiles.find(who):
                return {"error": "That profile isn't there any more."}
            own, jellyfin, _ = self.of(who)
            if act == "connect":
                return jellyfin.connect()
            if act == "check":
                return jellyfin.finish()
            if act == "disconnect":
                own.set("jellyfin", None)
                return {"ok": True}
        if path == "language":
            who, language = body.get("who") or self.profiles.who, str(body.get("language") or "")
            if not self.profiles.find(who):
                return {"error": "That profile isn't there any more."}
            if not re.fullmatch(r"([a-z]{2,3}(-[A-Za-z]{2,4}){0,2})?", language):
                return {"error": "There is no such language."}
            self.of(who)[0].set("language", language or None)
            return {"ok": True}
        if path == "welcome":
            self.settings.set("welcomed", True)
            return {"ok": True}
        if path == "game":
            return self.library.open(body.get("from") or "steam", body.get("id"), act, bool(body.get("sure")))
        if path == "adblock":
            return self.adblock(act)
        if path == "homepage":
            return self.homepage(act)
        if path == "programs":  # start, stop, restart, log
            return self.programs(act, body.get("id"))
        if path == "away":  # on, off
            return self.away(act)
        if path == "alerts":  # on, off, test, new, server
            return self.alerts.act(act, body.get("server"))
        if path == "overlay":  # off, fps, details
            return self.overlay(act)
        if path == "recover":
            return self.recover.put(body.get("place"), body.get("at"), body.get("path"))
        if path == "storage":
            return self.storage.act(act, body)
        if path == "store":  # install, remove, update
            return self.store.act(act, body.get("kind"), body.get("id"))
        if path == "machines":  # start, stop, restart, force, resume, open
            name = body.get("id")
            if self.hub.demo:
                if act in ("start", "resume", "stop", "force") and name in self.demo_state.get("machines", {}):
                    self.demo_state["machines"][name] = "on" if act in ("start", "resume") else "off"
                return {"demo": True} if act == "open" else {"ok": True}
            if act == "open":
                return self.hub.open("machine", name) if self.machines.known(name) else {"error": "That machine isn't there any more."}
            return self.machines.act(act, name)
        if path == "bluetooth":  # scan, stop, pair, connect, disconnect, forget
            if self.hub.demo:
                self.demo_state["scanning"] = act == "scan"
                changes = {"pair": (True, True), "connect": (True, True), "disconnect": (True, False), "forget": (False, False)}
                if act in changes:
                    self.demo_state.setdefault("bluetooth", {})[body.get("id")] = changes[act]
                return {"ok": True}
            return self.bt.act(act, body.get("id"))
        if path == "update" and act in ("auto-on", "auto-off"):
            self.settings.set("autoupdate", act == "auto-on")
            return {"ok": True}
        if path == "update":  # install, restart
            if self.hub.demo:
                self.demo_state["update"] = "done" if act == "install" else "idle"
                return {"ok": True}
            return self.updates.act(act)
        if path == "play":
            if self.hub.demo:
                return {"demo": True}
            r = self.hub.open("jellyfin")
            if "error" not in r:
                threading.Thread(target=self.jellyfin.play, args=(str(body.get("id")), body.get("at") or 0), daemon=True).start()
            return r
        return None
