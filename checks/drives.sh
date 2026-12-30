#!/usr/bin/env bash
# Pretend drives on a real Linux: a mirror, snapshots, a drive that breaks and is replaced, people and Time Machine. Then the same from the TV, and everything nas-tool has to refuse.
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
for n in 1 2 3 4 5 6; do bash -c 'source nas.sh; list_drives' > "/tmp/list$n" & done; wait   # lists at the same moment have to agree
for n in 1 2 3 4 5 6; do [ "$(grep -c '|empty|' "/tmp/list$n")" -ge 2 ] || { echo "FAIL a drive went missing from a list"; cat "/tmp/list$n"; exit 1; }; done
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

# ---------- the same through nas-tool, the way the TV and any other program can call it ----------
tool=/usr/local/sbin/duskbox-storage
sudo apt-get install -y --no-install-recommends lvm2 cryptsetup-bin >/dev/null
number_of() { sudo udevadm settle; sudo "$tool" drives | python3 -c 'import json, sys; print(next(d["id"] for d in json.load(sys.stdin)["found"] if d["dev"] == sys.argv[1]))' "$1"; }
refuses() {   # what, then what to ask for. It has to say no in its own words, with code 2
  local code=0 said what=$1; shift
  said=$(printf '%s\n' "$word" | sudo "$tool" "$@" 2>&1 >/dev/null) || code=$?
  if [ "$code" != 2 ] || [ -z "$said" ]; then echo "FAIL $what: code $code, $said"; exit 1; fi
  echo "ok   refuses $what: ${said%%$'\n'*}"
}
keeps() {   # what, drive: it must not be prepared, alone or in a mirror, and not one byte of it may change
  local before id; before=$(sudo sha256sum "$2"); id=$(number_of "$2")
  refuses "$1" prepare Nope "$id"
  refuses "$1, in a mirror" prepare Nope "$id" "$(number_of "$blank")"
  refuses "$1, as a new half" replace Photos "$id"
  [ "$(sudo sha256sum "$2")" = "$before" ] || { echo "FAIL $1 was changed"; exit 1; }
}
blank=$(new blank)
files=$(new files); sudo mkfs.ext4 -q -L "My files" "$files"
keeps "a drive with a filesystem" "$files"
table=$(new table); printf 'label: gpt\n,\n' | sudo sfdisk -q --no-reread --no-tell-kernel "$table"
keeps "a drive with a partition table" "$table"
lvm=$(new lvm); sudo pvcreate -qy "$lvm"
keeps "a part of LVM" "$lvm"
locked=$(new locked); printf %s "$word" | sudo cryptsetup -q luksFormat --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "$locked" -
keeps "an encrypted drive" "$locked"
raw=$(new raw); late=$(number_of "$raw")   # it was still empty when it was listed
head -c 5000 /dev/urandom | sudo dd of="$raw" bs=512 seek=100 conv=notrunc status=none; sync
refuses "a drive that got data after it was listed" prepare Nope "$late"
keeps "data without any known mark" "$raw"
sudo mount -o ro,noload "$files" /mnt
keeps "a mounted drive" "$files"
refuses "adding a mounted drive" add "$(number_of "$files")" Nope
sudo umount /mnt
lsblk -o PATH,TYPE,PKNAME,MOUNTPOINTS | grep -v loop
root=$(findmnt -nvo SOURCE /); while up=$(lsblk -ndpo PKNAME "$root" | head -n1) && [ -n "$up" ]; do root=$up; done   # the disk that / is on
sudo "$tool" drives | python3 -c 'import json, sys; print(*((d["dev"], d["use"], d["why"]) for d in json.load(sys.stdin)["found"] if "loop" not in d["dev"]), sep="\n")'
system=$(number_of "$root" || true)
if [ -n "$system" ]; then refuses "this PC's own disk" prepare Nope "$system"; else echo "note this PC's own disk ($root) isn't offered at all"; fi
refuses "a drive that a mirror uses" prepare Nope "$(number_of "$three")"
for odd in "$blank" /dev/sda sda "../../dev/sda" -f "" "a b" "\$(id)" "$(number_of "$blank")x"; do refuses "the drive \"$odd\"" prepare Nope "$odd"; done
for odd in .. . "a/b" /etc -rf "" "x y" $'x\ny' "\$(id)" abcdefghijklmnopq; do refuses "the name \"$odd\"" prepare "$odd" "$(number_of "$blank")"; done
for odd in root family "$USER" Sam "a b" ../x -x sudo; do refuses "the person \"$odd\"" add-person "$odd"; done
refuses "removing a person of this PC" remove-person "$USER"
refuses "a password for a person of this PC" password "$USER"
refuses "an unknown action" format "$(number_of "$blank")"
refuses "the part that only systemd starts" work
refuses "a name that is taken" prepare Photos "$(number_of "$blank")"
mv "$HOME/Drives" "$HOME/Drives.real"; ln -s /etc "$HOME/Drives"
refuses "a Drives folder that leads elsewhere" prepare newdrive "$(number_of "$blank")"
refuses "adding through it" add "$(number_of "$files")" newdrive
rm "$HOME/Drives"; mv "$HOME/Drives.real" "$HOME/Drives"
[ ! -e /etc/newdrive ]
[ ! -e "$HOME/Drives/Nope" ]
[ -z "$(sudo wipefs --no-act "$blank")" ]
echo "ok   after all that, the empty drive is still empty"

