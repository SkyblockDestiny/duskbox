#!/usr/bin/env bash
# Pretend drives on a real Linux: a mirror, snapshots, a drive that breaks and is replaced, people and Time Machine.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
trap 'echo "FAIL near line $LINENO"' ERR
sudo apt-get install -y --no-install-recommends smbclient btrfs-progs >/dev/null
real=$(command -v lsblk)
printf '#!/bin/sh\n%s "$@" | sed "s/\\"type\\": *\\"loop\\"/\\"type\\":\\"disk\\"/"\n' "$real" | sudo tee /usr/local/bin/lsblk >/dev/null   # pretend drives count as drives here
sudo chmod +x /usr/local/bin/lsblk
sudo mkdir -p /pretend
new() { sudo truncate -s 1G "/pretend/$1"; sudo losetup --find --show "/pretend/$1"; }
word="test-$RANDOM-$RANDOM"
printf '%s\n' "$word" | bash nas.sh setup --password-stdin
systemctl is-active smbd duskbox-care-hourly.timer duskbox-care-scrub.timer
as() { smbclient -m SMB3 -U "$1%$word" "//127.0.0.1/$2" -c "$3"; }

one=$(new one) two=$(new two)
number() { bash -c 'source nas.sh; list_drives' | grep '|empty|' | grep -v "^${2:-none}|" | grep -n "^$1|" | cut -d: -f1; }
if printf '%s\n%s\nPhotos\nno\n' "$(number "$one")" "$(number "$two" "$one")" | bash nas.sh mirror; then echo "FAIL it went ahead without a yes"; exit 1; fi
[ -z "$(sudo wipefs --no-act "$one")" ]
echo "ok   nothing happens without a clear yes"
printf '%s\n%s\nPhotos\n%s %s\n' "$(number "$one")" "$(number "$two" "$one")" "$one" "$two" | bash nas.sh mirror
sudo btrfs filesystem df "$HOME/Drives/Photos" | grep "Data, RAID1"
echo "ok   two drives became a mirror"

echo "a dear memory" > /tmp/photo.txt
as family Drives "cd Photos; put /tmp/photo.txt photo.txt"
sudo systemctl start duskbox-care-hourly
ls "$HOME/Drives/Photos/.snapshots"
as family Drives "cd Photos; del photo.txt"
[ ! -e "$HOME/Drives/Photos/photo.txt" ]
snap=$(basename "$HOME"/Drives/Photos/.snapshots/@GMT-*)
as family Drives "get Photos/$snap/photo.txt /tmp/back.txt" || as family Drives "get $snap/Photos/photo.txt /tmp/back.txt"
cmp /tmp/photo.txt /tmp/back.txt
echo "ok   a deleted file comes back from a snapshot, over the network"
as family Drives "cd Photos; rename .snapshots gone" || true   # has to be refused
if [ ! -d "$HOME/Drives/Photos/.snapshots" ]; then echo "FAIL snapshots can be moved away over the network"; exit 1; fi
if sudo touch "$HOME/Drives/Photos/.snapshots/$snap/x" 2>/dev/null; then echo "FAIL a snapshot can be changed"; exit 1; fi
echo "ok   snapshots can't be changed"
python3 -B - <<'P'
import time, recover
r = recover.Recover()
place = next(p for p in r.places() if p["id"] == "drive:Photos")
at = place["times"][0]
assert [(i["name"], i["gone"]) for i in r.look("drive:Photos", at, "")["items"]] == [("photo.txt", True)]
assert r.put("drive:Photos", at, "photo.txt") == {"ok": True}
while r.status()["state"] == "working": time.sleep(.1)
print(r.status()); assert r.status()["state"] == "done"
P
cmp /tmp/photo.txt "$HOME/Drives/Photos/photo.txt"
rm "$HOME/Drives/Photos/photo.txt"
echo "ok   the TV can put a deleted file back"
sudo cp /tmp/photo.txt "$HOME/Drives/Photos/photo.txt"

sudo umount "$HOME/Drives/Photos"
sudo losetup -d "$two"; sudo rm /pretend/two
sudo btrfs device scan --forget || true
sudo systemctl start duskbox-care-hourly
python3 -c 'import json; d, = json.load(open("/run/duskbox/drives.json")); assert d["closed"], d'
if touch "$HOME/Drives/Photos/stray" 2>/dev/null; then echo "FAIL files land on the system drive while the mirror is away"; exit 1; fi
echo "ok   a mirror that can't be opened is reported, and nothing is written in its place"
three=$(new three)
printf 'Photos\n%s\n%s\n' "$(number "$three")" "$three" | bash nas.sh replace-drive
sudo btrfs filesystem show "$HOME/Drives/Photos"
sudo btrfs filesystem show "$HOME/Drives/Photos" | grep -q "$three"
if sudo btrfs filesystem df "$HOME/Drives/Photos" | grep -E 'single|DUP' | grep -v GlobalReserve; then echo "FAIL some of it has only one copy"; exit 1; fi
cmp /tmp/photo.txt "$HOME/Drives/Photos/photo.txt"
sudo umount "$HOME/Drives/Photos"; sudo losetup -d "$one"; sudo btrfs device scan --forget || true
sudo mount -o degraded,ro "$three" /mnt
cmp /tmp/photo.txt /mnt/photo.txt
sudo umount /mnt
echo "ok   a broken drive was replaced, and the new one alone has everything"
sudo losetup --find --show /pretend/one >/dev/null; sudo btrfs device scan; sudo mount "$HOME/Drives/Photos"
sudo systemctl start duskbox-care-scrub duskbox-care-hourly
cat /run/duskbox/drives.json; echo
python3 -c 'import json; d, = json.load(open("/run/duskbox/drives.json")); assert d["name"] == "Photos" and d["mirror"] and d["drives"] == 2 and not d["missing"] and d["snapshots"] >= 1, d'
echo "ok   the report for the TV is right"

printf '%s\n' "$word" | bash nas.sh add-person sam --password-stdin
as sam sam "put /tmp/photo.txt mine.txt"
as sam Shared "put /tmp/photo.txt ours.txt; ls"
if as family sam ls >/dev/null 2>&1; then echo "FAIL someone else opened a private folder"; exit 1; fi
echo "ok   people have private folders"
as sam Shared "del ours.txt"
[ -f "$HOME/Shared/Deleted files/ours.txt" ]
touch -d "40 days ago" "$HOME/Shared/Deleted files/ours.txt"
sudo systemctl start duskbox-care-hourly
[ ! -e "$HOME/Shared/Deleted files/ours.txt" ]
echo "ok   deleted files wait, and are cleared out later"
bash nas.sh remove-person sam
if as sam Shared ls >/dev/null 2>&1; then echo "FAIL sam can still sign in"; exit 1; fi
[ -f "$HOME/People/sam/mine.txt" ]
echo "ok   a removed person is out, and their files stay"

printf '1\n' | bash nas.sh time-machine
testparm -s --section-name=TimeMachine --parameter-name="fruit:time machine" 2>/dev/null | grep -i yes
grep -q _adisk /etc/avahi/services/duskbox-files.service
as family TimeMachine "put /tmp/photo.txt test.txt"
echo "ok   Time Machine has a place"
