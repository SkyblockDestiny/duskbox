#!/usr/bin/env python3
"""Duskbox: shows the home screen, opens and closes apps, and brings you back home.

  server.py          run it (the duskbox service does this)
  server.py home     go to the home screen (for a keyboard shortcut)
  server.py --demo   run on any computer without opening anything
"""
import http.client, json, os, re, secrets, shutil, signal, socket, subprocess, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def whole(source, to):
    """Copies a file so that a power cut leaves either the old one or the new one, never half of it"""
    new = f"{to}.new"
    shutil.copy2(source, new)
    with open(new, "rb+") as f:
        os.fsync(f.fileno())
    os.replace(new, to)
    return to


def mend(here, data):
    """After a power cut halfway through an update, old and new files are mixed and may not even start. Puts the whole old version back"""
    try:
        if Path((data / "installing").read_text()) != here or not (data / "previous/server.py").exists():
            return False
        shutil.copytree(data / "previous", here, copy_function=whole, dirs_exist_ok=True)
        os.sync()
        (data / "installing").unlink()
        return True
    except (OSError, ValueError):
        return False


# Before the other files are read, because those may be the ones that don't fit together
if __name__ == "__main__" and len(sys.argv) == 1 and mend(
        Path(__file__).resolve().parent, Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "duskbox-data"):
    os.execv(sys.executable, sys.orig_argv)

import bus
from extras import Extras, Settings, quiet
from profiles import Profiles
from remote import Remote
from system import DATA, disks, FULL, full, log, temps

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("DUSKBOX_PORT", 8484))
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "duskbox" / "apps.json"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
CHROME = "google-chrome-stable"


def load_apps():
    for path in (CONFIG, HERE / "apps.json"):
        try:
            apps = json.loads(path.read_text())
            for a in apps:
                re.compile(a.get("match", ""))
            return {a["id"]: a for a in apps if a["name"]}
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError, AttributeError, re.error) as err:
            log(f"{path} has a mistake, using the default apps: {err!r}")
    raise SystemExit("apps.json not found")


# ---------- processes ----------

def process_table():
    """pid -> (parent pid, session id), zombies left out"""
    table = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/stat", errors="replace") as f:
                    state, ppid, _, sid = f.read().rsplit(")", 1)[1].split()[:4]
                if state != "Z":
                    table[int(d)] = (int(ppid), int(sid))
            except (OSError, ValueError):
                pass  # it ended while we were reading
    return table


def family(root, table):
    """Everything started from root: its session, plus all descendants"""
    pids = {p for p, (_, sid) in table.items() if p == root or sid == root}
    while True:
        more = {p for p, (ppid, _) in table.items() if ppid in pids} - pids
        if not more:
            return pids
        pids |= more


def chrome(profile, *args):
    """Chrome with a profile of its own. Only for when no Chrome of ours is using that profile."""
    # Left behind by a power cut, these can make Chrome think the profile is in use, above all after the PC was renamed
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        try:
            (profile / name).unlink(missing_ok=True)
        except OSError:
            pass
    return [CHROME, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--password-store=basic",
            "--hide-crash-restore-bubble", "--ozone-platform=wayland", *args]


def app_command(app, web=None):
    if "url" not in app:
        return app["cmd"]
    # Each web app gets its own browser profile, so it can be tracked and closed on its own
    return chrome((web or DATA / "web") / app["id"], "--start-maximized" if app.get("windowed") else "--kiosk", *([app["url"]] if app["url"] else []))


# ---------- windows ----------