sudo mount "$files" /mnt; sudo mkdir /mnt/etc; sudo touch /mnt/etc/passwd; sudo umount /mnt
refuses "a drive with a Linux system" add "$(number_of "$files")" Old
sudo mount "$files" /mnt; sudo rm -r /mnt/etc; sudo cp /tmp/photo.txt /mnt/; sudo cp /usr/bin/id /mnt/id; sudo chmod 4755 /mnt/id; sudo umount /mnt
sudo udevadm settle; sudo sed -i '/ID_FS_/d' "/run/udev/data/b$(lsblk -dnro MAJ:MIN "$files" | tr -d ' ')"   # Linux sometimes loses its note of what is on a drive
sudo "$tool" add "$(number_of "$files")" Old
cmp /tmp/photo.txt "$HOME/Drives/Old/photo.txt"
touch "$HOME/Drives/Old/new"
[ "$("$HOME/Drives/Old/id" -u)" = "$(id -u)" ] || { echo "FAIL a program on a drive can become root"; exit 1; }
sudo umount "$HOME/Drives/Old"; sudo mount "$HOME/Drives/Old"   # now the way it goes at every start
[ "$("$HOME/Drives/Old/id" -u)" = "$(id -u)" ] || { echo "FAIL a program on a drive can become root after a restart"; exit 1; }
echo "ok   a drive with files was added, and nothing on it can become root"

four=$(new four) five=$(new five)
cat > /tmp/tv.py <<'P'
import subprocess, sys, time
sys.path.insert(0, ".")
import storage
s = storage.Storage()
def do(action, **body):
    assert s.act(action, body) == {"ok": True}
    while s.status()["state"] == "working": time.sleep(.2)
    assert s.status()["state"] == "done", s.status()
def drive(dev):   # the TV never hears device names, so ask the tool
    import json
    out = subprocess.run(["sudo", storage.TOOL, "drives"], capture_output=True, text=True, check=True).stdout
    return next(d["id"] for d in json.loads(out)["found"] if d["dev"] == dev)
P
cat /tmp/tv.py - > /tmp/tv1.py <<'P'
do("prepare", name="Games", drive=drive(sys.argv[1]))
do("mirror", name="Pair", drive=drive(sys.argv[2]), second=drive(sys.argv[3]))
do("add-person", name="anna", password=sys.stdin.readline().strip())
now = s.look()
games, pair = (next(d for d in now["mine"] if d["name"] == n) for n in ("Games", "Pair"))
assert games["open"] and not games["mirror"] and pair["mirror"] and not pair["missing"] and pair["free"] > 0, now
assert now["on"] and now["people"] == ["anna"], now
assert not {drive(d) for d in sys.argv[1:]} & {d["id"] for d in now["found"]}, now
P
printf '%s\n' "$word" | python3 -B /tmp/tv1.py "$blank" "$four" "$five"
as anna anna "put /tmp/photo.txt mine.txt"
cp /tmp/photo.txt "$HOME/Drives/Pair/"
echo "ok   the TV can prepare a drive, make a mirror and add a person"
sudo umount "$HOME/Drives/Pair"; sudo losetup -d "$five"; sudo rm /pretend/five; sudo btrfs device scan --forget || true
six=$(new six)
cat /tmp/tv.py - > /tmp/tv2.py <<'P'
pair = next(d for d in s.look()["mine"] if d["name"] == "Pair")
assert pair["mirror"] and pair["missing"] and not pair["open"], pair
do("replace", name="Pair", drive=drive(sys.argv[1]))
while s.copy()["state"] == "working": time.sleep(.5)
assert s.copy()["state"] == "done", s.copy()
pair = next(d for d in s.look()["mine"] if d["name"] == "Pair")
assert pair["open"] and not pair["missing"], pair
do("password", name="anna", password="another-" + sys.stdin.readline().strip())
P
printf '%s\n' "$word" | python3 -B /tmp/tv2.py "$six"
cmp /tmp/photo.txt "$HOME/Drives/Pair/photo.txt"
if sudo btrfs filesystem df "$HOME/Drives/Pair" | grep -E 'single|DUP' | grep -v GlobalReserve; then echo "FAIL some of it has only one copy"; exit 1; fi
if grep duskbox-storage /proc/mounts; then echo "FAIL the private copy is still open"; exit 1; fi
if as anna Shared ls >/dev/null 2>&1; then echo "FAIL the old password still works"; exit 1; fi
sudo "$tool" remove-person anna
[ -f "$HOME/People/anna/mine.txt" ]
if id anna 2>/dev/null; then echo "FAIL anna still has a login"; exit 1; fi
echo "ok   the TV can repair a mirror, change a password and remove a person"
