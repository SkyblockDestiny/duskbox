#!/usr/bin/env bash
# Shares this PC's folders with the other devices at home.
#   bash nas.sh setup       turn sharing on, and choose its password
#   bash nas.sh password    change the password
#   bash nas.sh add-drive   add another drive, for more space
#   bash nas.sh status      show what is shared and how to connect
#   bash nas.sh off         stop sharing (your files stay where they are)
set -Eeuo pipefail

login=family   # what people type to connect. It can open the shared folders and nothing else on this PC
drives="$HOME/Drives"

ask_password() {   # leaves it in $password
  local again
  while :; do
    read -rsp "Choose a password for shared files (8 characters or more): " password; echo
    [ "${#password}" -ge 8 ] || { echo "That's too short."; continue; }
    read -rsp "Type it again: " again; echo
    [ "$password" = "$again" ] && return
    echo "Those didn't match."
  done
}

set_password() { printf '%s\n%s\n' "$password" "$password" | sudo smbpasswd -s -a "$login" >/dev/null; }

share() {   # name, folder, description
  cat <<S

[$1]
   comment = $3
   path = $2
   valid users = $login
   force user = $USER
   read only = no
   create mask = 0664
   directory mask = 0775
S
}

config() {
  cat <<S
# Written by Duskbox. The file from before is smb.conf.before-duskbox
[global]
   server role = standalone server
   server string = Duskbox
   workgroup = WORKGROUP
   map to guest = never
   # Home networks and Tailscale only, whatever the router does
   hosts allow = 127. 10. 172.16.0.0/12 192.168. 169.254. 100.64.0.0/10 ::1 fe80::/10 fc00::/7
   hosts deny = ALL
   server min protocol = SMB3
   server smb encrypt = desired
   disable netbios = yes
   smb ports = 445
   load printers = no
   disable spoolss = yes
   log file = /var/log/samba/log.%m
   max log size = 1000
   # Keeps Macs quick, and their extra information out of sight
   vfs objects = catia fruit streams_xattr
   fruit:metadata = stream
   fruit:model = MacSamba
   fruit:veto_appledouble = no
   fruit:wipe_intentionally_left_blank_rfork = yes
   fruit:delete_empty_adfiles = yes
S
  share Shared "$HOME/Shared" "Anything the household wants to share"
  share Media "$HOME/Media" "Movies, shows and music for Jellyfin"
  share Drives "$drives" "Extra drives"
}

setup() {
  printf '\n\033[1m==> File sharing\033[0m\n'
  sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends samba wsdd2 avahi-daemon libnss-mdns
  mkdir -p "$HOME/Shared" "$HOME/Media" "$drives"
  id "$login" >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin "$login"
  local new; new=$(mktemp)
  config > "$new"
  testparm -s "$new" >/dev/null 2>&1 || die "The sharing settings have a mistake, so nothing was changed."
  if [ -f /etc/samba/smb.conf ] && [ ! -f /etc/samba/smb.conf.before-duskbox ]; then
    sudo cp /etc/samba/smb.conf /etc/samba/smb.conf.before-duskbox
  fi
  sudo install -m644 "$new" /etc/samba/smb.conf
  set_password
  # Lets Macs, phones and Linux PCs find this PC by themselves; wsdd2 does the same for Windows
  sudo mkdir -p /etc/avahi/services
  sudo tee /etc/avahi/services/duskbox-files.service >/dev/null <<'S'
<?xml version="1.0" standalone='no'?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group><name replace-wildcards="yes">%h</name><service><type>_smb._tcp</type><port>445</port></service></service-group>
S
  sudo systemctl enable smbd wsdd2 avahi-daemon
  sudo systemctl restart smbd wsdd2 avahi-daemon
  sudo systemctl disable --now nmbd 2>/dev/null || true   # only very old versions of Windows need it
}

