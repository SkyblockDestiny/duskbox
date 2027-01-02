#!/usr/bin/env bash
# Keeps an encrypted copy of your files on another drive or another computer, every night.
#   bash backup.sh setup      choose where the copies go and what is in them
#   bash backup.sh now        back up right away
#   bash backup.sh restore    get files back from any day, into a new folder
#   bash backup.sh status     when the last backup was, and whether it worked
#   bash backup.sh off        stop the nightly backups (the ones you have stay)
# For a second backup beside the first, such as one away from home, put "offsite" in front: bash backup.sh offsite setup
# setup installs this as /usr/local/sbin/duskbox-backup, which runs as root at night. The owner can change most folders it works with,
# so it never trusts their paths: it holds on to each folder, checks that it is the real one, and works in a private view of the PC
# that nobody else can change (see hold and backup).
set -Eeuo pipefail
umask 022
tool=/usr/local/sbin/duskbox-backup
name=duskbox-backup shown=backup.json cmd="bash backup.sh" at=02:30 day=15 mode=()
etc=/etc/duskbox-backup        # the key and the settings, for root only
state=/var/lib/duskbox-backup  # what happened last
work=/run/duskbox-backup       # the private view goes here
paused=/run/duskbox-backup.paused why=/run/duskbox-backup.why lock=/run/duskbox-backup.lock   # both backups use this lock, so they take turns
cache=/var/cache/duskbox-backup
offsite() {   # the second one has its own key, settings and hour
  name=duskbox-backup-offsite shown=backup-offsite.json cmd="bash backup.sh offsite" at=03:30 day=16 mode=(offsite)
  etc=/etc/$name state=/var/lib/$name work=/run/$name paused=/run/$name.paused why=/run/$name.why cache=/var/cache/$name
}
apps=/srv/duskbox
junk=(Temp CrashDumps D3DSCache NVIDIA)   # what Windows programs keep in AppData/Local that nobody needs back
names=(--host duskbox --tag duskbox)   # the same after a reinstall or a new PC name
die() { echo "$*" >&2; [ -z "${inside:-}" ] || echo "$*" > "$why"; exit "${refuse:-1}"; }
r() { restic --retry-lock 5m "${options[@]}" "$@"; }
in_private() { unshare --mount --propagation private -- bash "$self" "${mode[@]}" inside "$@"; }

# ---------- telling the TV ----------

report() {   # /run is empty after a restart, so the copy in $state is put back at boot
  install -d -m755 /run/duskbox
  python3 -I - "$state" "$to" "/run/duskbox/$shown" <<'P'
import json, sys
from pathlib import Path
state = Path(sys.argv[1])
def read(name):
    f = state / name
    return f.read_text().strip() if f.exists() else ""
message = read("message")
out = json.dumps({"to": sys.argv[2], "ok": not message, "message": message, "last": int(read("last") or 0),
                  "since": int(read("since") or 0), "damaged": (state / "damaged").exists()})
for f in state / "report.json", Path(sys.argv[3]):
    new = f.with_suffix(".new")
    new.write_text(out)
    new.chmod(0o644)
    new.replace(f)
P
  systemctl is-enabled -q $name.timer || rm -f "/run/duskbox/$shown"   # turned off, so nothing to warn about
}

# ---------- drives and folders ----------

uuid_of() { findmnt -nvo UUID --target "$1" | head -n1; }

disks() {   # every partition and disk that a folder's files are on
  local uuid dev
  uuid=$(uuid_of "$1"); [ -n "$uuid" ] || return 0
  lsblk -nrpo NAME,UUID | awk -v u="$uuid" '$2 == u { print $1 }' | while read -r dev; do lsblk -nsrpo NAME "$dev"; done | sort -u
}
same_disk() { [ -n "$(comm -12 <(disks "$1") <(disks "$2"))" ]; }

extra_drives() {   # the mounted drives in ~/Drives
  local d
  for d in "$home"/Drives/*/; do
    d=${d%/}
    if [[ "${d##*/}" =~ ^[A-Za-z0-9_-]{1,16}$ ]] && [ ! -L "$d" ] && mountpoint -q "$d" && [ "$(findmnt -nvo FSTYPE -M "$d" | head -n1)" != fuse.mergerfs ]; then echo "${d##*/}"; fi   # a pool only shows what is on other drives
  done
}
unixy() { case "$(findmnt -nvo FSTYPE --target "$1" | head -n1)" in ext4 | xfs | btrfs) ;; *) return 1 ;; esac; }   # these know what belongs to root

# Makes a folder appear in a second place that only this process sees. Going into it first pins it, so swapping it for a link changes nothing
hold() {   # folder, second place
  cd -P -- "$1" 2>/dev/null && [ "$(env pwd -P)" = "$1" ] && mkdir -p -- "$2" && mount --rbind -- "$1" "$2" &&
    [ "$(stat -c %d:%i .)" = "$(stat -c %d:%i -- "$2")" ] && cd /
}

