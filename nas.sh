#!/usr/bin/env bash
# Shares this PC's folders with the other devices at home.
#   bash nas.sh setup           turn sharing on, and choose its password
#   bash nas.sh password        change the password
#   bash nas.sh add-drive       add another drive, for more space
#   bash nas.sh mirror          join two empty drives, so your files survive if one breaks
#   bash nas.sh replace-drive   put a new drive in a mirror in place of a broken one
#   bash nas.sh add-person      give someone their own login and private folder
#   bash nas.sh remove-person   take a login away (the files stay)
#   bash nas.sh time-machine    let Macs back up to this PC
#   bash nas.sh status          show what is shared and how to connect
#   bash nas.sh off             stop sharing (your files stay where they are)
set -Eeuo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
people=/etc/samba/duskbox-people          # one login per line
timemachine=/etc/samba/duskbox-timemachine   # the folder Macs back up to
login=family   # what people type to connect. It can open the shared folders and nothing else on this PC
drives="$HOME/Drives"

ask_password() {   # what it is for. Leaves it in $password
  local again
  echo "  Nothing shows while you type a password, not even dots. That's normal."
  while :; do
    printf '  Choose a password for %s (8 characters or more): ' "${1:-the shared folders}"
    IFS= read -rs password || { echo; echo "  No password came in." >&2; return 1; }
    echo
    [ "${#password}" -ge 8 ] || { echo "  That's too short. Use at least 8 characters."; continue; }
    [[ "$password" =~ [^[:space:]] ]] || { echo "  Only spaces won't work. Use letters or numbers too."; continue; }
    printf '  Type the same password again: '
    IFS= read -rs again || { echo; echo "  No password came in." >&2; return 1; }
    echo
    [ "$password" = "$again" ] && return
    echo "  Those two weren't the same. Start over with the first one."
  done
}

set_password() { printf '%s\n%s\n' "$password" "$password" | sudo smbpasswd -s -a "${1:-$login}" >/dev/null; }

share() {   # name, folder, description, who
  cat <<S

[$1]
   comment = $3
   path = $2
   valid users = $4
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
   # The avahi file this script writes does it instead
   multicast dns register = no
   log file = /var/log/samba/log.%m
   max log size = 1000
   # Files deleted over the network wait here for 30 days
   recycle:repository = Deleted files
   recycle:keeptree = yes
   recycle:versions = yes
   recycle:touch_mtime = yes
   recycle:exclude = *.tmp, ~\$*, .DS_Store
   # Keeps Macs quick, and their extra information out of sight
   vfs objects = catia fruit streams_xattr recycle
   fruit:metadata = stream
   fruit:model = MacSamba
   fruit:veto_appledouble = no
   fruit:wipe_intentionally_left_blank_rfork = yes
   fruit:delete_empty_adfiles = yes
S
  local all=$login who spot
  while read -r who; do all+=" $who"; done < <(cat "$people" 2>/dev/null)
  share Shared "$HOME/Shared" "Anything the household wants to share" "$all"
  share Media "$HOME/Media" "Movies, shows and music for Jellyfin" "$all"
  share Drives "$drives" "Extra drives" "$all"
  cat <<S
   # Snapshots, which Windows shows as "Previous versions". Nobody can change or delete them over the network
   vfs objects = shadow_copy2 catia fruit streams_xattr
   shadow:snapdir = .snapshots
   shadow:snapdirseverywhere = yes
   shadow:crossmountpoints = yes
   shadow:sort = desc
   veto files = /.snapshots/
S
  while read -r who; do share "$who" "$HOME/People/$who" "Only for $who" "$who"; done < <(cat "$people" 2>/dev/null)
  if [ -s "$timemachine" ]; then
    spot=$(cat "$timemachine")
    share TimeMachine "$spot" "Mac backups" "$all"
    printf '   vfs objects = catia fruit streams_xattr\n   fruit:time machine = yes\n   fruit:time machine max size = %sG\n' "$(($(df --output=size -BG "$spot" | tail -n1 | tr -dc 0-9) * 7 / 10))"
  fi
}

