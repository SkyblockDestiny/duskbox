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

# Everything that needs root is in nas-tool, which the TV uses too. It checks everything again by itself
tool() {
  local f
  [ -x /usr/bin/python3 ] || sudo apt-get install -y --no-install-recommends python3 >/dev/null </dev/null   # stdin may hold a password
  for f in nas-care:duskbox-care nas-tool:duskbox-storage; do
    cmp -s "$here/${f%:*}" "/usr/local/sbin/${f#*:}" || sudo install -m755 "$here/${f%:*}" "/usr/local/sbin/${f#*:}" </dev/null
  done
  sudo /usr/local/sbin/duskbox-storage "$@"
}

setup() {
  printf '\n\033[1m==> File sharing\033[0m\n'
  printf '%s\n' "$password" | tool share
}

list_drives() {   # path|filesystem or empty|uuid|size|label|id for drives that can be added
  tool drives | python3 -c '
import json, sys
for d in json.load(sys.stdin)["found"]:
    if d["use"] in ("empty", "files"):
        size = d["size"] / 2**30
        print(d["dev"], "empty" if d["use"] == "empty" else d["fs"], d["uuid"], f"{size / 1024:.1f}T" if size >= 1024 else f"{size:.0f}G", d["label"], d["id"], sep="|")'
}

ask_name() {   # leaves it in $name
  read -rp "Name for it, such as Films (letters, numbers, - and _): " name
  [[ "$name" =~ ^[A-Za-z0-9_][A-Za-z0-9_-]{0,15}$ ]] || die "Use 1 to 16 letters, numbers, - or _. Nothing was changed."
  [ ! -e "$drives/$name" ] || die "There already is something called $name. Nothing was changed."
}

pick_empty() {   # question. Leaves the drive in $dev and $id. Only ever offers drives with nothing on them
  local found=() line n=0 pick rest
  mapfile -t found < <(list_drives | grep '|empty|' | grep -v "^${skip:-none}|" || true)
  [ "${#found[@]}" -gt 0 ] || die "There is no ${skip:+second }empty drive. Only completely empty ones can be used. Nothing was changed."
  for line in "${found[@]}"; do n=$((n + 1)); IFS='|' read -r dev _ _ rest _ <<<"$line"; echo "  $n) $dev  $rest"; done
  read -rp "$1 [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,3}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  IFS='|' read -r dev _ _ _ _ id <<<"${found[$((pick - 1))]}"
}

mirror() {
  local dev id one two first name typed skip=""
  echo "Both drives hold the same files. If they differ in size, the smaller one counts."
  pick_empty "First drive?"; one=$dev first=$id skip=$dev
  pick_empty "Second drive?"; two=$dev
  ask_name
  read -rp "$one and $two will be prepared as one mirror. Type $one $two to go ahead: " typed
  [ "$typed" = "$one $two" ] || die "Nothing was changed."
  tool prepare "$name" "$first" "$id"
  echo "Done. It's at Drives/$name. A mirror protects against a broken drive, not against deleting something by mistake: snapshots do that."
}

replace_drive() {
  local name id dev typed state percent message skip=""
  read -rp "Which mirror has the broken drive? Its name in Drives: " name
  [[ "$name" =~ ^[A-Za-z0-9_][A-Za-z0-9_-]{0,15}$ ]] || die "That isn't one of the drives."
  pick_empty "New drive? It has to be at least as big as the old one."
  read -rp "$dev becomes part of $name. Type $dev to go ahead: " typed
  [ "$typed" = "$dev" ] || die "Nothing was changed."
  tool replace "$name" "$id"
  echo "Copying everything to the new drive. This can take hours. You can keep using $name, and close this window: the TV shows how far it is."
  while :; do
    IFS='|' read -r state percent message < <(python3 -c 'import json; d = json.load(open("/run/duskbox/mirror.json")); print(d["state"], int(d["percent"]), d["message"], sep="|")')
    [ "$state" = working ] || break
    printf '\r  %s%% ' "$percent"
    sleep 2
  done
  echo
  [ "$state" = "done" ] || die "$message"
  echo "Done. $name has two drives again."
}

sharing_ready() { [ -f /etc/samba/smb.conf.before-duskbox ] || die "Turn file sharing on first: bash nas.sh setup"; }

add_person() {
  sharing_ready
  local who=${1:-}
  [ -n "$who" ] || read -rp "Their login (small letters and numbers): " who
  [[ "$who" =~ ^[a-z][a-z0-9]{1,15}$ ]] || die "Use 2 to 16 small letters and numbers, starting with a letter."
  [ -n "${password:-}" ] || ask_password
  printf '%s\n' "$password" | tool add-person "$who"
  echo "Done. $who sees the shared folders, and a folder called $who that nobody else can open over the network."
}

remove_person() {
  sharing_ready
  local who=${1:-}
  [ -n "$who" ] || read -rp "Whose login? " who
  tool remove-person "$who"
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
  tool settings
  sudo systemctl restart smbd avahi-daemon
  echo "Done. On the Mac: System Settings > General > Time Machine > Add Backup Disk, and choose TimeMachine. Turn on encryption there, because everyone with a login here can open this folder."
}

add_drive() {
  local found=() line n=0 pick dev fs size label id name typed
  mapfile -t found < <(list_drives)
  [ "${#found[@]}" -gt 0 ] || die "No unused drive found. Plug it in and try again. Drives with several partitions, or one of an unknown kind, need preparing by hand."
  for line in "${found[@]}"; do
    n=$((n + 1)); IFS='|' read -r dev fs _ size label id <<<"$line"
    echo "  $n) $dev  $size  $fs  $label"
  done
  read -rp "Which one? [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,3}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  IFS='|' read -r dev fs _ size label id <<<"${found[$((pick - 1))]}"
  ask_name
  if [ "$fs" = empty ]; then
    read -rp "$dev ($size) is empty and has to be prepared first. Type $dev to go ahead: " typed
    [ "$typed" = "$dev" ] || die "Nothing was changed."
    tool prepare "$name" "$id"   # as btrfs, so it gets snapshots
  else tool add "$id" "$name"; fi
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
    password) ask_password; printf '%s\n' "$password" | tool password; echo "Password changed." ;;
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