KWIN_JS = """
const HOME = %(home)d, PIDS = %(pids)s, MATCH = %(match)s, FULL = %(full)s, MODE = %(mode)s;
const isHome = w => HOME > 0 && w.pid === HOME;
const isApp = w => !isHome(w) && (PIDS.includes(w.pid) || (MATCH && new RegExp(MATCH, "i").test(String(w.resourceClass))));
// Games and Steam also make tiny helper windows, which must not take the screen
const isReal = w => w.normalWindow && !w.skipTaskbar && !(w.width < 100) && !(w.height < 100);
let first = true;
function show(w) {
  w.minimized = false;
  if (!isHome(w) && first && !w.dialog && !w.transient) {   // a question that comes before the app itself keeps its size
    if (FULL && w.fullScreenable) w.fullScreen = true;
    first = false;
  }
  workspace.activeWindow = w;
}
const all = () => workspace.stackingOrder.filter(w => w.normalWindow && !w.deleted);
const top = list => { if (list.length) show(list[list.length - 1]); };
if (MODE === "home") {
  const home = () => all().filter(isHome).forEach(show);
  home();
  // KWin puts every new window in front, but an app that was still starting must not cover the home screen
  workspace.windowAdded.connect(w => { if (isHome(w) || (w.normalWindow && isApp(w))) home(); });
} else if (MODE === "desktop") {
  all().forEach(w => { w.minimized = true; });
  workspace.windowAdded.connect(w => { if (isHome(w)) w.minimized = true; });
} else if (MODE === "close") {
  all().filter(isApp).forEach(w => w.closeWindow());
} else {
  top(all().filter(isApp));
  // Bring new windows to the front, or they would open hidden behind the home screen.
  // The home screen itself only opens now if it crashed, and must not cover the app
  workspace.windowAdded.connect(w => { if (isHome(w)) top(all().filter(isApp)); else if (isReal(w)) show(w); });
}
"""
# What Windows games look like to KWin when a launcher runs them through Proton
GAME = re.compile(r"\.exe$|^steam_app_", re.I)
# Tells Duskbox which windows there are, so that it notices apps that close, or never open, their window
REPORT_JS = """
function report(gone) {
  const a = workspace.activeWindow;
  callDBus("%s", "/", "%s", "Windows", JSON.stringify({active: a ? a.pid : 0,
    windows: workspace.stackingOrder.filter(w => w.normalWindow && !w.deleted && w !== gone).map(w => [w.pid, String(w.resourceClass)])}));
}
workspace.windowAdded.connect(() => report());
workspace.windowRemoved.connect(report);
workspace.windowActivated.connect(() => report());
report();
""" % (bus.NAME, bus.NAME)


def kwin(mode, home=0, pids=(), match="", full=False):
    js = KWIN_JS % {"home": home, "pids": json.dumps(sorted(pids)), "match": json.dumps(match),
                    "full": json.dumps(bool(full)), "mode": json.dumps(mode)}
    name = "duskbox-close" if mode == "close" else "duskbox"
    path = RUNTIME / f"{name}-kwin.js"
    try:
        path.write_text(js + ("" if mode == "close" else REPORT_JS))
    except OSError as err:
        return log(f"can't write the window script: {err}")
    call = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    quiet(*call, "unloadScript", "s", name)
    for _ in range(5):
        out = quiet(*call, "loadScript", "ss", str(path), name)
        if out != "i -1":
            break
        time.sleep(.05)  # -1: the old one is still being unloaded
    if not re.fullmatch(r"i \d+", out):
        log(f"KWin did not load the window script (it said {out!r})")
        return
    # Not /Scripting/Script<n>: KWin reuses those numbers, so with other scripts loaded it can name the wrong one
    quiet(*call, "start")


def pause_media(keep):
    """Pause whatever is playing, except in apps marked "background" """
    for player in quiet("playerctl", "-l").splitlines():
        m = re.search(r"instance(\d+)$", player)
        if not (m and int(m[1]) in keep):
            quiet("playerctl", "-p", player, "pause")


# ---------- state ----------

