#!/usr/bin/env python3
"""Installs Duskbox on a virtual PC from the USB image, like a person would, and checks that the TV ends up on the home screen.
  test.py WORKFOLDER    (needs /dev/kvm, qemu, OVMF and xorriso)"""
import json, os, secrets, shutil, socket, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
disk, iso, key = work / "disk.qcow2", work / "test.iso", work / "key"
began = time.time()


def say(text):
    print(f"[{int(time.time() - began) // 60:3d} min] {text}", flush=True)


def run(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def pc(*extra, log):
    code = next(p for p in ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd") if os.path.exists(p))
    nvram = work / "nvram.fd"
    if not nvram.exists():
        shutil.copy(code.replace("CODE", "VARS"), nvram)
    monitor = work / "monitor"
    monitor.unlink(missing_ok=True)
    return subprocess.Popen(["qemu-system-x86_64", "-enable-kvm", "-machine", "q35", "-cpu", "host", "-smp", "4", "-m", "7G", "-display", "none",
        "-drive", f"if=pflash,format=raw,readonly=on,file={code}", "-drive", f"if=pflash,format=raw,file={nvram}",
        "-drive", f"file={disk},if=virtio,cache=unsafe", "-nic", "user,model=virtio,hostfwd=tcp:127.0.0.1:2222-:22", "-device", "virtio-vga,xres=1920,yres=1080",
        "-audiodev", "none,id=sound", "-device", "ich9-intel-hda", "-device", "hda-output,audiodev=sound", "-device", "qemu-xhci", "-device", "usb-tablet", "-serial", f"file:{work / log}",
        "-monitor", f"unix:{monitor},server,nowait", *map(str, extra)])


def screenshot(name):
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(work / "monitor"))
            time.sleep(.3)
            s.sendall(f"screendump {work / name}.ppm\n".encode())
            time.sleep(2)
        run("convert", work / f"{name}.ppm", work / f"{name}.png")
        (work / f"{name}.ppm").unlink()
        say(f"picture saved: {name}.png")
    except (OSError, subprocess.CalledProcessError) as err:
        say(f"no picture: {err}")


def ssh(command, check=True, timeout=120, quiet=False):
    r = subprocess.run(["ssh", "-i", key, "-p", "2222", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
                        "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=15", "owner@127.0.0.1", command],
                       stdin=subprocess.DEVNULL, timeout=timeout, text=True, stdout=subprocess.PIPE if quiet else None, stderr=subprocess.STDOUT if quiet else None)
    if check and r.returncode:
        raise SystemExit(f"FAIL ({r.returncode}): {command}\n{r.stdout or ''}")
    return r


def reachable(minutes=5):
    end = time.time() + minutes * 60
    while time.time() < end:
        try:
            if ssh("true", check=False, timeout=15, quiet=True).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            pass
        time.sleep(4)
    raise SystemExit("FAIL: the PC never came online")


def wait(proc, minutes, what):
    try:
        proc.wait(minutes * 60)
    except subprocess.TimeoutExpired:
        screenshot("stuck")
        proc.kill()
        raise SystemExit(f"FAIL: {what} took more than {minutes} minutes")


# ---------- the USB image, with answers for the questions a person would get ----------
word = secrets.token_hex(12)
run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key)
hashed = run("openssl", "passwd", "-6", "-stdin", input=word, text=True, capture_output=True).stdout.strip()
answers = work / "answers.cfg"
answers.write_text(f"""
d-i debian-installer/locale string en_US.UTF-8
d-i keyboard-configuration/xkb-keymap select us
d-i netcfg/choose_interface select auto
d-i passwd/user-fullname string Owner
d-i passwd/username string owner
d-i passwd/user-password-crypted password {hashed}
d-i time/zone string Etc/UTC
d-i partman-auto/disk string /dev/vda
d-i partman-auto/method string regular
d-i partman-auto/choose_recipe select atomic
d-i partman-partitioning/confirm_write_new_label boolean true
d-i partman/choose_partition select finish
d-i partman/confirm boolean true
d-i partman/confirm_nooverwrite boolean true
d-i grub-installer/only_debian boolean true
d-i grub-installer/bootdev string default
d-i finish-install/reboot_in_progress note
d-i preseed/late_command string sh /cdrom/duskbox/late.sh && echo 'owner ALL=(ALL) NOPASSWD: ALL' > /target/etc/sudoers.d/test && mkdir -p /target/home/owner/.ssh && echo '{key.with_suffix('.pub').read_text().strip()}' > /target/home/owner/.ssh/authorized_keys && in-target chown -R owner:owner /home/owner/.ssh
""")
run("bash", ROOT / "iso/build.sh", iso, answers)
run("qemu-img", "create", "-q", "-f", "qcow2", disk, "40G")

