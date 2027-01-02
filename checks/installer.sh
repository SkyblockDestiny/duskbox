#!/usr/bin/env bash
# Answers install.sh's questions like a person would, with pretend installation steps, and checks what the person sees.
# Changes nothing on this PC. Also runs with the old bash of a Mac.   bash checks/installer.sh [show]   prints the screens too
set -Eeuo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" USER=sam DUSKBOX_CHECK="$work" DUSKBOX_SYS="$work/sys"
unset DEBIAN_FRONTEND
first='first secret "1" $x' second='  second sécret'   # quotes and spaces must survive too

cat > "$work/pretend.sh" <<'S'
source ./install.sh
check_system() { :; }
online() { [ ! -e "$DUSKBOX_CHECK/offline" ]; }
sleep() { [ "$1" = 50 ] && command sleep 50 || :; }
free_gb() { cat "$DUSKBOX_CHECK/free" 2>/dev/null || echo 100; }
jellyfin_ready() { [ -e "$DUSKBOX_CHECK/jellyfin" ]; }
nvidia_card() { [ -e "$DUSKBOX_CHECK/secure" ]; }
secure_boot() { nvidia_card; }
sudo() { echo "sudo $*" >> "$DUSKBOX_CHECK/sudo"; }
address() { echo 192.168.1.50; }
python3() { cat > "$DUSKBOX_CHECK/films"; }   # what jellyfin-setup.py would be given
share_files() { printf '%s\n' "$files" > "$DUSKBOX_CHECK/files"; }
add_machines() { echo "machines"; }
add_app() { echo "$1" >> "$DUSKBOX_CHECK/apps"; [ "$1" != adguard ]; }
pretend() { echo "noise from $1"; echo "more noise from $1" >&2; echo "$1" >> "$DUSKBOX_CHECK/ran"; }
for name in base nvidia chrome media claude server remote ui; do eval "install_$name() { pretend $name; }"; done
configure_system() { pretend configure; }
install_games() { pretend "games, steam $steam"; if [ -e "$DUSKBOX_CHECK/broken" ]; then echo "No such file"; false; echo "went on after an error"; fi; warn "Epic is missing."; }
main "$@"
S