class Hub:
    """lock guards the state and is only ever held briefly. Anything slow, above all talking to KWin, happens outside it."""

    def __init__(self, apps, demo=False):
        self.demo = demo
        self.lock = threading.RLock()
        self.running = {}  # id -> Popen
        self.started, self.seen = {}, {}  # id -> when it was started, and when it last had a window
        self.closing = {}  # id -> whether to open it again once it has closed
        self.front = self.last = None
        self.home_pid = 0
        self.error = ""
        self.screen_off, self.dpms = False, threading.Lock()
        self.turn, self.wanted = threading.Lock(), None
        self.windows, self.home_at = None, None  # [(pid, class)], or None if KWin isn't telling us; when home became the active window
        self.gaming = False  # a game that an app such as the Epic launcher started is the active window
        self.pins, self.later = {}, {}  # later: the game that an app opens with, once it has closed and starts again
        self.guard = None  # the profiles, which say what may be opened now and where web apps keep their sign-ins
        self.extra, self.given = lambda app_id: {}, {}  # what to add to a program's environment, and what the running ones got
        self.nudge = threading.Event()
        self.changed = lambda: None  # tells the controller thread to look at pad_mode again
        self.apps = apps

    @property
    def apps(self):
        return self.known

    @apps.setter
    def apps(self, apps):
        """An app can be removed while it is still open. Everything else here counts on open apps being known"""
        with self.lock:
            for i in [i for i in self.running if i not in apps]:
                self.signal(i, signal.SIGKILL)
                for kept in (self.running, self.started, self.seen, self.closing, self.later, self.given):
                    kept.pop(i, None)
            self.front, self.last = (i if i in apps else None for i in (self.front, self.last))
            self.known = apps

    def pad_mode(self):
        front = self.front  # it can change between two looks
        if front:
            return "native" if self.gaming and self.apps[front].get("games") else self.apps[front].get("pad", "native")
        return "off" if self.screen_off else "native"

    def pids(self, app_id, table=None):
        proc = self.running.get(app_id)
        return family(proc.pid, table if table is not None else process_table()) if proc else set()

    def own(self, app_id, pids=None):
        """The app's windows, or None if we don't know"""
        if self.windows is None:
            return None
        match, proc = self.apps[app_id].get("match"), self.running.get(app_id)
        mine = lambda pids: [w for w in self.windows if w[0] in pids or match and re.search(match, w[1], re.I)]
        return mine(pids if pids is not None else {proc.pid} if proc else ()) or (mine(self.pids(app_id)) if pids is None else [])

    def spawn(self, cmd, env=None):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            out = open(DATA / "apps.log", "ab")
        except OSError as err:  # a full disk shouldn't stop anyone from opening an app
            log(f"no log for apps: {err}")
            out = open(os.devnull, "ab")
        with out:
            return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                    start_new_session=True, cwd=Path.home(), env={**os.environ, **env} if env else None)

    @staticmethod
    def trim_log():
        """Programs that run for weeks can write a lot. They keep appending, which still works after this"""
        try:
            if (DATA / "apps.log").stat().st_size > 10_000_000:
                os.truncate(DATA / "apps.log", 0)
        except OSError:
            pass

    def helper(self, cmd):
        """Run something short, such as "steam -shutdown", and forget about it"""
        proc = self.spawn(cmd)
        threading.Thread(target=proc.wait, daemon=True).start()

    # ---------- windows ----------
    def plan(self, *args):
        self.wanted = args
        return args

    def arrange(self, plan):
        """Tell KWin, without holding the lock. If several requests pile up, only the newest still matters"""
        with self.turn:
            if self.wanted is plan:
                kwin(*plan)

    def plan_front(self):
        app = self.apps[self.front]
        if app.get("action") == "desktop":
            return self.plan("desktop", self.home_pid)
        return self.plan("app", self.home_pid, self.pids(self.front), app.get("match", ""), app.get("fullscreen"))

    def news(self, text):
        """What the window script reports"""
        try:
            got = json.loads(text)
            windows, active = [(int(p), str(c)) for p, c in got["windows"]], int(got["active"])
        except (ValueError, KeyError, TypeError):
            return
        with self.lock:
            gaming, self.gaming = self.gaming, any(p == active and GAME.search(c) for p, c in windows)
            windows, before = [w for w in windows if w[0] != self.home_pid], self.windows
            self.windows = windows
            if not active or active != self.home_pid:
                self.home_at = None
            elif self.home_at is None or windows != before:  # a new window may still be about to come to the front
                self.home_at = time.monotonic()
        if gaming != self.gaming:
            self.changed()
        self.nudge.set()

    def no_news(self):
        with self.lock:
            self.windows = self.home_at = None
            self.gaming = False

    def home_opened(self, pid):
        """The home screen window (re)started. If an app is in front it has to stay there"""
        with self.lock:
            self.home_pid = pid
            plan = self.plan_front() if self.front else None
        self.arrange(plan) if plan else self.home()

    # ---------- opening and closing ----------
    def open(self, app_id, link=""):
        """link: something to hand to the program, such as steam://rungameid/220. A list of words is for a program that only listens when it starts"""
        with self.lock:
            app = self.apps.get(app_id)
            if not app:
                return {"error": "That app isn't set up."}
            no = self.guard and self.guard.refuse(app_id)
            if no:
                return {"error": no}
            if self.demo:
                return {"tip": app["tip"], "pin": "4827" if "{pin}" in app["cmd"] else ""} if "tip" in app else {"demo": True}
            told = {"ok": True, **({"tip": app["tip"]} if "tip" in app else {})}
            if "{pin}" in app.get("cmd", ()):  # a new code each time, which only the TV shows
                pin, made = self.pins.get(app_id, ("", -1e9))
                # Kept for a moment, so a reopening that had to wait for the old one to close still uses the code on the screen
                if (app_id not in self.running or app_id in self.closing) and time.monotonic() - made > 15:
                    pin = f"{secrets.randbelow(10**4):04d}"
                    self.pins[app_id] = pin, time.monotonic()
                told["pin"] = pin
                app = {**app, "cmd": [told["pin"] if a == "{pin}" else a for a in app["cmd"]]}
            if "via" in app:  # a game that belongs to another app, which is what then opens
                app_id, link = app["via"], app["link"]
                app = self.apps.get(app_id)
                if not app:
                    return {"error": "That app isn't set up."}
            self.error, self.home_at = "", None
            if app.get("action") in ("store", "games"):
                return {"error": "Open that on the TV."}
            if app.get("action") == "desktop":
                self.front = app_id
            else:
                if self.closing.get(app_id) is not None:  # check() opens it as soon as it has gone
                    self.closing[app_id], self.front, self.later[app_id] = True, app_id, link
                    self.changed()
                    return told
                now, proc, pids = time.monotonic(), self.running.get(app_id), self.pids(app_id)
                # Chrome has gone but left something behind, or it is stuck without a window
                if proc and "url" in app and (proc.poll() is not None or self.own(app_id, pids) == [] and now - self.started.get(app_id, now) > 20):
                    self.signal(app_id, signal.SIGKILL)
                    pids = set()
                own = self.own(app_id, pids) if proc else []
                if isinstance(link, list) and (pids or own):  # AllGames asked first whether it may close
                    self.close(app_id)
                    if app_id not in self.closing:
                        return {"error": f"{app['name']} is still open. Close it first."}
                    self.closing[app_id], self.front, self.later[app_id] = True, app_id, link
                    self.changed()
                    return told
                try:
                    if not pids and not own:
                        env = self.extra(app_id)
                        self.running[app_id] = self.spawn(app_command(app, self.guard and self.guard.web()) + (link if isinstance(link, list) else [link] if link else []), env)
                        self.given[app_id] = env
                        self.started[app_id] = now
                        self.seen.pop(app_id, None)
                    elif link:  # it passes the link to the copy that is already running
                        self.helper([a for a in app_command(app) if app.get("internal") or not a.startswith("-")] + [link])
                    elif own == [] and "url" not in app and now - self.started.get(app_id, now) > 20:
                        self.helper(app_command(app))  # running without a window, like Steam in the tray: this makes it open one
                        self.started[app_id] = now
                        self.seen.pop(app_id, None)
                except (OSError, KeyError) as err:
                    log(f"{app_id}: {err!r}")
                    return {"error": FULL if full(err) else f"{app['name']} isn't installed."}
                self.front = app_id
            plan = self.plan_front()
        self.changed()
        self.nudge.set()
        self.arrange(plan)
        return told

    def home(self):
        with self.lock:
            # last: what holding View + Menu closes. Nothing, if the home screen was already in front
            self.last, self.front = self.front, None
            if self.demo:
                return {"ok": True}
            table = process_table() if self.running else {}
            pids = {i: self.pids(i, table) for i in self.running}
            keep = set().union(*(p for i, p in pids.items() if self.apps[i].get("background")))
            match = "|".join(f"(?:{self.apps[i]['match']})" for i in pids if self.apps[i].get("match"))
            plan = self.plan("home", self.home_pid, set().union(*pids.values()), match)
        self.changed()
        if self.last and self.apps[self.last].get("once"):  # such as AirPlay, which should not stay open for others to find
            self.close(self.last)
        if self.last:
            threading.Thread(target=pause_media, args=(keep,), daemon=True).start()
        self.arrange(plan)
        return {"ok": True}

    def close(self, app_id):
        with self.lock:
            if self.demo or app_id not in self.running:
                return {"ok": True}
            if app_id in self.closing:
                self.closing[app_id] = False
                return {"ok": True}
            app, proc, steps = self.apps[app_id], self.running[app_id], [(6, signal.SIGKILL)]
            if app.get("quit"):
                try:
                    self.helper(app["quit"])
                    steps = [(30, signal.SIGTERM), (10, signal.SIGKILL)]  # it may be saving a game to the cloud
                except OSError:
                    self.signal(app_id, signal.SIGTERM)
            elif self.pids(app_id):
                self.signal(app_id, signal.SIGTERM)
            else:  # the window belongs to a copy that we didn't start
                threading.Thread(target=kwin, args=("close", self.home_pid, (), app.get("match", "")), daemon=True).start()
                return {"ok": True}
            self.closing[app_id] = False

        def push():
            with self.lock:
                if self.running.get(app_id) is proc:
                    self.signal(app_id, steps.pop(0)[1])
                    if steps:
                        later()

        def later():
            t = threading.Timer(steps[0][0], push)
            t.daemon = True
            t.start()
        later()
        return {"ok": True}

    def open_names(self):
        with self.lock:
            return [self.apps[i]["name"] for i in dict.fromkeys([*self.running, *([self.front] if self.front else [])]) if i not in self.closing]

    def close_all(self):
        with self.lock:
            ids, front = [i for i in self.running if self.closing.get(i) is not False], self.front
        if front:
            self.home()
        for i in ids:
            self.close(i)

    def signal(self, app_id, sig):
        for pid in self.pids(app_id):
            try:
                os.kill(pid, sig)
            except OSError:
                pass

    # ---------- noticing what happened ----------
    def alive(self, app_id, proc, now):
        if proc.poll() is None:  # the usual case, and it costs nothing
            return True
        app = self.apps[app_id]
        if "url" in app:
            self.signal(app_id, signal.SIGKILL)  # Chrome has closed; whatever it left behind is of no use
            return False
        pids = self.pids(app_id)
        own = self.own(app_id, pids)
        if own is None:
            return bool(pids)
        if own:  # possibly of a copy that was already open, which ours handed over to
            self.seen[app_id] = now
            return True
        if app_id in self.seen:
            return bool(pids) and now - self.seen[app_id] < 3
        return bool(pids or (app.get("match") and not proc.returncode)) and now - self.started.get(app_id, now) < 10

    def strayed(self, now):
        """Whether the app that should be in front has no window, or the person switched to the home screen some other way"""
        i = self.front
        if self.windows is None or i in self.closing:
            return False
        away = now - self.home_at if self.home_at else 0
        if self.apps[i].get("action") == "desktop":
            return away > 2
        if i not in self.running:
            return False
        if self.own(i):
            self.seen[i] = now
            return away > 3
        if i in self.seen:  # not at once: Steam and some games close one window before they open the next
            return now - self.seen[i] > 8
        if now - self.started.get(i, now) > 60 and not self.apps[i].get("patient"):
            self.error = f"{self.apps[i]['name']} is taking very long to open. Try again in a moment."
            return True
        return False

    def check(self):
        """Notice apps that closed, and return home if one was in front"""
        now, leave, again = time.monotonic(), False, None
        with self.lock:
            for app_id, proc in list(self.running.items()):
                if self.alive(app_id, proc, now):
                    continue
                code, reopen = proc.poll(), self.closing.pop(app_id, None)
                del self.running[app_id]
                seen, app = self.seen.pop(app_id, None), self.apps[app_id]
                if self.front != app_id:
                    continue
                if reopen:
                    again = app_id
                    continue
                leave = True
                if reopen is not None or code in (-signal.SIGHUP, -signal.SIGINT, -signal.SIGTERM):  # it was asked to stop
                    continue
                if code:
                    self.error = f"{app['name']} stopped unexpectedly."
                elif seen is None and self.windows is not None and "url" not in app and not app.get("patient"):
                    self.error = f"{app['name']} closed before it opened. Try again, or restart the PC if it keeps happening."
            if self.front and not again:
                leave = leave or self.strayed(now)
        if again:
            told = self.open(again, self.later.pop(again, ""))
            if "error" in told:
                self.error, leave = told["error"], True
        if leave:
            self.home()
        if self.guard:
            self.guard.tick()

    def watch(self):
        while True:
            self.nudge.wait(1 if self.running or self.front else 60)
            self.nudge.clear()
            try:
                self.check()
                self.trim_log()
            except Exception as err:
                log(f"check failed: {err!r}")
                time.sleep(1)

    # ---------- power and controller ----------
    def screen(self, on):
        self.screen_off = not on
        self.changed()
        threading.Thread(target=self.switch, daemon=True).start()

    def switch(self):
        with self.dpms:  # one at a time, and always to what is wanted last, so waking the TV at once can't leave it dark
            quiet("kscreen-doctor", "--dpms", "off" if self.screen_off else "on")

    def power(self, action):
        if self.guard and self.guard.limited and action != "screen-off":
            return {"error": "That isn't part of this profile."}
        if self.demo:
            return {"demo": True}
        if action == "screen-off":
            self.screen(False)
            return {"ok": True}
        cmd = {"restart": "reboot", "shutdown": "poweroff"}.get(action)
        if not cmd:
            return {"error": "Unknown action."}
        try:
            r = subprocess.run(["systemctl", "--no-ask-password", cmd], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"{cmd}: {err}")
            return {"error": "Linux didn't respond. Try again."}
        if r.returncode:
            log(r.stderr)
            return {"error": "Linux refused, usually because someone is connected over SSH. Disconnect them and try again."}
        return {"ok": True}

    def wake(self):
        if self.screen_off:
            self.screen(True)

    def pad_action(self, name):
        if name == "wake":
            self.wake()
        elif name == "home" or (name == "guide" and self.front and self.pad_mode() != "native"):
            self.home()
        elif name == "close" and self.last:
            self.close(self.last)

    def state(self):
        with self.lock:
            return {"front": self.front, "running": list(self.running), "error": self.error, "demo": self.demo}


