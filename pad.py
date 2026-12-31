"""Controller support outside the home screen.

Hold View + Menu (Select + Start) for half a second: go home. Keep holding: close the app.
The Guide / PS button also goes home, except in "native" apps such as Steam, which use it.

An app's "pad" setting in apps.json picks what the controller does while that app is open:
  native  leave the controller alone (games)
  keys    D-pad or left stick = arrows, A = Enter, B = Escape, X = Space
  web     for websites, with the Duskbox extension: like keys, plus Y = on-screen keyboard,
          LB / RB = page up / down, right stick = pointer, press it = click
  mouse   left stick = pointer, right stick = scroll both ways, D-pad = arrows, A = click, B = back,
          X = right click, Y = Space, LB / RB = page up / down
In all of these except native, holding B goes home. B itself acts when let go, so that a held B doesn't also go back.
"""
import ctypes, math, os, queue, struct, threading, time

A, B, X, Y = 304, 305, 307, 308
LB, RB, RIGHT_STICK = 310, 311, 318
SELECT, START, GUIDE = 314, 315, 316
OLD_XBOX = {158: SELECT, 172: GUIDE}  # Xbox controllers with old firmware send these as keyboard keys over Bluetooth
DPAD = {544: "UP", 545: "DOWN", 546: "LEFT", 547: "RIGHT"}
LX, LY, Z, RX, RY, RZ, GAS, BRAKE, HATX, HATY = 0, 1, 2, 3, 4, 5, 9, 10, 16, 17
HOME_AFTER, CLOSE_AFTER, BACK_HOLD = 0.5, 2.5, 0.6
POINTER_SPEED, SCROLL_SPEED = 1500, 14  # pixels and notches per second at full tilt
SMOOTH = 120  # Linux counts fine scrolling in 120ths of a notch
LOOSE = ("native", "off")  # modes that leave the controller alone; "off" also turns the screen back on at a touch


