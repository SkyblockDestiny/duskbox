"""Controller support outside the home screen.

Hold View + Menu (Select + Start) for half a second: go home. Keep holding: close the app.
The Guide / PS button also goes home, except in "native" apps such as Steam, which use it.

An app's "pad" setting in apps.json picks what the controller does while that app is open:
  native  leave the controller alone (games)
  keys    D-pad = arrows, A = Enter, B = Escape, X = Space
  web     for websites, with the Duskbox extension: like keys, plus Y = on-screen keyboard,
          LB / RB = page up / down, right stick = pointer, press it = click
  mouse   left stick = pointer, right stick = scroll, A = click, B = back, X = Space
"""
import os, queue, time

A, B, X, Y = 304, 305, 307, 308
LB, RB, RIGHT_STICK = 310, 311, 318
SELECT, START, GUIDE = 314, 315, 316
DPAD = {544: "UP", 545: "DOWN", 546: "LEFT", 547: "RIGHT"}
LX, LY, RX, RY, HATX, HATY = 0, 1, 3, 4, 16, 17
HOME_AFTER, CLOSE_AFTER = 0.5, 2.5
POINTER_SPEED, SCROLL_SPEED = 1500, 14  # pixels and notches per second at full tilt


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
    _waiting.put(actions)
    if _pipe:
        os.write(_pipe[1], b"x")


def curve(v):
    """Ignore stick drift near the centre and give fine control before full speed."""
    m = (abs(v) - 0.15) / 0.85
    return 0 if m <= 0 else min(m, 1) ** 2 * (1 if v > 0 else -1)


class Mapper:
    """Pure logic, so it can be tested without a controller. Methods return a list of actions."""

    def __init__(self):
        self.held, self.stale, self.down = set(), set(), set()
        self.axes = {}
        self.stick = {}
        self.mode = "native"
        self.combo_at, self.combo_stage = None, 0
        self.carry = [0.0, 0.0, 0.0]

    def set_mode(self, mode):
        if mode == self.mode:
            return []
        # A button still held from before the switch must not act in the new app
        self.stale = self.held | ({"axes"} if any(abs(v) >= 0.3 for v in self.axes.values()) else set())
        self.mode = mode
        return self.sync()

    def button(self, code, pressed, now):
        out = []
        if pressed:
            self.held.add(code)
            if code == GUIDE:
                out.append(("guide",))
        else:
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
        moving = self.mode == "mouse" and any(curve(self.axes.get(a, 0)) for a in (LX, LY, RY))
        moving |= self.mode == "web" and any(curve(self.axes.get(a, 0)) for a in (RX, RY))
        return moving or self.combo_at is not None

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
        if self.mode != "native":
            want = {"KEY_" + d for d in self._dirs()}
            keys = {A: "KEY_ENTER", B: "KEY_ESC", X: "KEY_SPACE", Y: "KEY_SPACE"}
            if self.mode == "mouse":
                keys = {A: "BTN_LEFT", B: "KEY_BACK", X: "KEY_SPACE", Y: "KEY_SPACE"}
            elif self.mode == "web":
                keys |= {Y: "KEY_COMPOSE", X: "KEY_SPACE", LB: "KEY_PAGEUP", RB: "KEY_PAGEDOWN", RIGHT_STICK: "BTN_LEFT"}
            want |= {keys[c] for c in self.held - self.stale if c in keys}
        out = [("key", k, 0) for k in sorted(self.down - want)] + [("key", k, 1) for k in sorted(want - self.down)]
        self.down = want
        return out

    def _pointer(self):
        if self.mode == "web":
            return (RX, POINTER_SPEED), (RY, POINTER_SPEED)
        return (LX, POINTER_SPEED), (LY, POINTER_SPEED), (RY, -SCROLL_SPEED)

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
        if self.mode in ("mouse", "web") and "axes" not in self.stale:
            for i, (axis, speed) in enumerate(self._pointer()):
                self.carry[i] += curve(self.axes.get(axis, 0)) * speed * dt
                whole = int(self.carry[i])
                self.carry[i] -= whole
                if whole:
                    out.append(("rel", ("REL_X", "REL_Y", "REL_WHEEL")[i], whole))
        return out


