#!/usr/bin/env python3
"""Duskbox: shows the home screen, opens and closes apps, and brings you back home.

  server.py          run it (the duskbox service does this)
  server.py home     go to the home screen (for a keyboard shortcut)
  server.py --demo   run on any computer without opening anything
"""
import json, os, re, shutil, signal, socket, subprocess, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from extras import Extras, quiet
from remote import Remote

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("DUSKBOX_PORT", 8484))
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "duskbox" / "apps.json"
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "duskbox-data"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
CHROME = "google-chrome-stable"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load_apps():
    for path in (CONFIG, HERE / "apps.json"):
        try:
            apps = json.loads(path.read_text())
            return {a["id"]: a for a in apps if a["name"]}
        except FileNotFoundError:
            continue
        except (ValueError, KeyError, TypeError) as err:
            log(f"{path} has a mistake, using the default apps: {err!r}")
    raise SystemExit("apps.json not found")


# ---------- processes ----------

def process_table():
    """pid -> (parent pid, session id), zombies left out"""
    table = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                state, ppid, _, sid = Path("/proc", d, "stat").read_text().rsplit(")", 1)[1].split()[:4]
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


def app_command(app):
    if "url" not in app:
        return app["cmd"]
    # Each web app gets its own browser profile, so it can be tracked and closed on its own
    cmd = [CHROME, f"--user-data-dir={DATA / 'web' / app['id']}", "--no-first-run", "--no-default-browser-check",
           "--password-store=basic", "--ozone-platform=wayland"]
    cmd.append("--start-maximized" if app.get("windowed") else "--kiosk")
    return cmd + ([app["url"]] if app["url"] else [])


# ---------- windows ----------

KWIN_JS = """
const HOME = %(home)d, PIDS = %(pids)s, MATCH = %(match)s, FULL = %(full)s, MODE = %(mode)s;
const isHome = w => w.pid === HOME;
const isApp = w => !isHome(w) && (PIDS.includes(w.pid) || (MATCH && new RegExp(MATCH, "i").test(String(w.resourceClass))));
let first = true;
function show(w) {
  w.minimized = false;
  if (!isHome(w) && FULL && first && w.fullScreenable) w.fullScreen = true;
  if (!isHome(w)) first = false;
  workspace.activeWindow = w;
}
const all = workspace.stackingOrder.filter(w => w.normalWindow);
if (MODE === "home") {
  all.filter(isHome).forEach(show);
  workspace.windowAdded.connect(w => { if (isHome(w)) show(w); });
} else if (MODE === "desktop") {
  all.forEach(w => { w.minimized = true; });
} else {
  const open = all.filter(isApp);
  if (open.length) show(open[open.length - 1]);
  // Bring new windows to the front, or they would open hidden behind the home screen
  workspace.windowAdded.connect(w => { if (w.normalWindow && !isHome(w)) show(w); });
}
"""


def kwin(mode, home=0, pids=(), match="", full=False):
    js = KWIN_JS % {"home": home, "pids": json.dumps(sorted(pids)), "match": json.dumps(match),
                    "full": json.dumps(bool(full)), "mode": json.dumps(mode)}
    path = RUNTIME / "duskbox-kwin.js"
    path.write_text(js)
    bus = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    quiet(*bus, "unloadScript", "s", "duskbox")
    for _ in range(5):
        out = quiet(*bus, "loadScript", "ss", str(path), "duskbox")
        if out != "i -1":
            break
        time.sleep(.05)  # -1: the old one is still being unloaded
    if not re.fullmatch(r"i \d+", out):
        log(f"KWin did not load the window script (it said {out!r})")
        return
    # Not /Scripting/Script<n>: KWin reuses those numbers, so with other scripts loaded it can name the wrong one
    quiet(*bus, "start")


def pause_media(keep):
    """Pause whatever is playing, except in apps marked "background" """
    for player in quiet("playerctl", "-l").splitlines():
        m = re.search(r"instance(\d+)$", player)
        if not (m and int(m[1]) in keep):
            quiet("playerctl", "-p", player, "pause")


# ---------- state ----------

