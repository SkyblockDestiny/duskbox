"""Everything beyond opening apps: Jellyfin, sound, weather, photos, the sleep timer and home screen layout."""
import json, os, re, socket, subprocess, threading, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path


def quiet(*cmd, timeout=5):
    """Run a helper and return its output, or '' if it is missing or fails."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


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
        try:
            self.data = json.loads(path.read_text()) if path else {}
        except (OSError, ValueError):
            pass

    def get(self, key, default=None):
        with self.lock:
            return self.data.get(key, default)

    def set(self, key, value):
        with self.lock:
            if value is None:
                self.data.pop(key, None)
            else:
                self.data[key] = value
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                    json.dump(self.data, f, indent=1)
                tmp.replace(self.path)


class Jellyfin:
    """Signs in with Quick Connect, so Duskbox never sees a password."""
    CLIENT = re.compile(r"jellyfin (desktop|media player)", re.I)
    KINDS = "Movie,Series,Episode"

    def __init__(self, settings, url=None):
        self.settings = settings
        self.url = (url or os.environ.get("DUSKBOX_JELLYFIN") or "http://127.0.0.1:8096").rstrip("/")
        self.secret, self.images, self.cache, self.shelf_at, self.shelf_was = None, {}, {}, 0, []

    @property
    def login(self):
        return self.settings.get("jellyfin")

    def call(self, path, body=None, post=False, raw=False, **query):
        auth = f'MediaBrowser Client="Duskbox", Device="{re.sub(r"[^ -~]|\"", "", socket.gethostname())}", DeviceId="duskbox", Version="1.0"'
        if self.login:
            auth += f', Token="{self.login["token"]}"'
        url = f"{self.url}/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        try:
            return fetch(url, {} if post and body is None else body, {"Authorization": auth}, raw=raw)
        except urllib.error.HTTPError as err:
            if err.code == 401 and self.login:  # signed out from Jellyfin's side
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
        self.images[i["Id"]] = {"card": img, "back": back or img}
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
        if key not in self.cache:
            try:
                data = self.call(f"Items/{img[0]}/Images/{img[1]}", raw=True, maxWidth=1920 if which == "back" else 640, quality=88)
            except OSError:
                return None
            if not data[1].startswith("image/") or data[1] == "image/svg+xml":
                return None
            while len(self.cache) > 40:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = data
        return self.cache[key]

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
    def playing(self):
        best = None
        for line in quiet("playerctl", "-a", "metadata", "--format", "{{playerInstance}}\t{{status}}\t{{title}}\t{{artist}}").splitlines():
            player, status, title, artist = (line.split("\t") + [""] * 4)[:4]
            if title and status in ("Playing", "Paused") and (not best or status == "Playing" and not best["on"]):
                best = {"player": player, "on": status == "Playing", "title": title[:120], "artist": artist[:120]}
        return best

    def media(self, action):
        now = self.playing()
        if now and action in ("play-pause", "next", "previous"):
            quiet("playerctl", "-p", now["player"], action)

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
        self.settings, self.was, self.at = settings, None, 0

    def towns(self, text):
        if len(text) < 2:
            return []
        try:
            q = urllib.parse.urlencode({"name": text[:60], "count": 6})
            found = fetch(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results", [])
        except (OSError, ValueError):
            return []
        return [{"name": t["name"], "area": ", ".join(x for x in (t.get("admin1"), t.get("country")) if x),
                 "lat": t["latitude"], "lon": t["longitude"], "f": t.get("country_code") == "US"} for t in found]

    def pick(self, town):
        self.settings.set("weather", town and {"name": str(town["name"])[:80], "lat": float(town["lat"]), "lon": float(town["lon"]), "f": bool(town["f"])})
        self.was, self.at = None, 0

    def now(self):
        town = self.settings.get("weather")
        if not town:
            return None
        if time.monotonic() - self.at > 1200 or not self.at:
            self.at = time.monotonic()
            q = urllib.parse.urlencode({"latitude": town["lat"], "longitude": town["lon"], "current": "temperature_2m,weather_code,is_day",
                                        "temperature_unit": "fahrenheit" if town["f"] else "celsius"})
            try:
                c = fetch(f"https://api.open-meteo.com/v1/forecast?{q}")["current"]
                self.was = {"town": town["name"], "temp": round(c["temperature_2m"]), "sky": self.sky(c["weather_code"], c["is_day"])}
            except (OSError, ValueError, KeyError):
                pass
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
        self.jellyfin, self.sound, self.weather = Jellyfin(self.settings), Sound(), Weather(self.settings)
        self.photos = Path.home() / "Pictures" / "Duskbox"
        self.timer, self.timer_ends = None, 0
        self.demo_state = {"on": True, "level": 45, "muted": False, "out": 0}

    # ---------- home screen layout ----------
    def apps(self):
        """The apps in the order, and on the page, that the person chose"""
        layout, apps = self.settings.get("layout") or {}, self.hub.apps
        out, placed = [], set()
        for page in ("home", "more"):
            for i in layout.get(page, []):
                if i in apps and i not in placed:
                    placed.add(i)
                    out.append({**apps[i], "more": page == "more"})
        hidden = set(layout.get("hidden", []))
        return out + [a for i, a in apps.items() if i not in placed | hidden]

    def set_layout(self, layout):
        clean = {k: [str(i) for i in (layout or {}).get(k, []) if i in self.hub.apps] for k in ("home", "more", "hidden")}
        self.settings.set("layout", clean if any(clean.values()) else None)
        return {"ok": True}

    # ---------- sleep timer ----------
    def sleep_in(self, minutes):
        if self.timer:
            self.timer.cancel()
        self.timer, self.timer_ends = None, 0
        minutes = max(0, min(int(minutes), 600))
        if minutes:
            self.timer_ends = time.time() + minutes * 60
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

    # ---------- what the screen asks for ----------
    def glance(self, full):
        """The small things around the home screen. full adds what only the control panel shows."""
        left = max(0, round((self.timer_ends - time.time()) / 60)) if self.timer_ends else 0
        out = {"sleep": left, "weather": self.weather.now()}
        if self.hub.demo:
            d = self.demo_state
            return {**out, "weather": out["weather"] or {"town": "Denver", "temp": 64, "sky": "sun"},
                    "playing": {"on": d["on"], "title": "Clair de Lune", "artist": "Claude Debussy"},
                    "volume": {"level": d["level"], "muted": d["muted"]}, "output": ("TV", "Headphones")[d["out"]]}
        out["playing"] = self.sound.playing()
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

    def get(self, path, query):
        """Returns a JSON-able answer, (bytes, type), or None if the path isn't ours"""
        q = query.get("q", [""])[0]
        if path == "glance":
            return self.glance("full" in query)
        if path == "shelf":
            return self.shelf()
        if path == "search":
            return self.jellyfin.search(q)
        if path == "towns":
            return self.weather.towns(q)
        if path == "hidden":
            return (self.settings.get("layout") or {}).get("hidden", [])
        if path == "photos":
            return len(self.photo_list())
        if path == "options":
            town, login = self.settings.get("weather"), self.jellyfin.login
            return {"weather": town and town["name"], "jellyfin": login and login["name"], "remote": bool(self.settings.get("remote")),
                    "hidden": len((self.settings.get("layout") or {}).get("hidden", [])), "layout": bool(self.settings.get("layout"))}
        m = re.fullmatch(r"image/([0-9a-f]{32})/(card|back)", path)
        if m:
            return self.jellyfin.image(m[1], m[2]) or (b"", "image/png")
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
        if path == "layout":
            return self.set_layout(body.get("layout"))
        if path == "sleep":
            return self.sleep_in(body.get("minutes", 0))
        if path == "weather":
            self.weather.pick(body.get("town"))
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
            if act == "connect":
                return self.jellyfin.connect()
            if act == "check":
                return self.jellyfin.finish()
            if act == "disconnect":
                self.settings.set("jellyfin", None)
                return {"ok": True}
        if path == "play":
            if self.hub.demo:
                return {"demo": True}
            r = self.hub.open("jellyfin")
            if "error" not in r:
                threading.Thread(target=self.jellyfin.play, args=(str(body.get("id")), body.get("at") or 0), daemon=True).start()
            return r
        return None