say("starting the PC from the USB image, to see its menu")
p = pc("-cdrom", iso, "-boot", "d", log="menu.log")
time.sleep(25)
screenshot("1-usb-menu")
p.kill()
p.wait()

say("installing Debian")
run("xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/install.amd/vmlinuz", work / "vmlinuz", "-extract", "/install.amd/initrd.gz", work / "initrd.gz", stderr=subprocess.DEVNULL)
p = pc("-cdrom", iso, "-no-reboot", "-kernel", work / "vmlinuz", "-initrd", work / "initrd.gz",
       "-append", "auto=true priority=critical file=/cdrom/duskbox/preseed.cfg DEBIAN_FRONTEND=text console=ttyS0 --- quiet", log="debian.log")
wait(p, 20, "installing Debian")

say("first start")
p = pc(log="first.log")
reachable()
screenshot("2-first-start")
ssh("grep -q duskbox /etc/profile.d/zz-duskbox.sh && test -f /opt/duskbox/install.sh && sudo -n true && cat /etc/debian_version")
ssh("mkdir -p ~/duskbox && cp -r /opt/duskbox/. ~/duskbox/")

say("installing Duskbox")
r = ssh("cd ~/duskbox && bash install.sh --yes > ~/install.log 2>&1; code=$?; tail -n 60 ~/install.log; grep -n WARNING ~/install.log; exit $code", check=False, timeout=45 * 60)
if r.returncode:
    screenshot("stuck")
    raise SystemExit("FAIL: the Duskbox installer stopped")
ssh("sudo systemctl poweroff", check=False)
wait(p, 3, "shutting down")

say("starting into Duskbox")
p = pc(log="duskbox.log")
reachable()
time.sleep(75)
screenshot("3-duskbox")
ssh("export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user --no-pager -n 40 status duskbox; journalctl --user -u duskbox --no-pager -n 60; tail -n 25 ~/.local/share/duskbox-data/apps.log; df -h /; free -m", check=False)
ssh("~/.local/bin/duskbox doctor", check=False)
checks = {
    "it signed in by itself, on Wayland": "loginctl show-session $(loginctl show-user owner -p Display --value) -p Type --value | grep -qx wayland",
    "the Duskbox service runs": "XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user is-active duskbox",
    "the home screen answers": "curl -sf http://127.0.0.1:8484/api/state",
    "Chrome shows the home screen": "pgrep -f -- '--app=http://127.0.0.1:8484/'",
    "Chrome loaded the controller extension": "ls -d ~/.local/share/duskbox-data/home/*/Extensions/*/ | grep -v Temp",
    "Jellyfin answers": "for i in $(seq 30); do curl -sf http://127.0.0.1:8096/health && exit 0; sleep 2; done; exit 1",
    "the lock screen is off": "grep -q 'Autolock=false' ~/.config/kscreenlockerrc",
    "the duskbox command works": "bash -lc 'command -v duskbox'",
}
failed = [name for name, command in checks.items() if ssh(command, check=False, quiet=True).returncode]
for name in checks:
    print("FAIL" if name in failed else "ok  ", name)

api = "curl -sf -H 'X-Duskbox: 1' -d '{}' http://127.0.0.1:8484/api/"


