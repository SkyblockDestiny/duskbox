"""Tests for the system side: Steam, Bluetooth, controllers, windows, notices and updates. Run with: python3 -m unittest"""
import errno, io, json, os, shutil, signal, socket, subprocess, sys, tempfile, threading, time, types, unittest
from pathlib import Path
from unittest import mock
import bluetooth, bus, pad, server, steam, system
from pad import A, B, GAS, GUIDE, HATX, LX, LY, RX, RY, RZ, SELECT, START, X, Y, Z, Mapper


def wait_for(ready, seconds=5):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        time.sleep(.01)
    return ready()


class TempTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name).resolve()

    def put(self, path, text=""):
        f = self.dir / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return f


# ---------- controller ----------

class MapperTest(unittest.TestCase):
    def mapper(self, mode):
        m = Mapper()
        m.set_mode(mode)
        return m

    def test_b_goes_back_when_let_go(self):
        for mode, key in (("mouse", "KEY_BACK"), ("web", "KEY_ESC"), ("keys", "KEY_ESC")):
            m = self.mapper(mode)
            self.assertEqual(m.button(B, True, 0) + m.tick(.3, .01), [])
            self.assertEqual(m.button(B, False, .3), [("tap", key)])

    def test_holding_b_goes_home_only(self):
        m = self.mapper("web")
        m.button(B, True, 0)
        self.assertTrue(m.busy)
        self.assertEqual([a for t in range(20) for a in m.tick(t / 10, .1)], [("home",)])
        self.assertEqual(m.set_mode("native") + m.button(B, False, 2), [])

    def test_b_is_left_to_games(self):
        m = self.mapper("native")
        self.assertEqual(m.button(B, True, 0) + m.tick(5, .1) + m.button(B, False, 5), [])
        m.button(B, True, 6)
        self.assertEqual(m.set_mode("keys") + m.tick(9, .1) + m.button(B, False, 9), [])  # held since before the switch

    def test_diagonals_are_as_fast_as_the_rest(self):
        m = self.mapper("mouse")
        m.axis(LX, .7072), m.axis(LY, .7072)
        got = dict(a[1:] for a in m.tick(0, 1))
        self.assertAlmostEqual((got["REL_X"] ** 2 + got["REL_Y"] ** 2) ** .5, pad.POINTER_SPEED, delta=5)

    def test_scrolling_both_ways(self):
        m = self.mapper("mouse")
        m.axis(RY, 1)
        self.assertEqual(m.tick(0, .1), [("rel", "REL_WHEEL_HI_RES", -168)])
        m.axis(RX, .3)
        self.assertNotIn("REL_HWHEEL_HI_RES", [a[1] for a in m.tick(0, .1)])  # a slightly crooked thumb
        m.axis(RY, 0), m.axis(RX, 1)
        self.assertEqual([a[1] for a in m.tick(0, .1)], ["REL_HWHEEL_HI_RES"])

    def test_right_click(self):
        self.assertEqual(self.mapper("mouse").button(X, True, 0), [("key", "BTN_RIGHT", 1)])


Info = types.SimpleNamespace
E = types.SimpleNamespace(EV_SYN=0, EV_KEY=1, EV_REL=2, EV_ABS=3, SYN_DROPPED=3)
CODES = {}


class Codes:
    """evdev.ecodes, near enough: every name gets a number of its own"""
    def __getattr__(self, name):
        if hasattr(E, name):
            return getattr(E, name)
        if not name.startswith(("KEY_", "BTN_", "REL_")):
            raise AttributeError(name)
        return CODES.setdefault(name, 1000 + len(CODES))


class FakePad:
    """Like evdev.InputDevice, fed through a pipe"""
    def __init__(self, vendor=0x045E, product=0x02EA, axes=(LX, LY, RX, RY, HATX), path="/dev/input/event7"):
        self.r, self.w = os.pipe()
        os.set_blocking(self.r, False)
        self.fd, self.path, self.name, self.info = self.r, path, "Pretend", Info(vendor=vendor, product=product)
        self.events, self.values, self.down, self.log, self.dead = [], {a: 0 for a in axes}, set(), [], False

    buttons = [A, B, X, Y, SELECT, START, GUIDE]

    def capabilities(self):
        return {1: self.buttons, 3: [(a, Info(min=-100, max=100)) for a in self.values]}

    def absinfo(self, code):
        return Info(value=self.values[code])

    def active_keys(self):
        return list(self.down)

    def grab(self):
        self.log.append("grab")

    def ungrab(self):
        self.log.append("ungrab")

    def close(self):
        self.log.append("close")

    def read(self):
        os.read(self.r, 100)
        if self.dead:
            raise OSError(19, "No such device")
        events, self.events = self.events, []
        return iter(events)

    def send(self, *events):
        self.events += [Info(type=t, code=c, value=v) for t, c, v in events]
        os.write(self.w, b"x")


class FakeOut:
    def __init__(self, *a, **k):
        self.got = []

    def write(self, kind, code, value):
        self.got.append((next(n for n, c in CODES.items() if c == code), value))

    def syn(self):
        pass

    def close(self):
        pass