list_drives() {   # path|filesystem|id|size|label for drives that aren't in use. Labels can hold anything, so only plain characters pass
  lsblk --json --paths -o PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINTS,PTTYPE,RO | python3 -c '
import json, re, sys
known = open("/etc/fstab").read()
def walk(devs):
    for d in devs:
        kids = d.get("children") or []
        fs, uid = d["fstype"] or "", d["uuid"] or ""
        used = any(d["mountpoints"]) or d["ro"] or (uid and uid in known)
        if d["type"] in ("disk", "part") and not kids and not used:
            if fs in ("ext4", "xfs", "btrfs", "ntfs", "exfat"):
                print(d["path"], fs, uid, d["size"], re.sub(r"[^\w .-]", "", d["label"] or ""), sep="|")
            elif d["type"] == "disk" and not fs and not d["pttype"]:
                print(d["path"], "empty", "", d["size"], "", sep="|")
        walk(kids)
walk(json.load(sys.stdin)["blockdevices"])'
}

add_drive() {
  local found=() line n=0 pick dev fs uuid size label name typed opts
  mapfile -t found < <(list_drives)
  [ "${#found[@]}" -gt 0 ] || die "No unused drive found. Plug it in and try again. Drives with several partitions, or one of an unknown kind, need preparing by hand."
  for line in "${found[@]}"; do
    n=$((n + 1)); IFS='|' read -r dev fs uuid size label <<<"$line"
    echo "  $n) $dev  $size  $fs  $label"
  done
  read -rp "Which one? [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,3}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  IFS='|' read -r dev fs uuid size label <<<"${found[$((pick - 1))]}"
  read -rp "Name for it, such as Films (letters, numbers, - and _): " name
  [[ "$name" =~ ^[A-Za-z0-9_-]{1,16}$ ]] || die "Use 1 to 16 letters, numbers, - or _. Nothing was changed."
  [ ! -e "$drives/$name" ] || die "There already is something called $name. Nothing was changed."
  if [ "$fs" = empty ]; then
    [ -z "$(sudo wipefs --no-act "$dev")" ] || die "$dev isn't empty after all, so it was left alone."
    read -rp "$dev ($size) is empty and has to be prepared first. Type $dev to go ahead: " typed
    [ "$typed" = "$dev" ] || die "Nothing was changed."
    sudo mkfs.ext4 -q -m 0 -L "$name" "$dev"
    fs=ext4 uuid=$(sudo blkid -s UUID -o value "$dev")
  fi
  [ -n "$uuid" ] || die "This drive has no id, so it can't be added safely."
  opts="nofail,x-systemd.device-timeout=10s,noatime"   # nofail: the PC still starts when the drive is missing
  case "$fs" in
    ntfs) fs=ntfs3; opts+=",uid=$(id -u),gid=$(id -g)" ;;
    exfat) opts+=",uid=$(id -u),gid=$(id -g)" ;;
  esac
  mkdir -p "$drives/$name"
  sudo cp /etc/fstab /etc/fstab.before-duskbox
  echo "UUID=$uuid ${drives// /\\040}/$name $fs $opts 0 0" | sudo tee -a /etc/fstab >/dev/null
  sudo systemctl daemon-reload
  if ! sudo mount "$drives/$name"; then
    sudo cp /etc/fstab.before-duskbox /etc/fstab
    sudo systemctl daemon-reload
    rmdir "${drives:?}/${name:?}"
    die "The drive couldn't be opened, so the settings were put back as they were."
  fi
  case "$fs" in ext4 | xfs | btrfs) sudo chown "$USER:" "$drives/$name" ;; esac
  echo "Done. It's at Drives/$name, on this PC and in the shared folders."
}

status() {
  local host; host=$(hostname)
  if ! systemctl is-active -q smbd; then echo "File sharing is off. Turn it on with: bash nas.sh setup"; return; fi
  cat <<S

Shared folders: Shared, Media and Drives. Name: $login, with the password you chose.
  Windows        File Explorer, in the address bar:   \\\\$host
  Mac            Finder > Go > Connect to Server:     smb://$host.local
  iPhone, iPad   Files > ... > Connect to Server:     smb://$host.local
  Android        any file manager that can open network (SMB) folders
S
}

sharing() {
  [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not root."
  case "${1:-status}" in
    setup)
      if [ "${2:-}" = --password-stdin ]; then IFS= read -r password; else ask_password; fi
      setup; status ;;
    password) ask_password; set_password; echo "Password changed." ;;
    add-drive) add_drive ;;
    status) status ;;
    off) sudo systemctl disable --now smbd wsdd2; echo "File sharing is off. Your files are still in place." ;;
    *) sed -n '2,7p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  die() { echo "$*" >&2; exit 1; }
  sharing "$@"
fi