checks=0
fail() { echo "FAIL $*"; echo "----- the screen:"; cat "$work/screen"; echo "----- the log:"; cat "$HOME/duskbox-install.log" 2>/dev/null || true; exit 1; }
ok() { checks=$((checks + 1)); echo "ok   $*"; }
sees() { grep -qF -- "$1" "$work/screen" || fail "the screen doesn't say: $1"; }
hidden() { if grep -qF -- "$1" "$work/screen"; then fail "the screen says: $1"; fi; }
fresh() { rm -rf "$HOME" "$work"/{sys,offline,secure,free,jellyfin,sudo,films,files,ran,broken,apps}; mkdir -p "$HOME"; }
card() {   # number, maker, class: a pretend card in this PC
  local at="$work/sys/bus/pci/devices/$1"; mkdir -p "$at"
  echo "0x$1" > "$at/device"; echo "${2:-0x10de}" > "$at/vendor"; echo "${3:-0x030000}" > "$at/class"
}
run() {   # expected exit code, options, then one answer per line on stdin
  local want=$1 got=0; shift
  bash "$work/pretend.sh" "$@" > "$work/screen" 2>&1 || got=$?
  if [ -n "${show:-}" ]; then echo "--------------------"; cat "$work/screen"; fi
  [ "$got" = "$want" ] || fail "it ended with $got instead of $want"
  # Without a keyboard, what follows a question lands on the same line, so those don't count. Nor do this folder's own path or --yes
  if [ $# = 0 ] && awk 'length($0) > 80 && !/Enter = |install.sh|nas.sh|backup.sh/ { print "too wide: " $0; bad = 1 } END { exit !bad }' "$work/screen"; then
    fail "some lines don't fit on a plain screen"; fi
}
show=${1:-}

fresh   # only Enter, except for the passwords: folders yes, a separate Jellyfin password, Steam yes, machines no
printf '%s\n' "" "$first" "$first" "" "" "$second" "$second" "" "" "" "" "" | run 0
for n in 1 2 3 4 5; do sees "Question $n of 5: "; done
sees "Shared folders:     yes"; sees "name sam, with its own password"; sees "Steam:              yes"; sees "Virtual machines:   no"
sees "signs in as \"sam\" by itself"
ok "pressing only Enter gives the suggested choices"
[ "$(cat "$work/files")" = "$first" ] && [ "$(cat "$work/films")" = "$second" ] || fail "a password changed on the way"
ok "each password arrives where it belongs"
sees "Step 1 of 11: Desktop"; sees "Step 11 of 11: Starting by itself"; hidden "noise from"
grep -q "more noise from base" "$HOME/duskbox-install.log" || fail "the log misses output"
[ -n "$(find "$HOME/duskbox-install.log" -perm 600)" ] || fail "others can read the log"
ok "the noise goes to a private log"
for f in "$HOME/duskbox-install.log" "$work/screen" "$work/sudo"; do
  if grep -qF -e "$first" -e "second sécret" "$f"; then fail "a password shows up in $f"; fi
done
ok "no password on the screen or in the log"
sees "It worked"; sees "192.168.1.50"; sees "Epic is missing."; grep -q "systemctl reboot" "$work/sudo" || fail "it didn't restart"
[ ! -e "$HOME/.config/duskbox-unfinished" ] || fail "it still counts as unfinished"
ok "the end says what to do next, and restarts"

fresh   # unclear answers, a short password, two that differ, the same password for both, and the other choices
kuma=$(source ./apps.sh; for n in "${!names[@]}"; do if [ "${names[n]}" = uptimekuma ]; then echo $((n + 1)); fi; done)   # its place in the list
printf '%s\n' "what?" " YES " short "$first" "other secret" "$first" "$first" "" y maybe N y "3 99" "$kuma, 1 $kuma" y n | run 0
[ "$(grep -c "That wasn't clear" "$work/screen")" = 2 ] || fail "unclear answers weren't asked again"
sees "too short"; sees "weren't the same"; sees "same password as the shared folders"
sees "Steam:              no"; sees "Virtual machines:   yes"; sees "of 13: Virtual machines"; sees "no app with the number 99"; sees "More apps:          uptimekuma adguard"; sees "of 13: Your apps"; [ "$(cat "$work/apps")" = $'uptimekuma\nadguard' ] || fail "other apps were added"; sees "The app adguard didn't install"; sees "type: sudo reboot"
grep -q "steam no" "$work/ran" || fail "Steam would be installed anyway"
[ "$(cat "$work/films")" = "$first" ] || fail "Jellyfin got another password"
if grep -q reboot "$work/sudo"; then fail "it restarted anyway"; fi
ok "unclear answers, short and different passwords are asked again"

fresh   # without Jellyfin
printf '%s\n' n n "" "" "" "" n | run 0
sees "no Jellyfin"; hidden "Choose a password"; hidden "Film server"; sees "Step 9 of 9"; sees "Without Jellyfin"; if grep -qx server "$work/ran"; then fail "Jellyfin was installed anyway"; fi
ok "Jellyfin can be left out"

fresh   # no at the end
printf '%s\n' n "" "$first" "$first" "" "" "" n | run 1
sees "Shared folders:     no"; sees "Nothing was changed"
[ ! -e "$work/ran" ] && [ ! -e "$work/sudo" ] && [ ! -e "$HOME/duskbox-install.log" ] || fail "something was changed"
ok "saying no changes nothing"

fresh; touch "$work/secure"   # Secure Boot with an NVIDIA card: just Enter stops, yes goes on
printf '%s\n' n "" "$first" "$first" "" "" "" "" | run 1
sees "Secure Boot is on"; sees "Nothing was changed"; [ ! -e "$work/ran" ] || fail "it started anyway"
printf '%s\n' n "" "$first" "$first" "" "" "" y n | run 0
sees "It worked"
ok "Secure Boot is explained before anything is installed"

for id in 1c03 1b06 13c2 1d01 0fc6; do   # GTX 1060, 1080 Ti, 970, GT 1030, GTX 650: just Enter stops
  fresh; card "$id"
  printf '%s\n' n "" "$first" "$first" "" "" "" "" | run 1
  sees "your NVIDIA graphics card is too old"; sees "Nothing was changed"; [ ! -e "$work/ran" ] || fail "it started anyway with $id"
done
printf '%s\n' n "" "$first" "$first" "" "" "" y n | run 0
sees "It worked"
touch "$work/secure"; printf '%s\n' n "" "$first" "$first" "" "" "" "" | run 1
sees "too old"; hidden "Secure Boot is on"
fresh; card 1c03; run 0 --yes
hidden "too old"; grep -qx nvidia "$work/ran" || fail "--yes changed"
ok "a graphics card that is too old is explained before anything is installed"
for id in 1e04 1e07 1e02 1f08 2184 1f82 2204 2684 2b85; do   # both RTX 2080 Ti, then other cards from the GTX 16 and RTX 20 on
  fresh; card "$id"
  printf '%s\n' n "" "$first" "$first" "" "" "" "" n | run 0
  hidden "too old"; sees "It worked"
done
fresh; card 1c03; card 1e07; printf '%s\n' n "" "$first" "$first" "" "" "" "" n | run 0; hidden "too old"
fresh; card 164e 0x1002; card 10f1 0x10de 0x040300; printf '%s\n' n "" "$first" "$first" "" "" "" "" n | run 0; hidden "too old"
ok "an RTX 2080 Ti, other new cards and other makers get no such warning"

fresh   # nobody there to answer
run 1 </dev/null
sees "No answer came in"; [ ! -e "$work/ran" ] || fail "it started anyway"
printf '\n' | run 1
sees "No password came in"; hidden "Stopped at line"
ok "without answers it stops instead of hanging"

fresh; touch "$work/broken"   # a step fails, then a second try
printf '%s\n' n "" "$first" "$first" "" "" "" "" | run 1
sees 'PROBLEM: "Steam and games" didn'"'"'t finish'; sees "duskbox-install.log"; sees "type this and press Enter"; hidden "It worked"; hidden "No such file"
[ "$(grep -c PROBLEM "$work/screen")" = 1 ] || fail "it says so more than once"
grep -q "No such file" "$HOME/duskbox-install.log" || fail "the log misses the reason"
if grep -q "went on" "$HOME/duskbox-install.log"; then fail "it went on after an error"; fi
if grep -q configure "$work/ran"; then fail "it went on with the next steps"; fi
[ -e "$HOME/.config/duskbox-unfinished" ] || fail "it doesn't count as unfinished"
ok "a failed step is explained once"
rm "$work/broken"; touch "$work/jellyfin"
printf '%s\n' n "" "" "" "" n | run 0
sees "Question 4 of 4"; sees "already set up"; sees "It worked"; hidden "Choose a password"
ok "a second run continues, and leaves a finished Jellyfin alone"

fresh; echo 3 > "$work/free"
run 1 </dev/null
sees "enough free space"
fresh; touch "$work/offline"
echo q | run 1
sees "no internet yet"; sees "With a cable"; [ ! -e "$work/ran" ] || fail "it started without internet"
ok "too little space and no internet are explained first"

fresh   # what iso/test.py does
run 0 --yes </dev/null
sees "noise from base"; sees "WARNING: Epic is missing."; hidden "Question"; sees "steam yes"
[ ! -e "$HOME/duskbox-install.log" ] && [ ! -e "$work/files" ] && [ ! -e "$work/films" ] || fail "--yes did an optional part"
if grep -q reboot "$work/sudo"; then fail "--yes restarted the PC"; fi
ok "--yes asks nothing and shows everything"
fresh
run 0 --ui-only --no-root </dev/null
[ "$(cat "$work/ran")" = ui ] && [ ! -e "$work/sudo" ] || fail "--ui-only did more than the interface"
ok "--ui-only --no-root only updates the interface"

# The real download steps, with a connection that breaks off
cat > "$work/flaky.sh" <<'S'
source ./install.sh
sleep() { :; }
apt_install() { :; }
flatpak() { [ "$2" = org.fcast.Receiver ]; }   # there already
online() { [ ! -e "$DUSKBOX_CHECK/offline" ]; }
sudo() {
  echo "$*" >> "$DUSKBOX_CHECK/ran"
  case "$*" in
    *VacuumTube) return 1 ;;   # never works
    *RetroArch) [ "$(grep -c RetroArch "$DUSKBOX_CHECK/ran")" -ge 3 ] ;;   # works the third time
  esac
}
install_media
echo "came to the end"
S
fresh
bash "$work/flaky.sh" > "$work/screen" 2>&1 || fail "one missing app stopped everything"
sees "The app VacuumTube didn't install"; sees "came to the end"; hidden "The app RetroArch"
if grep -q "install.*fcast" "$work/ran"; then fail "it installed an app that is there already"; fi
[ "$(grep -c VacuumTube "$work/ran")" = 3 ] || fail "it didn't try three times"
ok "a download that breaks off is tried again, and one missing app doesn't stop the rest"
rm "$work/ran"; touch "$work/offline"
if bash "$work/flaky.sh" > "$work/screen" 2>&1; then fail "it went on without internet"; fi
hidden "came to the end"
ok "without internet it stops there instead of skipping apps"

