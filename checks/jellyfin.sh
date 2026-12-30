#!/usr/bin/env bash
# Starts Jellyfin with install.sh's own code, finishes its setup, and signs in like another device would.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
export HOME; HOME=$(mktemp -d)   # so nothing of the real home folder is used
export USER="${USER:-$(id -un)}"
url=http://127.0.0.1:8096
password='Check "this", pässword 1'
fail() { trap - ERR; echo "FAIL $*"; sudo docker logs --tail 60 jellyfin 2>&1 || true; exit 1; }
sign_in() {   # password; prints the token, or nothing if refused
  PW="$1" python3 -c 'import json, os; print(json.dumps({"Username": "tv", "Pw": os.environ["PW"]}))' |
    curl -s -H 'Content-Type: application/json' -H 'Authorization: MediaBrowser Client="Check", Device="Check", DeviceId="check", Version="1"' \
      --data-binary @- "$url/Users/AuthenticateByName" | python3 -c 'import json, sys
try: print(json.load(sys.stdin)["AccessToken"])
except ValueError: pass'
}
get() { curl -sf -H "Authorization: MediaBrowser Token=\"$token\"" "$url/$1"; }
state() { get Library/VirtualFolders | python3 -c 'import json, sys
for f in sorted(json.load(sys.stdin), key=lambda f: f["Name"]): print(f["Name"], f["CollectionType"], *f["Locations"])'; get System/Configuration/encoding; echo; get Users | grep -o '"Name":"[^"]*"'; }

# The runner has no graphics chip. A stand-in is enough to save the setting, though not to convert any video
sudo mkdir -p /dev/dri
[ -e /dev/dri/renderD128 ] || sudo mknod -m 666 /dev/dri/renderD128 c 1 3
export DUSKBOX_DRM="$HOME/drm"
mkdir -p "$DUSKBOX_DRM/renderD128/device"
echo 0x1002 > "$DUSKBOX_DRM/renderD128/device/vendor"
getent group render >/dev/null || sudo groupadd -r render

source ./install.sh
apt_install() { :; }   # Docker is already on the runner
install_server
trap 'fail "stopped at line $LINENO"' ERR

out=$(printf '%s\n' "$password" | python3 jellyfin-setup.py tv 2>&1) || fail "the setup: $out"
echo "$out"
if grep -qF "$password" <<<"$out"; then fail "it printed the password"; fi
curl -sf "$url/System/Info/Public" | grep -q '"StartupWizardCompleted":true' || fail "the wizard is still open"
code=$(curl -s -o /dev/null -w '%{http_code}' "$url/Startup/User")
[ "$code" = 401 ] || [ "$code" = 403 ] || fail "strangers can still use the wizard ($code)"
echo "ok   the wizard is closed"

token=$(sign_in "$password")
[ -n "$token" ] || fail "the password doesn't work"
echo "ok   the password works"
[ -z "$(sign_in wrong)" ] || fail "a wrong password works too"
echo "ok   a wrong password is refused"

before=$(state)
echo "$before"
for line in "Movies movies /media/Movies" "Shows tvshows /media/Shows" "Music music /media/Music"; do
  grep -qxF "$line" <<<"$before" || fail "no library: $line"
done
echo "ok   the libraries are there"
grep -q '"HardwareAccelerationType":"vaapi"' <<<"$before" && grep -q '"VaapiDevice":"/dev/dri/renderD128"' <<<"$before" || fail "VAAPI is off"
grep -q '"H264Crf":23' <<<"$before" || fail "other conversion settings were lost"
echo "ok   video conversion is set to the AMD chip"
devices=$(get Devices)
if grep -q 'duskbox-setup' <<<"$devices"; then fail "the setup didn't sign out"; fi
echo "ok   the setup signed out"

# Right after a restart, when Jellyfin's start page claims it was never set up
sudo docker restart jellyfin >/dev/null
out=$(echo "another password" | python3 jellyfin-setup.py tv 2>&1) || fail "the second run: $out"
grep -q "already set up" <<<"$out" || fail "the second run did something: $out"
[ "$(state)" = "$before" ] || fail "the second run changed something"
[ -z "$(sign_in "another password")" ] || fail "the second run changed the password"
[ -n "$(sign_in "$password")" ] || fail "the first password stopped working"
echo "ok   a second run changes nothing"
sudo docker compose -f "$HOME/server/jellyfin/compose.yaml" down
