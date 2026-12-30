#!/usr/bin/env bash
# Turns the home page on for real, with systemd and sudo, and visits it like another device would. Needs a Linux PC to try things on, with port 80 free.
#   bash checks/homepage.sh
set -Eeuo pipefail
cd "$(dirname "$0")/.."
tool=/usr/local/sbin/duskbox-homepage
fail() { echo "FAIL $*"; systemctl status --no-pager duskbox-homepage.socket duskbox-homepage.service || true; sudo journalctl --no-pager -n 40 -u duskbox-homepage.service -u duskbox-homepage.socket || true; exit 1; }
ok() { echo "ok   $*"; }
holder=""
trap 'sudo "$tool" off || true; if [ -n "$holder" ]; then sudo kill "$holder" || true; fi' EXIT
at=$(ip -4 route get 192.0.2.1 | grep -oP 'src \K[0-9.]+')

sudo install -Dm644 homepage.html /usr/local/lib/duskbox/homepage.html
sudo install -m755 homepage.py "$tool"
[ "$("$tool" status)" = off ] || fail "it isn't off at first"
if curl -s -m 3 -o /dev/null "http://$at/"; then fail "port 80 is open while it is off"; fi
ok "off means closed"

sudo "$tool" on
[ "$("$tool" status)" = "on 80" ] || fail "the status is $("$tool" status)"
page=$(curl -sf -m 20 "http://$at/") || fail "it doesn't answer on port 80"
[[ "$page" == *Jellyfin* ]] || fail "the page is empty"
curl -sf -m 20 -o /dev/null "http://$(hostname | cut -d. -f1)/" -4 --resolve "$(hostname | cut -d. -f1):80:$at" || fail "it doesn't answer to its own name"
[ "$(curl -s -m 20 -o /dev/null -w '%{http_code}' -H 'Host: evil.example' "http://$at/")" = 403 ] || fail "it answers to another name"
ok "it answers on port 80"
pid=$(systemctl show -p MainPID --value duskbox-homepage.service)
[ "$pid" != 0 ] && [ "$(ps -o uid= -p "$pid" | tr -d ' ')" -ge 61184 ] || fail "it doesn't run as a user of its own"
grep -q '^CapEff:[[:space:]]*0*$' "/proc/$pid/status" || fail "it has special rights"
[ -z "$(sudo nsenter -t "$pid" -m ls -A /home)" ] || fail "it can see home folders"
ok "it runs as nobody, without rights and without home folders"

sudo "$tool" off
[ "$("$tool" status)" = off ] || fail "it doesn't turn off"
if curl -s -m 3 -o /dev/null "http://$at/"; then fail "port 80 stays open"; fi
ok "turning it off closes the port"

sudo python3 -c 'import socket, time; s = socket.create_server(("0.0.0.0", 80)); time.sleep(120)' &
holder=$!
for _ in $(seq 50); do if (: < "/dev/tcp/$at/80") 2>/dev/null; then break; fi; sleep .1; done
sudo "$tool" on
[ "$("$tool" status)" = "on 8486" ] || fail "with port 80 taken, the status is $("$tool" status)"
curl -sf -m 20 -o /dev/null "http://$at:8486/" || fail "it doesn't answer on port 8486"
ok "with port 80 taken it uses 8486"
echo "Everything works"
