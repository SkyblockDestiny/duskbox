#!/usr/bin/env bash
# Answers install.sh's questions like a person would, with pretend installation steps, and checks what the person sees.
# Changes nothing on this PC. Also runs with the old bash of a Mac.   bash checks/installer.sh [show]   prints the screens too
set -Eeuo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" USER=sam DUSKBOX_CHECK="$work"
unset DEBIAN_FRONTEND
first='first secret "1" $x' second='  second sécret'   # quotes and spaces must survive too

cat > "$work/pretend.sh" <<'S'
source ./install.sh
check_system() { :; }
online() { [ ! -e "$DUSKBOX_CHECK/offline" ]; }
sleep() { [ "$1" = 50 ] && command sleep 50 || :; }
free_gb() { cat "$DUSKBOX_CHECK/free" 2>/dev/null || echo 100; }
jellyfin_ready() { [ -e "$DUSKBOX_CHECK/jellyfin" ]; }
sudo() { echo "sudo $*" >> "$DUSKBOX_CHECK/sudo"; }
address() { echo 192.168.1.50; }
python3() { cat > "$DUSKBOX_CHECK/films"; }   # what jellyfin-setup.py would be given
share_files() { printf '%s\n' "$files" > "$DUSKBOX_CHECK/files"; }
add_machines() { echo "machines"; }
pretend() { echo "noise from $1"; echo "more noise from $1" >&2; echo "$1" >> "$DUSKBOX_CHECK/ran"; }
for name in base nvidia chrome media server remote ui; do eval "install_$name() { pretend $name; }"; done
configure_system() { pretend configure; }
install_games() { pretend "games, steam $steam"; if [ -e "$DUSKBOX_CHECK/broken" ]; then echo "No such file"; false; echo "went on after an error"; fi; warn "Epic is missing."; }
main "$@"
S

checks=0
fail() { echo "FAIL $*"; echo "----- the screen:"; cat "$work/screen"; echo "----- the log:"; cat "$HOME/duskbox-install.log" 2>/dev/null || true; exit 1; }
ok() { checks=$((checks + 1)); echo "ok   $*"; }
sees() { grep -qF -- "$1" "$work/screen" || fail "the screen doesn't say: $1"; }
hidden() { if grep -qF -- "$1" "$work/screen"; then fail "the screen says: $1"; fi; }
fresh() { rm -rf "$HOME" "$work"/{offline,free,jellyfin,sudo,films,files,ran,broken}; mkdir -p "$HOME"; }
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
printf '%s\n' "" "$first" "$first" "" "$second" "$second" "" "" "" "" | run 0
for n in 1 2 3 4; do sees "Question $n of 4: "; done
sees "Shared folders:     yes"; sees "name sam, with its own password"; sees "Steam:              yes"; sees "Virtual machines:   no"
sees "signs in as \"sam\" by itself"
ok "pressing only Enter gives the suggested choices"
[ "$(cat "$work/files")" = "$first" ] && [ "$(cat "$work/films")" = "$second" ] || fail "a password changed on the way"
ok "each password arrives where it belongs"
sees "Step 1 of 10: Desktop"; sees "Step 10 of 10: Starting by itself"; hidden "noise from"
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
printf '%s\n' "what?" " YES " short "$first" "other secret" "$first" "$first" y maybe N y y n | run 0
[ "$(grep -c "That wasn't clear" "$work/screen")" = 2 ] || fail "unclear answers weren't asked again"
sees "too short"; sees "weren't the same"; sees "same password as the shared folders"
sees "Steam:              no"; sees "Virtual machines:   yes"; sees "of 11: Virtual machines"; sees "type: sudo reboot"
grep -q "steam no" "$work/ran" || fail "Steam would be installed anyway"
[ "$(cat "$work/films")" = "$first" ] || fail "Jellyfin got another password"
if grep -q reboot "$work/sudo"; then fail "it restarted anyway"; fi
ok "unclear answers, short and different passwords are asked again"

fresh   # no at the end
printf '%s\n' n "$first" "$first" "" "" n | run 1
sees "Shared folders:     no"; sees "Nothing was changed"
[ ! -e "$work/ran" ] && [ ! -e "$work/sudo" ] && [ ! -e "$HOME/duskbox-install.log" ] || fail "something was changed"
ok "saying no changes nothing"

fresh   # nobody there to answer
run 1 </dev/null
sees "No answer came in"; [ ! -e "$work/ran" ] || fail "it started anyway"
printf '\n' | run 1
sees "No password came in"; hidden "Stopped at line"
ok "without answers it stops instead of hanging"

fresh; touch "$work/broken"   # a step fails, then a second try
printf '%s\n' n "$first" "$first" "" "" "" | run 1
sees 'PROBLEM: "Steam and games" didn'"'"'t finish'; sees "duskbox-install.log"; sees "type this and press Enter"; hidden "It worked"; hidden "No such file"
[ "$(grep -c PROBLEM "$work/screen")" = 1 ] || fail "it says so more than once"
grep -q "No such file" "$HOME/duskbox-install.log" || fail "the log misses the reason"
if grep -q "went on" "$HOME/duskbox-install.log"; then fail "it went on after an error"; fi
if grep -q configure "$work/ran"; then fail "it went on with the next steps"; fi
[ -e "$HOME/.config/duskbox-unfinished" ] || fail "it doesn't count as unfinished"
ok "a failed step is explained once"
rm "$work/broken"; touch "$work/jellyfin"
printf '%s\n' n "" "" "" n | run 0
sees "Question 3 of 3"; sees "already set up"; sees "It worked"; hidden "Choose a password"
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
echo "$checks checks passed"