# The first sign-in, after an earlier try was cut off while it fetched Duskbox
cat > "$work/first.sh" <<'S'
tty() { echo "$SCREEN"; }
id() { echo 1000; }
git() { for to in "$@"; do :; done; mkdir -p "$to"; echo 'echo "the setup runs"' > "$to/install.sh"; }
wait_for_internet() { :; }
bash() { if [ "$1" != -c ]; then command bash "$@"; fi; }
. iso/firstrun.sh
S
fresh; mkdir -p "$HOME/duskbox/.git" "$HOME/.duskbox-new/half"
echo | SCREEN=/dev/pts/0 bash "$work/first.sh" > "$work/screen" 2>&1; hidden "Welcome"   # not over SSH
echo | XDG_SESSION_TYPE=wayland SCREEN=/dev/tty2 bash "$work/first.sh" > "$work/screen" 2>&1; hidden "Welcome"   # nor on the way into the desktop
echo | XDG_SESSION_TYPE=tty SCREEN=/dev/tty3 bash "$work/first.sh" > "$work/screen" 2>&1 || fail "the first sign-in stopped"
sees "the setup runs"; [ ! -e "$HOME/.duskbox-new" ] && [ ! -e "$HOME/duskbox/.git" ] || fail "the half copy is still used"
ok "a copy of Duskbox that was cut off halfway is replaced"