def run(get_mode, act, log):
    """Watch every controller forever. get_mode() names the current mode; act() handles home, close, guide and wake."""
    try:
        import evdev
        from evdev import ecodes as e
    except ImportError:
        log("python3-evdev is missing: the controller only works on the home screen")
        return
    from select import select

    try:
        out = evdev.UInput({e.EV_KEY: [getattr(e, k) for k in (
            *("KEY_" + k for k in {*PLAIN.values()}), "KEY_LEFTSHIFT", "KEY_BACKSPACE",
            "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_ESC", "KEY_BACK", "KEY_COMPOSE", "KEY_PAGEUP", "KEY_PAGEDOWN", "BTN_LEFT", "BTN_RIGHT")],
            e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL]}, name="Duskbox virtual input")
    except Exception as err:
        out = None
        log(f"can't create the virtual keyboard and mouse: {err}")

    global _pipe
    _pipe = os.pipe()
    os.set_blocking(_pipe[0], False)
    os.set_blocking(_pipe[1], False)
    pads, scan_at, last = {}, 0, time.monotonic()  # path -> [device, mapper, axis info, grabbed]

    def perform(actions):
        wrote = False
        for a in actions:
            if a[0] == "key" and out:
                out.write(e.EV_KEY, getattr(e, a[1]), a[2])
                wrote = True
            elif a[0] == "rel" and out:
                out.write(e.EV_REL, getattr(e, a[1]), a[2])
                wrote = True
            elif a[0] == "tap" and out:
                out.write(e.EV_KEY, getattr(e, a[1]), 1)
                out.syn()
                out.write(e.EV_KEY, getattr(e, a[1]), 0)
                out.syn()
            elif a[0] in ("home", "close", "guide"):
                act(a[0])
        if wrote:
            out.syn()

    while True:
        now = time.monotonic()
        if now > scan_at:
            scan_at = now + 2
            for path in evdev.list_devices():
                if path in pads:
                    continue
                try:
                    dev = evdev.InputDevice(path)
                    caps = dev.capabilities()
                    # 28de is Valve: skip the virtual pads that Steam creates from the real one
                    if A in caps.get(e.EV_KEY, []) and e.EV_ABS in caps and dev.info.vendor != 0x28DE:
                        pads[path] = [dev, Mapper(), dict(caps[e.EV_ABS]), False]
                        log(f"controller connected: {dev.name}")
                    else:
                        dev.close()
                except OSError:
                    pass  # not readable, or unplugged while we looked

        mode = get_mode()
        for p in pads.values():
            perform(p[1].set_mode(mode))
            grab = mode != "native" and out is not None
            # Wait for all buttons to be released, or the browser would never see the release
            if grab != p[3] and (p[1].idle or not grab):
                try:
                    p[0].grab() if grab else p[0].ungrab()
                    p[3] = grab
                except OSError:
                    pass

        busy = any(p[1].busy for p in pads.values())
        by_fd = {p[0].fd: path for path, p in pads.items()}
        ready = select([*by_fd, _pipe[0]], [], [], 1 / 120 if busy else 0.15)[0]
        if _pipe[0] in ready:
            os.read(_pipe[0], 4096)
            while not _waiting.empty():
                perform(_waiting.get())
        for fd in ready:
            if fd == _pipe[0]:
                continue
            dev, m, info, _ = pads[by_fd[fd]]
            try:
                for ev in dev.read():
                    if ev.type == e.EV_KEY and ev.value != 2:
                        if ev.value:
                            act("wake")
                        code = ev.code
                        if dev.info.vendor == 0x054C:  # PlayStation numbers its top and left buttons the other way round
                            code = {X: Y, Y: X}.get(code, code)
                        perform(m.button(code, bool(ev.value), time.monotonic()))
                    elif ev.type == e.EV_ABS and ev.code in (LX, LY, RX, RY, HATX, HATY) and ev.code in info:
                        lo, hi = info[ev.code].min, info[ev.code].max
                        perform(m.axis(ev.code, (2 * ev.value - lo - hi) / ((hi - lo) or 1)))
            except OSError:  # unplugged: let go of anything it was holding
                m.held.clear(), m.axes.clear()
                perform(m.sync())
                dev.close()
                del pads[by_fd[fd]]
        now, dt = time.monotonic(), time.monotonic() - last
        last = now
        for p in pads.values():
            perform(p[1].tick(now, min(dt, 0.05)))
