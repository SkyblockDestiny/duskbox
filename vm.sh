#!/usr/bin/env bash
# Virtual machines, containers and a web control panel, for running other systems next to Duskbox.
#   bash vm.sh setup            install it all
#   bash vm.sh status           list the machines, and where the control panel is
#   bash vm.sh backup [NAME]    back up one machine, or all of them
#   bash vm.sh restore NAME     put a machine back as it was in its newest backup
#   bash vm.sh nightly FOLDER   back up every machine each night at 4:00, keeping the last 3
#   bash vm.sh nightly off      stop doing that
set -Eeuo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
tool=/usr/local/sbin/duskbox-vm-backup
die() { echo "$*" >&2; exit 1; }

setup() {
  printf '\n\033[1m==> Virtual machines and web control panel\033[0m\n'
  [ -e /dev/kvm ] || echo "WARNING: virtualization is off. Turn on SVM (AMD) or VT-x (Intel) in the BIOS, or machines will be very slow."
  sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends \
    cockpit cockpit-machines cockpit-podman cockpit-storaged \
    libvirt-daemon-system libvirt-clients qemu-system-x86 qemu-utils qemu-system-modules-spice ovmf swtpm-tools virtinst virt-viewer \
    dnsmasq-base osinfo-db gir1.2-libosinfo-1.0 python3-gi iptables
  # Docker blocks forwarded traffic, and only this way of writing firewall rules lets machines past it to the internet
  sudo touch /etc/libvirt/network.conf
  grep -q '^firewall_backend' /etc/libvirt/network.conf ||
    echo 'firewall_backend = "iptables"' | sudo tee -a /etc/libvirt/network.conf >/dev/null
  sudo systemctl enable --now libvirtd cockpit.socket
  sudo systemctl restart libvirtd
  sudo virsh net-autostart default >/dev/null
  sudo virsh net-start default >/dev/null 2>&1 || true   # already running
  sudo usermod -aG libvirt "$USER"
  # Owned by root, because the nightly backup runs as root and must not run a file that others can change
  sudo install -m755 "$here/vm-backup.sh" "$tool"
  echo "Good to know: from now on, programs running as $USER can control this whole PC through its machines."
  echo "Restart the PC, or sign out and in, before managing machines from the TV."
}

status() {
  command -v virsh >/dev/null || { echo "Not installed. Run: bash vm.sh setup"; return; }
  sudo virsh list --all
  cat <<S
Control panel: https://$(hostname -I | cut -d' ' -f1):9090   (sign in with your Linux name and password)
Your browser will warn about the certificate the first time, because this PC made it itself.
S
}

nightly() {
  if [ "${1:-}" = off ]; then
    sudo systemctl disable --now duskbox-vm-backup.timer
    echo "Nightly backups are off. The backups you have are still there."
    return
  fi
  [ -n "${1:-}" ] && [ -d "$1" ] || die "Name a folder that exists, best on another drive. For example: bash vm.sh nightly ~/Drives/Backup"
  local folder; folder=$(realpath "$1")
  [[ "$folder" =~ ^/[A-Za-z0-9_./-]+$ ]] || die "Use a folder without spaces or special characters in its name."
  sudo tee /etc/systemd/system/duskbox-vm-backup.service >/dev/null <<S
[Unit]
Description=Back up virtual machines
# Not when the backup drive is missing, or it would fill the system drive instead
RequiresMountsFor=$folder
ConditionPathExists=$folder

[Service]
Type=oneshot
ExecStart=$tool backup $folder
Nice=15
IOSchedulingClass=idle
S
  sudo tee /etc/systemd/system/duskbox-vm-backup.timer >/dev/null <<'S'
[Unit]
Description=Back up virtual machines every night

[Timer]
OnCalendar=*-*-* 04:00
Persistent=true

[Install]
WantedBy=timers.target
S
  sudo systemctl daemon-reload
  sudo systemctl enable --now duskbox-vm-backup.timer
  echo "Every machine is backed up at 4:00 to $folder/duskbox-machines. A running one shuts down for the copy and then starts again."
}

place() {   # the nightly folder if there is one, then the first extra drive, then the home folder
  local f d
  f=$(sed -n 's/^RequiresMountsFor=//p' /etc/systemd/system/duskbox-vm-backup.service 2>/dev/null || true)
  if [ -z "$f" ]; then
    for d in "$HOME"/Drives/*/; do if mountpoint -q "$d"; then f=${d%/}; break; fi; done
  fi
  echo "${f:-$HOME}"
}

main() {
  [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not root."
  case "${1:-status}" in
    setup) setup; status ;;
    status) status ;;
    backup) sudo "$tool" backup "$(place)" "${@:2:1}" ;;
    restore)
      [ -n "${2:-}" ] || die "Which one? bash vm.sh restore NAME"
      echo "This replaces the disks of $2 with its newest backup. Anything newer in it is lost."
      read -rp "Type $2 to go ahead: " sure
      [ "$sure" = "$2" ] || die "Nothing was changed."
      sudo "$tool" restore "$(place)" "$2" ;;
    nightly) nightly "${2:-}" ;;
    *) sed -n '2,8p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