class RunTest(unittest.TestCase):
    """The real loop, with pretend devices"""

    def start(self, dev, mode="keys"):
        self.mode, self.acts, self.out, self.masks = mode, [], FakeOut(), []
        devices = {dev.path: dev}
        fake = types.SimpleNamespace(ecodes=Codes(), UInput=lambda *a, **k: self.out, list_devices=lambda: list(devices),
                                     InputDevice=lambda p: devices[p])
        self.stop = False

        def get_mode():
            if self.stop:
                raise SystemExit
            return self.mode
        for p in (mock.patch.object(pad, "only_buttons", lambda fd, on: self.masks.append(on)), mock.patch.object(pad, "_pipe", os.pipe())):
            p.start()
            self.addCleanup(p.stop)
        for end in pad._pipe:
            os.set_blocking(end, False)
        self.pads = {}

        def go():
            try:
                pad.watch(fake, self.pads, get_mode, self.acts.append, lambda *a: None)
            except SystemExit:
                pass
        t = threading.Thread(target=go, daemon=True)
        t.start()

        def end():
            self.stop = True
            pad.inject([])
            t.join(5)
            self.assertFalse(t.is_alive())
        self.addCleanup(end)
        self.assertTrue(wait_for(lambda: self.pads))

    def use(self, mode):
        self.mode = mode
        pad.inject([])
        self.assertTrue(wait_for(lambda: all(p.map.mode == mode for p in self.pads.values())))

    def test_mapping_and_modes(self):
        dev = FakePad()
        self.start(dev)
        self.assertTrue(wait_for(lambda: "grab" in dev.log))
        dev.send((1, A, 1), (0, 0, 0))
        self.assertTrue(wait_for(lambda: self.out.got == [("KEY_ENTER", 1)]))
        self.use("native")
        self.assertTrue(wait_for(lambda: dev.log == ["grab", "ungrab"]))
        self.assertEqual(self.out.got[-1], ("KEY_ENTER", 0))
        self.assertEqual(self.masks[-1], True)
        dev.values[LX] = 100
        self.use("keys")
        self.assertEqual(self.masks[-1], False)
        dev.send((1, A, 0), (3, LX, 90))
        time.sleep(.1)
        self.assertEqual(len(self.out.got), 2)  # neither the button nor the stick from before the switch does anything
        dev.send((3, LX, 0), (3, LX, 100))
        self.assertTrue(wait_for(lambda: self.out.got[2:] == [("KEY_RIGHT", 1)]))

    def test_dying_mid_press_lets_go(self):
        dev = FakePad()
        self.start(dev)
        dev.send((1, A, 1), (1, B, 1))
        self.assertTrue(wait_for(lambda: self.out.got))
        dev.dead = True
        dev.send()
        self.assertTrue(wait_for(lambda: not self.pads))
        self.assertEqual(self.out.got, [("KEY_ENTER", 1), ("KEY_ENTER", 0)])
        self.assertIn("close", dev.log)

    def test_dropped_events_dont_leave_a_key_down(self):
        dev = FakePad()
        self.start(dev)
        dev.send((1, A, 1))
        self.assertTrue(wait_for(lambda: self.out.got))
        dev.send((0, 3, 0))  # nothing is down any more, but the release got lost
        self.assertTrue(wait_for(lambda: self.out.got == [("KEY_ENTER", 1), ("KEY_ENTER", 0)]))

    def test_waking_the_screen(self):
        dev = FakePad()
        self.start(dev, "off")
        dev.send((3, HATX, 100))
        self.assertTrue(wait_for(lambda: self.acts == ["wake"]))
        self.assertEqual((self.out.got, dev.log), ([], []))

    def test_playstation_and_plain_bluetooth_layouts(self):
        dev = FakePad(vendor=0x054C, axes=(LX, LY, Z, RZ, GAS))
        self.start(dev, "web")
        dev.send((1, X, 1))  # its driver calls the top button X
        self.assertTrue(wait_for(lambda: self.out.got == [("KEY_COMPOSE", 1)]))
        dev.send((3, Z, 100))
        self.assertTrue(wait_for(lambda: any(n == "REL_X" and v > 0 for n, v in self.out.got)))
        dev.send((3, Z, 0))

    def test_right_stick_or_triggers(self):
        def right(rest):
            dev = FakePad(axes=(LX, LY, Z, RZ))
            dev.values |= {Z: rest, RZ: rest}
            return RX in pad.Pad(dev, dev.capabilities(), Codes()).axes.values()
        self.assertEqual((right(0), right(-100)), (True, False))

    def test_old_xbox_firmware(self):
        dev = FakePad()
        dev.buttons = [A, B, X, Y, START, 158, 172]
        self.start(dev)
        dev.send((1, 172, 1), (1, 172, 0), (1, START, 1), (1, 158, 1))
        self.assertTrue(wait_for(lambda: self.acts == ["guide", "home"]))
        dev.send((1, 158, 0), (1, START, 0))

    def test_worn_stick(self):
        dev = FakePad()
        dev.values[RX] = 35
        self.start(dev, "web")
        self.assertTrue(wait_for(lambda: "grab" in dev.log))
        p = self.pads[dev.path]
        dev.send((3, RX, 36), (3, RX, 35))
        time.sleep(.1)
        self.assertEqual((self.out.got, p.map.busy), ([], False))  # the pointer stays put
        self.assertEqual((p.scale(RX, 100), p.scale(RX, -100)), (1, -1))  # and full speed is still there both ways
        dev.send((3, RX, -100), (3, RX, 35))  # pushing it the other way changes nothing
        time.sleep(1.2)
        self.assertEqual((p.scale(RX, 35), p.map.busy), (0, False))

    def test_stick_held_while_connecting(self):
        dev = FakePad()
        dev.values[RX] = 35
        p = pad.Pad(dev, dev.capabilities(), Codes())
        p.set_mode("web")
        p.event(Info(type=E.EV_ABS, code=RX, value=0), 10)
        self.assertTrue(p.map.busy)  # let go, which now looks like a pull to the left
        self.assertEqual((p.settle(10.5), p.map.busy), ([], True))
        p.settle(11.1)  # resting there, so that is the real middle
        self.assertEqual((p.map.busy, p.scale(RX, 0), p.scale(RX, 35)), (False, 0, .35))

    def test_phone_scrolling_sends_both_kinds(self):
        self.start(FakePad())
        pad.inject([("rel", "REL_WHEEL", -2)])
        self.assertTrue(wait_for(lambda: self.out.got == [("REL_WHEEL_HI_RES", -240), ("REL_WHEEL", -2)]))


class InjectTest(unittest.TestCase):
    def test_without_controller_support_nothing_piles_up(self):
        with mock.patch.object(pad, "_pipe", None):
            pad.inject([("tap", "KEY_A")])
        self.assertTrue(pad._waiting.empty())


# ---------- windows ----------