# duskbox doctor and report, on a pretend PC where everything works at first
mkdir -p "$work/bin"
cat > "$work/bin/any" <<'S'
#!/bin/bash
has() { [ -e "$DUSKBOX_CHECK/$1" ]; }
name=$(basename "$0")
case "$name $*" in
  "systemctl "*NRestarts*) if has crashing; then echo 7; else echo 0; fi ;;
  "timeout "*) ! has offline ;;
  "ip "*) has unplugged || echo "default via 192.168.1.1" ;;
  "dpkg --audit") if has halfway; then echo "half installed"; fi ;;
  "loginctl show-user"*) echo 2 ;;
  "loginctl show-session"*) echo wayland ;;
  "lspci "*) echo "01:00.0 VGA compatible controller: NVIDIA TU102 [GeForce RTX 2080 Ti]" ;;
  "nvidia-smi --query"*) echo "RTX 2080 Ti, 595.1" ;;
  "nvidia-smi "*) ! has nodriver ;;
  "mokutil "*) if has secure; then echo "SecureBoot enabled"; else echo "SecureBoot disabled"; fi ;;
  "wpctl "*) if has muted; then echo "Volume: 0.40 [MUTED]"; else echo "Volume: 0.40"; fi ;;
  "pactl get-default-sink") if has silent; then echo auto_null; else echo hdmi; fi ;;
  "pactl "*) printf '\tName: hdmi\n\tDescription: TU102 HDMI Audio\n' ;;
  "df "*) printf 'Use%% Avail\n 12%% 700G\n' ;;
  "getent "*) echo "sam:x:1000:1000:Sam Example,,,:/home/sam:/bin/bash" ;;
  "journalctl "*) echo "sam (Example) opened /films from 192.168.1.23, aa:bb:cc:dd:ee:ff, fe80::1:2:3:4, sam@example.org, box.tail12.ts.net, key abcdefghijklmnopqrstuvwxyz012345, sample at 127.0.0.1" ;;