class Hub:
    def __init__(self, apps, demo=False):
        self.apps, self.demo = apps, demo
        self.lock = threading.RLock()
        self.running = {}  # id -> Popen
        self.front = self.last = None
        self.home_pid = 0
        self.error = ""
        self.screen_off = False

    def pad_mode(self):
        return self.apps[self.front].get("pad", "native") if self.front else "native"

    def pids(self, app_id, table=None):
        proc = self.running.get(app_id)
        return family(proc.pid, table if table is not None else process_table()) if proc else set()

    def spawn(self, cmd):
        DATA.mkdir(parents=True, exist_ok=True)
        with open(DATA / "apps.log", "ab") as out:
            return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                    start_new_session=True, cwd=Path.home())

    def open(self, app_id):
        with self.lock:
            app = self.apps.get(app_id)
            if not app:
                return {"error": "That app isn't set up."}
            if self.demo:
                return {"demo": True}
            self.error = ""
            if app.get("action") == "desktop":
                self.front = self.last = app_id
                kwin("desktop", self.home_pid)
                return {"ok": True}
            pids = self.pids(app_id)
            if not pids:
                try:
                    self.running[app_id] = self.spawn(app_command(app))
                except (OSError, KeyError) as err:
                    log(f"{app_id}: {err!r}")
                    return {"error": f"{app['name']} isn't installed."}
                pids = {self.running[app_id].pid}
            self.front = self.last = app_id
            kwin("app", self.home_pid, pids, app.get("match", ""), app.get("fullscreen"))
            return {"ok": True}

    def home(self):
        with self.lock:
            was, self.front = self.front, None
            if not self.demo:
                kwin("home", self.home_pid)
                if was:
                    table = process_table()
                    keep = set()
                    for i in self.running:
                        if self.apps[i].get("background"):
                            keep |= self.pids(i, table)
                    threading.Thread(target=pause_media, args=(keep,), daemon=True).start()
        return {"ok": True}

    def close(self, app_id):
        with self.lock:
            if self.demo or app_id not in self.running:
                return {"ok": True}
            if self.apps[app_id].get("quit"):
                try:
                    self.spawn(self.apps[app_id]["quit"])
                    return {"ok": True}
                except OSError:
                    pass
            self.signal(app_id, signal.SIGTERM)
            proc = self.running[app_id]

        def force():
            with self.lock:
                if self.running.get(app_id) is proc:
                    self.signal(app_id, signal.SIGKILL)
        threading.Timer(6, force).start()
        return {"ok": True}

    def signal(self, app_id, sig):
        for pid in self.pids(app_id):
            try:
                os.kill(pid, sig)
            except OSError:
                pass

    def check(self):
        """Notice apps that closed, and return home if one was in front"""
        with self.lock:
            table, gone_home = process_table(), False
            for app_id, proc in list(self.running.items()):
                code = proc.poll()
                if not self.pids(app_id, table):
                    del self.running[app_id]
                    if self.front == app_id:
                        gone_home = True
                        if code and code > 0:
                            self.error = f"{self.apps[app_id]['name']} stopped unexpectedly."
            if gone_home:
                self.home()

    def power(self, action):
        if self.demo:
            return {"demo": True}
        if action == "screen-off":
            self.screen_off = True
            subprocess.Popen(["kscreen-doctor", "--dpms", "off"])
            return {"ok": True}
        cmd = {"restart": "reboot", "shutdown": "poweroff"}.get(action)
        if not cmd:
            return {"error": "Unknown action."}
        r = subprocess.run(["systemctl", "--no-ask-password", cmd], capture_output=True, text=True)
        if r.returncode:
            log(r.stderr)
            return {"error": "Linux refused, usually because someone is connected over SSH. Disconnect them and try again."}
        return {"ok": True}

    def wake(self):
        if self.screen_off:
            self.screen_off = False
            subprocess.Popen(["kscreen-doctor", "--dpms", "on"])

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
                        "temps": {"CPU": 48, "GPU": 41}, "uptime": 356400, "address": "192.168.1.20", "jellyfin": True, "demo": True}
            total_idle = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:9]]
            now = (sum(total_idle), total_idle[3] + total_idle[4])
            if self.prev and now[0] > self.prev[0]:
                self.cpu = round(100 * (1 - (now[1] - self.prev[1]) / (now[0] - self.prev[0])))
            self.prev = now
            mem = {k: int(v.split()[0]) for k, v in (l.split(":") for l in Path("/proc/meminfo").read_text().splitlines())}
            return {"cpu": self.cpu, "mem_used": round((mem["MemTotal"] - mem["MemAvailable"]) / 2**20, 1),
                    "mem_total": round(mem["MemTotal"] / 2**20, 1), "disks": self.disks(), "temps": self.temps(),
                    "uptime": int(float(Path("/proc/uptime").read_text().split()[0])), "address": self.address(),
                    "jellyfin": self.jellyfin()}

    @staticmethod
    def disks():
        out, seen = [], set()
        for line in Path("/proc/mounts").read_text().splitlines():
            dev, mount = line.split()[:2]
            mount = mount.replace("\\040", " ")
            if not dev.startswith("/dev/") or dev.startswith("/dev/loop") or dev in seen or mount.startswith("/boot"):
                continue
            seen.add(dev)
            try:
                u = shutil.disk_usage(mount)
            except OSError:
                continue
            out.append({"name": "System" if mount == "/" else Path(mount).name, "used": u.used // 10**9, "total": u.total // 10**9})
        return out[:5]

    @staticmethod
    def temps():
        t = {}
        for h in Path("/sys/class/hwmon").glob("hwmon*"):
            try:
                if (h / "name").read_text().strip() in ("k10temp", "coretemp"):
                    t["CPU"] = int((h / "temp1_input").read_text()) // 1000
            except (OSError, ValueError):
                pass
        gpu = quiet("nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader", timeout=3)
        if gpu.isdigit():
            t["GPU"] = int(gpu)
        return t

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
        except OSError:
            return False


# ---------- web ----------

FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/features.js": ("features.js", "text/javascript; charset=utf-8"),
         "/logo.svg": ("logo.svg", "image/svg+xml")}


def make_handler(hub, stats, port, extras, remote):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def allowed(self):
            """Only our own page may talk to us, not websites open in a browser on this PC"""
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts or (origin and origin.removeprefix("http://") not in hosts):
                return False
            return self.command == "GET" or self.headers.get("X-Duskbox") == "1"

        def reply(self, body, code=200, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.allowed():
                return self.reply({"error": "forbidden"}, 403)
            if self.path in FILES:
                name, kind = FILES[self.path]
                return self.reply((HERE / name).read_bytes(), kind=kind)
            name = self.path.split("?")[0].removeprefix("/controller/")
            if name in ("update.xml", "duskbox.crx") and (DATA / "controller" / name).exists():
                return self.reply((DATA / "controller" / name).read_bytes(),
                                  kind="text/xml" if name == "update.xml" else "application/x-chrome-extension")
            if self.path == "/api/apps":
                keys = ("id", "name", "sub", "icon", "bg", "fg", "action", "more")
                return self.reply([{k: a[k] for k in keys if k in a} for a in extras.apps()])
            if self.path == "/api/state":
                return self.reply(hub.state())
            if self.path == "/api/stats":
                return self.reply(stats.read())
            url = urllib.parse.urlsplit(self.path)
            if url.path.startswith("/api/"):
                got = extras.get(url.path[5:], urllib.parse.parse_qs(url.query))
                if isinstance(got, tuple):
                    return self.reply(got[0], 200 if got[0] else 404, got[1])
                if got is not None or url.path[5:] in ("glance", "shelf"):
                    return self.reply(got)
            self.reply({"error": "not found"}, 404)

        def do_POST(self):
            if not self.allowed():
                return self.reply({"error": "forbidden"}, 403)
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 4096)) or "{}")
                arg = body.get("id") or body.get("action")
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
    cmd = [CHROME, f"--user-data-dir={DATA / 'home'}", "--no-first-run", "--no-default-browser-check", "--password-store=basic",
           "--ozone-platform=wayland", "--autoplay-policy=no-user-gesture-required", "--kiosk", f"--app=http://127.0.0.1:{PORT}/"]
    while True:
        try:
            proc = hub.spawn(cmd)
        except OSError as err:
            log(f"can't start {CHROME}: {err}")
            time.sleep(30)
            continue
        hub.home_pid = proc.pid
        if not hub.front:
            hub.home()
        proc.wait()
        log("home screen closed, reopening")
        time.sleep(2)


def main():
    if sys.argv[1:] == ["home"]:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/home", b"{}", {"X-Duskbox": "1"})
        return urllib.request.urlopen(req, timeout=5).read()
    demo = "--demo" in sys.argv
    hub = Hub(load_apps(), demo)
    extras = Extras(hub, CONFIG.parent, pause_media)
    remote = Remote(hub, extras, Stats.address)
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

        def watch():
            while True:
                time.sleep(1)
                try:
                    hub.check()
                except Exception as err:
                    log(f"check failed: {err!r}")
        for target, args in ((watch, ()), (keep_home_open, (hub,)), (pad.run, (hub.pad_mode, hub.pad_action, log))):
            threading.Thread(target=target, args=args, daemon=True).start()
    web.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