class BusTest(TempTest):
    def test_hello_is_what_libdbus_sends(self):
        want = (b"l\1\0\1\0\0\0\0\1\0\0\0n\0\0\0\1\1o\0\25\0\0\0/org/freedesktop/DBus\0\0\0\6\1s\0\24\0\0\0org.freedesktop.DBus\0\0\0\0"
                b"\2\1s\0\24\0\0\0org.freedesktop.DBus\0\0\0\0\3\1s\0\5\0\0\0Hello\0\0\0")
        self.assertEqual(bus.message(1, 1, [*bus.BUS, (3, "s", "Hello")]), want)

    def test_talking_to_a_bus(self):
        path = tempfile.mkdtemp(dir="/tmp")
        self.addCleanup(shutil.rmtree, path)
        there, heard, asked = socket.socket(socket.AF_UNIX), [], []
        there.bind(path + "/b")
        there.listen()
        self.addCleanup(there.close)
        with mock.patch.dict(os.environ, DBUS_SESSION_BUS_ADDRESS=f"unix:path={path}/b,guid=1"):
            def server_side():
                c, _ = there.accept()
                with c, c.makefile("rb") as f:
                    asked.append(f.readline())
                    c.sendall(b"OK 1234\r\n")
                    asked.append(f.readline())
                    asked.append(bus.receive(f)[3][3]), asked.append(bus.receive(f)[4])
                    c.sendall(bus.message(2, 1, [(5, "u", 1), (8, "g", "s")], bus.string(":1.5")))
                    c.sendall(bus.message(1, 9, [(1, "o", "/"), (3, "s", "Windows"), (7, "s", ":1.2"), (8, "g", "s")], bus.string("[é]")))
                    kind, _, _, fields, _ = bus.receive(f)
                    asked.append((kind, fields[5], fields[6]))
            t = threading.Thread(target=server_side, daemon=True)
            t.start()
            s, f = bus.connect()
            with s, f, self.assertRaises(OSError):
                bus.serve(s, f, heard.append)
            t.join(5)
        self.assertEqual(asked, [b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n", b"BEGIN\r\n", "Hello", bus.NAME, (2, 9, ":1.2")])
        self.assertEqual(heard, ["[é]"])


class HubTest(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps())
        self.hub.home_pid = 10
        self.table, self.calls, self.now, self.code = {10: (1, 10)}, [], 1000.0, None
        self.proc = mock.Mock(pid=50, returncode=None)
        self.proc.poll.side_effect = lambda: self.code
        self.kill = mock.Mock()
        for target, name, new in ((server, "process_table", lambda: self.table), (server, "pause_media", mock.Mock()),
                                  (server, "kwin", lambda *a: self.calls.append(a)), (server.time, "monotonic", lambda: self.now),
                                  (server.os, "kill", self.kill), (server.threading, "Timer", mock.Mock())):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.hub.spawn = mock.Mock(return_value=self.proc)

    def windows(self, *windows, active=0):
        self.hub.news(json.dumps({"active": active, "windows": [[10, "chrome-home"], *windows]}))

    def exit(self, code, *left):
        self.code = self.proc.returncode = code
        self.table = {10: (1, 10), **{p: (1, 50) for p in left}}

    def pass_time(self, seconds):
        for _ in range(int(seconds)):
            self.now += 1
            self.hub.check()

    def test_handing_over_to_a_copy_that_was_already_open(self):
        self.windows([70, "systemsettings"], active=10)
        self.hub.open("settings")
        self.exit(0)
        self.windows([70, "systemsettings"], active=70)
        self.pass_time(30)
        self.assertEqual(self.hub.front, "settings")
        self.windows(active=10)
        self.hub.check()
        self.assertIsNone(self.hub.front)
        self.assertEqual(self.hub.state()["error"], "")

    def test_steam_in_the_tray_gets_time_to_open_its_window(self):
        self.windows()
        self.hub.open("steam")
        self.exit(0)
        self.pass_time(5)
        self.assertEqual(self.hub.front, "steam")
        self.windows([80, "steamwebhelper"], active=80)
        self.pass_time(20)
        self.assertEqual(self.hub.front, "steam")

    def test_leftovers_dont_keep_an_app_open(self):
        self.windows()
        self.hub.open("jellyfin")
        self.windows([50, "org.jellyfin.JellyfinDesktop"], active=50)
        self.hub.check()
        self.exit(0, 51)
        self.windows(active=10)
        self.pass_time(5)
        self.assertIsNone(self.hub.front)

    def test_a_closed_website_is_closed_even_if_chrome_leaves_something(self):
        self.hub.open("netflix")
        self.exit(0, 51)
        self.hub.check()
        self.assertEqual((self.hub.front, self.hub.running), (None, {}))
        self.kill.assert_called_once_with(51, signal.SIGKILL)

    def test_an_app_that_never_opens_a_window(self):
        self.windows(active=10)
        self.hub.open("jellyfin")
        self.pass_time(50)
        self.assertEqual(self.hub.front, "jellyfin")
        self.pass_time(15)
        self.assertIsNone(self.hub.front)
        self.assertIn("Jellyfin", self.hub.state()["error"])

    def test_a_program_that_ends_without_a_window_says_so(self):
        for code, said in ((0, "closed before"), (-11, "unexpectedly"), (1, "unexpectedly"), (-15, "")):  # -11: it crashed, -15: Linux asked it to stop
            self.windows(active=10)
            self.code = None
            self.hub.open("retroarch")
            self.exit(code)
            self.pass_time(12)
            self.assertIsNone(self.hub.front)
            self.assertIn(said, self.hub.state()["error"])
            self.assertEqual(bool(said), bool(self.hub.state()["error"]))

    def test_a_website_stuck_without_a_window_starts_again(self):
        self.windows(active=10)
        self.table[50] = (10, 50)
        self.hub.open("netflix")
        self.pass_time(65)
        self.assertIsNone(self.hub.front)
        self.kill.side_effect = lambda pid, sig: self.table.pop(pid, None)
        self.hub.open("netflix")
        self.kill.assert_called_with(50, signal.SIGKILL)
        self.assertEqual(self.hub.spawn.call_count, 2)

    def test_an_app_that_is_removed_while_it_is_still_open(self):
        self.windows(active=10)
        self.hub.apps = {**self.hub.apps, "flat-x": {"id": "flat-x", "name": "X", "cmd": ["x"]}}
        self.table[50] = (10, 50)
        self.hub.open("flat-x")
        self.hub.home()
        self.hub.apps = {i: a for i, a in self.hub.apps.items() if i != "flat-x"}
        self.kill.assert_called_with(50, signal.SIGKILL)
        self.pass_time(3)
        self.assertEqual(self.hub.home(), {"ok": True})
        self.assertEqual((self.hub.running, self.hub.open_names()), ({}, []))

    def test_an_app_that_cannot_open_again_says_why(self):
        self.windows(active=10)
        self.table[50] = (10, 50)
        self.hub.open("jellyfin")
        self.hub.home()
        self.hub.close("jellyfin")
        self.hub.open("jellyfin")
        self.exit(0)
        self.hub.spawn.side_effect = FileNotFoundError
        self.pass_time(12)
        self.assertIsNone(self.hub.front)
        self.assertIn("installed", self.hub.state()["error"])

    def test_waking_the_tv_at_once_doesnt_leave_it_dark(self):
        said, slow = [], threading.Event()

        def quiet(*cmd):
            if cmd[-1] == "off":
                slow.wait(5)
            said.append(cmd[-1])
        with mock.patch.object(server, "quiet", quiet):
            self.hub.screen(False)
            self.hub.screen(True)
            slow.set()
            self.assertTrue(wait_for(lambda: len(said) == 2))
        self.assertEqual(said[-1], "on")

    def test_a_full_disk_is_not_a_missing_app(self):
        self.hub.spawn.side_effect = OSError(errno.ENOSPC, "No space left on device")
        self.assertIn("full", self.hub.open("jellyfin")["error"])
        self.hub.spawn.side_effect = FileNotFoundError(errno.ENOENT, "No such file")
        self.assertIn("installed", self.hub.open("jellyfin")["error"])

    def test_going_to_the_home_screen_with_a_mouse(self):
        self.hub.open("browser")
        self.windows([50, "google-chrome"], active=10)
        self.pass_time(2)
        self.assertEqual(self.hub.front, "browser")  # the window may still be coming to the front
        self.windows([50, "google-chrome"], active=50)
        self.pass_time(20)
        self.assertEqual(self.hub.front, "browser")
        self.windows([50, "google-chrome"], active=10)
        self.pass_time(5)
        self.assertIsNone(self.hub.front)

    def test_a_crashed_home_screen_stays_behind_the_app(self):
        self.hub.open("steam")
        self.hub.home_opened(11)
        self.assertEqual((self.hub.front, self.calls[-1][:2]), ("steam", ("app", 11)))

    def test_home_knows_the_apps_that_are_still_starting(self):
        self.table[50] = (10, 50)
        self.hub.open("jellyfin")
        self.hub.home()
        self.assertEqual(self.calls[-1], ("home", 10, {50}, "(?:jellyfin)"))

    def test_opening_an_app_that_is_closing(self):
        self.table[50] = (10, 50)
        self.hub.open("netflix")
        self.hub.home()
        self.hub.close("netflix")
        self.assertEqual(self.hub.open("netflix"), {"ok": True})
        self.assertEqual(self.hub.spawn.call_count, 1)
        self.exit(0)
        self.hub.check()
        self.assertEqual((self.hub.spawn.call_count, self.hub.front), (2, "netflix"))

    def test_view_and_menu_on_the_home_screen_close_nothing(self):
        self.hub.open("steam")
        self.hub.pad_action("home")
        self.assertEqual(self.hub.last, "steam")
        self.hub.pad_action("home")
        self.hub.pad_action("close")
        self.assertEqual(self.hub.closing, {})

    def test_games(self):
        self.hub.open("steam", "steam://rungameid/220")
        self.assertEqual(self.hub.spawn.call_args.args[0], ["steam", "-gamepadui", "steam://rungameid/220"])
        self.table[50] = (10, 50)
        self.hub.open("steam", "steam://rungameid/400")
        self.assertEqual(self.hub.spawn.call_args.args[0], ["steam", "steam://rungameid/400"])
        self.assertIs(self.hub.running["steam"], self.proc)

    def test_only_the_newest_request_reaches_kwin(self):
        old = self.hub.plan("home", 10)
        self.hub.arrange(self.hub.plan("app", 10))
        self.hub.arrange(old)
        self.assertEqual(self.calls, [("app", 10)])

    def test_a_slow_kwin_doesnt_block_the_page(self):
        go, started = threading.Event(), threading.Event()
        with mock.patch.object(server, "kwin", lambda *a: (started.set(), go.wait(5))):
            t = threading.Thread(target=self.hub.open, args=("jellyfin",))
            t.start()
            self.assertTrue(started.wait(5))
            self.assertTrue(self.hub.lock.acquire(timeout=1))
            self.hub.lock.release()
            go.set()
            t.join()

    def test_nonsense_from_the_bus(self):
        for text in ("", "[]", '{"active":null,"windows":[]}', '{"active":1,"windows":[1]}'):
            self.hub.news(text)
        self.assertIsNone(self.hub.windows)

    def test_pad_mode(self):
        self.hub.screen_off = True
        self.assertEqual(self.hub.pad_mode(), "off")
        self.hub.front = "netflix"
        self.assertEqual(self.hub.pad_mode(), "web")


@unittest.skipUnless(shutil.which("node"), "needs node")
class WindowScriptTest(unittest.TestCase):
    def run_js(self, mode, pids, match, new):
        js = server.KWIN_JS % {"home": 10, "pids": json.dumps(pids), "match": json.dumps(match), "full": "false", "mode": json.dumps(mode)}
        fake = """
const added=[],sent=[]; const W=(n,pid,c,x)=>({n,pid,resourceClass:c,normalWindow:true,minimized:false,closeWindow(){sent.push("close "+n)},...x});
const callDBus=(...a)=>sent.push(a[4]), signal={connect(){}};
const workspace={activeWindow:null,stackingOrder:[W('home',10,'chrome'),W('app',50,'x')],windowAdded:{connect:f=>added.push(f)},windowRemoved:signal,windowActivated:signal};
""" + js + server.REPORT_JS + f"""
const w=W(...{json.dumps(new)}); workspace.stackingOrder.push(w); workspace.activeWindow=w; added.forEach(f=>f(w));
console.log(JSON.stringify([workspace.activeWindow.n,w.minimized,sent]))"""
        return json.loads(subprocess.run(["node", "-e", fake], capture_output=True, text=True, check=True).stdout)

    def test_new_windows(self):
        self.assertEqual(self.run_js("home", [50, 60], "", ["late", 60, "z"])[0], "home")
        self.assertEqual(self.run_js("home", [], "^steam", ["late", 61, "steam_app_1"])[0], "home")
        self.assertEqual(self.run_js("home", [50], "", ["dialog", 99, "z"])[0], "dialog")
        self.assertEqual(self.run_js("app", [50], "", ["home2", 10, "chrome"])[0], "app")
        self.assertTrue(self.run_js("desktop", [], "", ["home2", 10, "chrome"])[1])

    def test_report_and_close(self):
        sent = self.run_js("app", [50], "", ["game", 60, "steam_app_1"])[2]
        self.assertEqual(json.loads(sent[-1]), {"active": 60, "windows": [[10, "chrome"], [50, "x"], [60, "steam_app_1"]]})
        self.assertEqual(self.run_js("close", [50], "", ["game", 60, "z"])[2][0], "close app")


# ---------- Steam ----------

def manifest(i, name, played=0, flags=4):
    return f'"AppState"\n{{\n\t"appid"\t\t"{i}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n\t"installdir"\t\t"{i}"\n\t"LastPlayed"\t\t"{played}"\n\t"UserConfig"\n\t{{\n\t\t"language"\t\t"english"\n\t}}\n}}\n'


class SteamTest(TempTest):
    def test_format(self):
        self.assertEqual(steam.vdf('// note\n"A" { "Path" "C:\\\\x \\"y\\"" "b" { } } "c" "d"'), {"a": {"path": 'C:\\x "y"', "b": {}}, "c": "d"})
        self.assertEqual(steam.vdf('}}"a"'), {})

    def test_games(self):
        root, now = ".steam/debian-installation/", int(time.time())
        disk = self.dir / "disk"
        self.put(root + "steamapps/libraryfolders.vdf", f'"libraryfolders"\n{{\n"0" {{ "path" "{self.dir / root}" "apps" {{ "220" "1" }} }}\n"1" {{ "path" "{disk}" }}\n"2" {{ "path" "/not/mounted" }}\n}}')
        for i, name, played, flags in ((220, "Half-Life 2", 0, 4), (228980, "Steamworks Common Redistributables", now, 4), (1493710, "Proton Experimental", now, 4),
                                       (1628350, "Steam Linux Runtime 3.0 (sniper)", now, 4), (400, "Portal", now - 3 * 86400, 6), (10, "Still downloading", now, 1026)):
            self.put(root + f"steamapps/appmanifest_{i}.acf", manifest(i, name, played, flags))
        self.put("disk/steamapps/appmanifest_620.acf", manifest(620, "Portal 2"))
        self.put("disk/steamapps/appmanifest_9.acf", manifest(9, "Some new tool", now))
        self.put("disk/steamapps/common/9/toolmanifest.vdf")
        self.put(root + "userdata/1/config/localconfig.vdf", f'"UserLocalConfigStore" {{ "Software" {{ "valve" {{ "Steam" {{ "Apps" {{ "620" {{ "LastPlayed" "{now}" }} "400" {{ "cloud" {{ }} }} }} }} }} }} }}')
        jpg = lambda text: b"\xff\xd8\xff\xc0\0\x11\x08\0\xd7\x01\xcc" + text  # as much of a JPEG as says how large it is
        for name, text in (("220_header", b"old"), ("400/library_600x900", b"tall"), ("400/header", b"new"), ("620/0a1b/library_header", b"newest")):
            f = self.dir / root / "appcache/librarycache" / (name + ".jpg")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(jpg(text))
        (self.dir / ".steam/steam").symlink_to(self.dir / root)
        g = steam.Games(self.dir)
        self.assertEqual(g.list(), [{"id": "620", "title": "Portal 2", "sub": "Played today", "image": True}, {"id": "400", "title": "Portal", "sub": "Played 3 days ago", "image": True},
                                    {"id": "220", "title": "Half-Life 2", "sub": "Installed", "image": True}])
        self.assertEqual([g.image(i) for i in ("620", "400", "220", "10")], [(jpg(b"newest"), "image/jpeg"), (jpg(b"new"), "image/jpeg"), (jpg(b"old"), "image/jpeg"), None])
        self.assertEqual(g.image("400", steam.COVER), (jpg(b"tall"), "image/jpeg"))

    def test_no_steam(self):
        self.assertEqual(steam.Games(self.dir).list(), [])

    def test_when(self):
        now = time.mktime((2026, 6, 15, 12, 0, 0, 0, 0, -1))
        day = lambda y, m, d: time.mktime((y, m, d, 23, 0, 0, 0, 0, -1))
        self.assertEqual([steam.when(t, now) for t in (day(2026, 6, 14), day(2026, 6, 16), day(2026, 3, 1), day(2025, 12, 1))],
                         ["Played yesterday", "Played today", "Played in March", "Played in December 2025"])


# ---------- Bluetooth ----------

def bluez(powered=True):
    v = lambda x: {"type": "s", "data": x}
    dev = lambda mac, **k: {"org.freedesktop.DBus.Properties": {}, "org.bluez.Device1": {"Address": v(mac), **{a: v(b) for a, b in k.items()}}}
    pads = dev("AA:BB:CC:00:00:01", Name="Xbox Wireless Controller", Alias="Xbox Wireless Controller", Icon="input-gaming", Paired=True, Connected=True)
    pads["org.bluez.Battery1"] = {"Percentage": {"type": "y", "data": 80}}
    return json.dumps({"type": "a{oa{sa{sv}}}", "data": [{
        "/org/bluez": {"org.bluez.AgentManager1": {}}, "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": v(powered), "Discovering": v(True)}},
        "/org/bluez/hci0/dev_AA_BB_CC_00_00_01": pads,
        "/org/bluez/hci0/dev_AA_BB_CC_00_00_02": dev("AA:BB:CC:00:00:02", Name="WH-1000XM4", Alias="Headphones", Icon="audio-headset", Paired=False),
        "/org/bluez/hci0/dev_AA_BB_CC_00_00_03": dev("AA:BB:CC:00:00:03", Alias="AA-BB-CC-00-00-03")}]})