# ---------- server stats ----------

class Stats:
    def __init__(self, demo):
        self.demo, self.prev, self.cpu = demo, None, 0
        self.lock = threading.Lock()

    def read(self):
        with self.lock:
            if self.demo:
                return {"cpu": 12, "mem_used": 6.6, "mem_total": 16, "disks": [{"name": "System", "used": 580, "total": 1000}],
                        "temps": {"CPU": 48, "GPU": 41}, "uptime": 356400, "address": "192.168.1.20", "jellyfin": True, "demo": True,
                        "apps": [{"name": "Home Assistant", "port": 8123, "up": True}, {"name": "Navidrome", "port": 4533, "up": True}]}
            total_idle = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:9]]
            now = (sum(total_idle), total_idle[3] + total_idle[4])
            if self.prev and now[0] > self.prev[0]:
                self.cpu = round(100 * (1 - (now[1] - self.prev[1]) / (now[0] - self.prev[0])))
            self.prev = now
            mem = {k: int(v.split()[0]) for k, v in (l.split(":") for l in Path("/proc/meminfo").read_text().splitlines())}
            return {"cpu": self.cpu, "mem_used": round((mem["MemTotal"] - mem["MemAvailable"]) / 2**20, 1),
                    "mem_total": round(mem["MemTotal"] / 2**20, 1), "disks": self.disks(), "temps": temps(),
                    "uptime": int(float(Path("/proc/uptime").read_text().split()[0])), "address": self.address(),
                    "jellyfin": self.jellyfin(), "apps": self.apps()}

    @staticmethod
    def apps(root=None):
        """What apps.sh added, and whether it answers"""
        out = []
        for f in sorted((root or Path("/srv/duskbox")).glob("*/duskbox.json")):
            try:
                app = json.loads(f.read_text())
                port = int(app["port"])
                try:
                    socket.create_connection(("127.0.0.1", port), 0.3).close()
                    up = True
                except OSError:
                    up = False
                out.append({"name": str(app["name"])[:40], "port": port, "up": up})
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return out

    @staticmethod
    def disks():
        return [{"name": d["name"], "used": d["used"] // 10**9, "total": d["total"] // 10**9} for d in disks()][:5]

    @staticmethod
    def address():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.0.2.1", 9))  # picks a route; UDP connect sends nothing
                return s.getsockname()[0]
        except OSError:
            return ""

    @staticmethod
    def jellyfin():
        try:
            with urllib.request.urlopen("http://127.0.0.1:8096/health", timeout=1) as r:
                return r.status == 200
        except (OSError, http.client.HTTPException):  # the second is half an answer, while it starts
            return False


# ---------- web ----------

FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/features.js": ("features.js", "text/javascript; charset=utf-8"),
         "/alerts.js": ("alerts.js", "text/javascript; charset=utf-8"), "/profiles.js": ("profiles.js", "text/javascript; charset=utf-8"), "/storage.js": ("storage.js", "text/javascript; charset=utf-8"), "/ambient.js": ("ambient.js", "text/javascript; charset=utf-8"),
         "/homepage.js": ("homepage.js", "text/javascript; charset=utf-8"), "/games.js": ("games.js", "text/javascript; charset=utf-8"),
         "/comfort.js": ("comfort.js", "text/javascript; charset=utf-8"), "/logo.svg": ("logo.svg", "image/svg+xml"), "/languages.js": ("languages.js", "text/javascript; charset=utf-8"),
         **{f"/languages/{f.name}": (f"languages/{f.name}", "application/json") for f in (HERE / "languages").glob("*.json")}}


def languages():
    """The languages there are, each by its own name. A file with a mistake in it is left out"""
    found = {"en": "English"}
    for f in sorted((HERE / "languages").glob("*.json")):
        try:
            name = json.loads(f.read_text(encoding="utf-8")).get("_name")
            found.update({f.stem: str(name)} if name else {})
        except (OSError, ValueError, AttributeError) as err:
            log(f"{f} has a mistake, so this language is left out: {err}")
    return found


def make_handler(hub, stats, port, extras, remote):
    ready = {}  # installing an update replaces the files, but this process stays the old version until it restarts
    if not hub.demo:
        ready = {path: (HERE / name).read_bytes() for path, (name, _) in FILES.items()}
        ready["index"] = json.dumps(languages()).encode()
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        timeout = 60  # for connections that Chrome opens but never uses

        def log_message(self, *a):
            pass

        def allowed(self):
            """Only our own page may talk to us, not websites open in a browser on this PC"""
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts or (origin and origin.removeprefix("http://") not in hosts):
                return False
            # Chrome says so itself when a website puts one of our addresses in its page
            if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and not self.path.startswith("/controller/"):
                return False
            return self.command == "GET" or self.headers.get("X-Duskbox") == "1"

        def safely(self, work):
            """Every question gets an answer, also when something breaks"""
            self.answered = False
            try:
                work()
            except Exception as err:
                if self.answered:  # the page was closed or reloaded meanwhile
                    return
                log(f"{self.command} {self.path.split('?')[0]}: {err!r}")
                self.reply({"error": FULL if full(err) else "Something went wrong. Try again."}, 500)

        def do_GET(self):
            self.safely(self.get)

        def do_POST(self):
            self.safely(self.post)

        def reply(self, body, code=200, kind="application/json"):
            self.answered = True
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def get(self):
            if not self.allowed():
                return self.reply({"error": "forbidden"}, 403)
            page = self.path.split("?")[0]
            if page == "/languages/index.json":
                return self.reply(ready.get("index") or languages())
            if page in FILES:
                name, kind = FILES[page]
                return self.reply(ready.get(page) or (HERE / name).read_bytes(), kind=kind)
            name = self.path.split("?")[0].removeprefix("/controller/")
            if name in ("update.xml", "duskbox.crx") and (DATA / "controller" / name).exists():
                return self.reply((DATA / "controller" / name).read_bytes(),
                                  kind="text/xml" if name == "update.xml" else "application/x-chrome-extension")
            if self.path == "/api/apps":
                keys = ("id", "name", "sub", "icon", "bg", "fg", "action", "more", "img")
                return self.reply([{k: a[k] for k in keys if k in a} for a in extras.apps()])
            if self.path == "/api/state":
                return self.reply({**hub.state(), "profile": extras.profiles.state()})
            if self.path == "/api/stats" and extras.profiles.allows("stats"):
                return self.reply(stats.read())
            url = urllib.parse.urlsplit(self.path)
            if url.path.startswith("/api/"):
                got = extras.get(url.path[5:], urllib.parse.parse_qs(url.query))
                if isinstance(got, tuple):
                    return self.reply(got[0], 200 if got[0] else 404, got[1])
                if got is not None or url.path[5:] in ("glance", "shelf"):
                    return self.reply(got)
            self.reply({"error": "not found"}, 404)

        def post(self):
            if not self.allowed():
                return self.reply({"error": "forbidden"}, 403)
            try:
                body = json.loads(self.rfile.read(max(0, min(int(self.headers.get("Content-Length") or 0), 4096))) or "{}")
                arg = str(body.get("id") or body.get("action") or "")
                if self.path == "/api/remote":
                    return self.reply(remote.control(arg))
                got = extras.post(self.path.removeprefix("/api/"), body)
                if got is not None:
                    return self.reply(got)
            except (ValueError, AttributeError, TypeError, KeyError):
                return self.reply({"error": "bad request"}, 400)
            act = {"/api/open": lambda: hub.open(arg), "/api/close": lambda: hub.close(arg),
                   "/api/home": hub.home, "/api/power": lambda: hub.power(arg)}.get(self.path)
            self.reply(act()) if act else self.reply({"error": "not found"}, 404)

    return Handler


def keep_home_open(hub):
    """Run the home screen window, and reopen it if it ever closes"""
    wait = 2
    while True:
        started = time.monotonic()
        try:
            proc = hub.spawn(chrome(DATA / "home", "--autoplay-policy=no-user-gesture-required", "--kiosk", f"--app=http://127.0.0.1:{PORT}/"))
        except OSError as err:
            log(f"can't start {CHROME}: {err}")
            time.sleep(30)
            continue
        try:
            hub.home_opened(proc.pid)
        except Exception as err:
            log(f"can't show the home screen: {err!r}")
        proc.wait()
        wait = 2 if time.monotonic() - started > 60 else min(wait * 2, 60)  # don't keep the PC busy if it crashes every time
        log(f"home screen closed, reopening in {wait} s")
        time.sleep(wait)


def main():
    if sys.argv[1:] == ["home"]:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/home", b"{}", {"X-Duskbox": "1"})
        return urllib.request.urlopen(req, timeout=5).read()
    if sys.argv[1:] == ["forget-pin"]:  # "duskbox forget-pin" stops the service first, because it keeps the settings in memory
        return Profiles(Hub({}), Settings(CONFIG.parent / "settings.json")).forget_pin()
    demo = "--demo" in sys.argv
    # Some came later than others, and an update doesn't install programs. Their tile waits until the program is there
    hub = Hub({i: a for i, a in load_apps().items() if demo or shutil.which(a.get("needs", "sh"))}, demo)
    extras = Extras(hub, CONFIG.parent, pause_media)
    remote = Remote(hub, extras, Stats.address)
    extras.address = Stats.address
    web = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(hub, Stats(demo), PORT, extras, remote))
    if extras.settings.get("remote"):
        try:
            remote.start()
        except OSError as err:
            log(f"phone remote: {err}")
    if demo:
        log(f"Duskbox demo: http://127.0.0.1:{PORT}/")
    else:
        import pad
        if "/usr/games" not in os.environ.get("PATH", "").split(":"):  # where Debian puts Steam
            os.environ["PATH"] = os.environ.get("PATH", "/usr/bin:/bin") + ":/usr/games"
        hub.changed = lambda: pad.inject([])
        for target, args in ((bus.listen, (hub.news, hub.no_news, log)), (hub.watch, ()), (keep_home_open, (hub,)),
                             (extras.health.run, ()), (extras.alerts.run, ()), (pad.run, (hub.pad_mode, hub.pad_action, log))):
            threading.Thread(target=target, args=args, daemon=True).start()
    web.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
