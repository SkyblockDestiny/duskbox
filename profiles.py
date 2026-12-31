"""Profiles for the people in a home, and kids mode.

The first profile is whatever was there before profiles existed: its layout, weather town and Jellyfin account stay at the top of
settings.json and its browser folders stay in "web", so an older version still finds everything. The others are kept under "profiles".

Kids mode is a list of what is allowed, and everything else is refused, also things that are added to Duskbox later.
It keeps children to the chosen apps with a controller or a phone. It can't stop someone who has a keyboard and knows computers."""
import contextlib, datetime, hashlib, hmac, math, re, secrets, shutil, threading, time

from system import DATA, log, quiet

FIRST, MOST = "first", 12
COLORS, FACES = 8, ("cat", "bear", "rabbit", "robot", "ghost", "flower", "rocket", "smile")
# Never for kids, even if someone managed to choose them: these lead to everything else on the PC
NEVER, NEVER_DO = {"browser", "files", "settings"}, {"desktop", "store"}
# What the page may still ask for and do in a kids profile. The apps themselves are checked when they open
MAY_GET = re.compile(r"(state|apps|glance|shelf|games|all-games|game-room|search|options|hidden|photos|profiles)|(photo|image|game-image|store-icon)/.*")
MAY_POST = {"open", "close", "home", "power", "sleep", "media", "volume", "output", "game", "play", "profiles"}
FREE_TRIES, LONGEST = 3, 1800
WARN, SOON, MORE = 300, 3600, (15, 30, 60)  # seconds: when the message comes, and from when on bedtime is shown. Minutes the PIN can add


def scrypt(pin, salt):
    return hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=2**26).hex()


def wait_after(wrong):
    """Seconds to wait after this many wrong PINs in a row: 30, 60, 120 and so on, up to half an hour"""
    return 0 if wrong < FREE_TRIES else min(30 * 2 ** min(wrong - FREE_TRIES, 10), LONGEST)


def words(seconds):
    n = max(1, round(seconds / 60))
    return f"{round(seconds)} seconds" if seconds < 60 else "a minute" if n == 1 else f"{n} minutes"


# The message before time is up. KDE shows it, not the page, so languages/*.json can't reach it
MESSAGE = {
    "": ("Almost time to stop", "Bedtime is in {}.", "Time left for today: {}.", "Finish what you're watching, or save your game.", ("1 second", "{} seconds"), ("a minute", "{} minutes")),
    "de": ("Gleich ist Schluss", "Schlafenszeit ist in {}.", "Zeit übrig für heute: {}.", "Schau zu Ende oder speichere dein Spiel.", ("1 Sekunde", "{} Sekunden"), ("1 Minute", "{} Minuten")),
    "es": ("Ya casi es hora de parar", "Hora de dormir en {}.", "Tiempo que te queda hoy: {}.", "Termina lo que estás viendo o guarda tu partida.", ("1 segundo", "{} segundos"), ("1 minuto", "{} minutos"))}


def message(language, bed, seconds):
    """The title and text of that message in this language, or in English if it isn't one of these"""
    title, bedtime, today, finish, secs, mins = MESSAGE.get(str(language or "").split("-")[0], MESSAGE[""])
    n, (one, more) = (max(1, round(seconds)), secs) if round(seconds) < 60 else (round(seconds / 60), mins)
    return title, f"{(bedtime if bed else today).format(one if n == 1 else more.format(n))} {finish}"


class Own:
    """The settings of one profile, with the same get and set as Settings"""

    def __init__(self, settings, who):
        self.settings, self.who = settings, who

    def place(self):
        if self.who == FIRST:
            return self.settings.data
        # Something that finishes after the profile was removed writes into an empty dict that nobody keeps
        return ((self.settings.data.get("profiles") or {}).get("own") or {}).get(self.who, {})

    def get(self, key, default=None):
        with self.settings.lock:
            return self.place().get(key, default)

    def set(self, key, value):
        with self.settings.lock:
            place = self.place()
            if value is None:
                place.pop(key, None)
            else:
                place[key] = value
            self.settings.save()