# US keyboard positions, for text typed on the phone remote
PLAIN = {" ": "SPACE", "\n": "ENTER", "-": "MINUS", "=": "EQUAL", "[": "LEFTBRACE", "]": "RIGHTBRACE", ";": "SEMICOLON", "'": "APOSTROPHE",
         "`": "GRAVE", "\\": "BACKSLASH", ",": "COMMA", ".": "DOT", "/": "SLASH", **{c: c.upper() for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
SHIFTED = dict(zip('_+{}:"~|<>?!@#$%^&*()ABCDEFGHIJKLMNOPQRSTUVWXYZ', "-=[];'`\\,./1234567890abcdefghijklmnopqrstuvwxyz"))
_waiting, _pipe = queue.SimpleQueue(), None


def typing(text):
    """Key presses for text; characters that a US keyboard lacks are skipped"""
    out = []
    for c in text:
        base = SHIFTED.get(c, c)
        if base in PLAIN:
            tap = ("tap", "KEY_" + PLAIN[base])
            out += [("key", "KEY_LEFTSHIFT", 1), tap, ("key", "KEY_LEFTSHIFT", 0)] if c in SHIFTED else [tap]
    return out


def inject(actions):
    """Called by the phone remote: press keys or move the pointer as if from a controller"""
    if not _pipe:
        return  # controller support isn't running, so nobody would ever pick these up
    _waiting.put(actions)
    try:
        os.write(_pipe[1], b"x")
    except BlockingIOError:
        pass  # full, so it is about to wake up anyway


def curve(v):
    """Ignore stick drift near the centre and give fine control before full speed."""
    m = (abs(v) - 0.15) / 0.85
    return 0 if m <= 0 else min(m, 1) ** 2 * (1 if v > 0 else -1)


def tilt(x, y):
    """A stick's direction and speed. Judging both axes together keeps diagonals straight and as fast as the rest."""
    m = math.hypot(x, y)
    k = curve(min(m, 1)) / m if m else 0
    return x * k, y * k


class Mapper:
    """Pure logic, so it can be tested without a controller. Methods return a list of actions."""

    def __init__(self):
        self.held, self.stale, self.down = set(), set(), set()
        self.axes = {}
        self.stick = {}
        self.mode = "native"
        self.combo_at, self.combo_stage = None, 0
        self.back_at = None  # when B went down
        self.carry = [0.0] * 4

    def set_mode(self, mode):
        if mode == self.mode:
            return []
        # A button still held from before the switch must not act in the new app
        self.stale = self.held | ({"axes"} if any(abs(v) >= 0.3 for v in self.axes.values()) else set())
        self.mode, self.back_at = mode, None
        return self.sync()

    def button(self, code, pressed, now):
        out = []
        if pressed:
            self.held.add(code)
            if code == GUIDE:
                out.append(("guide",))
            if code == B and self.mode not in LOOSE:
                self.back_at = now
        else:
            if code == B and self.back_at is not None:
                self.back_at = None
                out.append(("tap", "KEY_BACK" if self.mode == "mouse" else "KEY_ESC"))
            self.held.discard(code)
            self.stale.discard(code)
        if {SELECT, START} <= self.held:
            if self.combo_at is None:
                self.combo_at, self.combo_stage = now, 0
        else:
            self.combo_at = None
        return out + self.sync()

    def axis(self, code, value):
        self.axes[code] = value
        if all(abs(v) < 0.3 for v in self.axes.values()):
            self.stale.discard("axes")
        return self.sync()

    @property
    def idle(self):
        return not self.held and all(abs(v) < 0.3 for v in self.axes.values())

    @property
    def busy(self):
        """True while time-based work (pointer movement, a held combo) needs frequent ticks."""
        return self.combo_at is not None or self.back_at is not None or any(self._speeds())

    def _dirs(self):
        d = {DPAD[c] for c in self.held - self.stale if c in DPAD}
        if "axes" in self.stale:
            return d
        axes = [(HATX, "LEFT", "RIGHT"), (HATY, "UP", "DOWN")]
        if self.mode in ("keys", "web"):
            axes += [(LX, "LEFT", "RIGHT"), (LY, "UP", "DOWN")]
        for a, neg, pos in axes:
            v = self.axes.get(a, 0)
            limit = 0.4 if self.stick.get(a) else 0.6
            self.stick[a] = abs(v) > limit
            if self.stick[a]:
                d.add(pos if v > 0 else neg)
        return d

    def sync(self):
        want = set()
        if self.mode not in LOOSE:
            want = {"KEY_" + d for d in self._dirs()}
            keys = {A: "KEY_ENTER", X: "KEY_SPACE", Y: "KEY_SPACE"}
            if self.mode == "mouse":
                keys = {A: "BTN_LEFT", X: "BTN_RIGHT", Y: "KEY_SPACE", LB: "KEY_PAGEUP", RB: "KEY_PAGEDOWN"}
            elif self.mode == "web":
                keys |= {Y: "KEY_COMPOSE", X: "KEY_SPACE", LB: "KEY_PAGEUP", RB: "KEY_PAGEDOWN", RIGHT_STICK: "BTN_LEFT"}
            want |= {keys[c] for c in self.held - self.stale if c in keys}
        out = [("key", k, 0) for k in sorted(self.down - want)] + [("key", k, 1) for k in sorted(want - self.down)]
        self.down = want
        return out

    def _speeds(self):
        """Pointer right and down in pixels, scroll up and right in 120ths of a notch, per second"""
        if self.mode not in ("mouse", "web") or "axes" in self.stale:
            return 0, 0, 0, 0
        left, right = (tilt(self.axes.get(x, 0), self.axes.get(y, 0)) for x, y in ((LX, LY), (RX, RY)))
        x, y = right if self.mode == "web" else left
        side, down = (0, 0) if self.mode == "web" else right
        if abs(side) < abs(down) / 2:
            side = 0  # a thumb rarely moves straight up and down
        return x * POINTER_SPEED, y * POINTER_SPEED, -down * SCROLL_SPEED * SMOOTH, side * SCROLL_SPEED * SMOOTH

    def tick(self, now, dt):
        out = []
        if self.combo_at is not None:
            t = now - self.combo_at
            if self.combo_stage == 0 and t >= HOME_AFTER:
                self.combo_stage = 1
                out.append(("home",))
            elif self.combo_stage == 1 and t >= CLOSE_AFTER:
                self.combo_stage = 2
                out.append(("close",))
        if self.back_at is not None and now - self.back_at >= BACK_HOLD:
            self.back_at = None
            out.append(("home",))
        for i, speed in enumerate(self._speeds()):
            self.carry[i] = self.carry[i] + speed * dt if speed else 0
            whole = int(round(self.carry[i], 6))
            self.carry[i] -= whole
            if whole:
                out.append(("rel", ("REL_X", "REL_Y", "REL_WHEEL_HI_RES", "REL_HWHEEL_HI_RES")[i], whole))
        return out


def only_buttons(fd, on):
    """Have the kernel keep stick movement from us. A stick sends hundreds of events a second, and in a game none of them matter here.
    This changes nothing for the game. (EVIOCSMASK in linux/input.h; a type of 0 selects whole kinds of events)"""
    import fcntl
    kinds = ctypes.create_string_buffer(struct.pack("=Q", 0b11 if on else 2**64 - 1), 8)  # bit 0 is EV_SYN, bit 1 EV_KEY
    try:
        fcntl.ioctl(fd, 0x40104593, struct.pack("=IIQ", 0, 8, ctypes.addressof(kinds)))
    except OSError:
        pass  # then we just see more than we need


class Pad:
    """One controller"""

    def __init__(self, dev, caps, e):
        self.dev, self.e, self.map = dev, e, Mapper()
        self.info = dict(caps[e.EV_ABS])
        self.grabbed, self.masked = False, False
        self.known = set(caps[e.EV_KEY])
        # PlayStation and Nintendo drivers name the top and left buttons by position, the Xbox ones by letter
        self.swap = {X: Y, Y: X} if dev.info.vendor in (0x054C, 0x057E) else {}
        self.swap |= {old: new for old, new in OLD_XBOX.items() if old in self.known and new not in self.known}
        self.rest, self.still = {}, {}  # where worn sticks rest, and since when they have been where they are
        self.axes = {a: a for a in (LX, LY, RX, RY, HATX, HATY)}
        # Without triggers of their own these two can only be told apart by where they rest: a stick in the middle, a trigger at the end
        if RX not in self.info and Z in self.info and RZ in self.info and (
                GAS in self.info or BRAKE in self.info or all(abs(self.scale(a, dev.absinfo(a).value)) < 0.5 for a in (Z, RZ))):
            self.axes = {LX: LX, LY: LY, Z: RX, RZ: RY, HATX: HATX, HATY: HATY}  # Xbox and others over plain Bluetooth
        self.axes = {a: to for a, to in self.axes.items() if a in self.info}
        # A worn stick rests beside the middle, which would push the pointer along forever. So its middle is where it is now.
        for a, to in self.axes.items():
            v = self.scale(a, dev.absinfo(a).value)
            if to not in (HATX, HATY) and 0.05 < abs(v) < 0.45:
                self.rest[a] = v

    def scale(self, code, value):
        lo, hi = self.info[code].min, self.info[code].max
        v, rest = (2 * value - lo - hi) / ((hi - lo) or 1), self.rest.get(code, 0)
        return (v - rest) / (1 - rest if v > rest else 1 + rest)

    def settle(self, now):
        """If a stick comes to rest closer to the middle than when it was connected, it was being held then, and isn't worn"""
        out = []
        for code, rest in list(self.rest.items()):
            value, since = self.still.get(code, (0, now))
            if now - since < 1 or self.masked:
                continue
            del self.rest[code], self.still[code]
            v = self.scale(code, value)
            if abs(v) > abs(rest) - 0.05:
                self.rest[code] = rest
            else:
                self.rest |= {code: v} if abs(v) > 0.05 else {}
                out += self.map.axis(self.axes[code], self.scale(code, value))
        return out

    def refresh(self):
        """Read where the sticks are now, without acting on it"""
        for code, to in self.axes.items():
            self.map.axes[to] = self.scale(code, self.dev.absinfo(code).value)

    def set_mode(self, mode):
        m, out = self.map, []
        if mode != m.mode:
            if m.mode == "native" or mode == "native":
                only_buttons(self.dev.fd, mode == "native")
                self.masked = mode == "native"
                if self.masked:
                    m.axes.clear(), self.still.clear()
                else:
                    self.refresh()
            out = m.set_mode(mode)
        elif mode == "native" and not self.masked:
            only_buttons(self.dev.fd, True)
            self.masked = True
        return out

    def hold(self, want):
        """Take the controller for ourselves, or give it back"""
        # Wait for all buttons to be released, or the browser would never see the release
        if want != self.grabbed and (self.map.idle or not want):
            try:
                self.dev.grab() if want else self.dev.ungrab()
                self.grabbed = want
            except OSError:
                pass

    def resync(self, now):
        """After the kernel had to drop events, find out what is really pressed"""
        held = {self.swap.get(c, c) for c in self.dev.active_keys() if c in self.known}
        out = [a for c in sorted(self.map.held - held) for a in self.map.button(c, False, now) if a[0] != "tap"]
        if not self.masked:
            self.refresh()
            self.map.stale -= set() if any(abs(v) >= 0.3 for v in self.map.axes.values()) else {"axes"}
        return out + self.map.sync()

    def event(self, ev, now):
        e = self.e
        if ev.type == e.EV_KEY and ev.value != 2 and ev.code in self.known:
            out = [("wake",)] if ev.value and self.map.mode == "off" else []
            return out + self.map.button(self.swap.get(ev.code, ev.code), bool(ev.value), now)
        if ev.type == e.EV_ABS and ev.code in self.axes and not self.masked:
            v = self.scale(ev.code, ev.value)
            if ev.code in self.rest:
                self.still[ev.code] = ev.value, now
            out = [("wake",)] if self.map.mode == "off" and abs(v) > 0.5 else []
            return out + self.map.axis(self.axes[ev.code], v)
        if ev.type == e.EV_SYN and ev.code == e.SYN_DROPPED:
            return self.resync(now)
        return []


def run(get_mode, act, log):
    """Watch every controller forever. get_mode() names the current mode; act() handles home, close, guide and wake."""
    try:
        import evdev
    except ImportError:
        log("python3-evdev is missing: the controller only works on the home screen")
        return
    global _pipe
    _pipe = os.pipe()
    os.set_blocking(_pipe[0], False)
    os.set_blocking(_pipe[1], False)
    todo = queue.SimpleQueue()

    def work():  # switching windows takes a moment, and must not hold up the buttons
        while True:
            name = todo.get()
            try:
                act(name)
            except Exception as err:
                log(f"{name} failed: {err!r}")
    threading.Thread(target=work, daemon=True).start()
    while True:
        pads = {}
        try:
            watch(evdev, pads, get_mode, todo.put, log)
        except Exception as err:
            log(f"controller support stopped, starting again: {err!r}")
        for p in pads.values():
            try:
                p.dev.close()
            except OSError:
                pass
        time.sleep(2)


def watch(evdev, pads, get_mode, act, log):
    from select import select
    e = evdev.ecodes
    out, out_at, told = None, 0, False
    notches = {"REL_WHEEL": 0, "REL_HWHEEL": 0}
    scan_at, listing, look_until, look_at, last = 0, "", 0, 0, time.monotonic()

    def virtual():
        """The keyboard and mouse that apps see"""
        return evdev.UInput({e.EV_KEY: [getattr(e, k) for k in (
            *("KEY_" + k for k in {*PLAIN.values()}), "KEY_LEFTSHIFT", "KEY_BACKSPACE", "KEY_DELETE", "KEY_TAB", "KEY_HOME", "KEY_END",
            "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_ESC", "KEY_BACK", "KEY_COMPOSE", "KEY_PAGEUP", "KEY_PAGEDOWN",
            "BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE")],
            e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES]}, name="Duskbox virtual input")

    def scroll(name, fine):
        """Both kinds of scroll event: the fine one is what modern apps use, whole notches are for the rest"""
        out.write(e.EV_REL, getattr(e, name + "_HI_RES"), fine)
        notches[name] += fine
        whole = int(notches[name] / SMOOTH)
        notches[name] -= whole * SMOOTH
        if whole:
            out.write(e.EV_REL, getattr(e, name), whole)

    def perform(actions):
        wrote = False
        for a in actions:
            if a[0] in ("home", "close", "guide", "wake"):
                act(a[0])
            elif not out:
                continue
            elif a[0] == "key":
                out.write(e.EV_KEY, getattr(e, a[1]), a[2])
                wrote = True
            elif a[0] == "rel":
                if "WHEEL" in a[1]:
                    scroll(a[1].removesuffix("_HI_RES"), a[2] if a[1].endswith("_HI_RES") else a[2] * SMOOTH)
                else:
                    out.write(e.EV_REL, getattr(e, a[1]), a[2])
                wrote = True
            elif a[0] == "tap":
                for down in (1, 0):
                    out.write(e.EV_KEY, getattr(e, a[1]), down)
                    out.syn()
        if wrote:
            out.syn()

    def gone(path):
        """Unplugged, or its battery died: let go of anything it was holding"""
        p = pads.pop(path)
        p.map.held.clear(), p.map.axes.clear()
        perform(p.map.sync())
        try:
            p.dev.close()
        except OSError:
            pass

    try:
        while True:
            now = time.monotonic()
            if not out and now >= out_at:
                try:
                    out = virtual()
                except Exception as err:  # at boot the permission for it can arrive late
                    out_at = now + 10
                    if not told:
                        log(f"can't create the virtual keyboard and mouse yet: {err}")
                    told = True
            if now >= scan_at:
                scan_at = now + 2
                try:
                    stamp = os.stat("/dev/input").st_mtime_ns
                except OSError:
                    stamp = None
                if stamp != listing:  # something was plugged in; its permissions can follow a little later
                    listing, look_until = stamp, now + 10
                if now < look_until or now >= look_at:
                    look_at = now + 60  # and once a minute in any case
                    for path in evdev.list_devices():
                        if path in pads:
                            continue
                        try:
                            dev = evdev.InputDevice(path)
                        except OSError:
                            continue  # not readable, or unplugged while we looked
                        try:
                            caps = dev.capabilities()
                            # 28de:11ff are the pretend controllers that Steam makes from the real ones
                            if A in caps.get(e.EV_KEY, []) and e.EV_ABS in caps and (dev.info.vendor, dev.info.product) != (0x28DE, 0x11FF):
                                pads[path] = Pad(dev, caps, e)
                                log(f"controller connected: {dev.name}")
                            else:
                                dev.close()
                        except OSError:
                            dev.close()

            mode = get_mode()
            for path, p in list(pads.items()):
                try:
                    perform(p.set_mode(mode))
                except OSError:
                    gone(path)
                    continue
                p.hold(mode not in LOOSE and out is not None)

            busy = any(p.map.busy for p in pads.values())
            by_fd = {p.dev.fd: path for path, p in pads.items()}
            # Without anything to do this sleeps: a button, inject() or a change of mode wakes it
            ready = select([*by_fd, _pipe[0]], [], [], 1 / 120 if busy else 2)[0]
            if _pipe[0] in ready:
                try:
                    os.read(_pipe[0], 4096)
                except BlockingIOError:
                    pass
                while not _waiting.empty():
                    perform(_waiting.get())
            for fd in ready:
                if fd == _pipe[0]:
                    continue
                p = pads[by_fd[fd]]
                try:
                    for ev in p.dev.read():
                        perform(p.event(ev, time.monotonic()))
                except BlockingIOError:
                    pass
                except OSError:
                    gone(by_fd[fd])
            now = time.monotonic()
            dt, last = min(now - last, 0.05) if busy else 0, now  # no jump after a pause
            for p in pads.values():
                perform(p.settle(now))
                perform(p.map.tick(now, dt))
    finally:
        if out:
            out.close()