apply_config() {   # checks the settings before using them
  local new extra=""; new=$(mktemp)
  config > "$new"
  testparm -s "$new" >/dev/null 2>&1 || die "The sharing settings have a mistake, so nothing was changed."
  if [ -f /etc/samba/smb.conf ] && [ ! -f /etc/samba/smb.conf.before-duskbox ]; then
    sudo cp /etc/samba/smb.conf /etc/samba/smb.conf.before-duskbox
  fi
  sudo install -m644 "$new" /etc/samba/smb.conf
  rm "$new"
  if [ -s "$timemachine" ]; then
    extra='<service><type>_adisk._tcp</type><port>9</port><txt-record>sys=waMa=0,adVF=0x100</txt-record><txt-record>dk0=adVN=TimeMachine,adVF=0x82</txt-record></service>'
  fi
  # Lets Macs, phones and Linux PCs find this PC by themselves; wsdd2 does the same for Windows
  sudo mkdir -p /etc/avahi/services
  sudo tee /etc/avahi/services/duskbox-files.service >/dev/null <<S
<?xml version="1.0" standalone='no'?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group><name replace-wildcards="yes">%h</name><service><type>_smb._tcp</type><port>445</port></service>$extra</service-group>
S
}

care() {   # snapshots and checks for extra drives, and clearing out old deleted files
  sudo install -m755 "$here/nas-care" /usr/local/sbin/duskbox-care
  local job
  for job in hourly scrub; do
    printf '[Unit]\nDescription=Duskbox drives, %s\n\n[Service]\nType=oneshot\nNice=10\nIOSchedulingClass=idle\nExecStart=/usr/local/sbin/duskbox-care %s %s\n' "$job" "$job" "$USER" |
      sudo tee "/etc/systemd/system/duskbox-care-$job.service" >/dev/null
  done
  printf '[Unit]\nDescription=Duskbox drives, every hour\n\n[Timer]\nOnBootSec=5min\nOnCalendar=hourly\n\n[Install]\nWantedBy=timers.target\n' |
    sudo tee /etc/systemd/system/duskbox-care-hourly.timer >/dev/null
  printf '[Unit]\nDescription=Duskbox drives, every month\n\n[Timer]\nOnCalendar=*-*-01 04:30\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n' |
    sudo tee /etc/systemd/system/duskbox-care-scrub.timer >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl enable --now duskbox-care-hourly.timer duskbox-care-scrub.timer
}

