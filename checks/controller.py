"""Plugs a make-believe Xbox controller into Linux and checks what pad.py does with it. Needs root and /dev/uinput."""
import sys, threading, time
from pathlib import Path
from select import select

sys.path.insert(0, str(Path(__file__).parent.parent))
import evdev
from evdev import AbsInfo, UInput, ecodes as e
import pad

mode, acts = ["native"], []
stick = AbsInfo(0, -32768, 32767, 16, 128, 0)
hat = AbsInfo(0, -1, 1, 0, 0, 0)
xbox = UInput({e.EV_KEY: [pad.A, pad.B, pad.X, pad.Y, pad.LB, pad.RB, pad.SELECT, pad.START, pad.GUIDE, pad.RIGHT_STICK],
               e.EV_ABS: [(pad.LX, stick), (pad.LY, stick), (pad.RX, stick), (pad.RY, stick), (pad.HATX, hat), (pad.HATY, hat)]},
              name="Pretend controller", vendor=0x045E, product=0x02EA)
threading.Thread(target=pad.run, args=(lambda: mode[0], acts.append, print), daemon=True).start()
time.sleep(3)
out = next(evdev.InputDevice(p) for p in evdev.list_devices() if evdev.InputDevice(p).name == "Duskbox virtual input")


def use(name):
    """What the hub does when another app comes to the front"""
    mode[0] = name
    pad.inject([])
    time.sleep(.3)


def got(seconds=.5):
    seen, end = [], time.time() + seconds
    while time.time() < end:
        if select([out], [], [], .05)[0]:
            seen += [(e.bytype[v.type][v.code], v.value) for v in out.read() if v.type in (e.EV_KEY, e.EV_REL)]
    return [(n[0] if isinstance(n, (list, tuple)) else n, v) for n, v in seen]


def press(*codes, hold=.1):
    for down in (1, 0):
        for c in codes:
            xbox.write(e.EV_KEY, c, down)
        xbox.syn()
        time.sleep(hold if down else .1)


def tilt(axis, value):
    xbox.write(e.EV_ABS, axis, value)
    xbox.syn()


def check(name, result, want):
    ok = want(result) if callable(want) else result == want
    print("ok  " if ok else "FAIL", name, result if not ok else "")
    failed.append(name) if not ok else None


failed = []
press(pad.A)
check("games get the controller untouched", got(), [])
use("keys")
press(pad.A)
check("A is Enter", got(), [("KEY_ENTER", 1), ("KEY_ENTER", 0)])
tilt(pad.HATX, 1), time.sleep(.1), tilt(pad.HATX, 0)
check("D-pad is arrows", got(), [("KEY_RIGHT", 1), ("KEY_RIGHT", 0)])
use("web")
press(pad.Y)
check("Y opens the keyboard", got(), [("KEY_COMPOSE", 1), ("KEY_COMPOSE", 0)])
tilt(pad.RX, 32767), time.sleep(.3), tilt(pad.RX, 0)
check("right stick moves the pointer", got(), lambda r: sum(v for n, v in r if n == "REL_X") > 200)
press(pad.SELECT, pad.START, hold=.9)
check("View + Menu goes home", [a for a in acts if a != "wake"], ["home"])
got()
pad.inject(pad.typing("Hi"))
check("phone typing", got(), [("KEY_LEFTSHIFT", 1), ("KEY_H", 1), ("KEY_H", 0), ("KEY_LEFTSHIFT", 0), ("KEY_I", 1), ("KEY_I", 0)])
use("mouse")
tilt(pad.RY, 32767), time.sleep(.3), tilt(pad.RY, 0)
check("right stick scrolls", got(), lambda r: sum(v for n, v in r if n == "REL_WHEEL_HI_RES") < -120 and any(n == "REL_WHEEL" for n, v in r))
tilt(pad.RX, 32767), time.sleep(.3), tilt(pad.RX, 0)
check("and sideways", got(), lambda r: sum(v for n, v in r if n == "REL_HWHEEL_HI_RES") > 120)
press(pad.B)
check("B goes back when let go", got(), [("KEY_BACK", 1), ("KEY_BACK", 0)])
acts.clear()
press(pad.B, hold=.9)
check("holding B goes home and does nothing else", (got(), acts), ([], ["home"]))

tilt(pad.HATX, 1)
time.sleep(.1)
got(.2)
use("native")
check("leaving an app lets go of its keys", got(), [("KEY_RIGHT", 0)])
tilt(pad.HATX, 0)
game = next(evdev.InputDevice(p) for p in evdev.list_devices() if evdev.InputDevice(p).name == "Pretend controller")
seen = 0
for i in range(1, 200):
    tilt(pad.LX, i * 100)
    if select([game], [], [], .5)[0]:  # read as we go: Linux only keeps the last few dozen
        seen += sum(v.type == e.EV_ABS for v in game.read())
check("a game sees every stick movement", seen, 199)
check("none of it reaches the apps' keyboard and mouse", got(), [])
tilt(pad.LX, 32767)
use("keys")
check("a stick held while switching does nothing", got(), [])
tilt(pad.LX, 0), time.sleep(.1), tilt(pad.LX, 32767), time.sleep(.1), tilt(pad.LX, 0)
check("until it was let go", got(), [("KEY_RIGHT", 1), ("KEY_RIGHT", 0)])

xbox.write(e.EV_KEY, pad.A, 1)
xbox.syn()
time.sleep(.2)
xbox.close()
check("a controller that dies mid-press lets go", got(), [("KEY_ENTER", 1), ("KEY_ENTER", 0)])
again = UInput({e.EV_KEY: [pad.A, pad.B], e.EV_ABS: [(pad.LX, stick), (pad.LY, stick)]}, name="Pretend controller 2", vendor=0x045E, product=0x02EA)
time.sleep(5)
again.write(e.EV_KEY, pad.A, 1), again.syn(), time.sleep(.1), again.write(e.EV_KEY, pad.A, 0), again.syn()
check("and works again when it is back", got(), [("KEY_ENTER", 1), ("KEY_ENTER", 0)])
sys.exit(bool(failed))