class BluetoothTest(unittest.TestCase):
    def setUp(self):
        self.b, self.calls, self.broken = bluetooth.Bluetooth(), [], ()
        self.helper = mock.Mock(stdin=io.StringIO())
        self.helper.poll.return_value = None
        self.said, self.helper.stdin.write = [], lambda line: self.said.append(line.strip())

        def busctl(*args, timeout=5):
            self.calls.append(args)
            return not set(args) & set(self.broken)
        for name, new in (("quiet", lambda *a: bluez()), ("busctl", busctl), ("subprocess", mock.Mock(Popen=mock.Mock(return_value=self.helper)))):
            p = mock.patch.object(bluetooth, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: self.b.act("stop"))
        self.addCleanup(setattr, self.helper.poll, "return_value", 0)

    def test_devices(self):
        self.assertEqual(self.b.status(), {"on": True, "scanning": False, "devices": [
            {"id": "AA:BB:CC:00:00:01", "name": "Xbox Wireless Controller", "kind": "gamepad", "paired": True, "connected": True, "battery": 80},
            {"id": "AA:BB:CC:00:00:02", "name": "Headphones", "kind": "audio", "paired": False, "connected": False, "battery": None}]})
        with mock.patch.object(bluetooth, "quiet", lambda *a: ""):
            self.assertEqual(self.b.status(), {"on": False, "scanning": False, "devices": []})
            self.assertIn("error", self.b.act("scan"))

    def test_code_to_type(self):
        red, off = "\x1b[0;91m", "\x1b[0m"
        for text, code in ((f"{red}[agent]{off} PIN code: 482913\n", "482913"), (f"\r\x1b[K{red}[agent]{off} Passkey: \x1b[1;90m04\x1b[1;37m2913{off}\n", "042913"),
                           (f"\x01\x1b[0;94m\x02[bluetooth]\x01{off}\x02# {red}[agent]{off} PIN code: 1234", "1234"),
                           ("[agent] PIN code: 111111\n[agent] PIN code: 222222\n", "222222"),
                           (f"{red}[agent]{off} Enter PIN code: ", None), ("[agent] Confirm passkey 123456 (yes/no): ", None),
                           ("[NEW] Device AA:BB:CC:00:00:09 [agent] PIN code: 6666\n", None), ("[CHG] Controller Discovering: yes\n", None), ("", None)):
            self.assertEqual(bluetooth.code_in(text), code, text)

    def test_code_shows_only_while_pairing(self):
        self.b.hear("[agent] PIN code: 482913\n")
        self.assertNotIn("code", self.b.status())
        seen = []

        def busctl(*args, timeout=5):
            if args[-1] == "Pair":
                self.b.hear("\x1b[0;91m[agent]\x1b[0m PIN code: 48")
                self.b.hear("2913\n")
                self.b.hear("[CHG] Device AA:BB:CC:00:00:02 Connected: yes\n")
                seen.append(self.b.status().get("code"))
            return True
        with mock.patch.object(bluetooth, "busctl", busctl):
            self.b.act("scan")
            self.assertEqual(self.b.act("pair", "AA:BB:CC:00:00:02"), {"ok": True})
        self.assertEqual(seen, ["482913"])
        self.assertNotIn("code", self.b.status())

    def test_reads_what_the_helper_prints(self):
        out, into = os.pipe()
        self.b.pairing = True
        os.write(into, b"\xff[bluetooth]# \n" + b"x" * 9000 + b"\n[agent] Passkey: 012345\n")
        os.close(into)
        self.b.listen(os.fdopen(out, "rb"))
        self.assertEqual(self.b.code, "012345")

    def test_scanning_ends(self):
        self.assertEqual(self.b.act("scan"), {"ok": True})
        self.assertTrue(self.b.status()["scanning"])
        self.assertIn("scan on", self.said)
        self.b.scan_ends = 0
        self.assertTrue(wait_for(lambda: self.helper.terminate.called))
        self.assertFalse(self.b.status()["scanning"])

    def test_pairing(self):
        self.b.act("scan")
        self.assertEqual(self.b.act("pair", "AA:BB:CC:00:00:02"), {"ok": True})
        self.assertEqual([c[-1] if c[0] == "call" else c[4] for c in self.calls], ["Pair", "Trusted", "Connect"])
        self.broken = ("Pair",)
        self.assertIn("pairing mode", self.b.act("pair", "AA:BB:CC:00:00:02")["error"])
        self.assertEqual(self.b.act("forget", "AA:BB:CC:00:00:01"), {"ok": True})
        self.assertEqual(self.calls[-1][-2:], ("o", "/org/bluez/hci0/dev_AA_BB_CC_00_00_01"))

    def test_bluetooth_that_was_switched_off(self):
        off = json.loads(bluez())
        for o in off["data"][0].values():
            if "org.bluez.Adapter1" in o:
                o["org.bluez.Adapter1"]["Powered"]["data"] = False
        self.broken = ("Powered",)
        with mock.patch.object(bluetooth, "quiet", lambda *a: json.dumps(off)), mock.patch.object(bluetooth, "unblock", lambda: setattr(self, "broken", ())):
            self.assertEqual(self.b.act("scan"), {"ok": True})
        with mock.patch.object(bluetooth, "quiet", lambda *a: json.dumps(off)), mock.patch.object(bluetooth, "unblock", lambda: None):
            self.broken = ("Powered",)
            self.assertIn("turn on", self.b.act("scan")["error"])

    def test_bad_requests(self):
        for action, mac in (("pair", "x; rm"), ("pair", None), ("connect", "aa:bb"), ("explode", "AA:BB:CC:00:00:01"), ("pair", "AA:BB:CC:00:00:01\n")):
            self.assertIn("error", self.b.act(action, mac))
        self.assertIn("error", self.b.act("pair", "11:11:11:11:11:11"))
        self.assertEqual(self.calls, [])


