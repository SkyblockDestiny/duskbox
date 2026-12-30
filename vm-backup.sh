#!/usr/bin/env bash
# Backs up and restores virtual machines. vm.sh installs this as /usr/local/sbin/duskbox-vm-backup and runs it as root.
#   backup FOLDER [NAME]     restore FOLDER NAME
set -Eeuo pipefail
umask 077   # the copies hold everything that is in the machines
keep=3
failed=0
export LC_ALL=C
[ "$(id -u)" -eq 0 ] || { echo "This needs root. Use vm.sh." >&2; exit 1; }
v() { virsh -c qemu:///system "$@"; }
off() { [ "$(v domstate "$1")" = "shut off" ]; }
disks() {   # every file a machine's disks are made of, with the ones its snapshots build on. Fails if there is any it can't copy
  v dumpxml --inactive "$1" | python3 -I -c '
import json, os, subprocess, sys, xml.etree.ElementTree as xml
seen = []
for disk in xml.parse(sys.stdin).iter("disk"):
    source = disk.find("source")
    if disk.get("device", "disk") != "disk":
        continue
    kind = disk.get("type")
    if kind == "file" and source is not None:
        path = source.get("file")
    elif kind == "volume" and source is not None:
        path = subprocess.run(["virsh", "-c", "qemu:///system", "vol-path", "--pool", source.get("pool"), source.get("volume")], check=True, capture_output=True, text=True).stdout.strip()
    else:
        sys.exit(f"it has a {kind} disk, which this cannot copy")
    if not os.path.isfile(path):
        sys.exit(f"{path} is not a plain file, so this cannot copy it")
    chain = json.loads(subprocess.run(["qemu-img", "info", "-U", "--backing-chain", "--output=json", path], check=True, capture_output=True).stdout)
    for part in [path] + [os.path.join(os.path.dirname(path), c["filename"]) for c in chain]:
        if part not in seen:
            seen.append(part)
if not seen:
    sys.exit("it has no disks")
print("\n".join(seen))'
}
nvram() { v dumpxml --inactive "$1" | sed -nE "s#.*<nvram[^>]*>([^<]+)</nvram>.*#\1#p"; }

tpm() { echo "/var/lib/libvirt/swtpm/$(v domuuid "$1" | head -n1)"; }   # Windows 11 needs its security chip to match

# These run inside "if", where bash doesn't stop at errors by itself, so every step says what to do when it fails
save() {   # name, folder
  local f i=0 list
  list=$(disks "$1") || return 1
  mkdir -p "$2" && v dumpxml --inactive --security-info "$1" > "$2/machine.xml" || return 1
  f=$(nvram "$1")
  if [ -n "$f" ] && [ -f "$f" ]; then cp "$f" "$2/nvram" || return 1; fi
  f=$(tpm "$1")
  if [ -d "$f" ]; then cp -a "$f" "$2/tpm" || return 1; fi
  : > "$2/disks"
  while IFS= read -r f; do
    i=$((i + 1))
    cp --sparse=always "$f" "$2/disk$i" || return 1
    printf '%s\n' "$f" >> "$2/disks" || return 1
  done <<<"$list"
  sync "$2"
}

backup() {   # folder, name
  local dir="$1/$2" stamp new was=off good=""
  stamp=$(date +%Y-%m-%d_%H%M%S)
  new="$dir/$stamp.unfinished"
  if ! off "$2"; then
    was=on
    echo "$2: shutting down for the copy"
    v shutdown "$2" >/dev/null || true
    for _ in $(seq "${WAIT:-90}"); do sleep 2; if off "$2"; then break; fi; done
    if ! off "$2"; then echo "$2: SKIPPED, it didn't shut down by itself. Shut it down and try again."; return 1; fi
  fi
  if save "$2" "$new" && mv "$new" "$dir/$stamp"; then
    good=1
    echo "$2: backed up to $dir/$stamp"
  else
    echo "$2: FAILED. If it says nothing above, the drive may be full. Earlier backups are untouched."
    rm -rf -- "${new:?}"
  fi
  if [ "$was" = on ]; then
    if v start "$2" >/dev/null; then echo "$2: running again"; else echo "$2: DIDN'T START AGAIN"; good=""; fi
  fi
  [ -n "$good" ] || return 1
  # Only folders named like a finished backup are ever removed
  find "$dir" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended -regex '.*/[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{6}' |
    sort -r | tail -n +$((keep + 1)) | while IFS= read -r old; do rm -r -- "${old:?}"; done
}

restore() {   # folder, name
  local last i=0 f
  last=$(find "$1/$2" -mindepth 1 -maxdepth 1 -type d ! -name '*.unfinished' 2>/dev/null | sort | tail -n1)
  [ -n "$last" ] || { echo "There is no backup of $2 in $1."; return 1; }
  if v dominfo "$2" >/dev/null 2>&1 && ! off "$2"; then echo "Shut $2 down first."; return 1; fi
  # Full copies first, so running out of space halfway can't leave a broken disk
  while IFS= read -r f; do
    i=$((i + 1))
    if ! mkdir -p "$(dirname "$f")" || ! cp --sparse=always "$last/disk$i" "$f.restoring"; then
      echo "FAILED to copy the backup, perhaps the drive is full. $2 wasn't changed."
      return 1
    fi
  done < "$last/disks"
  while IFS= read -r f; do mv "$f.restoring" "$f" || return 1; done < "$last/disks"
  v define "$last/machine.xml" >/dev/null || return 1
  f=$(nvram "$2")
  if [ -n "$f" ] && [ -f "$last/nvram" ]; then mkdir -p "$(dirname "$f")" && cp "$last/nvram" "$f" || return 1; fi
  f=$(tpm "$2")
  if [ -d "$last/tpm" ]; then mkdir -p "$f" && cp -a "$last/tpm/." "$f/" || return 1; fi
  echo "$2 is back as it was on $(basename "$last")."
}

folder="${2:?}/duskbox-machines"
mapfile -t all < <(v list --all --name | grep .)
case "$1" in
  backup)
    [ "${#all[@]}" -gt 0 ] || { echo "There are no machines yet."; exit 0; }
    for name in "${all[@]}"; do
      if [ -n "${3:-}" ] && [ "$3" != "$name" ]; then continue; fi
      if [[ ! "$name" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]; then echo "$name: SKIPPED, rename it to letters, numbers, - _ and ."; failed=1; continue; fi
      # Its own subvolume where possible, so snapshots don't hold on to old backups and fill the drive
      [ -e "$folder" ] || btrfs subvolume create "$folder" >/dev/null 2>&1 || true
      backup "$folder" "$name" || failed=1
    done ;;
  restore)
    [[ "${3:-}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || { echo "Unknown machine."; exit 1; }
    restore "$folder" "$3" || failed=1 ;;
  *) echo "Use vm.sh instead."; exit 1 ;;
esac
exit "$failed"
