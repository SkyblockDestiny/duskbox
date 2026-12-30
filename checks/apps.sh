#!/usr/bin/env bash
# Adds the server apps for real, waits until each answers, and removes one again.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
wait_for() { for _ in $(seq 60); do if curl -sf -o /dev/null "http://127.0.0.1:$1/"; then echo "ok   $2 answers"; return; fi; sleep 2; done; echo "FAIL $2 never answered"; sudo docker ps -a; exit 1; }
bash apps.sh list
bash apps.sh json | python3 -c 'import json, sys; assert len(json.load(sys.stdin)) == 5'
if bash apps.sh add ../../etc 2>/dev/null; then echo "FAIL it took a made-up name"; exit 1; fi
for a in "navidrome 4533" "audiobookshelf 13378" "syncthing 8384" "uptimekuma 3001" "homeassistant 8123"; do
  read -r name port <<<"$a"
  bash apps.sh add "$name"
  wait_for "$port" "$name"
done
python3 -B -c 'import server; got = server.Stats.apps(); print(got); assert len(got) == 5 and all(a["up"] for a in got)'
echo "ok   the Server page sees them all"
bash apps.sh remove uptimekuma
[ -d /srv/duskbox/uptimekuma/data ]
if curl -sf -m 3 -o /dev/null http://127.0.0.1:3001/; then echo "FAIL it still runs"; exit 1; fi
echo "ok   removing one keeps its data"