class Profiles:
    """Lock order: the hub's lock may be held when calling refuse() and web(), so never call the hub while holding settings.lock"""

    def __init__(self, hub, settings):
        self.hub, self.settings = hub, settings
        self.trying = threading.Lock()  # one PIN at a time
        self.since, self.unsaved, self.warned, self.day = None, 0, False, self.today()
        hub.guard = self

    # ---------- who ----------
    @property
    def data(self):
        got = self.settings.data.get("profiles")
        return got if isinstance(got, dict) else {}

    def all(self):
        return self.data.get("list") or [{"id": FIRST, "name": "Me", "color": 0, "face": "smile", "kid": False}]

    def find(self, who):
        return next((p for p in self.all() if p["id"] == who), None)

    @property
    def now(self):
        return self.find(self.data.get("now")) or self.all()[0]

    @property
    def who(self):
        return self.now["id"]

    @property
    def locked(self):
        """Nobody has been chosen yet, so nothing opens"""
        return bool(self.data.get("locked"))

    @property
    def limited(self):
        return self.locked or bool(self.now.get("kid"))

    @contextlib.contextmanager
    def change(self):
        """Change what is kept, and write it down. The file gets its "profiles" part at the first change"""
        with self.settings.lock:
            if not self.data.get("list"):
                self.settings.data["profiles"] = {"list": self.all(), "now": FIRST}
            yield self.settings.data["profiles"]
            try:
                self.settings.save()
            except OSError as err:  # a full drive must not keep apps open at bedtime, or a grown-up out. It counts until the next restart
                log(f"profiles not saved: {err}")

    def web(self):
        """Where the web apps of this profile keep their sign-ins"""
        return DATA / ("web" if self.who == FIRST else f"web-{self.who}")

    # ---------- what a kids profile may do ----------
    @staticmethod
    def suits_kids(app):
        return not (app["id"] in NEVER or app.get("action") in NEVER_DO or app.get("internal") or app.get("windowed") or app.get("url") == "")

    def may(self, app_id):
        if not self.limited:
            return True
        app = self.hub.apps.get(app_id)
        return bool(app and not self.locked and self.suits_kids(app) and app_id in self.now.get("apps", []))

    def refuse(self, app_id):
        """Why this app may not open now, or \""""
        with self.settings.lock:
            if self.locked:
                return "Choose who's watching on the TV first."
            if not self.may(app_id):
                return "That isn't part of this profile."
            return "" if self.left() != 0 else "It's bedtime." if self.bed_first() else "Time is up for today."

    def allows(self, path, post=False):
        return not self.limited or (path in MAY_POST if post else bool(MAY_GET.fullmatch(path)))

    # ---------- the time limit ----------
    @staticmethod
    def today():
        return datetime.date.today().isoformat()

    def limit(self, p):
        """Minutes for today, 0 without a limit. Saturday and Sunday can have their own"""
        weekend = datetime.date.fromisoformat(self.today()).weekday() >= 5
        return p["weekend"] if weekend and p.get("weekend") is not None else p.get("minutes", 0)

    def to_bed(self, p=None):
        """Seconds until bedtime, 0 during it, or None without one"""
        p = p or self.now
        if not (p.get("kid") and p.get("bed")):
            return None
        now, (start, end) = time.time(), (m * 60 for m in p["bed"])
        later = (self.data.get("late") or {}).get(p["id"], 0) - now  # the PIN moved it. Never by more than it can add, in case the clock was set back
        if 0 < later <= SOON + MORE[-1] * 60:
            return later
        t = time.localtime(now)
        t = t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec
        return 0 if (start <= t < end if start < end else t >= start or t < end) else (start - t) % 86400

    def of_limit(self, p):
        """Seconds left of today's limit, or None without one"""
        limit = p.get("kid") and self.limit(p)
        return max(0, limit * 60 + self.extra(p["id"]) - self.used(p["id"])) if limit else None

    def left(self, p=None):
        """Seconds until the apps close, or None if that isn't today or bedtime is still far off"""
        p = p or self.now
        bed = self.to_bed(p)
        return min((s for s in (self.of_limit(p), bed if bed is not None and bed <= SOON else None) if s is not None), default=None)

    def bed_first(self):
        """Whether it is bedtime that ends it, and not the limit"""
        bed, limit = self.to_bed(), self.of_limit(self.now)
        return bed is not None and bed <= SOON and (limit is None or bed <= limit)

    def used(self, who):
        return (self.data.get("time") or {}).get(who, {}).get(self.today(), 0) + (self.unsaved if who == self.who else 0)

    def extra(self, who):
        """Seconds that the PIN added today"""
        return (self.data.get("extra") or {}).get(who, {}).get(self.today(), 0)

    def add_time(self, minutes):
        """More time from now on, also when the limit was made shorter than what is used up. If bedtime is near, it moves too"""
        with self.change() as d:
            p, bed = self.now, self.to_bed()
            if self.limit(p):
                days = d.setdefault("extra", {}).setdefault(p["id"], {})
                over = max(0, self.used(p["id"]) - self.limit(p) * 60 - self.extra(p["id"]))
                days[self.today()] = round(days.pop(self.today(), 0) + minutes * 60 + over, 1)
                for old in list(days)[:-3]:
                    del days[old]
            if bed is not None and bed <= SOON:
                d.setdefault("late", {})[p["id"]] = time.time() + min(bed, SOON) + minutes * 60
            self.warned = False

    def spend(self, seconds, day=None):
        """Each day has its own count, so a clock that is wrong for a while after a power cut doesn't mix them up"""
        day, self.unsaved = day or self.today(), 0
        with self.change() as d:
            days = d.setdefault("time", {}).setdefault(self.who, {})
            days[day] = round(days.pop(day, 0) + seconds, 1)
            for old in list(days)[:-3]:
                del days[old]

    def tick(self):
        """Called about every second while something is open. Time counts while an app is in front and the screen is on"""
        with self.settings.lock:
            now, before = time.monotonic(), self.since
            counts = bool(self.now.get("kid") and self.hub.front) and not self.hub.screen_off  # without a limit too, so a grown-up can see it
            self.since = now if counts else None
            if before is not None:
                self.unsaved += now - before
            day, self.day = self.day, self.today()
            if self.unsaved and day != self.day:  # midnight: what was left over belongs to yesterday
                self.spend(self.unsaved, day)
            left = self.left()
            if self.unsaved and (self.unsaved >= 30 or not counts or left == 0):  # not every second, for the sake of the drive
                self.spend(self.unsaved)
            warn = counts and left is not None and 0 < left <= WARN and not self.warned
            bed = self.bed_first()
            self.warned = left is not None and left <= WARN and (self.warned or warn)
        if warn:
            threading.Thread(target=self.tell, args=message(Own(self.settings, self.who).get("language", ""), bed, left), daemon=True).start()
        if left == 0:
            self.hub.close_all()

    @staticmethod
    def tell(title, text):
        """A message on top of whatever is on the screen. KDE only shows urgent ones above a full-screen app, and leaves those up until they're closed"""
        call = ["busctl", "--user", "call", "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications"]
        m = re.fullmatch(r"u (\d+)", quiet(*call, "Notify", "susssasa{sv}i", "Duskbox", "0", "", title, text, "0", "1", "urgency", "y", "2", "20000"))
        if m:
            time.sleep(20)
            quiet(*call, "CloseNotification", "u", m[1])

    # ---------- the PIN ----------
    def wait(self):
        """Seconds until the next try. Never more than the delay itself, in case the clock was set back"""
        t = self.data.get("tries") or {}
        return max(0, min(t.get("until", 0) - time.time(), wait_after(t.get("wrong", 0))))

    def check(self, pin):
        """None if the PIN is right, otherwise what to tell the person"""
        if not re.fullmatch(r"[0-9]{4}", str(pin or "")):
            return {"needs": "pin", "wait": round(self.wait())}
        with self.trying:
            if self.wait() > 0:
                return {"needs": "pin", "error": f"Too many wrong tries. Try again in {words(self.wait())}.", "wait": round(self.wait())}
            with self.change() as d:  # counted before looking, so pulling the plug doesn't give a free try
                wrong = (d.get("tries") or {}).get("wrong", 0) + 1
                d["tries"] = {"wrong": wrong, "until": time.time() + wait_after(wrong)}
                kept = d.get("pin")
            if not kept or not hmac.compare_digest(scrypt(str(pin), kept["salt"]), kept["hash"]):
                wait = self.wait()
                return {"needs": "pin", "error": "That PIN isn't right." + (f" Try again in {words(wait)}." if wait else ""), "wait": round(wait)}
            with self.change() as d:
                d.pop("tries", None)

    def set_pin(self, pin):
        if not re.fullmatch(r"[0-9]{4}", str(pin or "")):
            return {"error": "A PIN has 4 digits."}
        salt = secrets.token_hex(16)
        made = {"salt": salt, "hash": scrypt(str(pin), salt)}
        with self.change() as d:
            d["pin"] = made
            d.pop("tries", None)
        return {"ok": True}

    def forget_pin(self):
        """For "duskbox forget-pin": back to the first profile, without a PIN until someone chooses a new one"""
        with self.change() as d:
            for k in ("pin", "tries", "locked"):
                d.pop(k, None)
            d["now"] = FIRST

    # ---------- what the page asks for ----------
    def state(self):
        with self.settings.lock:
            p, left = self.now, self.left()
            return {"who": p["id"], "name": p["name"], "many": len(self.all()) > 1, "kid": bool(p.get("kid")), "locked": self.locked, "left": None if left is None else math.ceil(left), "bed": self.bed_first(),
                    "language": Own(self.settings, p["id"]).get("language", "")}

    def look(self):
        with self.settings.lock:
            out = []
            for p in self.all():
                q = {k: p.get(k) for k in ("id", "name", "color", "face", "kid")}
                if not self.limited:
                    login = Own(self.settings, p["id"]).get("jellyfin")
                    q |= {"language": Own(self.settings, p["id"]).get("language", ""), "apps": p.get("apps", []), "minutes": p.get("minutes", 0), "weekend": p.get("weekend"), "bed": p.get("bed"), "used": max(0, int(self.used(p["id"]) // 60)), "jellyfin": login and login["name"]}
                out.append(q)
            return {"now": self.who, "locked": self.locked, "pin": bool(self.data.get("pin")), "list": out}

    def kids_apps(self):
        """What can be chosen for a kids profile"""
        return [{"id": a["id"], "name": a["name"]} for a in self.hub.apps.values() if self.suits_kids(a)]

    def act(self, action, body):
        if action == "switch":
            return self.switch(self.find(body.get("id")), body.get("pin"), bool(body.get("sure")))
        if action == "leave":  # nobody has used the TV for a while
            if self.data.get("pin") and any(p.get("kid") for p in self.all()) and not self.now.get("kid"):
                with self.change() as d:
                    d["locked"] = True
            return {"ok": True}
        if action == "more":
            if self.left() is None:
                return {"error": "This profile has no time limit."}
            wrong = self.check(body.get("pin"))
            if not wrong:
                self.add_time(body["minutes"] if body.get("minutes") in MORE else 30)
            return wrong or {"ok": True}
        if self.limited:
            return {"error": "That isn't part of this profile."}
        if action == "apps":
            return self.kids_apps()
        if action == "pin":
            return self.set_pin(body.get("pin"))
        if action == "add":
            return self.add(body)
        p = self.find(body.get("id"))
        if not p:
            return {"error": "That profile isn't there any more."}
        if action == "edit":
            return self.edit(p["id"], body)
        if action == "remove":
            return self.remove(p["id"])
        return {"error": "Unknown action."}

    def switch(self, to, pin, sure):
        if not to:
            return {"error": "That profile isn't there any more."}
        with self.settings.lock:
            same = to["id"] == self.who
            # Leaving a kids profile always takes the PIN. After a break, so does everyone except the kids
            guarded = not same if self.now.get("kid") else self.locked and not to.get("kid")
            if to.get("kid") and not self.data.get("pin"):
                return {"error": "Choose a kids PIN first, under Settings > Profiles."}
        if guarded:
            wrong = self.check(pin)
            if wrong:
                return wrong
        if not same:
            names = self.hub.open_names()
            if names and not sure:
                return {"open": names}
            self.settle()
        with self.change() as d:
            if not any(p["id"] == to["id"] for p in d["list"]):
                return {"error": "That profile isn't there any more."}
            d["now"] = to["id"]
            d.pop("locked", None)
            self.since, self.warned = None, False
        if not same:  # after the change, so anything opened in between belongs to the new profile or is closed too
            self.hub.close_all()
        return {"ok": True}

    def settle(self):
        """Write down the time of the profile that is being left"""
        with self.settings.lock:
            if self.unsaved:
                self.spend(self.unsaved)

    def add(self, body):
        with self.change() as d:
            if len(d["list"]) >= MOST:
                return {"error": f"There is room for {MOST} profiles."}
            who = secrets.token_hex(4)
            mine = Own(self.settings, self.who)  # most likely they live here too, and speak the same language
            own = {"weather": mine.get("weather") and dict(mine.get("weather")), "language": mine.get("language")}
            d["list"].append({"id": who, "name": "", "color": 0, "face": "smile", "kid": False, "apps": [], "minutes": 0})
            d.setdefault("own", {})[who] = {k: v for k, v in own.items() if v}
            self.edit(who, {"name": "New", **{k: body[k] for k in ("name", "color", "face") if k in body}})
            return {"ok": True, "id": who}

    def edit(self, who, body):
        with self.change() as d:
            p = next(p for p in d["list"] if p["id"] == who)
            if "kid" in body and bool(body["kid"]) != bool(p.get("kid")):
                if who == FIRST:
                    return {"error": "The first profile stays one for grown-ups, so someone can always change things."}
                if who == self.who:
                    return {"error": "Switch to another profile first."}
                if body["kid"] and not d.get("pin"):
                    return {"needs": "new-pin"}
                p["kid"] = bool(body["kid"])
            name = " ".join(str(body.get("name") or "").split())[:20]
            if name:
                p["name"] = name
            if "color" in body:
                p["color"] = int(body["color"]) % COLORS
            if body.get("face") in FACES:
                p["face"] = body["face"]
            if "minutes" in body:
                p["minutes"] = max(0, min(int(body["minutes"]), 1440))
            if "weekend" in body:  # None: the same as on other days
                p["weekend"] = None if body["weekend"] is None else max(0, min(int(body["weekend"]), 1440))
            if "bed" in body:  # from and until, in minutes after midnight. None: no bedtime
                bed = body["bed"] and [int(m) % 1440 for m in body["bed"]]
                if bed and (len(bed) != 2 or bed[0] == bed[1]):
                    return {"error": "Bedtime has to end at another time than it starts."}
                p["bed"] = bed or None
                (d.get("late") or {}).pop(who, None)
            if "app" in body:  # one at a time
                app = self.hub.apps.get(str(body["app"]))
                if not app or not self.suits_kids(app):
                    return {"error": "That app can't be part of a kids profile."}
                p["apps"] = [i for i in p.get("apps", []) if i != app["id"]] + ([app["id"]] if body.get("on") else [])
        return {"ok": True}

    def remove(self, who):
        if who in (FIRST, self.who):
            return {"error": "The first profile can't be removed." if who == FIRST else "Switch to another profile first."}
        if self.hub.closing:
            return {"error": "Some apps are still closing. Try again in a moment."}
        with self.change() as d:
            d["list"] = [p for p in d["list"] if p["id"] != who]
            for part in ("own", "time", "extra", "late"):
                (d.get(part) or {}).pop(who, None)
        if not self.hub.demo and re.fullmatch(r"[0-9a-f]{8}", who):
            threading.Thread(target=shutil.rmtree, args=(DATA / f"web-{who}",), kwargs={"ignore_errors": True}, daemon=True).start()
        log("a profile was removed")
        return {"ok": True}
