#!/usr/bin/env bash
# Shows drives of different sizes as one big folder, with one more drive that can bring back the files of a broken one.
#   bash pool.sh setup            choose the drives
#   bash pool.sh now              update the recovery data right away (it happens every night at 5:00)
#   bash pool.sh add DRIVE        put another drive in the pool
#   bash pool.sh replace OLD NEW  OLD broke: bring its files back onto NEW, an empty drive added with nas.sh
#   bash pool.sh status           what is in it, and how the last night went
#   bash pool.sh off              take the pool apart. Every file stays on the drive it is on
# mergerfs makes the folder and SnapRAID keeps the recovery data. For two drives of the same size, a mirror (bash nas.sh mirror) is simpler
# and always up to date. Here, files from today are only safe after the next night. Neither replaces a backup.
# At night this runs as /usr/local/sbin/duskbox-pool, as the owner of the files and never as root.
set -Eeuo pipefail
etc=/etc/duskbox-pool conf=/etc/duskbox-pool/snapraid.conf state=/var/lib/duskbox-pool tool=/usr/local/sbin/duskbox-pool
pool=Pool
drives="${HOME:?}/Drives"
die() { echo "$*" >&2; exit 1; }
raid() { snapraid -c "$conf" "$@"; }

settings() {   # parity, and the other drives in $labels and $members. The numbers stay with the files, so a new drive takes over an old number
  [ -f "$etc/drives" ] || die "There is no pool yet. Run: bash pool.sh setup"
  local label name
  labels=() members=()
  while read -r label name; do
    if [ "$label" = parity ]; then parity=$name; else labels+=("$label"); members+=("$name"); fi
  done < "$etc/drives"
}
usable() {   # the drives in Drives that this works with
  local d kind
  for d in "$drives"/*/; do
    d=${d%/}
    if [[ ! "${d##*/}" =~ ^[A-Za-z0-9_-]{1,16}$ ]] || [ -L "$d" ] || ! mountpoint -q "$d"; then continue; fi
    kind=$(findmnt -nvo FSTYPE -M "$d" | head -n1)
    case "$kind" in ext4 | xfs | btrfs) echo "${d##*/}" ;; esac
  done
}
is_usable() { usable | grep -xF -- "$1" >/dev/null; }
bytes() { df --output="$2" -B1 "$drives/$1" | tail -n1 | tr -d ' '; }
size() { numfmt --to=si "$1"; }

write() {   # the list of drives, SnapRAID's settings, and the folder that shows them as one
  local n smallest=0 here list="" needs="" least all
  all=$(mktemp)
  echo "parity $parity" > "$all"
  for n in "${!members[@]}"; do
    echo "${labels[$n]} ${members[$n]}" >> "$all"
    here=$(bytes "${members[$n]}" size)
    if [ "$smallest" -eq 0 ] || [ "$here" -lt "$smallest" ]; then smallest=$here; fi
    list+="${list:+:}$drives/${members[$n]}" needs+=",x-systemd.requires=$drives/${members[$n]}"
  done
  sudo install -d -m755 "$etc"
  sudo install -m644 "$all" "$etc/drives"
  {
    echo "parity $drives/$parity/snapraid/snapraid.parity"
    echo "content $state/snapraid.content"
    echo "content $drives/$parity/snapraid/snapraid.content"
    for n in "${!members[@]}"; do echo "data ${labels[$n]} $drives/${members[$n]}/"; done
    printf 'exclude %s\n' '*.unrecoverable' /.snapshots/ /lost+found/ /TimeMachine/ /duskbox-backup/ '/.Trash-*/' /snapraid/
  } > "$all"
  sudo install -m644 "$all" "$conf"
  rm -- "$all"
  # New files go to the drive with the most room. On small drives, 20 GB spare would be too much to ask
  least=$((smallest / 20 / 1000000)); [ "$least" -lt 20000 ] || least=20000
  # It only opens when every drive is there. Otherwise new files could end up on the system drive
  show "$list $drives/$pool fuse.mergerfs nofail,nosuid,nodev,cache.files=off,category.create=mfs,minfreespace=${least}M,fsname=pool$needs 0 0"
}
show() {   # puts this line in fstab in place of the one that was there. Without one, only takes the old one out
  local new=/etc/fstab.new-duskbox
  { grep -vF " $drives/$pool fuse.mergerfs " /etc/fstab || true; [ -z "${1:-}" ] || echo "$1"; } | sudo tee "$new" >/dev/null
  sudo chmod 644 "$new"
  sudo mv "$new" /etc/fstab
  sudo systemctl daemon-reload
}
close() {
  if mountpoint -q "$drives/$pool"; then sudo umount "$drives/$pool" || die "Something is using the pool. Close it, or restart the PC, and try again. Nothing was changed."; fi
}
open() {   # the folder below it is root's own, so nothing lands there while the pool is closed
  [ -d "$drives/$pool" ] || sudo mkdir -m755 "$drives/$pool"
  sudo mount "$drives/$pool"
}