setup() {
  printf '\n\033[1m==> File sharing\033[0m\n'
  sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends samba samba-vfs-modules wsdd2 avahi-daemon libnss-mdns btrfs-progs
  mkdir -p "$HOME/Shared" "$HOME/Media" "$drives"
  id "$login" >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin "$login"
  apply_config
  set_password
  care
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

ask_name() {   # leaves it in $name
  read -rp "Name for it, such as Films (letters, numbers, - and _): " name
  [[ "$name" =~ ^[A-Za-z0-9_-]{1,16}$ ]] || die "Use 1 to 16 letters, numbers, - or _. Nothing was changed."
  [ ! -e "$drives/$name" ] || die "There already is something called $name. Nothing was changed."
}

pick_empty() {   # question. Leaves the drive in $dev. Only ever offers drives with nothing on them
  local found=() line n=0 pick rest
  mapfile -t found < <(list_drives | grep '|empty|' | grep -v "^${skip:-none}|" || true)
  [ "${#found[@]}" -gt 0 ] || die "There is no ${skip:+second }empty drive. Only completely empty ones can be used. Nothing was changed."
  for line in "${found[@]}"; do n=$((n + 1)); IFS='|' read -r dev _ _ rest _ <<<"$line"; echo "  $n) $dev  $rest"; done
  read -rp "$1 [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,3}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  IFS='|' read -r dev _ <<<"${found[$((pick - 1))]}"
  [ -z "$(sudo wipefs --no-act "$dev")" ] || die "$dev isn't empty after all, so it was left alone."
}

attach() {   # uuid, filesystem, options, name: mounts it now and at every start
  mkdir -p "$drives"
  sudo install -d -m755 "$drives/$4"   # root's own, so nothing lands on the system drive while this one is missing
  sudo cp /etc/fstab /etc/fstab.before-duskbox
  echo "UUID=$1 ${drives// /\\040}/$4 $2 $3 0 0" | sudo tee -a /etc/fstab >/dev/null
  sudo systemctl daemon-reload
  if ! sudo mount "$drives/$4"; then
    sudo cp /etc/fstab.before-duskbox /etc/fstab
    sudo systemctl daemon-reload
    sudo rmdir "${drives:?}/${4:?}"
    die "The drive couldn't be opened, so the settings were put back as they were."
  fi
}

have_btrfs() { command -v mkfs.btrfs >/dev/null || [ -x /usr/sbin/mkfs.btrfs ] || sudo apt-get install -y --no-install-recommends btrfs-progs; }

mirror() {
  local dev one two name typed skip=""
  have_btrfs
  echo "Both drives hold the same files. If they differ in size, the smaller one counts."
  pick_empty "First drive?"; one=$dev skip=$dev
  pick_empty "Second drive?"; two=$dev
  ask_name
  read -rp "$one and $two will be prepared as one mirror. Type $one $two to go ahead: " typed
  [ "$typed" = "$one $two" ] || die "Nothing was changed."
  sudo mkfs.btrfs -q -L "$name" -d raid1 -m raid1 "$one" "$two"
  attach "$(sudo blkid -s UUID -o value "$one")" btrfs "nofail,x-systemd.device-timeout=10s,noatime" "$name"
  sudo chown "$USER:" "$drives/$name"
  echo "Done. It's at Drives/$name. A mirror protects against a broken drive, not against deleting something by mistake: snapshots do that."
}

replace_drive() {
  local name uuid left id dev typed skip=""
  read -rp "Which mirror has the broken drive? Its name in Drives: " name
  [[ "$name" =~ ^[A-Za-z0-9_-]{1,16}$ ]] || die "That isn't one of the drives."
  uuid=$(awk -v at="${drives// /\\\\040}/$name" '$2 == at && $3 == "btrfs" { sub("UUID=", "", $1); print $1 }' /etc/fstab)
  [ -n "$uuid" ] || die "$name isn't a mirror made with this tool."
  if mountpoint -q "$drives/$name"; then
    sudo btrfs filesystem show "$uuid" 2>&1 | grep -qi missing || die "Both drives of $name are present. To swap a working one, turn the PC off, unplug it, and start again."
    sudo umount "$drives/$name" || die "Something is using $name. Close it and try again."
  fi
  left=$(sudo blkid -t "UUID=$uuid" -o device | head -n1)
  [ -n "$left" ] || die "Neither drive of $name was found."
  sudo mount -o degraded,noatime "$left" "$drives/$name" || die "The remaining drive couldn't be opened. Nothing was changed."
  # The number of the drive that's gone: the one that is in the mirror's list but not in the PC
  id=$(sudo btrfs device usage "$drives/$name" | awk 'tolower($0) ~ /^missing/ { gsub(/.*ID: /, ""); print $1; exit }')
  [[ "$id" =~ ^[0-9]+$ ]] || { sudo umount "$drives/$name"; sudo mount "$drives/$name" || true; die "No drive is missing from $name. Nothing was changed."; }
  pick_empty "New drive? It has to be at least as big as the old one."
  read -rp "$dev becomes part of $name. Type $dev to go ahead: " typed
  [ "$typed" = "$dev" ] || die "Nothing was changed. $name is open with one drive."
  echo "Copying everything to the new drive. This can take hours. You can keep using $name."
  sudo btrfs replace start -B "$id" "$dev" "$drives/$name"
  # Whatever was written while a drive was missing exists only once, so give it its second copy
  sudo btrfs balance start -dconvert=raid1,soft -mconvert=raid1,soft -sconvert=raid1,soft -f "$drives/$name"
  echo "Done. $name has two drives again."
}

sharing_ready() { [ -f /etc/samba/smb.conf.before-duskbox ] || die "Turn file sharing on first: bash nas.sh setup"; }

add_person() {
  sharing_ready
  local who=${1:-}
  [ -n "$who" ] || read -rp "Their login (small letters and numbers): " who
  [[ "$who" =~ ^[a-z][a-z0-9]{1,15}$ ]] || die "Use 2 to 16 small letters and numbers, starting with a letter."
  case "$who" in shared | media | drives | timemachine | global | homes | printers | ipc | print | "$login") die "That name is already used for something else." ;; esac
  if id "$who" >/dev/null 2>&1; then die "There already is a $who on this PC."; fi
  [ -n "${password:-}" ] || ask_password
  sudo useradd --system --no-create-home --shell /usr/sbin/nologin "$who"
  mkdir -p "$HOME/People/$who"; chmod 700 "$HOME/People" "$HOME/People/$who"
  echo "$who" | sudo tee -a "$people" >/dev/null
  apply_config
  set_password "$who"
  sudo systemctl restart smbd avahi-daemon
  echo "Done. $who sees the shared folders, and a folder called $who that nobody else can open over the network."
}