def add(kind, app_id, look):
    """Installs an app the way the TV does"""
    print(ssh(f"curl -sf 'http://127.0.0.1:8484/api/{look}' | head -c 400", check=False, quiet=True).stdout)
    print(ssh(api.replace("{}", json.dumps({"action": "install", "kind": kind, "id": app_id})) + "store", check=False, quiet=True).stdout)
    end = time.time() + 12 * 60
    while time.time() < end:
        got = ssh("curl -sf http://127.0.0.1:8484/api/store-status", check=False, quiet=True).stdout
        if '"working"' not in got:
            break
        time.sleep(5)
    print(got)
    if '"done"' not in got:
        ssh("XDG_RUNTIME_DIR=/run/user/$(id -u) journalctl --user -u duskbox --no-pager -n 30", check=False)
        failed.append(f"installing {app_id}")
    else:
        print("ok   installed", app_id)


say("updating the tools that run as root")   # an older apps tool has to be replaced by the tested one
ssh("sudo sh -c 'echo \"# old\" >> /usr/local/sbin/duskbox-apps'; sudo -n /usr/local/sbin/duskbox-root-update; echo \"exit $?\"; tail -n 1 /usr/local/sbin/duskbox-apps; "
    "sudo cat /etc/sudoers.d/duskbox-apps; curl -sf http://127.0.0.1:8484/api/update", check=False, timeout=300)
say("installing apps from the TV")
add("server", "uptimekuma", "store-server")
add("app", "org.videolan.VLC", "store?q=vlc")
say("opening an app, then going home")
ssh(api.replace("{}", '{"id":"flat-org.videolan.VLC"}') + "open", check=False)
time.sleep(20)
screenshot("4-vlc")
ssh(api + "home", check=False)
time.sleep(5)
screenshot("5-home-again")


say("opening every app from the couch")   # only the TV's own ways are used: no desktop, mouse or terminal
SLOW = {"steam": 150, "epic": 100, "claude": 60, "youtube": 50, "jellyfin": 50, "retroarch": 50, "fcast": 50}
got = json.loads(ssh("curl -sf http://127.0.0.1:8484/api/apps", quiet=True).stdout)
state = lambda: json.loads(ssh("curl -s http://127.0.0.1:8484/api/state", check=False, quiet=True).stdout or "{}")
tour, lines = [], [ssh("df -h / | tail -n 1; free -m | head -n 2; ~/.local/bin/duskbox doctor", check=False, quiet=True).stdout]
for a in got:
    if a.get("action") or a["id"] in ("rocketleague", "windows"):   # pages of Duskbox, and two that need a game first
        continue
    told = ssh(api.replace("{}", json.dumps({"id": a["id"]})) + "open", check=False, quiet=True).stdout.strip()
    time.sleep(SLOW.get(a["id"], 30))
    screenshot(f"app-{len(tour) + 10}-{a['id']}")
    s = state()
    open_ = a["id"] in s.get("running", []) and s.get("front", a["id"]) == a["id"]
    ssh(api + "home", check=False, quiet=True)
    ssh(api.replace("{}", json.dumps({"id": a["id"]})) + "close", check=False, quiet=True)
    end, gone = time.time() + 40, False
    while time.time() < end and not gone:
        time.sleep(2)
        gone = a["id"] not in state().get("running", [])
    tour.append(a["id"])
    lines.append(f"{'ok  ' if open_ and gone else 'LOOK'} {a['name']:<18} {'opened' if open_ else 'did not stay open'}, {'closed' if gone else 'did not close'}  {told[:90]}  {str(s.get('error') or '')[:120]}")
    print(lines[-1], flush=True)
lines.append(ssh("tail -n 60 ~/.local/share/duskbox-data/apps.log", check=False, quiet=True).stdout)
(work / "results.txt").write_text("\n".join(lines))
pictures = sorted(work.glob("app-*.png"))
for n in range(0, len(pictures), 6):   # a few sheets are easier to go through than thirty pictures
    run("montage", "-label", "%t", *pictures[n:n + 6], "-tile", "2x3", "-geometry", "960x540+6+6", "-quality", "82", work / f"sheet-{n // 6 + 1}.jpg")

p.kill()
if failed:
    raise SystemExit("FAIL: " + ", ".join(failed))
say("a complete install works")