# ---------- batteries, notices ----------

GAMEPAD = "7cdb000000000000 0 0 0 0"
TOUCHPAD = "2420 10000 0 0 0 0"


class PadsTest(TempTest):
    def battery(self, name, inputs, **props):
        self.put(f"{name}/uevent", "".join(f"POWER_SUPPLY_{k}={v}\n" for k, v in {"NAME": name, "TYPE": "Battery", "SCOPE": "Device", **props}.items()))
        for n, (title, keys) in enumerate(inputs):
            self.put(f"{name}/device/input/input{n}/name", title + "\n")
            self.put(f"{name}/device/input/input{n}/capabilities/key", keys + "\n")

    def test_drivers(self):
        self.battery("a-ps-controller-battery-aa:bb", [("DualSense Wireless Controller Touchpad", TOUCHPAD), ("DualSense Wireless Controller", GAMEPAD)],
                     STATUS="Charging", PRESENT=1, CAPACITY=65)
        self.battery("b-hid-aa:bb-battery", [("Xbox Wireless Controller", GAMEPAD)], STATUS="Discharging", PRESENT=1, ONLINE=1, CAPACITY=85, MODEL_NAME="x")
        self.battery("c-xpadneo_battery_0", [("Xbox Wireless Controller", GAMEPAD)], STATUS="Discharging", CAPACITY_LEVEL="Low")
        self.battery("d-nintendo_switch_controller_battery_0", [("Nintendo Switch Pro Controller", GAMEPAD)], STATUS="Full", CAPACITY_LEVEL="Full")
        self.battery("e-hid-mouse-battery", [("A mouse", "1f0000 0 0 0 0")], STATUS="Discharging", CAPACITY=50)
        self.battery("f-new", [("Not heard from yet", GAMEPAD)], STATUS="Unknown", CAPACITY=100)
        self.battery("g-xone", [("Wired", GAMEPAD)], STATUS="Not charging", CAPACITY_LEVEL="Unknown")
        self.assertEqual([tuple(p.values()) for p in system.pads(self.dir)], [("DualSense Wireless Controller", 65, True), ("Xbox Wireless Controller", 85, False),
                         ("Xbox Wireless Controller", 15, False), ("Nintendo Switch Pro Controller", 100, True)])


