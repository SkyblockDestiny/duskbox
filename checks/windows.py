"""Runs the real KDE window manager without a screen and checks that server.py can switch windows.
Usage: dbus-run-session -- python3 checks/windows.py"""
import os, re, subprocess, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
run = tempfile.mkdtemp()
os.environ.update(XDG_RUNTIME_DIR=run, QT_LOGGING_RULES="*.debug=false;js=true;kwin_scripting=true;qml=true", QT_FORCE_STDERR_LOGGING="1", LIBGL_ALWAYS_SOFTWARE="1")
log = open(f"{run}/kwin.log", "w+")
kwin = subprocess.Popen(["kwin_wayland", "--virtual", "--width", "1920", "--height", "1080", "--no-lockscreen", "--socket", "wayland-t"],
                        stdout=log, stderr=log)
import server

for _ in range(40):
    if os.path.exists(f"{run}/wayland-t") and "org.kde.KWin" in server.quiet("busctl", "--user", "list"):
        break
    time.sleep(.5)
os.environ["WAYLAND_DISPLAY"] = "wayland-t"
time.sleep(2)
failed, count = [], 0


def window(title):
    return subprocess.Popen(["foot", "--app-id", title, "sleep", "300"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ask(what):
    """Have KWin print something, and read it back from its log"""
    global count
    count += 1
    p, mark = Path(run, f"ask{count}.js"), f"ANSWER{count}:"
    p.write_text(f'console.error("{mark}" + ({what}) + ";");')
    bus = ["busctl", "--user", "call", "org.kde.KWin"]
    # Never unloaded, so Duskbox's own script also gets tested alongside other people's
    server.quiet(*bus, "/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss", str(p), f"ask{count}")
    server.quiet(*bus, "/Scripting", "org.kde.kwin.Scripting", "start")
    for _ in range(20):
        time.sleep(.1)
        m = re.search(mark + "(.*?);", Path(log.name).read_text())
        if m:
            return m[1]
    return "no answer"


def check(name, got, want):
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"got {got!r}, wanted {want!r}")
    if got != want:
        failed.append(name)


front = "workspace.activeWindow ? workspace.activeWindow.pid : 0"
home = window("home")
time.sleep(2)
hub = server.Hub(server.load_apps())
threading.Thread(target=server.bus.listen, args=(hub.news, hub.no_news, print), daemon=True).start()
time.sleep(1)
hub.home_opened(home.pid)
time.sleep(1)
check("home window is found", ask(front), str(home.pid))
hub.apps = {"a": {"id": "a", "name": "A", "cmd": ["foot", "--app-id", "a", "sleep", "300"], "fullscreen": True},
            "h": {"id": "h", "name": "H", "cmd": ["true"], "match": "^late$"},
            "s": {"id": "s", "name": "S", "cmd": ["sh", "-c", "sleep 3; exec foot --app-id s sleep 300"]},
            "d": {"id": "d", "name": "D", "action": "desktop"}}
hub.open("a")
time.sleep(3)
app = hub.running["a"].pid
check("a new app comes to the front", ask(front), str(app))
check("and is full screen", ask("workspace.activeWindow.fullScreen"), "true")
hub.home()
time.sleep(1)
check("home comes back", ask(front), str(home.pid))
hub.open("a")
time.sleep(1)
check("reopening resumes the same window", ask(front), str(app))
late = window("late")
time.sleep(2)
check("a second window, like a game, comes forward", ask(front), str(late.pid))
check("KWin tells us about the windows", sorted(c for _, c in hub.windows or []), ["a", "late"])
hub.home()
time.sleep(1)
hub.open("h")
for _ in range(4):
    time.sleep(1)
    hub.check()
check("an app that hands over to a copy that was already open stays", (hub.front, ask(front)), ("h", str(late.pid)))
hub.close("h")
time.sleep(2)
hub.check()
time.sleep(1)
check("and can be closed", (hub.front, late.poll() is not None, ask(front)), (None, True, str(home.pid)))
hub.open("s")
time.sleep(1)
hub.home()
time.sleep(4)
check("an app that was still starting doesn't cover the home screen", (len(hub.own("s")), ask(front)), (1, str(home.pid)))
hub.open("a")
time.sleep(1)
home.kill()
home = window("home")
hub.home_opened(home.pid)
time.sleep(2)
check("a home screen that crashed comes back behind the app", (hub.front, ask(front)), ("a", str(app)))
hub.open("d")
time.sleep(1)
check("the desktop is clear", ask("workspace.stackingOrder.filter(w => w.normalWindow && !w.minimized).length"), "0")
hub.home()
time.sleep(1)
check("home returns from the desktop", ask(front), str(home.pid))
hub.open("a")
hub.close("a")
time.sleep(2)
hub.check()
time.sleep(1)
check("closing an app goes home", (hub.front, ask(front)), (None, str(home.pid)))
if failed:
    print(Path(log.name).read_text()[-3000:])
hub.signal("s", 9)
for p in (home, late, kwin):
    p.kill()
sys.exit(bool(failed))
