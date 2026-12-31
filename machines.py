"""The virtual machines on this PC, through libvirt's virsh. vm.sh installs what this needs."""
import re, shutil, subprocess

from system import log, quiet

VIRSH = ("virsh", "-c", "qemu:///system")
STATES = {1: "on", 2: "on", 3: "paused", 4: "stopping", 5: "off", 6: "crashed", 7: "asleep"}
ACTIONS = {"start": "start", "stop": "shutdown", "restart": "reboot", "force": "destroy", "resume": "resume"}
FAILED = {"start": "It didn't start. The control panel shows why.", "resume": "It didn't continue."}


def parse(text):
    """virsh domstats prints a block per machine: Domain: 'name', then key=value lines"""
    out = []
    for block in re.split(r"^Domain: ", text, flags=re.M)[1:]:
        name, _, rest = block.partition("\n")
        info = dict(l.strip().split("=", 1) for l in rest.splitlines() if "=" in l)
        number = lambda k: int(info[k]) if info.get(k, "").isdigit() else 0
        out.append({"name": name.strip().strip("'"), "state": STATES.get(number("state.state"), "off"),
                    "memory": round(number("balloon.maximum") / 2**20, 1), "cores": number("vcpu.maximum")})
    return sorted(out, key=lambda m: (m["state"] == "off", m["name"].lower()))


class Machines:
    def list(self):
        return parse(quiet(*VIRSH, "domstats", "--state", "--balloon", "--vcpu", timeout=8))

    def status(self):
        out = {"installed": bool(shutil.which("virsh")), "machines": self.list()}
        if out["installed"] and not out["machines"] and not quiet(*VIRSH, "uri", timeout=8):  # it says so when it may, also without any machines
            out["error"] = "Duskbox can't reach the virtual machines yet. Restart the PC, then look again."
        return out

    def known(self, name):
        """Only names that libvirt just told us, and none that a program could take for an option"""
        return isinstance(name, str) and not name.startswith("-") and any(m["name"] == name for m in self.list())

    def act(self, action, name):
        if action not in ACTIONS or not self.known(name):
            return {"error": "That machine isn't there any more."}
        try:
            r = subprocess.run([*VIRSH, ACTIONS[action], "--domain", name], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as err:
            log(f"{action} {name}: {err}")
            return {"error": "That took too long. Try again."}
        if r.returncode:
            log(f"{action} {name}: {r.stderr.strip()}")
            return {"error": FAILED.get(action, "That didn't work.")}
        return {"ok": True}
