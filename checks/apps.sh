#!/usr/bin/env bash
# Adds the server apps for real, waits until each answers, and removes one again.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
wait_for() { for _ in $(seq 60); do if curl -sf -o /dev/null "http://127.0.0.1:$1/"; then echo "ok   $2 answers"; return; fi; sleep 2; done; echo "FAIL $2 never answered"; sudo docker ps -a; exit 1; }
bash apps.sh list
bash apps.sh json | python3 -c 'import json, sys; assert len(json.load(sys.stdin)) == 6'
if bash apps.sh add ../../etc 2>/dev/null; then echo "FAIL it took a made-up name"; exit 1; fi
for a in "navidrome 4533" "audiobookshelf 13378" "syncthing 8384" "uptimekuma 3001" "homeassistant 8123" "adguard 3053"; do
  read -r name port <<<"$a"
  bash apps.sh add "$name"
  wait_for "$port" "$name"
done
python3 -B -c 'import server; got = server.Stats.apps(); print(got); assert len(got) == 6 and all(a["up"] for a in got)'
echo "ok   the Server page sees them all"
if curl -sf -m 3 -o /dev/null "http://$(hostname -I | cut -d' ' -f1):8384/"; then echo "FAIL Syncthing's settings are open to the network"; exit 1; fi
if ls /srv/duskbox/homeassistant/private 2>/dev/null; then echo "FAIL anyone can get at files of an app that runs as root"; exit 1; fi
# A program planted in the owner's home must not run as root
mkdir -p "$HOME/.docker/cli-plugins"
printf '#!/bin/sh\ntouch /tmp/planted\n' > "$HOME/.docker/cli-plugins/docker-compose"
chmod +x "$HOME/.docker/cli-plugins/docker-compose"
bash apps.sh add navidrome
rm "$HOME/.docker/cli-plugins/docker-compose"
if [ -e /tmp/planted ]; then echo "FAIL a program from the home folder ran as root"; exit 1; fi
echo "ok   nothing in the home folder can run as root"
at=$(ip -4 route get 192.0.2.1 | grep -oP 'src \K[0-9.]+')
for _ in $(seq 30); do [ "$(dig +short +time=2 +tries=1 "@$at" doubleclick.net)" != 0.0.0.0 ] || break; sleep 2; done
[ "$(dig +short "@$at" doubleclick.net)" = 0.0.0.0 ]
dig +short "@$at" example.com | grep -qE '^[0-9.]+$'
echo "ok   AdGuard Home blocks an ad server and lets the rest through"
[ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3053/control/status)" = 401 ]
word=$(bash apps.sh json | python3 -c 'import json, sys; print(json.load(sys.stdin)[0]["password"])')
curl -sf -u "duskbox:$word" http://127.0.0.1:3053/control/status >/dev/null
echo "ok   its settings need the password"
bash apps.sh remove uptimekuma
[ -d /srv/duskbox/uptimekuma/private ]
if curl -sf -m 3 -o /dev/null http://127.0.0.1:3001/; then echo "FAIL it still runs"; exit 1; fi
echo "ok   removing one keeps its data"
