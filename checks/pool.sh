#!/usr/bin/env bash
# A pool of pretend drives on a real Linux: files on all of them, a drive that is lost and made again, and the mistakes it has to notice.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
trap 'echo "FAIL near line $LINENO"; sudo journalctl -u duskbox-pool --no-pager -n 60 || true' ERR
fail() { echo "FAIL $*"; sudo journalctl -u duskbox-pool --no-pager -n 60; exit 1; }
sudo apt-get install -y --no-install-recommends btrfs-progs >/dev/null
sudo mkdir -p /pretend; mkdir -p "$HOME/Drives"
at="$HOME/Drives"
drive() {   # name, filesystem, size
  local dev; sudo truncate -s "$3" "/pretend/$1"; dev=$(sudo losetup --find --show "/pretend/$1")
  sudo "mkfs.$2" -q "$dev"; sudo udevadm settle
  sudo install -d -m755 "$at/$1"; sudo mount "$dev" "$at/$1"; sudo chown "$USER:" "$at/$1"
}
report() { python3 -c 'import json, sys; r = json.load(open("/var/lib/duskbox-pool/report.json")); print(r); assert eval(sys.argv[1], {}, r), sys.argv[1]' "$1"; }
idle() { while [ "$(systemctl show -P ActiveState duskbox-pool.service)" = activating ]; do sleep 1; done; }
no() { local want=$1 out; shift; if out=$("$@" 2>&1); then fail "this worked: $*"; fi; [[ "$out" == *"$want"* ]] || fail "instead of '$want' it says: $out"; }

drive Big ext4 700M; drive Small ext4 400M
no "at least three drives" bash pool.sh setup </dev/null
drive Spare btrfs 900M
echo old > "$at/Big/was there.txt"
no "smaller than the biggest" bash pool.sh setup <<<$'2\ny\ny'
[ ! -e "$at/Pool" ] && [ ! -e /etc/duskbox-pool ] || fail "a refused setup left something behind"
bash pool.sh setup <<<$'3\ny\ny'
idle; report "ok and last"
[ "$(cat "$at/Pool/was there.txt")" = old ] || fail "what was there doesn't show up"
mountpoint -q "$at/Pool"; grep -c fuse.mergerfs /etc/fstab | grep -x 1
echo "ok   three drives show up as one"

mkdir "$at/Pool/photos"
for n in $(seq 300); do echo "photo $n" > "$at/Pool/photos/$n.jpg"; done
for n in 1 2 3 4; do head -c 60M /dev/urandom > "$at/Pool/film $n.mkv"; done
[ "$(stat -c %U "$at/Pool/film 1.mkv")" = "$USER" ] || fail "new files aren't the owner's"
if ls "$at"/Spare/*.mkv 2>/dev/null; then fail "a file went to the recovery drive"; fi
cp /etc/hostname "$at/Small/straight.txt"; head -c 30M /dev/urandom > "$at/Small/series.mkv"
bash pool.sh now; report "ok"
mkdir /tmp/original; sudo cp -a "$at/Pool/." /tmp/original/; mkdir /tmp/small; sudo cp -a "$at/Small/." /tmp/small/
bash pool.sh status | tee /dev/stderr | grep "went well" >/dev/null
echo "ok   the recovery data is up to date"

mkdir /tmp/away; mv "$at/Pool/photos" /tmp/away/
no "gone or changed" bash pool.sh now
report "not ok and last and 'gone or changed' in message"
mv /tmp/away/photos "$at/Pool/"; bash pool.sh now --sure; report "ok"
echo "ok   many lost files at once are noticed before it is too late"

# Small breaks. Its files are made again from the others
sudo umount "$at/Pool"; sudo umount "$at/Small"
no "isn't connected" bash pool.sh now
report "not ok and 'Small' in message"
[ -z "$(ls -A "$at/Small")" ] || fail "something landed on the system drive"
drive New ext4 450M
no "isn't in the pool" bash pool.sh replace Nothing New <<<New
no "Nothing was changed" bash pool.sh replace Small New <<<oops
bash pool.sh replace Small New <<<New
sudo diff -r --exclude=lost+found /tmp/small "$at/New" || fail "the lost files are different"
sudo diff -r --exclude=lost+found --exclude=.snapshots /tmp/original "$at/Pool" || fail "the pool has other files than before"
bash pool.sh now; report "ok"
echo "ok   a broken drive's files came back, byte for byte"

drive More ext4 300M
bash pool.sh add More
no "already" bash pool.sh add More
bash pool.sh now; report "ok"; bash pool.sh status | grep "More," >/dev/null
sudo systemctl start duskbox-pool.service; report "ok"
echo "ok   another drive can join"

bash pool.sh off
if grep mergerfs /etc/fstab || mountpoint -q "$at/Pool"; then fail "the pool is still there"; fi
[ "$(cat "$at/Big/was there.txt")" = old ]
[ "$(cat "$at"/{Big,New,More}/photos/*.jpg 2>/dev/null | wc -l)" -eq 300 ] || fail "files are gone after taking it apart"
if [ -e /var/lib/duskbox-pool/report.json ]; then fail "the TV still thinks there is a pool"; fi
echo "ok   taking it apart loses nothing"