esac
S
chmod +x "$work/bin/any"
for name in systemctl timeout ip dpkg loginctl lspci nvidia-smi mokutil wpctl pactl df getent journalctl curl udevadm kscreen-doctor tailscale google-chrome-stable; do ln -s any "$work/bin/$name"; done
doctor() { PATH="$work/bin:$PATH" DUSKBOX_SYS="$work/sys" bash ./duskbox "$@" > "$work/screen" 2>&1 || true; if [ -n "$show" ]; then cat "$work/screen"; fi; }
healthy() {
  fresh; rm -rf "$work/sys" "$work"/{crashing,unplugged,halfway,nodriver,muted,silent}
  mkdir -p "$work/sys/class/drm"/{card0-HDMI-A-1,card1-HDMI-A-1,card0/device,card1/device} "$HOME/.local/share/duskbox"
  echo 0x1002 > "$work/sys/class/drm/card0/device/vendor"; echo 0x10de > "$work/sys/class/drm/card1/device/vendor"
  echo disconnected > "$work/sys/class/drm/card0-HDMI-A-1/status"; echo connected > "$work/sys/class/drm/card1-HDMI-A-1/status"
}
healthy; doctor
for good in "It is running" "The internet works" "The NVIDIA driver works: RTX 2080 Ti" "Volume: 0.40, to TU102 HDMI Audio" "Free space: 700 GB"; do sees "$good"; done
hidden "cut off"; hidden "plugged into"; hidden "No screen"; hidden "command not found"
ok "duskbox doctor finds nothing wrong on a healthy PC"
trouble() { healthy; touch "$work/$1"; doctor; sees "$2"; sees "$3"; }
trouble crashing "started again 7 times" "duskbox update"
trouble halfway "cut off halfway" "sudo dpkg --configure -a"
trouble offline "the internet doesn't" "Restart the router"
healthy; touch "$work"/{offline,unplugged}; doctor; sees "isn't connected to your network"; sees "sudo nmtui connect"
trouble muted "The sound is muted" "wpctl set-mute"
trouble silent "No sound output found" "Turn the TV on"; hidden "Sound is on"
trouble nodriver "The NVIDIA driver" "to fix, see above"
hidden "The NVIDIA driver works"
healthy; touch "$work"/{nodriver,secure}; doctor; sees "because Secure Boot is on"; sees "tap Delete"
healthy; card 1c03; touch "$work"/{nodriver,secure}; doctor; sees "card is too old for the driver"; sees "GTX 16, an RTX 20 or newer"; hidden "Secure Boot"
for id in 1e04 1e07; do healthy; card "$id"; doctor; hidden "too old"; touch "$work/nodriver"; doctor; hidden "too old"; done
healthy; echo connected > "$work/sys/class/drm/card0-HDMI-A-1/status"; echo disconnected > "$work/sys/class/drm/card1-HDMI-A-1/status"; doctor
sees "isn't plugged into the NVIDIA card"; sees "Move the HDMI cable"
healthy; mkdir -p "$HOME/.config"; touch "$HOME/.config/duskbox-unfinished"; echo "$HOME/my folder" > "$HOME/.local/share/duskbox/source"; doctor
sees "didn't reach its end"; sees "bash \"$HOME/my folder\"/install.sh"
ok "duskbox doctor names each problem and its fix"
healthy; mkdir -p "$HOME/.config"; touch "$HOME/.config/duskbox-unfinished"; echo "failed for sam" > "$HOME/duskbox-install.log"; doctor report
sees "Nothing was sent"
cp "$HOME/duskbox-report.txt" "$work/screen"
[ -n "$(find "$HOME/duskbox-report.txt" -perm 600)" ] || fail "others can read the report"
sees "The internet works"; sees "USER (NAME) opened /films from ADDRESS, ADDRESS, ADDRESS, EMAIL, ADDRESS, key HIDDEN, sample at 127.0.0.1"
sees "failed for USER"; hidden "$HOME"; hidden "192.168"
ok "duskbox report leaves out names, addresses and codes"
echo "$checks checks passed"