setup() {
  local all=() n pick d yes most=0 here
  [ ! -f "$etc/drives" ] || die "There already is a pool. To change it: bash pool.sh add, replace or off"
  [ ! -e "$drives/$pool" ] || die "There already is something called $pool in Drives. Rename it first."
  mapfile -t all < <(usable)
  [ "${#all[@]}" -ge 3 ] || die "A pool needs at least three drives in Drives: two or more for your files, and one for the recovery data. Add empty ones with: bash nas.sh add-drive"
  cat <<S

This shows several drives as one folder, Drives/$pool. One more drive, at least as big as the biggest of them, holds recovery data:
if any one drive breaks, its files come back. That data is updated at night, so files from today aren't safe yet.

Which drive is for the recovery data? Nothing else should be kept on it.
S
  n=0; for d in "${all[@]}"; do n=$((n + 1)); echo "  $n) $d, $(size "$(bytes "$d" size)"), with $(size "$(bytes "$d" used)") on it"; done
  read -rp "Which one? [1-$n] " pick
  if ! [[ "$pick" =~ ^[0-9]{1,2}$ ]] || [ "$pick" -lt 1 ] || [ "$pick" -gt "$n" ]; then die "Nothing was changed."; fi
  parity=${all[$((pick - 1))]} labels=() members=()
  for d in "${all[@]}"; do
    [ "$d" != "$parity" ] || continue
    read -rp "Put $d in the pool? What is on it stays, and shows up there too. [Y/n] " yes
    if [[ "$yes" =~ ^[Nn] ]]; then continue; fi
    members+=("$d") labels+=("d$((${#labels[@]} + 1))")
    here=$(bytes "$d" size); if [ "$here" -gt "$most" ]; then most=$here; fi
  done
  [ "${#members[@]}" -ge 2 ] || die "A pool needs at least two drives for your files. Nothing was changed."
  [ "$(bytes "$parity" size)" -ge "$most" ] || die "$parity is smaller than the biggest drive in the pool. Choose the biggest one for the recovery data. Nothing was changed."

  if ! command -v snapraid >/dev/null || ! command -v mergerfs >/dev/null; then
    sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends mergerfs snapraid </dev/null
  fi
  # Its own subvolume where possible, or the hourly snapshots would hold on to old recovery data and fill the drive
  [ -d "$drives/$parity/snapraid" ] || btrfs subvolume create "$drives/$parity/snapraid" >/dev/null 2>&1 || mkdir "$drives/$parity/snapraid"
  write
  open
  sudo install -m755 "$(realpath "$0")" "$tool"
  sudo tee /etc/systemd/system/duskbox-pool.service >/dev/null <<S
[Unit]
Description=Duskbox pool, recovery data

[Service]
Type=oneshot
User=$(id -un)
Environment="HOME=$HOME"
StateDirectory=duskbox-pool
ExecStart=$tool night
Nice=15
IOSchedulingClass=idle
S
  sudo tee /etc/systemd/system/duskbox-pool.timer >/dev/null <<'S'
[Unit]
Description=Duskbox pool, every night

[Timer]
OnCalendar=*-*-* 05:00
Persistent=true

[Install]
WantedBy=timers.target
S
  sudo install -d -m755 -o "$(id -un)" -g "$(id -gn)" "$state"
  sudo systemctl daemon-reload
  sudo systemctl enable --now duskbox-pool.timer
  sudo systemctl start --no-block duskbox-pool.service
  echo
  echo "Done. Put your files in Drives/$pool from now on. The recovery data is being made, which can take hours the first time."
  echo "See how it goes: bash pool.sh status"
}