# Where games keep what you did in them: Steam's folder for each person, the usual places on what a Windows game takes for its own PC
# (from Steam, also on other drives, from Epic, and from Windows games outside them), and what RetroArch saved. Leaves them in $found, never a game itself.
# The owner can change all of this at any moment, so backup() still has to hold each one
real() { [ "$(cd -P -- "$1" 2>/dev/null && env pwd -P)" = "$1" ]; }   # a folder, without a link anywhere on the way
saves() {
  local d users part n=0 steam=("$home/.steam/debian-installation" "$home/.local/share/Steam") spots=()
  found=()
  for d in "${steam[@]/%//userdata}" "$home/.var/app/org.libretro.RetroArch/config/retroarch"/{saves,states}; do if real "$d"; then found+=("$d"); fi; done
  while read -r d; do
    case " ${drives[*]-}" in *" $d:"*) continue ;; esac   # all of it is in the backup already
    [ -z "$d" ] || { [ -n "$uuid" ] && [ "$(uuid_of "$home/Drives/$d")" = "$uuid" ]; } || steam+=("$home/Drives/$d/SteamLibrary")
  done < <(extra_drives)
  for d in "${steam[@]/%//steamapps/compatdata}" "$home/.local/share/com.epicgames.eglv2/compat/compatdata"; do if real "$d"; then spots+=("$d"); fi; done
  for users in "${spots[@]/%//*/pfx/drive_c/users}" "$home/.local/share/duskbox-windows/drive_c/users"; do
    while IFS= read -r -d '' d; do
      n=$((n + 1)); [ "$n" -le 1000 ] || { echo "There are too many games to look at, so the saves of some are left out." >&2; return 0; }
      for part in steamuser/{Documents,"Saved Games",AppData/Roaming,AppData/Local,AppData/LocalLow} Public/Documents; do if real "$d/$part"; then found+=("$d/$part"); fi; done
    done < <(IFS=; for d in $users; do printf '%s\0' "$d"; done)
  done
}
saves_size() {   # of what is in $found, in bytes
  [ "${#found[@]}" -gt 0 ] || { echo 0; return; }
  { printf '%s\0' "${found[@]}" | du -scB1 --files0-from=- "${junk[@]/#/--exclude=*/AppData/Local/}" 2>/dev/null || true; } | tail -n1 | cut -f1
}
large() { [ "$1" -gt 5000000000 ]; }

settings() {
  [ -f "$etc/config" ] || die "Backups aren't set up yet. Run: $cmd setup"
  games=yes   # for a setup from before there was a choice
  # shellcheck disable=SC1090,SC1091
  source "$etc/config"   # only root can write it. Sets owner, home, to, uuid, folder, media, games and drives
  export RESTIC_PASSWORD_FILE="$etc/key" RESTIC_CACHE_DIR=$cache
  options=()
}

find_drive() {   # where the backup drive is mounted, if it is. Leaves it in $spot
  spot=$(findmnt -lnvo UUID,FSROOT,TARGET | awk -v u="$uuid" '$1 == u && $2 == "/" && !n++ { sub(/^[^ ]+ +[^ ]+ +/, ""); print }')
}

open_to() {   # opens the place where the backups are. With "new" it may be made; otherwise it has to be there
  local up spot gone="The backup drive $to isn't connected. Nothing was backed up."
  mkdir -p "$work"
  mount -t tmpfs -o mode=755 none "$work"
  if [ -z "$uuid" ]; then
    options=(-o "sftp.command=ssh -F $etc/ssh_config duskbox-target -s sftp")
    export RESTIC_REPOSITORY="sftp:duskbox-target:$folder"
    return
  fi
  find_drive
  while [ -z "$spot" ]; do   # drives can take a moment just after the PC starts
    read -r up _ < /proc/uptime
    [ "${up%.*}" -lt 180 ] || die "$gone"
    sleep 5; find_drive
  done
  mkdir "$work/drive"
  mount --bind -- "$spot" "$work/drive"
  [ "$(findmnt -nvo UUID,FSROOT -M "$work/drive" | awk '{ print $1, $2 }')" = "$uuid /" ] || die "$gone"
  if [ "${1:-}" = new ] && [ ! -e "$work/drive/duskbox-backup" ]; then
    # Its own subvolume where possible, so snapshots don't hold on to old backups and fill the drive
    btrfs subvolume create "$work/drive/duskbox-backup" >/dev/null 2>&1 || mkdir "$work/drive/duskbox-backup"
  fi
  hold "$work/drive/duskbox-backup" "$work/to" && [ "$(stat -c %u "$work/to")" = 0 ] || die "The folder duskbox-backup on $to is missing, or isn't the one Duskbox made."
  chmod 700 "$work/to"
  export RESTIC_REPOSITORY="$work/to"
}
unlock() { r unlock || die "The backup on $to couldn't be opened. The key doesn't fit, or the connection failed."; }   # also clears what a power cut left

# ---------- backing up ----------

resume() {   # lets paused apps continue. Harmless when none are
  local id
  [ -f "$paused" ] || return 0
  while read -r id; do docker unpause "$id" >/dev/null 2>&1 || true; done < "$paused"
  rm -f "$paused"
}

copy() {   # a database, with no more rights than its owner has, so that a link put in its place opens nothing new
  local u g at
  read -r u g at < <(stat -c '%u %g %Y' -- "$1")
  if [ "$u" = "$(id -u "$owner")" ]; then setpriv --reuid="$u" --regid="$(id -g "$owner")" --clear-groups -- cat -- "$1" > "$2"; else cat -- "$1" > "$2"; fi
  chown "$u:$g" "$2"; chmod 600 "$2"; touch -d "@$at" "$2"
}
plain() { sed 's/[][*?\\]/\\&/g'; }   # restic reads these characters as wildcards
skip() { printf '%s\n' "${1#"$view"}" | plain | sed 's/\$/$$/g' >> "$work/skip"; }

