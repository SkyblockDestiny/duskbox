#!/usr/bin/env bash
# Real backups on a real Linux: to a pretend drive and over SFTP, files deleted and brought back, and everything that has to fail.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
trap 'echo "FAIL near line $LINENO"; sudo journalctl -u duskbox-backup --no-pager -n 60 || true' ERR
fail() { echo "FAIL $*"; sudo journalctl -u duskbox-backup --no-pager -n 60; exit 1; }
sudo apt-get install -y --no-install-recommends btrfs-progs openssh-server restic >/dev/null
# The version that Debian 13 has, where it runs here
mkdir -p /tmp/debian
if docker run --rm -v /tmp/debian:/out debian:13 sh -c 'apt-get update && apt-get install -y --no-install-recommends restic && cp /usr/bin/restic /out/' >/dev/null 2>&1 && /tmp/debian/restic version; then
  sudo install -m755 /tmp/debian/restic /usr/bin/restic
else echo "note Debian's restic doesn't run here, so this uses Ubuntu's"; fi
restic version

sudo mkdir -p /pretend
drive() {   # name, filesystem
  local dev; sudo truncate -s 1G "/pretend/$1"; dev=$(sudo losetup --find --show "/pretend/$1")
  sudo "mkfs.$2" -q "$dev"; sudo udevadm settle
  mkdir -p "$HOME/Drives"; sudo install -d -m755 "$HOME/Drives/$1"
  sudo mount "$dev" "$HOME/Drives/$1"; sudo chown "$USER:" "$HOME/Drives/$1"
}
drive Backup btrfs
drive Films ext4
report() { python3 -c 'import json, sys; b = json.load(open("/run/duskbox/backup.json")); print(b); assert eval(sys.argv[1], {}, b), sys.argv[1]' "$1"; }
now() { bash backup.sh now; }
fails() { if now; then fail "$1"; fi; report "not ok and message"; }
listing() { (cd "$1" && find . -printf '%p|%y|%m|%u|%g|%s|%T@|%l\0' | sort -z); }
same() { diff -r --no-dereference "$1" "$2"; cmp <(listing "$1") <(listing "$2"); }