report() {   # did it work, and if not, why. For the TV
  python3 -I - "$state/report.json" "$1" "$2" <<'P'
import json, os, sys, time
f, ok, why = sys.argv[1], sys.argv[2] == "true", sys.argv[3]
try:
    with open(f) as old:
        last = int(json.load(old)["last"])
except (OSError, ValueError, KeyError, TypeError):
    last = 0
with open(f + ".new", "w") as new:
    json.dump({"ok": ok, "message": why, "last": int(time.time()) if ok else last}, new)
os.chmod(f + ".new", 0o644)
os.replace(f + ".new", f)
P
}
stop() { report false "$*"; die "$*"; }
count() { awk -v w="$1" '$2 == w && $1 ~ /^[0-9]+$/ { n = $1 } END { print n + 0 }'; }   # from what "diff" says

night() {   # updates the recovery data, then reads a part of everything to see if it is still right
  local d said rc=0 gone same extra=()
  settings
  exec 9>"$state/lock"; flock -n 9 || die "It is running already. See: bash pool.sh status"
  for d in "$parity" "${members[@]}"; do mountpoint -q "$drives/$d" || stop "The drive $d isn't connected, so the pool's recovery data wasn't updated."; done
  if [ -f "$state/replaced" ]; then extra=(--force-uuid)
  else
    said=$(raid diff 2>&1) || rc=$?   # 2 means that there is something to do
    if [ "$rc" -ne 0 ] && [ "$rc" -ne 2 ]; then tail -n 20 <<<"$said"; stop "The pool couldn't be checked. In a terminal, journalctl -u duskbox-pool says why."; fi
    gone=$(($(count removed <<<"$said") + $(count updated <<<"$said"))) same=$(count equal <<<"$said")
    # After a mistake, or an attack that scrambles files, the recovery data from before is what can undo it
    if [ "${1:-}" != --sure ] && [ "$gone" -gt 200 ] && [ "$gone" -gt $(((gone + same) / 4)) ]; then
      stop "$gone files in the pool are gone or changed since last time, so the recovery data was left alone. If that is right, bash ~/duskbox/pool.sh now --sure updates it."
    fi
  fi
  raid touch >/dev/null || true
  raid "${extra[@]}" --force-zero sync || stop "The pool's recovery data couldn't be updated. In a terminal, journalctl -u duskbox-pool says why."
  rm -f -- "${state:?}/replaced"
  raid -p 4 -o 20 scrub || stop "Some files in the pool may be damaged. In a terminal, bash ~/duskbox/pool.sh status says more."
  report true ""
}

