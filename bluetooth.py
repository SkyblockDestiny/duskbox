"""Bluetooth through BlueZ, the Linux Bluetooth service.

busctl reads the devices and does one-off jobs. BlueZ stops searching as soon as whoever asked for it is gone, and pairing needs
an "agent" that stays connected, so while either is going on a bluetoothctl runs in the background and does both."""
import json, re, subprocess, threading, time

from system import quiet

SCAN = 120
MAC = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
KINDS = (("input-gaming", "gamepad"), ("audio-", "audio"), ("input-keyboard", "keyboard"), ("input-", "mouse"), ("phone", "phone"))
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


class Bluetooth:
    def __init__(self):
        self.lock, self.helper, self.scan_ends, self.jobs = threading.Lock(), None, 0, set()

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
        return {"on": bool(adapter and tree[adapter]["org.bluez.Adapter1"].get("Powered")), "scanning": self.scanning, "devices": sorted(devices.values(), key=order)}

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
            self.helper = subprocess.Popen(["bluetoothctl", "--agent", "NoInputNoOutput"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                           stderr=subprocess.DEVNULL, text=True)
        except OSError:
            return False
        threading.Thread(target=self.mind, args=(self.helper,), daemon=True).start()
        return True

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
            if not busctl("set-property", "org.bluez", adapter, "org.bluez.Adapter1", "Powered", "b", "true"):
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
            if not call("Pair", 45) and not self.objects().get(path, {}).get("org.bluez.Device1", {}).get("Paired"):
                return False
        # Trusted devices reconnect by themselves
        busctl("set-property", "org.bluez", path, "org.bluez.Device1", "Trusted", "b", "true")
        return call("Connect", 25) or action == "pair"