class RoomTest(TempTest):
    def test_a_drive_that_never_answers(self):
        """The others still show, nobody waits long, and it isn't asked again while the first question hangs"""
        mounts = self.put("mounts", "/dev/a / ext4 rw 0 0\n/dev/b /media/My\\040stick vfat ro 0 0\nproc /proc proc rw 0 0\n")
        stuck, go, asked = False, threading.Event(), []
        self.addCleanup(go.set)

        def usage(mount):
            asked.append(mount)
            if stuck and mount != "/":
                go.wait(30)
            return mock.Mock(used=1, free=2, total=3)

        room = system.Room(wait=.2)
        names = lambda: [(d["name"], d["fixed"]) for d in system.disks(mounts)]
        both = [("System", False), ("My stick", True)]
        with mock.patch.object(system, "ROOM", room), mock.patch.object(system.shutil, "disk_usage", usage):
            self.assertEqual(names(), both)
            stuck, start, threads = True, time.monotonic(), threading.active_count()
            for _ in range(20):
                self.assertEqual(names(), both)  # with what it last said
            self.assertLess(time.monotonic() - start, 3)
            self.assertLessEqual(threading.active_count(), threads + 1)
            self.assertEqual((asked.count("/media/My stick"), asked.count("/")), (2, 21))
            room.keep = 0.1
            time.sleep(.15)
            self.assertEqual(names(), both[:1])
            stuck = False
            go.set()
            self.assertTrue(wait_for(lambda: names() == both))

    def test_a_drive_that_is_gone(self):
        mounts = self.put("mounts", "/dev/a / ext4 rw 0 0\n")
        with mock.patch.object(system, "ROOM", system.Room()), mock.patch.object(system.shutil, "disk_usage", side_effect=OSError("gone")):
            self.assertEqual(system.disks(mounts), [])


class HealthTest(TempTest):
    def setUp(self):
        super().setUp()
        self.h, self.t, self.disks = system.Health("http://127.0.0.1:1", lambda: True), {}, []
        self.down = self.restart = False
        self.h.jellyfin_down = lambda: self.down
        for name, new in (("temps", lambda: self.t), ("disks", lambda: self.disks), ("restart_pending", lambda: self.restart), ("failing_drives", lambda d: [])):
            p = mock.patch.object(system, name, new)
            p.start()
            self.addCleanup(p.stop)

    def run_for(self, start, minutes):
        for m in range(minutes + 1):
            self.h.step(start + m * 60)
        return [n["id"] for n in self.h.notices]

    def test_quiet_when_all_is_well(self):
        self.t = {"CPU": 60, "GPU": 80}
        self.disks = [{"name": "System", "dev": "/dev/a", "used": 5 * 10**11, "free": 5 * 10**11, "total": 10**12, "fixed": False},
                      {"name": "stick", "dev": "/dev/b", "used": 10**10, "free": 0, "total": 10**10, "fixed": False},
                      {"name": "disc", "dev": "/dev/c", "used": 10**11, "free": 0, "total": 10**11, "fixed": True}]
        self.assertEqual(self.run_for(5, 30), [])

    def test_disk(self):
        self.disks = [{"name": "System", "dev": "/dev/a", "used": 959 * 10**9, "free": 41 * 10**9, "total": 10**12, "fixed": False}]
        self.h.step(10)
        self.assertEqual(self.h.notices, [{"id": "disk-System", "title": "Storage is almost full", "text": "System has 41 GB left of 1000 GB."}])

    def test_jellyfin(self):
        self.down = True
        self.assertEqual(self.run_for(5, 14), [])  # still starting after boot
        self.assertEqual(self.run_for(900, 2), ["jellyfin"])
        self.down = False
        self.assertEqual(self.run_for(1200, 1), [])
        self.down = True
        self.assertEqual(self.run_for(2000, 3), [])  # a short restart
        self.assertEqual(self.run_for(2240, 2), ["jellyfin"])

    def test_heat(self):
        self.t = {"GPU": 90}
        self.assertEqual(self.run_for(1000, 9), [])
        self.assertEqual(self.run_for(1600, 1), ["heat-GPU"])
        self.t = {"GPU": 50}
        self.assertEqual(self.run_for(1720, 5), ["heat-GPU"])  # still there after the game
        self.assertEqual(self.run_for(2020, 30), [])

    def test_restart(self):
        self.put("boot/vmlinuz-6.12.9+deb13-amd64"), self.put("boot/vmlinuz-6.12.10+deb13-amd64"), self.put("boot/vmlinuz-6.99.0-cloud")
        pending = system_restart_pending
        self.assertFalse(pending(self.dir, "6.12.10+deb13-amd64"))
        self.assertTrue(pending(self.dir, "6.12.9+deb13-amd64"))
        lib = "usr/lib/x86_64-linux-gnu/libnvidia-ml.so."
        self.put(lib + "595.45.04")
        (self.dir / (lib + "1")).symlink_to("libnvidia-ml.so.595.45.04")
        self.put("sys/module/nvidia/version", "595.45.04\n")
        self.assertFalse(pending(self.dir, "6.12.10+deb13-amd64"))
        self.put("sys/module/nvidia/version", "595.44.01\n")
        self.assertTrue(pending(self.dir, "6.12.10+deb13-amd64"))

    def test_drives(self):
        self.put("sda2/errors_count", "0\n"), self.put("sdb1/errors_count", "3\n")
        v = lambda x: {"type": "b", "data": x}
        udisks = json.dumps({"data": [{"/a": {"org.freedesktop.UDisks2.Drive": {"Model": v("OK disk")}, "org.freedesktop.UDisks2.Drive.Ata": {"SmartFailing": v(False)}},
                                       "/b": {"org.freedesktop.UDisks2.Drive": {"Model": v("Bad disk")}, "org.freedesktop.UDisks2.Drive.Ata": {"SmartFailing": v(True)}},
                                       "/c": {"org.freedesktop.UDisks2.NVMe.Controller": {"SmartCriticalWarning": v(["temperature"])}}}]})
        with mock.patch.object(system, "quiet", lambda *a, **k: udisks):
            self.assertEqual(system_failing_drives([{"dev": "/dev/sdb1", "name": "Media"}], self.dir), ["Media", "Bad disk"])