# Files with every kind of awkward name
mkdir -p "$HOME"/{Shared,Media/Movies,People/sam,.config/duskbox,server/jellyfin/config} "$HOME/Shared/a folder/deeper"
odd='st*r [x]? \ $HOME "quoted".txt'
(
  cd "$HOME/Shared"
  echo plain > plain.txt; : > empty; echo dash > "-rf"; echo space > " two  spaces "; echo unicode > "Zoë 🎬.txt"
  echo newline > $'line\nbreak'; echo wild > "$odd"; echo wrong > 'star x.txt'
  head -c 5000000 /dev/urandom > "a folder/deeper/random.bin"; truncate -s 20M sparse; ln -s /etc/passwd link; ln plain.txt hard
  chmod 700 "a folder"; touch -d "2001-02-03 04:05:06" plain.txt
)
mkdir -p "$HOME/Media/Phone photos/library"; echo cat > "$HOME/Media/Phone photos/library/cat.jpg"
echo movie > "$HOME/Media/Movies/film.mkv"; echo secret > "$HOME/People/sam/diary"; echo '{}' > "$HOME/.config/duskbox/settings.json"
echo holiday > "$HOME/Drives/Films/holiday.mp4"; mkdir -p "$HOME/Drives/Films/.snapshots"; echo old > "$HOME/Drives/Films/.snapshots/old"
# Games: their saves belong in it, the games themselves don't
steam="$HOME/.steam/debian-installation"; pfx=pfx/drive_c/users/steamuser; retro="$HOME/.var/app/org.libretro.RetroArch/config/retroarch"; epic="$HOME/.local/share/com.epicgames.eglv2/compat/compatdata"
put() { mkdir -p "$(dirname "$1")"; echo "$2" > "$1"; }
put "$steam/userdata/7/220/remote/one.sav" one; put "$steam/steamapps/compatdata/220/$pfx/Saved Games/two.sav" two; put "$steam/steamapps/compatdata/220/$pfx/AppData/Local/Game/three.sav" three
put "$epic/0a1b/$pfx/Documents/four.sav" four; put "$retro/saves/five.srm" five; put "$retro/states/six.state" six
put "$steam/steamapps/common/Big/big.pak" big; put "$steam/steamapps/compatdata/220/pfx/drive_c/Program Files/big.exe" big; put "$steam/steamapps/compatdata/220/$pfx/AppData/Local/Temp/big.tmp" big; put "$HOME/roms/big.bin" big
win="$HOME/.local/share/duskbox-windows/drive_c"; put "$win/users/steamuser/Documents/My Games/seven.sav" seven; put "$win/Program Files/big.exe" big; put "$HOME/Shared/Windows games/Big/big.exe" big
ln -s / "$steam/steamapps/compatdata/220/$pfx/Documents"; ln -s /etc "$steam/steamapps/compatdata/220/$pfx/Saved Games/link"   # Windows games get such links
saves() {   # folder where everything came back
  local n=0 f
  for f in "$steam/userdata/7/220/remote/one.sav" "$steam/steamapps/compatdata/220/$pfx/Saved Games/two.sav" "$steam/steamapps/compatdata/220/$pfx/AppData/Local/Game/three.sav" "$epic/0a1b/$pfx/Documents/four.sav" "$retro/saves/five.srm" "$retro/states/six.state" "$win/users/steamuser/Documents/My Games/seven.sav"; do
    cmp "$f" "$1$f" || fail "a game save is missing: $f"; n=$((n + 1))
  done
  [ "$n" -eq 7 ]; [ -L "$1$steam/steamapps/compatdata/220/$pfx/Saved Games/link" ] || fail "a link was followed"
  [ ! -e "$1$steam/steamapps/compatdata/220/$pfx/Documents" ] || fail "a link in place of a folder was followed"
  if sudo find "$1" -name 'big.*' | grep .; then fail "a whole game was backed up"; fi
}
# A server app that writes to its database all the time
sudo mkdir -p /srv/duskbox/clock/private
docker run -d --name clock --label com.docker.compose.project.working_dir=/srv/duskbox/clock -v /srv/duskbox/clock/private:/data python:3-alpine python -c '
import sqlite3
d = sqlite3.connect("/data/clock.db"); d.execute("pragma journal_mode=wal")
d.execute("create table a(n, x)"); d.execute("create table b(n, x)"); d.commit()
n = 0
while True:
    n += 1
    for t in "ab": d.execute(f"insert into {t} values(?, hex(randomblob(500)))", (n % 5000,))
    d.execute("delete from a where rowid < (select max(rowid) from a) - 5000"); d.execute("delete from b where rowid < (select max(rowid) from b) - 5000")
    d.commit()' >/dev/null
for _ in $(seq 30); do if sudo test -s /srv/duskbox/clock/private/clock.db-wal; then break; fi; sleep 1; done
sleep 2

key=$(bash -c 'source backup.sh; new_key'); [[ "$key" =~ ^([a-z2-9]{5}-){4}[a-z2-9]{5}$ ]] || fail "strange key"
sudo install -d -m700 /etc/duskbox-backup; echo "$key" | sudo tee /etc/duskbox-backup/key >/dev/null   # so that this check knows it
printf '1\ny\ny\n\nnot the key\n%s\n' "${key^^}" | bash backup.sh setup
systemctl is-active duskbox-backup.timer duskbox-backup-check.timer
[ "$(sudo stat -c '%U %a' /etc/duskbox-backup)" = "root 700" ]
[ "$(stat -c '%U %a' /usr/local/sbin/duskbox-backup)" = "root 755" ]
now
report "ok and last >= since and to == 'Backup' and not damaged"
[ "$(docker inspect -f '{{.State.Paused}} {{.State.Running}}' clock)" = "false true" ] || fail "an app stayed paused"
if ls "$HOME/Drives/Backup/duskbox-backup" 2>/dev/null; then fail "others can look into the backup"; fi
echo "ok   set up and backed up"