# A database that changes while it is copied comes out broken. So the apps stop for the seconds it takes to copy their databases,
# and those copies are backed up in place of the live files. Everything else is copied while the apps run
databases() {
  local id dir f part n=0 found=() places=()
  for dir in "$view$apps" "$view$home/server"; do [ ! -d "$dir" ] || places+=("$dir"); done
  [ "${#places[@]}" -gt 0 ] || return 0
  rm -rf "${state:?}/databases"; install -d -m700 "$state/databases"
  while IFS= read -r -d '' f; do found+=("$f"); done < <(find "${places[@]}" -regextype posix-extended -name cache -prune -o -type f -regex '.*\.(db|db3|sqlite|sqlite3)' -print0)
  [ "${#found[@]}" -gt 0 ] || return 0
  trap resume EXIT
  if systemctl is-active -q docker; then
    docker ps --filter status=running --filter label=com.docker.compose.project.working_dir --format '{{.ID}} {{.Label "com.docker.compose.project.working_dir"}}' |
      while read -r id dir; do case "$dir" in "$apps"/* | "$home"/server/*) echo "$id" ;; esac; done > "$paused"
    while read -r id; do docker pause "$id" >/dev/null || die "The server apps couldn't be paused, so nothing was backed up."; done < "$paused"
  fi
  for f in "${found[@]}"; do
    n=$((n + 1))
    skip "$f-shm"
    for part in "" -wal -journal; do
      # One that only appears later belongs to newer data, and would damage this copy
      if [ -f "$f$part" ]; then copy "$f$part" "$state/databases/$n$part"; else skip "$f$part"; fi
    done
  done
  resume
  n=0
  for f in "${found[@]}"; do
    n=$((n + 1))
    for part in "" -wal -journal; do
      [ ! -f "$state/databases/$n$part" ] || mount --bind -- "$state/databases/$n$part" "$f$part" || die "A server app changed its files during the backup. Try again."
    done
  done
}

backup() {
  local view="$work/view" src entry paths=() missing="" rc=0 found=()
  open_to; unlock
  mkdir "$view"
  local wanted=("$home/Shared" "$home/People" "$home/.config/duskbox" "$home/server" "$apps")
  # Phone photos can't be downloaded again like a movie can, so they are always in it, with the copies Immich makes of its database
  if [ "$media" = yes ]; then wanted+=("$home/Media"); else wanted+=("$home/Media/Phone photos"); fi
  for src in "${wanted[@]}"; do
    [ -e "$src" ] || [ -L "$src" ] || continue
    hold "$src" "$view$src" || die "$src is a link to somewhere else, or can't be opened. Nothing was backed up."
    [ -z "$uuid" ] || [ "$(uuid_of "$view$src")" != "$uuid" ] || die "$src is on the backup drive itself. Nothing was backed up."
    paths+=("$src")
  done
  for entry in "${drives[@]}"; do   # name:id
    src="$home/Drives/${entry%%:*}"
    if hold "$src" "$view$src" && [ "$(uuid_of "$view$src")" = "${entry#*:}" ]; then paths+=("$src"); continue; fi
    cd /
    missing+="${missing:+, }${entry%%:*}"
  done
  if [ "$games" = yes ]; then
    saves
    if large "$(saves_size)"; then echo "The game saves take more than 5 GB. To leave them out, run: $cmd setup"; fi
    for src in "${found[@]}"; do   # one that turned into a link is left out. That is no reason to go without a backup
      if hold "$src" "$view$src" && { [ -z "$uuid" ] || [ "$(uuid_of "$view$src")" != "$uuid" ]; }; then paths+=("$src"); else cd /; echo "Left out: $src"; fi
    done
  fi
  [ "${#paths[@]}" -gt 0 ] || die "There is nothing to back up."
  printf '%s\n' "$home/Shared/Deleted files" "$home/Media/Deleted files" "$home/People/*/Deleted files" "$home/server/jellyfin/cache" \
    "$home/Drives/*/.snapshots" "$home/Drives/*/TimeMachine" "$home/Drives/*/lost+found" "$home/Drives/*/duskbox-backup" "${junk[@]/#/pfx/drive_c/users/steamuser/AppData/Local/}" \
    "${junk[@]/#/duskbox-windows/drive_c/users/steamuser/AppData/Local/}" "$home/Shared/Windows games" > "$work/skip"
  databases
  # From here on, these places show only what was checked above, under their usual names
  if [ -d "$view$home" ]; then mount --rbind "$view$home" "$home"; fi
  if [ -d "$view$apps" ]; then mount --rbind "$view$apps" "$apps"; fi
  for _ in 1 2; do   # 3 means that some files couldn't be read, which can pass
    rc=0
    r backup "${names[@]}" --group-by host,tags --exclude-file "$work/skip" -- "${paths[@]}" || rc=$?
    [ "$rc" -eq 3 ] || break
  done
  [ "$rc" -ne 3 ] || die "Some files couldn't be read. Everything else was backed up."
  [ "$rc" -eq 0 ] || die "It didn't finish. $to may be full, or the connection failed."
  # Old backups are only cleared out after a complete one
  [ -z "$missing" ] || die "Not connected, so not backed up: $missing. Everything else was."
  r forget "${names[@]}" --group-by host,tags --keep-daily 7 --keep-weekly 5 --keep-monthly 12 --prune || die "Your files were backed up, but clearing out old backups failed."
}

run() {   # what the timer starts
  local rc=0
  exec 9>"$lock"; flock 9
  rm -f "$why"; echo "It was interrupted." > "$state/message"   # stays true if this gets killed
  in_private backup || rc=$?
  resume; rm -rf "${state:?}/databases"
  if [ "$rc" -eq 0 ]; then rm -f "${state:?}/message"; date +%s > "$state/last"
  elif [ -s "$why" ]; then cp "$why" "$state/message"
  else echo "It stopped unexpectedly. To see why: journalctl -u duskbox-backup" > "$state/message"; fi
  report
  return "$rc"
}

check() {   # reads a twelfth of the backup every month, so all of it once a year
  local rc=0
  exec 9>"$lock"; flock 9
  in_private check || rc=$?
  [ "$rc" -ne 0 ] || rm -f "${state:?}/damaged"
  report
  return "$rc"
}
check_inside() {
  open_to; unlock
  r check --read-data-subset="$((10#$(date +%m)))/12" || { touch "$state/damaged"; die "The monthly check found a problem with the backup."; }
}

# ---------- getting files back ----------

pick() {   # question, highest number. Leaves it in $n
  read -rp "$1 [1-$2, Enter = 1] " n
  n=${n:-1}
  if ! [[ "$n" =~ ^[0-9]{1,4}$ ]] || [ "$((10#$n))" -lt 1 ] || [ "$((10#$n))" -gt "$2" ]; then die "Nothing was changed."; fi
  n=$((10#$n))
}

restore() {
  local n line list id old what="" spots=("$home") d dir args=() rc=0
  open_to; unlock
  list=$(r snapshots --json "${names[@]}" | python3 -I -c '
import json, sys
for s in sorted(json.load(sys.stdin) or [], key=lambda s: s["time"], reverse=True):
    # The home folder it came from, which can have another name on a new PC
    old = [p[:-len(e)] for e in ("/.config/duskbox", "/Shared", "/server") for p in s["paths"] if p.endswith(e) and "/Drives/" not in p]
    print(s["id"], (old or ["-"])[0], s["time"][:16].replace("T", " "))')
  [ -n "$list" ] || die "There are no backups yet."
  echo "Your backups, newest first:"
  n=0; while read -r _ _ line; do n=$((n + 1)); echo "  $n) $line"; done <<<"$list"
  pick "Which one?" "$n"
  read -r id old line <<<"$(sed -n "${n}p" <<<"$list")"
  echo "What do you want back? For example: Shared/Photos or Drives/Films/holiday.mp4"
  IFS= read -rp "Enter = everything: " what
  [ "$old" != - ] || old=$home
  what=${what%/}; what=${what#\~/}
  if [ -n "$what" ]; then
    [[ "$what" = /* ]] || what="$old/$what"
    [[ "$what/" != */../* && "$what/" != */./* && "$what" != *//* ]] || die "Type it without . or .. in it. Nothing was changed."
    args=(--include "$(printf '%s' "$what" | plain)")
  fi
  while read -r d; do if [ -n "$d" ] && unixy "$home/Drives/$d"; then spots+=("$home/Drives/$d"); fi; done < <(extra_drives)
  echo "Where should it go? It gets a new folder there, so nothing you have is changed."
  n=0; for d in "${spots[@]}"; do n=$((n + 1)); echo "  $n) $d  $(df --output=avail -h "$d" | tail -n1 | tr -d ' ') free"; done
  pick "Where?" "$n"
  dir="${spots[$((n - 1))]}/Restored $(date '+%Y-%m-%d %H%M%S')"
  mkdir -m700 -- "$dir"
  hold "$dir" "$work/back" && [ "$(stat -c '%u %a' "$work/back")" = "0 700" ] && [ -z "$(ls -A "$work/back")" ] || die "The new folder couldn't be made."
  # Only root can enter it until everything is there, so nothing can be put in the way
  r restore "$id" --target "$work/back" "${args[@]}" || rc=$?
  if [ "$rc" -eq 0 ] && [ -n "$what" ] && [ ! -e "$work/back$what" ] && [ ! -L "$work/back$what" ]; then
    find "$work/back" -xdev -mindepth 1 -delete; umount "$work/back"; rmdir -- "$dir"
    die "There is no $what in the backup of $line."
  fi
  chown "$owner:" "$work/back"
  [ "$rc" -eq 0 ] || die "It stopped before it was finished. What came back is in $dir"
  echo "Done. Your files are in: $dir"
  echo "Copy what you need to its old place, then remove that folder with: sudo rm -r '$dir'"
  if [ "$n" -gt 1 ]; then echo "Until then, everyone who can open the shared Drives folder can see it."; fi
}

# ---------- setting it up ----------

new_key() { python3 -I -c 'import secrets; print("-".join("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5)) for _ in range(5)))'; }
tidy_key() { tr -dc 'a-zA-Z0-9' | tr 'A-Z' 'a-z' | sed -E 's/.{5}/&-/g; s/-$//'; }   # however someone types it
there() { sftp -q -F "$etc/ssh_config" -b - duskbox-target >/dev/null 2>&1; }   # runs sftp commands from stdin on the other computer

other_computer() {   # sets to, folder
  local host port user keys
  echo "The other computer has to be on at night and allow SSH. Another NAS, a Linux PC or a Mac works."
  read -rp "Its address, such as 192.168.1.20: " host
  [[ "$host" =~ ^[A-Za-z0-9:][A-Za-z0-9.:-]*$ ]] || die "That isn't an address. Nothing was changed."
  read -rp "Your user name there: " user
  [[ "$user" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ ]] || die "That isn't a user name. Nothing was changed."
  read -rp "SSH port [22]: " port; port=${port:-22}
  [[ "$port" =~ ^[0-9]{1,5}$ ]] || die "That isn't a port. Nothing was changed."
  read -rp "Folder there [duskbox-backup]: " folder; folder=${folder:-duskbox-backup}
  [[ "$folder" =~ ^[A-Za-z0-9_./][A-Za-z0-9_./-]*$ ]] || die "Use a folder without spaces or special characters. Nothing was changed."
  to=$host
  [ -f "$etc/ssh_key" ] || ssh-keygen -q -t ed25519 -N '' -C duskbox-backup -f "$etc/ssh_key"
  keys=$(ssh-keyscan -T 10 -p "$port" "$host" 2>/dev/null) || true
  [ -n "$keys" ] || die "$host doesn't answer. Is it on, and is SSH allowed there?"
  printf '%s\n' "$keys" > "$etc/known_hosts"
  echo "This is how $host identifies itself:"
  ssh-keygen -lf "$etc/known_hosts"
  read -rp "Is that the right computer? If it's in your home and you typed its address correctly, say y. [y/N] " keys
  [[ "$keys" =~ ^[Yy] ]] || die "Nothing was changed."
  cat > "$etc/ssh_config" <<S
Host duskbox-target
  HostName $host
  Port $port
  User $user
  IdentityFile $etc/ssh_key
  IdentitiesOnly yes
  IdentityAgent none
  UserKnownHostsFile $etc/known_hosts
  GlobalKnownHostsFile /dev/null
  StrictHostKeyChecking yes
  BatchMode yes
  ConnectTimeout 20
  ServerAliveInterval 60
  ServerAliveCountMax 240
S
  if there </dev/null; then return; fi
  echo "Type your password for $user on $host once, so this PC may connect by itself from now on."
  ssh-copy-id -f -i "$etc/ssh_key.pub" -p "$port" -o UserKnownHostsFile="$etc/known_hosts" -o StrictHostKeyChecking=yes "$user@$host" || true
  if there </dev/null; then return; fi
  echo "That didn't work. On $host, add this line to the file .ssh/authorized_keys of $user:"
  cat "$etc/ssh_key.pub"
  read -rp "Press Enter when it's there. "
  there </dev/null || die "$host still doesn't let this PC in. Nothing was changed."
}

choose_key() {   # a new one, or the one that belongs to a backup that is already there
  local typed=""
  if in_private exists; then
    echo; echo "There already is a Duskbox backup on $to, so it needs the key you wrote down."
    if [ -s "$etc/key" ] && in_private probe >/dev/null 2>&1; then echo "This PC still has it."; return; fi
    for _ in 1 2 3; do
      IFS= read -rp "The key: " typed
      printf '%s' "$typed" | tidy_key > "$etc/key"
      if in_private probe >/dev/null 2>&1; then return; fi
      echo "That key doesn't fit."
    done
    die "Without the key, nobody can open that backup. To start a new one, rename its duskbox-backup folder first."
  fi
  [ -s "$etc/key" ] || new_key > "$etc/key"
  cat <<S

Your backups are locked with this key:

    $(cat "$etc/key")

WRITE IT DOWN ON PAPER, or save it on your phone. If this PC breaks, it is the only way to open your backups.
Nobody can recover it for you. Don't keep it only on this PC.

S
  while :; do
    IFS= read -rp "Now type it from your note, to be sure it's right: " typed
    [ "$(printf '%s' "$typed" | tidy_key)" != "$(cat "$etc/key")" ] || break
    echo "That isn't the same. Look at it again: $(cat "$etc/key")"
  done
  in_private new || die "The backup couldn't be started on $to. Nothing was changed."
}

undo() {   # a setup that didn't finish leaves the one from before in place
  rm -rf "${etc:?}"
  mv "$etc.before" "$etc"
}

whose() {   # sets owner, home
  owner=$1
  [ -n "$owner" ] && [ "$(id -u "$owner")" -ge 1000 ] || die "Run this as your normal user."
  home=$(realpath "$(getent passwd "$owner" | cut -d: -f6)")
  [[ "$home" =~ ^/[A-Za-z0-9._/-]+$ ]] || die "Your home folder has special characters in its name, which this can't handle."
}
begin() {   # until finish, whatever stops this puts the setup from before back
  exec 9>"$lock"; flock -n 9 || die "A backup is running. Try again when it's done."
  install -d -m700 "$etc"; rm -rf "${etc:?}.before"; cp -a "$etc" "$etc.before"
  trap undo EXIT
}
write_config() { (umask 077; declare -p owner home to uuid folder media games drives | sed -E 's/^declare -[-a-zA-Z]+ //' > "$etc/config"; touch "$etc/key"); }
finish() {
  [ "$self" -ef "$tool" ] || install -m755 "$self" "$tool"
  install -d -m700 "$state"
  rm -f "${state:?}/last" "${state:?}/message" "${state:?}/damaged"; date +%s > "$state/since"
  units; report
  trap - EXIT; rm -rf "${etc:?}.before"
  systemctl start --no-block $name.service
}

setup() {
  whose "${SUDO_USER:-}"
  local d n most yes spots=() others=() found=()
  to="" uuid="" folder="" media=no games=yes drives=()
  if ! command -v restic >/dev/null || ! command -v ssh-copy-id >/dev/null; then
    DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends restic openssh-client </dev/null
  fi
  cat <<S

This makes a locked copy of your files every night, somewhere else. If a drive breaks or you delete something, you can get it back.

  In it:      the Shared and People folders, photos from your phones, Duskbox's settings, and those of Jellyfin and your server apps
  You choose: the rest of the Media folder, each extra drive, and what you saved in games
  Not in it:  Mac backups, "Deleted files", snapshots, the games themselves, installed programs, and virtual machines (vm.sh backs those up)

It keeps one backup a day for a week, one a week for five weeks and one a month for a year. After the first, only changes take up room.

Where should the copies go?
S
  while read -r d; do
    if [ -z "$d" ]; then continue; fi
    if ! unixy "$home/Drives/$d"; then echo "  -) $d can't be used, because of how it is formatted. Empty drives added with nas.sh work."
    elif same_disk "$home/Drives/$d" "$home"; then echo "  -) $d can't be used, because it's on the same disk as your files."
    else spots+=("$d"); echo "  ${#spots[@]}) the drive $d, $(df --output=avail -h "$home/Drives/$d" | tail -n1 | tr -d ' ') free"; fi
  done < <(extra_drives)
  most=$((${#spots[@]} + 1))
  echo "  $most) another computer, over the network (outside your home, it also helps against fire and theft)"
  [ "$most" -gt 1 ] || echo "To use a drive instead, plug one in, run: bash nas.sh add-drive, and then start this again."
  pick "Which one?" "$most"

  begin
  if [ "$n" -eq "$most" ]; then other_computer
  else to=${spots[$((n - 1))]}; uuid=$(uuid_of "$home/Drives/$to"); [ -n "$uuid" ] || die "This drive has no id, so it can't be used safely."; fi
  d=/etc/duskbox-backup; [ "${#mode[@]}" -gt 0 ] || d=/etc/duskbox-backup-offsite
  if [ -f "$d/config" ] && [ "$(grep -E '^(to|uuid|folder)=' "$d/config")" = "$(declare -p to uuid folder | sed -E 's/^declare -[-a-zA-Z]+ //')" ]; then
    die "Your other backup goes there already. Choose another place, or one broken drive could take both."
  fi

  read -rp "Include all of the Media folder? Movies need a lot of room. Photos from your phones are always included. [y/N] " yes
  if [[ "$yes" =~ ^[Yy] ]]; then media=yes; fi
  mapfile -t others < <(extra_drives)
  for d in "${others[@]}"; do
    if [ -n "$uuid" ]; then
      [ "$d" != "$to" ] || continue
      if same_disk "$home/Drives/$d" "$home/Drives/$to"; then echo "The drive $d is left out, because it's the same disk as $to."; continue; fi
    fi
    read -rp "Include the drive $d, with $(df --output=used -h "$home/Drives/$d" | tail -n1 | tr -d ' ') on it? [Y/n] " yes
    if [[ ! "$yes" =~ ^[Nn] ]]; then drives+=("$d:$(uuid_of "$home/Drives/$d")"); fi
  done
  echo "Looking at your game saves..."
  saves; n=$(saves_size)
  if large "$n"; then echo "NOTE: they take more than 5 GB, so the first backup needs more time and room. Some games keep more than saves in there."; fi
  read -rp "Include game saves from Steam, Epic Games and RetroArch? They take $(numfmt --to=si "$n") now. The games themselves are never included. [Y/n] " yes
  if [[ "$yes" =~ ^[Nn] ]]; then games=no; fi
  write_config
  choose_key
  finish
  cat <<S

Done. The first backup has started, and can take hours. After that it runs every night at ${at#0}, or when the PC is next on.
If it fails, or there is no new backup for 3 days, the TV tells you.
  See how it went:   $cmd status
  Get files back:    $cmd restore    (try it once, so you know how)
S
}

unit() {   # name, what it does, command
  cat <<S
[Unit]
Description=Duskbox backup, $1
Wants=network-online.target
After=network-online.target local-fs.target docker.service
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart=$tool ${mode[*]} $2
Nice=15
CPUWeight=20
IOSchedulingClass=idle
S
}

units() {
  { unit "every night" run; echo "ExecStopPost=$tool ${mode[*]} resume"; } > "/etc/systemd/system/$name.service"   # even if it gets killed, no app stays paused
  unit "monthly check" check > "/etc/systemd/system/$name-check.service"
  local timer='[Unit]\nDescription=Duskbox backup, %s\n\n[Timer]\nOnCalendar=%s\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n'
  # shellcheck disable=SC2059
  { printf "$timer" "every night" "*-*-* $at" > "/etc/systemd/system/$name.timer"
    printf "$timer" "monthly check" "*-*-$day 05:00" > "/etc/systemd/system/$name-check.timer"; }
  printf 'd /run/duskbox 0755 root root -\nC /run/duskbox/%s 0644 root root - %s/report.json\n' "$shown" "$state" > "/etc/tmpfiles.d/$name.conf"
  systemctl daemon-reload
  systemctl enable --now $name.timer $name-check.timer
}

# ---------- the same from the TV ----------
# nas-tool starts these for the TV, so any program of the owner can too, without a password. That is why they can do less: only to a drive in
# this PC, never over the network, never while backups are already on, and what comes back only ever goes into a new folder.
# They stop with 3 when they refuse, and then the last line says why

has() { extra_drives | grep -xF -- "$1" >/dev/null; }

tv_choices() {   # owner. The drives there are, and what each could be for
  local d kind
  whose "$1"
  while read -r d; do
    [ -n "$d" ] || continue
    if ! unixy "$home/Drives/$d"; then kind=format
    elif same_disk "$home/Drives/$d" "$home"; then kind=same
    elif [ -e "$home/Drives/$d/duskbox-backup/config" ]; then kind=old
    else kind=new; fi
    echo "$d $kind $(df --output=avail,used -B1 "$home/Drives/$d" | tail -n1)"
  done < <(extra_drives) | python3 -I -c '
import json, sys
print(json.dumps([{"name": n, "kind": k, "free": int(f), "used": int(u)} for n, k, f, u in map(str.split, sys.stdin)]))'
}

tv_setup() {   # owner, drive, all of Media, game saves, the other drives. The key comes on stdin
  local typed="" d
  whose "$1"
  to=$2 media=$3 games=$4 uuid="" folder="" drives=()
  shift 4
  IFS= read -r typed || true
  typed=$(printf '%s' "$typed" | tidy_key)
  [[ "$typed" =~ ^([a-z0-9]{5}-){4}[a-z0-9]{5}$ ]] || die "A key has 25 letters and numbers. Look at your note again."
  if systemctl is-enabled -q $name.timer 2>/dev/null; then die "Backups are already on. In a terminal, bash ~/duskbox/backup.sh setup can change them."; fi
  for d in "$to" "$@"; do has "$d" || die "The drive $d isn't connected any more. Nothing was changed."; done
  unixy "$home/Drives/$to" || die "$to can't be used, because of how it is formatted."
  if same_disk "$home/Drives/$to" "$home"; then die "$to can't be used, because it's on the same disk as your files."; fi
  if ! command -v restic >/dev/null; then
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 install -y --no-install-recommends restic </dev/null >&2 ||
      die "Something it needs couldn't be downloaded. Check the internet connection and try again."
  fi
  begin
  uuid=$(uuid_of "$home/Drives/$to"); [ -n "$uuid" ] || die "This drive has no id, so it can't be used safely."
  for d in "$@"; do
    if [ "$d" != "$to" ] && ! same_disk "$home/Drives/$d" "$home/Drives/$to"; then drives+=("$d:$(uuid_of "$home/Drives/$d")"); fi
  done
  write_config
  (umask 077; echo "$typed" > "$etc/key")
  if in_private exists; then in_private probe >/dev/null 2>&1 || die "That key doesn't fit the backup on $to."
  else in_private new || die "The backup couldn't be started on $to. Nothing was changed."; fi
  finish
}

free_now() { exec 9>"$lock"; flock -n 9 || die "A backup is running. Try again when it's done."; rm -f "$why"; }
said() {   # why something inside failed
  if [ -s "$why" ]; then sed 's/ Nothing was backed up\.//' "$why"; else echo "The backup on $to couldn't be opened."; fi
}

days() {   # what "snapshots" says about each backup that has the owner's files, newest first
  r snapshots --json "${names[@]}" "$@" | python3 -I -c '
import json, sys
from datetime import datetime
out = []
for s in json.load(sys.stdin) or []:
    # The home folder it came from, which can have another name on a new PC
    old = next((p[:-len(e)] for e in ("/.config/duskbox", "/Shared", "/server") for p in s["paths"] if p.endswith(e) and "/Drives/" not in p), "")
    parts = [p[len(old) + 1:] for p in s["paths"] if old and p.startswith(old + "/")]
    parts = [p for p in parts if p in ("Shared", "People", "Media", "Media/Phone photos") or p.startswith("Drives/") and p.count("/") == 1]
    if parts:
        # Python before 3.11 only knows 6 digits after the second, and restic writes 9
        when = s["time"].replace("Z", "+00:00")
        zone = when[19:].lstrip(".0123456789")
        out.append({"id": s["id"], "time": int(datetime.fromisoformat(when[:19] + zone).timestamp()), "old": old, "parts": parts})
print(json.dumps(sorted(out, key=lambda d: -d["time"])))'
}

progress() {   # state, message, percent. For the TV
  install -d -m755 /run/duskbox
  python3 -I - "$1" "$2" "${3:-0}" <<'P'
import json, os, sys
f = "/run/duskbox/restore.json"
with open(f + ".new", "w") as new:
    json.dump({"state": sys.argv[1], "message": sys.argv[2], "percent": float(sys.argv[3])}, new)
os.chmod(f + ".new", 0o644)
os.replace(f + ".new", f)
P
}

tv_restore() {   # id, part. Runs by itself, so every answer goes through progress
  local rc=0
  progress working ""
  exec 9>"$lock"
  if ! flock -n 9; then progress failed "A backup is running. Try again when it's done."; return 1; fi
  rm -f "$why"
  in_private tv-restore "$1" "$2" || rc=$?
  if [ "$rc" -eq 0 ]; then progress "done" "$(cat "$why")"; else progress failed "$(said)"; fi
  rm -f "$why"
  return "$rc"
}
tv_restore_inside() {
  local id=$1 part=$2 from old p dir parts=() args=() need free size left rc=0
  open_to; unlock
  from=$(days "$id")
  old=$(python3 -I -c 'import json, sys; print(json.loads(sys.argv[1])[0]["old"])' "$from") || die "That backup isn't there any more. Look at the list again."
  mapfile -t parts < <(python3 -I -c '
import json, sys
have, want = json.loads(sys.argv[1])[0]["parts"], {"Photos": "Media/Phone photos"}.get(sys.argv[2], sys.argv[2])
for p in have:
    if want in ("all", p) or p == "Media" and want == "Media/Phone photos":
        print(want if want != "all" else p)' "$from" "$part")
  [ "${#parts[@]}" -gt 0 ] || die "That isn't in this backup."
  need=$(r ls --json --recursive "$id" "${parts[@]/#/$old/}" | python3 -I -c '
import json, sys
print(sum(n.get("size", 0) for n in map(json.loads, sys.stdin) if n.get("type") == "file"))')
  free=$(df --output=avail -B1 "$home" | tail -n1)
  # 10 GB stay free, because a full system drive stops the whole PC
  size=$((need / 1000000000 + 1)) left=$((free / 1000000000))
  [ "$((need + 10000000000))" -lt "$free" ] || die "It needs $size GB, and this PC has $left GB free. Make room or choose less. In a terminal, bash ~/duskbox/backup.sh restore can put it on another drive."
  dir="$home/Restored $(date '+%Y-%m-%d %H%M%S')"
  mkdir -m700 -- "$dir"
  hold "$dir" "$work/back" && [ "$(stat -c '%u %a' "$work/back")" = "0 700" ] && [ -z "$(ls -A "$work/back")" ] || die "The new folder couldn't be made."
  for p in "${parts[@]}"; do args+=(--include "/$(printf '%s' "$p" | plain)"); done
  # Only root can enter it until everything is there and checked
  r restore "$id:$old" --json --target "$work/back" "${args[@]}" | python3 -I -c '
import json, os, sys, time
last, f = 0, "/run/duskbox/restore.json"
for line in sys.stdin:
    try:
        n = json.loads(line)
        share = 100 * float(n["percent_done"]) if n.get("message_type") == "status" else None
    except (ValueError, KeyError, TypeError, AttributeError):
        continue
    if share is not None and time.time() - last > 2:
        last = time.time()
        with open(f + ".new", "w") as new:
            json.dump({"state": "working", "message": "", "percent": round(share, 1)}, new)
        os.chmod(f + ".new", 0o644)
        os.replace(f + ".new", f)' || rc=$?
  harmless "$work/back"
  for p in "" Media Drives; do if [ -d "$work/back/$p" ] && [ ! -L "$work/back/$p" ]; then chown "$owner:" "$work/back/$p"; fi; done
  [ "$rc" -eq 0 ] || die "It stopped before it was finished. What came back is in your home folder, in a folder that starts with Restored."
  echo "${dir##*/}" > "$why"
}
harmless() {   # a backup on a drive from elsewhere may hold anything, so nothing in it may give rights on this PC
  python3 -I - "$1" <<'P'
import os, stat, sys
for top, dirs, files in os.walk(sys.argv[1]):
    for f in (os.path.join(top, n) for n in dirs + files):
        s = os.lstat(f)
        if stat.S_ISBLK(s.st_mode) or stat.S_ISCHR(s.st_mode):
            os.unlink(f)
        elif not stat.S_ISLNK(s.st_mode):
            if s.st_mode & 0o6000:
                os.chmod(f, stat.S_IMODE(s.st_mode) & ~0o6000)
            if "security.capability" in os.listxattr(f):
                os.removexattr(f, "security.capability")
P
}

# ---------- everyday use ----------

status() {
  local last
  if systemctl is-enabled -q $name.timer 2>/dev/null; then echo "Backups go to $to every night."
  else echo "Nightly backups are off. Turn them on with: $cmd setup"; fi
  if [ -f "$state/last" ]; then read -r last < "$state/last"; echo "The last good one: $(date -d "@$last" '+%A %e %B, %H:%M')"; else echo "There is no finished backup yet."; fi
  if [ "$(systemctl show -P ActiveState $name.service)" = activating ]; then echo "One is running now."
  elif [ -s "$state/message" ]; then echo "The latest try failed: $(cat "$state/message")"; fi
  if [ -e "$state/damaged" ]; then echo "The monthly check found a problem. Details: journalctl -u $name-check"; fi
}

main() {
  self=$(realpath "$0")
  if [ "${1:-}" = offsite ]; then offsite; shift; fi
  if [ "$(id -u)" -ne 0 ]; then
    case "${1:-status}" in setup | now | restore | status | off) exec sudo bash "$self" "${mode[@]}" "$@" ;; *) sed -n '2,7p' "$self"; exit ;; esac
  fi
  # Restic, docker and ssh obey files in $HOME, so it must never be the owner's here
  export HOME=/root DOCKER_CONFIG=/root/.docker PATH=/usr/sbin:/usr/bin:/sbin:/bin
  cd /
  local rc=0
  if [ "${1:-status}" = setup ]; then setup; return; fi
  case "${1:-}" in tv-*) refuse=3 ;; esac
  case "${1:-}" in tv-choices) tv_choices "$2"; return ;; tv-setup) tv_setup "${@:2}"; return ;; esac
  if [ "${1:-}" = inside ]; then inside=1; fi
  settings
  case "${1:-status}" in
    now)
      echo "Backing up to $to. You can close this; it carries on by itself."
      systemctl start $name.service || rc=1
      status; return "$rc" ;;
    status) status ;;
    restore)
      exec 9>"$lock"
      flock -n 9 || die "A backup is running. Try again when it's done: $cmd status"
      in_private restore ;;
    off)
      systemctl disable --now $name.timer $name-check.timer
      rm -f "/etc/tmpfiles.d/$name.conf" "/run/duskbox/$shown"
      echo "Nightly backups are off. The ones you have are still on $to, and $cmd restore still works." ;;
    # The rest is only for this tool itself
    run) run ;;
    check) check ;;
    resume) resume; report ;;
    tv-days) free_now; in_private tv-days || die "$(said)" ;;
    tv-restore) tv_restore "$2" "$3" ;;
    inside)
      case "${2:-}" in
        backup) backup ;;
        check) check_inside ;;
        restore) restore ;;
        tv-days) open_to; unlock >&2; days ;;
        tv-restore) tv_restore_inside "$3" "$4" ;;
        exists) if [ -n "$uuid" ]; then open_to new; [ -e "$work/to/config" ]; else there <<<"ls $folder/config"; fi ;;
        probe) open_to; r cat config ;;
        new) open_to new; r init ;;
      esac ;;
    *) sed -n '2,7p' "$self" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
