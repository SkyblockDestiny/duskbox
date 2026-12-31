"""Bluetooth through BlueZ, the Linux Bluetooth service.

busctl reads the devices and does one-off jobs. BlueZ stops searching as soon as whoever asked for it is gone, and pairing needs
an "agent" that stays connected, so while either is going on a bluetoothctl runs in the background and does both."""
import json, os, re, struct, subprocess, threading, time

from system import quiet

SCAN = 120
MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
KINDS = (("input-gaming", "gamepad"), ("audio-", "audio"), ("input-keyboard", "keyboard"), ("input-", "mouse"), ("phone", "phone"))
# What bluetoothctl prints when a code has to be typed on the device. Only its own [agent] lines count, not a device's name
CODE = re.compile(r"^(?:\[[^\]\n]*\][#>][ \t]*)*\[agent\][ \t]*(?:Passkey|PIN code):[ \t]*(\d{4,16})\b", re.M)
COLOURS = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08]")
FAILED = {"pair": "That didn't work. Put the device in pairing mode and try again.",
          "connect": "It didn't answer. Turn it on, or press a button on it, and try again.",
          "disconnect": "Couldn't disconnect it.", "forget": "Couldn't forget it."}


def busctl(*args, timeout=5):
    """True, or False with BlueZ's reason in the log"""
    try:
        return subprocess.run(["busctl", "--system", f"--timeout={timeout}", *args], stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                              timeout=timeout + 5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def code_in(text):
    """The last code to type on a device in bluetoothctl's output, or None"""
    found = CODE.findall(COLOURS.sub("", text).replace("\r", "\n"))
    return found[-1] if found else None


def unblock():
    """Lift the kernel's own Bluetooth switch, which airplane mode turns off. Whoever sits at the PC may write to it"""
    try:
        switch = os.open("/dev/rfkill", os.O_WRONLY)
        try:
            os.write(switch, struct.pack("<IBBBB", 0, 2, 3, 0, 0))  # Bluetooth, change all, not blocked
        finally:
            os.close(switch)
        time.sleep(.5)  # until BlueZ has noticed
    except OSError:
        pass


class Bluetooth:
    def __init__(self):
        self.lock, self.helper, self.scan_ends, self.jobs = threading.Lock(), None, 0, set()
        self.pairing, self.heard, self.code = False, "", None

    @staticmethod
    def objects():
        """object path -> interface -> property -> value"""
        try:
            tree = json.loads(quiet("busctl", "--system", "--json=short", "call", "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"))["data"][0]
            return {path: {name: {k: v["data"] for k, v in props.items()} for name, props in faces.items()} for path, faces in tree.items()}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return {}

    @staticmethod
    def adapter(tree):
        found = [(not o["org.bluez.Adapter1"].get("Powered"), p) for p, o in sorted(tree.items()) if "org.bluez.Adapter1" in o]
        return min(found)[1] if found else None

    def device(self, tree, mac):
        paths = [p for p, o in tree.items() if o.get("org.bluez.Device1", {}).get("Address") == mac]
        return max(paths, key=lambda p: bool(tree[p]["org.bluez.Device1"].get("Paired")), default=None)

    @property
    def scanning(self):
        return bool(self.helper and self.helper.poll() is None and time.monotonic() < self.scan_ends)

    def status(self):
        tree = self.objects()
        adapter, devices = self.adapter(tree), {}
        for o in tree.values():
            d = o.get("org.bluez.Device1")
            # Without a name it is just some passing gadget nobody could recognise
            if not d or not d.get("Name") or not MAC.fullmatch(d.get("Address", "")) or d.get("Blocked"):
                continue
            name = d.get("Alias") or d["Name"]
            kind = next((k for start, k in KINDS if d.get("Icon", "").startswith(start)), None)
            if not kind:
                kind = "gamepad" if re.search(r"controller|gamepad|joy-con|xbox", name, re.I) else "other"
            new = {"id": d["Address"], "name": name[:80], "kind": kind, "paired": bool(d.get("Paired")), "connected": bool(d.get("Connected")),
                   "battery": o.get("org.bluez.Battery1", {}).get("Percentage")}
            if d["Address"] not in devices or new["paired"]:
                devices[d["Address"]] = new
        order = lambda d: (not d["connected"], not d["paired"], d["kind"] != "gamepad", d["name"].lower())
        code = self.code
        return {**({"code": code} if code else {}), "on": bool(adapter and tree[adapter]["org.bluez.Adapter1"].get("Powered")), "scanning": self.scanning, "devices": sorted(devices.values(), key=order)}

    # ---------- the helper that stays connected ----------
    def tell(self, line):
        try:
            self.helper.stdin.write(line + "\n")
            self.helper.stdin.flush()
        except (OSError, ValueError, AttributeError):
            pass

    def start_helper(self):
        """Called with the lock held"""
        if self.helper and self.helper.poll() is None:
            return True
        try:
            # NoInputNoOutput: devices that can't show a code, such as controllers and headphones, pair without asking anything
            self.helper = subprocess.Popen(["bluetoothctl", "--agent", "NoInputNoOutput"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, text=True)
        except OSError:
            return False
        threading.Thread(target=self.listen, args=(self.helper.stdout,), daemon=True).start()
        threading.Thread(target=self.mind, args=(self.helper,), daemon=True).start()
        return True

    def listen(self, out):
        """Read all it prints, or it would get stuck, and pick out a code"""
        try:
            while chunk := os.read(out.fileno(), 4096):
                self.hear(chunk.decode("utf-8", "replace"))
            out.close()
        except (OSError, ValueError, TypeError):
            pass

    def hear(self, text):
        with self.lock:
            if self.pairing:
                self.heard += text  # a code can arrive in pieces
                self.code = code_in(self.heard) or self.code
                self.heard = self.heard[-2000:]

    def mind(self, helper):
        """Stop it when it is no longer needed"""
        time.sleep(1)  # it ignores this until its agent is registered
        self.tell("default-agent")
        while helper.poll() is None:
            time.sleep(.5)
            with self.lock:
                if not self.jobs and time.monotonic() >= self.scan_ends:
                    self.scan_ends, self.helper = 0, None
                    break
        helper.terminate()
        try:
            helper.wait(5)
        except subprocess.TimeoutExpired:
            helper.kill()
            helper.wait()
        helper.stdin.close()

    # ---------- what the screen may ask ----------
    def act(self, action, mac=""):
        if action == "stop":
            with self.lock:
                self.scan_ends = 0
                self.tell("scan off")
            return {"ok": True}
        if action != "scan" and (action not in FAILED or not isinstance(mac, str) or not MAC.fullmatch(mac)):
            return {"error": "Unknown action."}
        tree = self.objects()
        adapter = self.adapter(tree)
        if not adapter:
            return {"error": "This PC has no Bluetooth, or it isn't working."}
        if action in ("scan", "pair", "connect") and not tree[adapter]["org.bluez.Adapter1"].get("Powered"):
            on = lambda: busctl("set-property", "org.bluez", adapter, "org.bluez.Adapter1", "Powered", "b", "true")
            if not on() and (unblock() or not on()):
                return {"error": "Bluetooth won't turn on."}
        if action == "scan":
            with self.lock:
                if not self.start_helper():
                    return {"error": "Bluetooth isn't available."}
                self.scan_ends = time.monotonic() + SCAN
                self.tell("scan on")
            return {"ok": True}
        path = self.device(tree, mac)
        if not path:
            return {"error": "That device is no longer in range."}
        with self.lock:
            if mac in self.jobs:
                return {"ok": True}
            self.jobs.add(mac)
        result = []

        def work():
            try:
                result.append(self.do(action, path))
            finally:
                with self.lock:
                    self.jobs.discard(mac)
        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(8)  # usually long enough to say how it went; otherwise the device list will show it
        return {"error": FAILED[action]} if result == [False] else {"ok": True}

    def do(self, action, path):
        call = lambda method, timeout: busctl("call", "org.bluez", path, "org.bluez.Device1", method, timeout=timeout)
        if action == "forget":
            return busctl("call", "org.bluez", path.rsplit("/", 1)[0], "org.bluez.Adapter1", "RemoveDevice", "o", path)
        if action == "disconnect":
            return call("Disconnect", 10)
        if action == "pair":
            with self.lock:
                fresh = not (self.helper and self.helper.poll() is None)
                self.start_helper()
            if fresh:
                time.sleep(1.5)  # until its agent is registered
            with self.lock:
                self.pairing, self.heard, self.code = True, "", None
            try:
                paired = call("Pair", 45)
            finally:
                with self.lock:
                    self.pairing, self.heard, self.code = False, "", None
            if not paired and not self.objects().get(path, {}).get("org.bluez.Device1", {}).get("Paired"):
                return False
        # Trusted devices reconnect by themselves
        busctl("set-property", "org.bluez", path, "org.bluez.Device1", "Trusted", "b", "true")
        return call("Connect", 25) or action == "pair"