system_restart_pending, system_failing_drives, system_tested = system.restart_pending, system.failing_drives, system.tested


# ---------- updates ----------

@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "needs git")
class UpdatesTest(TempTest):
    def git(self, where, *args):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@example.com"))}}
        return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True, check=True, env=env).stdout.strip()

    def release(self, installer, subject):
        self.put("repo/install.sh", installer)
        self.git(self.repo, "add", "."), self.git(self.repo, "commit", "-qm", subject)
        return self.git(self.repo, "rev-parse", "HEAD")

    def setUp(self):
        super().setUp()
        self.repo, self.here, self.source = self.dir / "repo", self.dir / "here", self.dir / "source"
        self.repo.mkdir()
        self.git(self.repo, "init", "-qb", "main")
        first = self.release("exit 1", "First")
        self.git(self.dir, "clone", "-q", str(self.repo), str(self.source))
        self.put("here/source", f"{self.source}\n"), self.put("here/version", first + "\n"), self.put("here/server.py", "old"), self.put("here/languages/de.json", "{}")
        for name, new in (("REPO", str(self.repo)), ("tested", lambda: self.passed or self.git(self.repo, "rev-parse", "HEAD")), ("ROOT_UPDATE", "/nowhere"), ("log", lambda *a: None), ("starts", lambda folder: (folder / "server.py").read_text() != "broken")):
            p = mock.patch.object(system, name, new)
            p.start()
            self.addCleanup(p.stop)
        self.passed = None
        self.u = system.Updates(self.here, self.dir / "data")

    def installer(self, content, code=0):
        return f'[ "$*" = "--ui-only --no-root" ] || exit 9\necho {content} > "{self.here}/server.py"; touch "{self.here}/new.py"; mkdir -p "{self.here}/languages"; echo {{}} > "{self.here}/languages/new.json"\ngit -C "{self.source}" rev-parse HEAD > "{self.here}/version"\nexit {code}\n'

    def install(self):
        self.assertEqual(self.u.act("install"), {"ok": True})
        self.assertTrue(wait_for(lambda: self.u.state != "working", 20))
        return self.u.status()

    def test_nothing_new(self):
        got = self.u.status()
        self.assertEqual((got["available"], got["notes"], got["state"], got["message"]), (False, [], "idle", ""))
        self.assertRegex(got["current"], r"^\d{1,2} [A-Z]\w\w \d{4}$")

    def test_saying_why_it_cannot_look(self):
        self.passed = "0" * 40
        self.repo.rename(self.dir / "moved")
        self.assertIn("internet", self.u.status()["message"])
        (self.here / "source").unlink()
        self.assertIn("installer", system.Updates(self.here, self.dir / "data").status()["message"])

    def test_installing(self):
        self.release(self.installer("new"), "Steam games on the home screen [skip ci]")
        got = self.u.status()
        self.assertEqual((got["available"], got["notes"]), (True, ["Steam games on the home screen"]))
        got = self.install()
        self.assertEqual((got["state"], got["available"], (self.here / "server.py").read_text()), ("done", False, "new\n"))

    def test_a_failed_update_puts_the_old_version_back(self):
        for script in (self.installer("half", 1), self.installer("broken").replace("echo broken", "printf broken")):
            self.release(script, "Bad")
            got = self.install()
            self.assertEqual((got["state"], got["available"], (self.here / "server.py").read_text(), (self.here / "new.py").exists()), ("failed", True, "old", False))
            self.assertEqual([f.name for f in (self.here / "languages").iterdir()], ["de.json"])
            self.assertIn("old version", got["message"])

    def test_a_power_cut_during_an_update(self):
        first = self.git(self.source, "rev-parse", "HEAD")
        new = self.release(self.installer("new"), "New")
        self.u.check()
        # Halfway through: a file is new already, but git hadn't noted it down, and its lock is still there
        shutil.copy(self.repo / "install.sh", self.source / "install.sh")
        (self.source / ".git/index.lock").touch()
        self.put("data/merging", new)
        self.u.check()  # only looking leaves it alone, because an update may be busy
        self.assertTrue((self.source / ".git/index.lock").exists())
        self.assertEqual(self.install()["state"], "done")
        self.assertIn("exit 1", (self.dir / "data/before-mending.patch").read_text())
        self.assertEqual((self.git(self.source, "rev-parse", "HEAD"), (self.here / "server.py").read_text()), (new, "new\n"))
        self.assertFalse((self.dir / "data/merging").exists())
        self.assertNotEqual(first, new)

    def test_own_work_in_the_folder_is_never_lost(self):
        self.put("data/merging", self.git(self.source, "rev-parse", "HEAD"))
        (self.source / "install.sh").write_text("echo mine")
        self.git(self.source, "commit", "-qam", "Mine")
        mine = self.git(self.source, "rev-parse", "HEAD")
        self.release(self.installer("new"), "New")
        self.assertEqual(self.install()["state"], "failed")
        self.assertEqual(self.git(self.source, "rev-parse", "HEAD"), mine)

    def test_a_power_cut_while_files_are_replaced(self):
        data = self.dir / "data"
        self.release(self.installer("new"), "New")
        self.install()
        self.assertFalse((data / "installing").exists())
        self.assertFalse(server.mend(self.here, data))  # it went well, so there is nothing to mend
        self.assertEqual((self.here / "server.py").read_text(), "new\n")
        self.put("data/installing", str(self.here))
        self.assertFalse(server.mend(self.dir / "elsewhere", data))
        self.assertTrue(server.mend(self.here, data))
        self.assertEqual((self.here / "server.py").read_text(), "old")
        self.assertEqual(list(self.here.glob("*.new")), [])
        self.assertFalse(server.mend(self.here, data))

    def test_old_locks_go_and_fresh_ones_stay(self):
        old, fresh = self.source / ".git/refs/remotes/origin/main.lock", self.source / ".git/index.lock"
        old.touch(), fresh.touch(), os.utime(old, (1e9, 1e9))
        self.u.tidy()
        self.assertEqual((old.exists(), fresh.exists()), (False, True))

    def test_no_update_on_a_full_disk(self):
        self.release(self.installer("new"), "New")
        with mock.patch.object(system.shutil, "disk_usage", return_value=mock.Mock(free=10**7)):
            self.assertIn("full", self.install()["message"])
        self.assertEqual((self.here / "server.py").read_text(), "old")

    def test_refusing(self):
        self.release(self.installer("new"), "New")
        (self.source / "install.sh").write_text("mine")
        self.assertIn("by hand", self.install()["message"])
        self.git(self.source, "checkout", "-q", "."), self.git(self.source, "checkout", "-qb", "other")
        self.assertIn("main version", self.install()["message"])
        self.git(self.source, "checkout", "-q", "main"), self.git(self.source, "remote", "set-url", "origin", "https://example.com/x.git")
        self.assertIn("somewhere else", self.install()["message"])
        (self.here / "source").unlink()
        self.assertIn("installer", self.install()["message"])
        self.assertEqual((self.here / "server.py").read_text(), "old")

    def test_only_tested_versions(self):
        self.passed = self.git(self.repo, "rev-parse", "HEAD")
        self.release(self.installer("untested"), "Untested")
        self.assertFalse(self.u.status()["available"])
        self.passed = "0" * 40  # not part of the main version
        self.u.check()
        self.assertFalse(self.u.info["available"])

    def test_updating_by_itself(self):
        restarts, on, busy, now = [], True, False, time.monotonic
        self.u.auto, self.u.busy = lambda: on, lambda: busy
        act = self.u.act
        self.u.act = lambda a: restarts.append(a) if a == "restart" else act(a)
        self.release(self.installer("new"), "Better menus")
        self.u.check()
        on = False
        self.assertIn("ready", self.u.news(now(), unused=True)["title"])
        on, busy = True, True
        self.assertIsNone(self.u.news(now(), unused=True))
        busy = False
        self.assertIsNone(self.u.news(now(), unused=False))
        self.assertEqual((self.u.state, (self.here / "server.py").read_text()), ("idle", "old"))
        self.u.news(now(), unused=True)
        self.assertTrue(wait_for(lambda: self.u.state == "done", 20))
        self.u.news(now(), unused=False)
        self.assertEqual(restarts, [])
        self.u.news(now(), unused=True)
        self.assertEqual(restarts, ["restart"])
        after = system.Updates(self.here, self.dir / "data", auto=lambda: True)
        after.check()
        self.assertEqual(after.news(now()), {"title": "Duskbox was updated", "text": "Better menus."})

    def test_a_bad_update_is_not_tried_over_and_over(self):
        self.u.auto = lambda: True
        self.release(self.installer("half", 1), "Bad")
        self.u.check()
        self.u.news(time.monotonic(), unused=True)
        self.assertTrue(wait_for(lambda: self.u.state == "failed", 20))
        with mock.patch.object(self.u, "act") as act:
            self.assertIn("couldn't", self.u.news(time.monotonic(), unused=True)["title"])
            act.assert_not_called()
            self.u.checked += 7 * 3600
            self.u.news(time.monotonic() + 7 * 3600, unused=True)
            act.assert_called_with("install")

    def test_what_is_new_comes_from_the_changelog(self):
        self.put("repo/CHANGELOG.md", "# Changes\n- **Old** thing\n"), self.release(self.installer("one"), "One")
        self.install()
        self.put("repo/CHANGELOG.md", "# Changes\n- **Away from home:** turn on `Tailscale`\n- Second\n- **Old** thing\n"), self.release(self.installer("two"), "Commit text nobody should read")
        u = system.Updates(self.here, self.dir / "data")
        got = u.status()
        self.assertEqual((got["available"], got["notes"], got["auto"]), (True, ["Away from home: turn on Tailscale", "Second"], False))
        self.assertEqual(u.news(time.monotonic(), unused=True)["title"], "A Duskbox update is ready")
        self.assertEqual(u.state, "idle")  # nothing is installed without asking
        self.u = u
        self.assertEqual(self.install()["last"], ["Away from home: turn on Tailscale", "Second"])

    def test_nothing_sent_out_yet(self):
        with mock.patch.object(system, "tested", lambda: ""):
            self.release(self.installer("new"), "Not sent")
            got = self.u.status()
        self.assertEqual((got["available"], got["message"]), (False, ""))

    def test_restart_waits_for_open_apps(self):
        self.u.busy = lambda: True
        self.assertIn("error", self.u.act("restart"))
        self.u.busy = lambda: False
        with mock.patch.object(system.threading, "Timer") as timer:
            self.assertEqual(self.u.act("restart"), {"ok": True})
        self.assertEqual(timer.call_args.kwargs["args"], ("systemctl", "--user", "--no-block", "restart", "duskbox.service"))