mkdir /tmp/original; cp -a "$HOME/Shared" "$HOME/People" "$HOME/Media" /tmp/original/
rm -r "/tmp/original/Shared/Windows games"   # whole games stay out of it
rm -r "$HOME/Shared" "$HOME/People" "$HOME/Media" "$HOME/Drives/Films/holiday.mp4"
printf '\n\n\n' | bash backup.sh restore
back=("$HOME"/Restored*); [ "${#back[@]}" -eq 1 ]
for d in Shared People Media; do same "/tmp/original/$d" "${back[0]}$HOME/$d"; [ ! -e "$HOME/$d" ] || fail "it restored over the old place"; done
[ "$(cat "${back[0]}$HOME/Drives/Films/holiday.mp4")" = holiday ]
[ ! -e "${back[0]}$HOME/Drives/Films/.snapshots" ] || fail "snapshots were backed up"
[ -f "${back[0]}$HOME/.config/duskbox/settings.json" ]
saves "${back[0]}"
echo "ok   everything came back, byte for byte"
sudo cp -r "${back[0]}/srv/duskbox/clock/private" /tmp/clock; sudo chown -R "$USER:" /tmp/clock
python3 - <<'P'
import sqlite3
d = sqlite3.connect("/tmp/clock/clock.db")
assert d.execute("pragma integrity_check").fetchone() == ("ok",)
a, b = (d.execute(f"select count(*), max(rowid) from {t}").fetchone() for t in "ab")
print(a, b)
assert a == b and a[0] > 0
P
docker rm -f clock >/dev/null
echo "ok   a database that was in use came back whole"
sudo rm -r "${back[0]}"
printf '1\nShared/%s\n2\n' "$odd" | bash backup.sh restore   # to a drive this time
back=("$HOME"/Drives/Backup/Restored*)
got=("${back[0]}$HOME/Shared"/*); [ "${#got[@]}" -eq 1 ] || fail "more than one file came back"
cmp "/tmp/original/Shared/$odd" "${got[0]}"
sudo rm -r "${back[0]}"
if printf '1\nShared/never was\n1\n' | bash backup.sh restore; then fail "it found a file that never was"; fi
if compgen -G "$HOME/Restored*"; then fail "an empty folder was left"; fi
cp -a /tmp/original/. "$HOME/"; echo holiday > "$HOME/Drives/Films/holiday.mp4"
echo "ok   one file came back by itself"

mv "$HOME/Shared" "$HOME/Shared.real"; ln -s /etc "$HOME/Shared"
fails "it followed a link out of the shared folder"
rm "$HOME/Shared"; mv "$HOME/Shared.real" "$HOME/Shared"
# Game saves that can't be trusted are left out, and the rest is still backed up. So are those of a setup from before there was a choice
mv "$steam/userdata" "$steam/userdata.real"; ln -s /etc "$steam/userdata"; sudo sed -i '/^games=/d' /etc/duskbox-backup/config
now; report "ok"
sudo rm "$steam/userdata"; mv "$steam/userdata.real" "$steam/userdata"
printf '1\n%s\n1\n' "${steam#"$HOME/"}/steamapps" | bash backup.sh restore
back=("$HOME"/Restored*); [ -f "${back[0]}$steam/steamapps/compatdata/220/$pfx/Saved Games/two.sav" ] || fail "an older setup has no game saves"; sudo rm -r "${back[0]}"
if printf '1\n%s\n1\n' "${steam#"$HOME/"}/userdata" | bash backup.sh restore; then fail "it followed a link in place of the game saves"; fi
echo "ok   game saves are in it, games are not, and links are not followed"
sudo umount "$HOME/Drives/Films"
fails "a missing drive went unnoticed"
report "'Films' in message"
films=$(sudo losetup -j /pretend/Films | cut -d: -f1); sudo mount "$films" "$HOME/Drives/Films"
now; report "ok"
echo "ok   a link and a missing drive are noticed"

sudo umount "$HOME/Drives/Backup"
fails "it backed up without its drive"
[ -z "$(ls -A "$HOME/Drives/Backup")" ] || fail "it wrote to the system drive"
[ -z "$(sudo find / -xdev -path '*/duskbox-backup/config' ! -path '/etc/*')" ] || fail "it made a backup on the system drive"
spare=$(sudo losetup -j /pretend/Backup | cut -d: -f1); sudo mount "$spare" "$HOME/Drives/Backup"
echo "ok   without its drive it fails, and writes nothing"

sudo cp -a /etc/duskbox-backup/key /etc/duskbox-backup/key.right; echo wrong | sudo tee /etc/duskbox-backup/key >/dev/null
fails "it worked with a wrong key"
sudo mv /etc/duskbox-backup/key.right /etc/duskbox-backup/key; now
echo "ok   a wrong key fails"

r() { sudo env HOME=/root restic -r "$HOME/Drives/Backup/duskbox-backup" --password-file /etc/duskbox-backup/key --no-cache "$@"; }
for n in $(seq 10) $(seq 20 20 420); do r backup -q --host duskbox --tag duskbox --time "$(date -d "$n days ago" '+%Y-%m-%d 12:00:00')" /etc/hostname; done
r snapshots --json > /tmp/before.json
now
r snapshots --json > /tmp/after.json
python3 - <<'P'
import json
from datetime import date
def days(f): return [date.fromisoformat(s["time"][:10]) for s in json.load(open(f))]
left = sorted({*days("/tmp/before.json"), max(days("/tmp/after.json"))}, reverse=True)
want, counts, last = set(), [7, 5, 12], [None] * 3   # restic's rule: the newest of each day, week and month, and the oldest if there is room
for i, d in enumerate(left):
    for k, v in enumerate((d, d.isocalendar()[:2], (d.year, d.month))):
        if counts[k] and (v != last[k] or i == len(left) - 1):
            want.add(d); last[k] = v; counts[k] -= 1
got = days("/tmp/after.json")
print(len(got), "kept of", len(left), "days")
assert sorted(got) == sorted(want), (sorted(got), sorted(want))
P
echo "ok   old backups are cleared out, and the right ones stay"

# A new PC: only the drive and the written-down key are left
sudo rm -r /etc/duskbox-backup /var/lib/duskbox-backup /var/cache/duskbox-backup
if printf '1\nn\nn\nn\none\ntwo\nthree\n' | bash backup.sh setup; then fail "it opened with a wrong key"; fi
if sudo test -e /etc/duskbox-backup/config; then fail "a failed setup left settings behind"; fi
printf '1\nn\ny\nn\noops\n%s\n' "$key" | bash backup.sh setup
now
printf '1\nShared/plain.txt\n1\n' | bash backup.sh restore
back=("$HOME"/Restored*)
cmp /tmp/original/Shared/plain.txt "${back[0]}$HOME/Shared/plain.txt"; sudo rm -r "${back[0]}"
echo "ok   a new PC can open the old backup with the key"
printf '1\nMedia\n1\n' | bash backup.sh restore   # this time without the Media folder
back=("$HOME"/Restored*)
[ "$(cat "${back[0]}$HOME/Media/Phone photos/library/cat.jpg")" = cat ] || fail "phone photos were left out"
[ ! -e "${back[0]}$HOME/Media/Movies" ] || fail "movies were backed up without asking"
sudo rm -r "${back[0]}"
if printf '1\n%s\n1\n' "${steam#"$HOME/"}" | bash backup.sh restore; then fail "game saves were backed up after a no"; fi
echo "ok   phone photos are always in it"

sudo systemctl start duskbox-backup-check; report "not damaged"
pack=$(sudo find "$HOME/Drives/Backup/duskbox-backup/data" -type f -size +100k -print -quit)
sudo truncate -s 1000 "$pack"
if sudo systemctl start duskbox-backup-check; then fail "damage went unnoticed"; fi
report "damaged"
sudo rm /run/duskbox/backup.json; sudo systemd-tmpfiles --create /etc/tmpfiles.d/duskbox-backup.conf; report "damaged"
echo "ok   the monthly check finds damage, and the TV still knows after a restart"

# Another computer: this one, over SFTP. Its key is let in beforehand, because ssh-copy-id would ask for a password
sudo systemctl start ssh
sudo ssh-keygen -q -t ed25519 -N '' -f /etc/duskbox-backup/ssh_key
mkdir -p ~/.ssh; chmod 700 ~/.ssh; sudo cat /etc/duskbox-backup/ssh_key.pub | tee -a ~/.ssh/authorized_keys >/dev/null; chmod 600 ~/.ssh/authorized_keys
printf '3\nlocalhost\n%s\n\noffsite/backup\ny\nn\nn\nn\n\n%s\n' "$USER" "$key" | bash backup.sh setup
now; report "ok and to == 'localhost' and not damaged"
[ -f "$HOME/offsite/backup/config" ]
printf '\nShared\n1\n' | bash backup.sh restore
back=("$HOME"/Restored*)
same /tmp/original/Shared "${back[0]}$HOME/Shared"
sudo systemctl stop ssh.socket 2>/dev/null || true
sudo systemctl stop ssh
fails "the other computer was away and nobody noticed"
echo "ok   backing up to another computer works"
bash backup.sh off
[ ! -e /run/duskbox/backup.json ]
if systemctl is-active -q duskbox-backup.timer; then fail "it is still on"; fi
echo "ok   it can be turned off"

# ---------- the same from the TV: nas-tool asks for it, and nobody types anything ----------
tool=/usr/local/sbin/duskbox-storage
sudo install -m755 nas-tool "$tool"; sudo install -m755 backup.sh /usr/local/sbin/duskbox-backup
no() {   # words of the refusal, key, arguments
  local want=$1 word=$2 out; shift 2
  if out=$(sudo "$tool" "$@" <<<"$word" 2>&1 >/dev/null); then fail "the TV may do this: $*"; fi
  [[ "$(tail -n1 <<<"$out")" == *"$want"* ]] || fail "instead of '$want' it says: $out"
}
idle() { while [ "$(systemctl show -P ActiveState duskbox-backup.service)" = activating ]; do sleep 1; done; }
sudo "$tool" backup-choices | tee /dev/stderr | python3 -c 'import json, sys; d = {c["name"]: c["kind"] for c in json.load(sys.stdin)}; assert d == {"Backup": "old", "Films": "new"}, d'
new=$(bash -c 'source backup.sh; new_key')
no "25 letters" "short key" backup-setup Films no yes -
no "doesn't fit" "$new" backup-setup Backup no yes -
no "isn't connected" "$new" backup-setup Nothere no yes -
no "1 to 16" "$new" backup-setup ../etc no yes -
sudo grep -q '^to="localhost"' /etc/duskbox-backup/config || fail "a refused setup changed the one from before"
echo "$new" | sudo "$tool" backup-setup Films no yes -
idle; report "ok and last >= since and to == 'Films'"
no "already on" "$new" backup-setup Backup no yes -
echo "ok   the TV can set up backups, but not change them"

latest() { sudo "$tool" backup-days | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["id"])'; }
restored() { python3 -c 'import json; r = json.load(open("/run/duskbox/restore.json")); print(r["state"] + ":" + r["message"])'; }
bring() {   # part. Leaves the new folder in $folder
  local end
  sudo "$tool" backup-restore "$(latest)" "$1"
  for _ in $(seq 120); do
    end=$(restored 2>/dev/null || true)
    case "$end" in done:*) folder="$HOME/${end#done:}"; [ -d "$folder" ] || fail "no folder $folder"; return 0 ;; failed:*) echo "$end"; return 1 ;; esac
    sleep 1
  done
  sudo journalctl -u duskbox-restore --no-pager -n 40; fail "bringing back $1 never ends"
}
sudo "$tool" backup-days
bring Shared; same /tmp/original/Shared "$folder/Shared"; [ "$(ls -A "$folder")" = Shared ] || fail "more than Shared came back"
[ "$(stat -c '%U %a' "$folder")" = "$USER 700" ]; rm -r "$folder"   # without root, as someone at the TV would
bring Photos; [ "$(cat "$folder/Media/Phone photos/library/cat.jpg")" = cat ]; rm -r "$folder"
bring all; same /tmp/original/People "$folder/People"; [ ! -e "$folder/srv" ] && [ ! -e "$folder/server" ] && [ ! -e "$folder/.config" ] || fail "settings came back too"; rm -r "$folder"
if bring Drives/Backup; then fail "it brought back a drive that isn't in there"; fi
[[ "$(restored)" == *"isn't in this backup"* ]] || fail "it says: $(restored)"
echo "ok   the TV can bring files back"

# A drive from elsewhere can hold a backup that someone made up
echo owned > "$HOME/Shared/evil"; sudo chown root: "$HOME/Shared/evil"; sudo chmod 6755 "$HOME/Shared/evil"; sudo mknod "$HOME/Shared/disk" b 7 0; sudo chmod 666 "$HOME/Shared/disk"
cp /bin/true "$HOME/Shared/able"; sudo setcap cap_setuid+ep "$HOME/Shared/able"
sudo env HOME=/root restic -r "$HOME/Drives/Films/duskbox-backup" --password-file /etc/duskbox-backup/key --no-cache backup -q --host duskbox --tag duskbox "$HOME/Shared"
sudo rm "$HOME/Shared"/{evil,disk,able}
bring Shared
[ -f "$folder/Shared/evil" ] && [ -f "$folder/Shared/able" ] || fail "the files didn't come back"
[ -z "$(sudo find "$folder" -perm /6000)$(sudo find "$folder" -type b)$(sudo getcap -r "$folder")" ] || fail "a restored file can give root rights"
sudo rm -r "$folder"
echo "ok   nothing that comes back gives anyone rights"

bash backup.sh off
sudo rm -r /etc/duskbox-backup /var/lib/duskbox-backup /var/cache/duskbox-backup
no "doesn't fit" "$(bash -c 'source backup.sh; new_key')" backup-setup Films no no Backup
tr -d - <<<"${new^^}" | sudo "$tool" backup-setup Films no no Backup
idle; report "ok"; bring Shared; rm -r "$folder"
echo "ok   on a new PC, the TV opens the old backup with the key"

# A second backup beside the first, on another computer
sudo systemctl start ssh
sudo install -d -m700 /etc/duskbox-backup-offsite; second=$(bash -c 'source backup.sh; new_key'); echo "$second" | sudo tee /etc/duskbox-backup-offsite/key >/dev/null
sudo ssh-keygen -q -t ed25519 -N '' -f /etc/duskbox-backup-offsite/ssh_key; sudo cat /etc/duskbox-backup-offsite/ssh_key.pub | tee -a ~/.ssh/authorized_keys >/dev/null
if printf '2\nn\n' | bash backup.sh offsite setup; then fail "both backups may go to one drive"; fi
printf '3\nlocalhost\n%s\n\nsecond\ny\nn\nn\nn\n\n%s\n' "$USER" "$second" | bash backup.sh offsite setup
bash backup.sh offsite now
python3 -B -c 'import system; a, b = system.backup(), system.offsite(); print(a, b); assert a["to"] == "Films" and b["to"] == "localhost" and a["ok"] and b["ok"] and b["last"]'
systemctl is-active duskbox-backup.timer duskbox-backup-offsite.timer
now; report "ok and to == 'Films'"
printf '\nShared\n1\n' | bash backup.sh offsite restore
back=("$HOME"/Restored*); same /tmp/original/Shared "${back[0]}$HOME/Shared"; sudo rm -r "${back[0]}"
bash backup.sh offsite off; systemctl is-active duskbox-backup.timer; report "ok"
[ ! -e /run/duskbox/backup-offsite.json ] || fail "the second one is still on"
echo "ok   two backups work side by side"