remove_person() {
  sharing_ready
  local who=${1:-}
  [ -n "$who" ] || read -rp "Whose login? " who
  [[ "$who" =~ ^[a-z][a-z0-9]{1,15}$ ]] && grep -qx "$who" "$people" 2>/dev/null || die "There is no such person."
  sudo smbpasswd -x "$who" >/dev/null
  sudo sed -i "/^$who\$/d" "$people"
  sudo userdel "$who"
  apply_config
  sudo systemctl restart smbd avahi-daemon
  echo "Done. $who can't sign in any more. Their files are still in $HOME/People/$who."
}

time_machine() {
  sharing_ready
  local spots=("$HOME") d n=0 pick
  for d in "$drives"/*/; do if mountpoint -q "$d"; then spots+=("${d%/}"); fi; done
  echo "Where should the backups go? They may use up to 70% of that drive."
  for d in "${spots[@]}"; do n=$((n + 1)); echo "  $n) $d  $(df --output=avail -h "$d" | tail -n1 | tr -d ' ') free"; done
  read -rp "Which one? [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,2}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  d="${spots[$((pick - 1))]}/TimeMachine"
  # Its own subvolume where possible, so snapshots don't hold on to old backups and fill the drive
  [ -e "$d" ] || btrfs subvolume create "$d" >/dev/null 2>&1 || mkdir -p "$d"
  echo "$d" | sudo tee "$timemachine" >/dev/null
  apply_config
  sudo systemctl restart smbd avahi-daemon
  echo "Done. On the Mac: System Settings > General > Time Machine > Add Backup Disk, and choose TimeMachine. Turn on encryption there, because everyone with a login here can open this folder."
}

add_drive() {
  have_btrfs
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
  ask_name
  if [ "$fs" = empty ]; then
    [ -z "$(sudo wipefs --no-act "$dev")" ] || die "$dev isn't empty after all, so it was left alone."
    read -rp "$dev ($size) is empty and has to be prepared first. Type $dev to go ahead: " typed
    [ "$typed" = "$dev" ] || die "Nothing was changed."
    sudo mkfs.btrfs -q -L "$name" "$dev"   # so it gets snapshots
    fs=btrfs uuid=$(sudo blkid -s UUID -o value "$dev")
  fi
  [ -n "$uuid" ] || die "This drive has no id, so it can't be added safely."
  opts="nofail,x-systemd.device-timeout=10s,noatime"   # nofail: the PC still starts when the drive is missing
  case "$fs" in
    ntfs) fs=ntfs3; opts+=",uid=$(id -u),gid=$(id -g)" ;;
    exfat) opts+=",uid=$(id -u),gid=$(id -g)" ;;
  esac
  attach "$uuid" "$fs" "$opts" "$name"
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
    mirror) mirror ;;
    replace-drive) replace_drive ;;
    add-person | remove-person)
      if [ "${3:-}" = --password-stdin ]; then IFS= read -r password; fi
      if [ "$1" = add-person ]; then add_person "${2:-}"; else remove_person "${2:-}"; fi ;;
    time-machine) time_machine ;;
    status) status ;;
    off) sudo systemctl disable --now smbd wsdd2; echo "File sharing is off. Your files are still in place." ;;
    *) sed -n '2,12p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  die() { echo "$*" >&2; exit 1; }
  sharing "$@"
fi