class MachinesTest(unittest.TestCase):
    def test_no_machines_or_no_access(self):
        import machines
        for uri, trouble in (("qemu:///system", False), ("", True)):
            with mock.patch.object(machines.shutil, "which", return_value="/usr/bin/virsh"), \
                    mock.patch.object(machines, "quiet", lambda *a, timeout=0: uri if a[-1] == "uri" else ""):
                self.assertEqual("error" in machines.Machines().status(), trouble)


class MendTest(TempTest):
    def test_starting_after_a_power_cut_runs_the_old_version(self):
        app = (self.dir / "app").resolve()
        app.mkdir()
        shutil.copy(server.HERE / "server.py", app)  # the new one, with the files it needs still missing
        self.put("share/duskbox-data/previous/server.py", "print('the old one runs')")
        self.put("share/duskbox-data/installing", str(app))
        r = subprocess.run([sys.executable, "-B", str(app / "server.py")], env={**os.environ, "XDG_DATA_HOME": str(self.dir / "share")}, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.strip(), "the old one runs", r.stderr)


class RootUpdateTest(TempTest):
    def test_a_damaged_copy_is_fetched_again(self):
        tool = types.ModuleType("root_update")
        exec(compile((server.HERE / "root-update").read_text(), "root-update", "exec"), tool.__dict__)
        tool.SOURCE, tool.TOOLS, tried = self.dir / "copy", {}, []
        self.put("copy/.git/index.lock", "")

        def fetch(tested):
            tried.append(tool.SOURCE.exists())
            if tried[-1]:
                raise subprocess.CalledProcessError(128, "git")
        sent = [{"tag_name": t, "draft": False, "prerelease": False, "created_at": at, "target_commitish": c * 40} for t, at, c in (("usb-image", "2027-03", "c"), ("v2027.01.02", "2027-01", "b"), ("v2027.02.03", "2027-02", "a"))]
        said = lambda req, timeout: io.BytesIO(json.dumps(sent if "/releases" in req.full_url else {"workflow_runs": [{"head_sha": "a" * 40}]}).encode())
        with mock.patch.object(tool, "fetch", fetch), mock.patch.object(tool.os, "geteuid", lambda: 0), mock.patch.object(tool.os, "umask"), \
                mock.patch.object(tool.sys, "argv", ["x"]), mock.patch.object(tool.urllib.request, "urlopen", said):
            tool.main()
            self.assertEqual((tool.newest(), system_tested()), ("a" * 40, "a" * 40))  # both choose the same
            sent.append({**sent[1], "created_at": "2027-04"})  # newer, but its checks didn't pass
            self.assertEqual(system_tested(), "")
            self.assertRaises(SystemExit, tool.newest)
            sent.clear()
            self.assertEqual(system_tested(), "")
        self.assertEqual(tried, [True, False])


class StartsTest(TempTest):
    def test_this_version_starts(self):
        self.assertTrue(system.starts(server.HERE))
        self.put("server.py", "import nothing_like_this")
        self.assertFalse(system.starts(self.dir))


class ExtrasTest(unittest.TestCase):
    def test_real_answers_without_any_of_the_tools(self):
        hub = server.Hub(server.load_apps())
        hub.open = mock.Mock(return_value={"ok": True})
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, PATH=d):
            x = server.Extras(hub, Path(d), lambda keep: None)
            x.steam.home = Path(d)
            self.assertEqual(x.get("games", {}), [])
            self.assertEqual(x.get("bluetooth", {}), {"on": False, "scanning": False, "devices": []})
            self.assertIn("error", x.post("bluetooth", {"action": "scan"}))
            self.assertEqual(x.get("game-image/220", {}), (b"", "image/png"))
            got = x.get("glance", {"full": [""]})
            self.assertEqual((got["pads"], got["notices"], got["playing"]), ([], [], None))
            for bad in ("", "1;2", "٣", None):
                self.assertIn("error", x.post("game", {"id": bad}))
            hub.open.assert_not_called()
            self.assertEqual(x.post("game", {"id": "220"}), {"ok": True})
            hub.open.assert_called_once_with("steam", "steam://rungameid/220")


if __name__ == "__main__":
    unittest.main()
