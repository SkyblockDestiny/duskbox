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
mode[0] = "keys"
time.sleep(.5)
press(pad.A)
check("A is Enter", got(), [("KEY_ENTER", 1), ("KEY_ENTER", 0)])
tilt(pad.HATX, 1), time.sleep(.1), tilt(pad.HATX, 0)
check("D-pad is arrows", got(), [("KEY_RIGHT", 1), ("KEY_RIGHT", 0)])
mode[0] = "web"
time.sleep(.5)
press(pad.Y)
check("Y opens the keyboard", got(), [("KEY_COMPOSE", 1), ("KEY_COMPOSE", 0)])
tilt(pad.RX, 32767), time.sleep(.3), tilt(pad.RX, 0)
check("right stick moves the pointer", got(), lambda r: sum(v for n, v in r if n == "REL_X") > 200)
press(pad.SELECT, pad.START, hold=.9)
check("View + Menu goes home", [a for a in acts if a != "wake"], ["home"])
got()
pad.inject(pad.typing("Hi"))
check("phone typing", got(), [("KEY_LEFTSHIFT", 1), ("KEY_H", 1), ("KEY_H", 0), ("KEY_LEFTSHIFT", 0), ("KEY_I", 1), ("KEY_I", 0)])
sys.exit(bool(failed))