add() {
  settings
  local d=${1:?Which drive? For example: bash pool.sh add Films2} most=0 m
  is_usable "$d" || die "There is no drive called $d in Drives that can be used."
  for m in "$parity" "${members[@]}"; do [ "$m" != "$d" ] || die "$d is in the pool already."; done
  [ "$(bytes "$parity" size)" -ge "$(bytes "$d" size)" ] || die "$d is bigger than $parity, which holds the recovery data. Nothing was changed."
  for m in "${labels[@]}"; do if [ "${m#d}" -gt "$most" ]; then most=${m#d}; fi; done
  close
  members+=("$d") labels+=("d$((most + 1))")
  write; open
  echo "Done. $d is part of the pool. Its files are safe after the next night, or right away with: bash pool.sh now"
}

replace() {
  settings
  local old=${1:?Which drive broke? bash pool.sh replace OLD NEW} new=${2:?Which drive takes its place? bash pool.sh replace OLD NEW} n at="" m sure
  for n in "${!members[@]}"; do if [ "${members[$n]}" = "$old" ]; then at=$n; fi; done
  [ "$old" != "$parity" ] || die "$old only holds recovery data, so no file is lost. Take the pool apart with bash pool.sh off, then set it up again with the new drive."
  [ -n "$at" ] || die "$old isn't in the pool. It has: ${members[*]}"
  is_usable "$new" || die "There is no drive called $new in Drives that can be used. Add it first: bash nas.sh add-drive"
  for m in "$parity" "${members[@]}"; do [ "$m" != "$new" ] || die "$new is in the pool already."; done
  [ -z "$(find "$drives/$new" -mindepth 1 -maxdepth 1 ! -name lost+found ! -name .snapshots -print -quit)" ] || die "$new isn't empty. Nothing was changed."
  [ "$(bytes "$parity" size)" -ge "$(bytes "$new" size)" ] || die "$new is bigger than $parity, which holds the recovery data. Nothing was changed."
  echo "The files of $old, as they were after the last good night, are made again on $new. This can take many hours."
  read -rp "Type $new to go ahead: " sure
  [ "$sure" = "$new" ] || die "Nothing was changed."
  close
  members[at]=$new
  # The other drives have to be there for this, so none of their sizes is that of an empty folder
  for m in "$parity" "${members[@]}"; do mountpoint -q "$drives/$m" || die "The drive $m isn't connected. All the others are needed for this. Nothing was changed."; done
  write
  touch "$state/replaced"
  n=0; raid --force-uuid fix -d "${labels[$at]}" || n=$?
  open
  [ "$n" -eq 0 ] || die "Not everything came back. What did is in Drives/$new. Files that couldn't be saved end in .unrecoverable."
  echo "Done. The files of $old are on $new, and the pool is open again. Now update the recovery data: bash pool.sh now"
}

status() {
  settings
  local d
  echo "Drives/$pool shows these drives as one:"
  for d in "${members[@]}"; do
    if mountpoint -q "$drives/$d"; then echo "  $d, $(size "$(bytes "$d" avail)") free of $(size "$(bytes "$d" size)")"; else echo "  $d, NOT CONNECTED"; fi
  done
  echo "The recovery data is on $parity."
  if ! mountpoint -q "$drives/$pool"; then echo "The pool is closed. It opens when all of its drives are there. Each drive that is there still works by itself."; fi
  if [ "$(systemctl show -P ActiveState duskbox-pool.service)" = activating ]; then echo "The recovery data is being updated now."; fi
  python3 -I -c '
import json, sys, time
try:
    r = json.load(open(sys.argv[1]))
    print("The latest update went well." if r["ok"] else "The latest try failed: " + r["message"])
    print("Last good update:", time.strftime("%A %d %B, %H:%M", time.localtime(r["last"])) if r["last"] else "none yet")
except (OSError, ValueError, KeyError):
    print("No update has finished yet.")' "$state/report.json"
  raid status 2>&1 | grep -iE 'error|danger' || true
}

off() {
  settings
  close
  show
  sudo systemctl disable --now duskbox-pool.timer
  sudo rmdir "${drives:?}/${pool:?}" || true
  sudo rm -f -- /etc/duskbox-pool/drives /etc/duskbox-pool/snapraid.conf /etc/systemd/system/duskbox-pool.service /etc/systemd/system/duskbox-pool.timer \
    /usr/local/sbin/duskbox-pool /var/lib/duskbox-pool/report.json /var/lib/duskbox-pool/snapraid.content /var/lib/duskbox-pool/replaced
  sudo systemctl daemon-reload
  echo "The pool is gone. Every file is still on the drive it was on. You can delete the folder snapraid on $parity."
}

main() {
  [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not root."
  case "${1:-status}" in
    setup) setup ;;
    now)
      if [ "${2:-}" = --sure ]; then night --sure; else night; fi
      echo "Done. Everything in the pool can be brought back now." ;;
    night) night ;;
    add) add "${2:-}" ;;
    replace) replace "${2:-}" "${3:-}" ;;
    status) status ;;
    off) off ;;
    *) sed -n '2,8p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
