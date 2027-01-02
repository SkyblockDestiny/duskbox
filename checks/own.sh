#!/usr/bin/env bash
# Someone's own programs in containers, and the sign-in page of Tailscale, on a real Linux.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
trap 'echo "FAIL near line $LINENO"; sudo docker ps -a' ERR
fail() { echo "FAIL $*"; sudo docker ps -a; exit 1; }
no() { local want=$1 out; shift; if out=$("$@" 2>&1); then fail "this worked: $*"; fi; [[ "$out" == *"$want"* ]] || fail "instead of '$want' it says: $out"; }
soon() { for _ in $(seq 30); do if "$@" >/dev/null 2>&1; then return 0; fi; sleep 1; done; fail "never true: $*"; }
mkdir -p ~/bot ~/broken ~/two ~/web ~/image ~/stack/conf
cat > ~/bot/bot.py <<'P'
import os, sqlite3, time, yaml
d = sqlite3.connect("coins.db"); d.execute("create table if not exists seen(n, secret)"); d.commit()
while True:
    d.execute("insert into seen values(1, ?)", (os.environ["TOKEN"],)); d.commit(); print("version 1", flush=True); time.sleep(.5)
P
echo pyyaml > ~/bot/requirements.txt; echo TOKEN=abc123 > ~/bot/.env; chmod 600 ~/bot/.env
bash own.sh add coins ~/bot
app=/srv/duskbox/coins/app
soon sudo test -s "$app/coins.db"
[ "$(sudo python3 -c "import sqlite3; print(sqlite3.connect('$app/coins.db').execute('select secret from seen').fetchone()[0])")" = abc123 ] || fail "it can't read its .env"
id=$(sudo docker ps -qf name=coins)
[ "$(sudo docker exec "$id" id -u)" = "$(id -u)" ] || fail "it runs as root"
[ "$(sudo stat -c %a "$app")" = 700 ] && sudo test "$(sudo stat -c '%U %a' /srv/duskbox/coins/compose.yaml)" = "root 600" || fail "others can look into it"
[ "$(sudo docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")" = /srv/duskbox/coins ] || fail "the backup won't find it"
bash own.sh list | tee /dev/stderr | grep "coins .*Up" >/dev/null
sed -i 's/version 1/version 2/' ~/bot/bot.py
rows() { sudo python3 -c "import sqlite3; print(sqlite3.connect('$app/coins.db').execute('select count(*) from seen').fetchone()[0])"; }
before=$(rows); bash own.sh update coins ~/bot
[ "$(rows)" -ge "$before" ] || fail "an update lost what it saved"
soon bash -c 'sudo docker logs $(sudo docker ps -qf name=coins) 2>&1 | grep "version 2" >/dev/null'
echo "ok   a Python bot runs, keeps its data, and can be updated"

echo 'raise SystemExit("no key")' > ~/broken/main.py
no "no key" bash own.sh add broken ~/broken
[ "$(bash own.sh list | grep -c "coins .*Up")" = 1 ] || fail "one broke the other"
bash own.sh remove broken
touch ~/two/{a,b}.py; no "Which file starts it" bash own.sh add two ~/two
[ ! -e /srv/duskbox/two ] || fail "a refused program left something behind"
no "already is something" bash own.sh add coins ~/bot
no "server apps" bash own.sh add plex ~/bot
no "Give it a name" bash own.sh add ../x ~/bot
no "folder of its own" bash own.sh add home ~
echo "ok   a broken one says why, and the other carries on"

echo '{"name": "web", "scripts": {"start": "node index.js"}, "dependencies": {"ms": "2.1.3"}}' > ~/web/package.json
echo 'const ms = require("ms"); require("http").createServer((q, r) => r.end("node " + ms("1m"))).listen(8123)' > ~/web/index.js
bash own.sh add web ~/web --port 8123 --memory 300m
soon curl -sf http://127.0.0.1:8123/; [ "$(curl -s http://127.0.0.1:8123/)" = "node 60000" ]
python3 -B -c 'import server; got = server.Stats.apps(); print(got); assert got == [{"name": "web", "port": 8123, "up": True}]'
printf 'FROM busybox\nCMD while true; do date >> /data/when; sleep 1; done\n' > ~/image/Dockerfile
bash own.sh add image ~/image; soon sudo test -s /srv/duskbox/image/data/when
printf 'services:\n  one:\n    image: busybox\n    command: sh -c "cp /conf/a /out/b; sleep 999"\n    volumes: ["./conf:/conf:ro", "./out:/out"]\n' > ~/stack/compose.yaml; echo hi > ~/stack/conf/a
bash own.sh add stack ~/stack; soon sudo test -s /srv/duskbox/stack/out/b
echo "ok   Node, a Dockerfile and a compose file work too"
bash apps.sh update >/dev/null
if sudo docker ps --format '{{.Names}}' | grep broken; then fail "an update brought back what was removed"; fi
for n in coins web image stack; do bash own.sh remove $n; done
[ -z "$(sudo docker ps -q)" ] || fail "something still runs"
sudo bash -c 'test -s /srv/duskbox/coins.removed-*/app/coins.db' || fail "removing lost its data"
echo "ok   removing one keeps its files"

# shellcheck disable=SC1091
. /etc/os-release
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/$VERSION_CODENAME.noarmor.gpg" | sudo tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null
echo "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] https://pkgs.tailscale.com/stable/ubuntu $VERSION_CODENAME main" | sudo tee /etc/apt/sources.list.d/tailscale.list >/dev/null
sudo apt-get update >/dev/null; sudo apt-get install -y tailscale qrencode >/dev/null
state() { python3 -B -c 'import types, extras; r = extras.Extras.away(types.SimpleNamespace(hub=types.SimpleNamespace(demo=False))); print(r["state"], r.get("url", "")[:28], "svg" in r.get("qr", ""))'; }
[[ "$(state)" == off* ]] || fail "it is on by itself: $(state)"
bash apps.sh tailscale on
soon bash -c "$(declare -f state); [[ \"\$(state)\" == 'signin https://login.tailscale.com/ True' ]]"
state
bash apps.sh tailscale off; [[ "$(state)" == off* ]] || fail "it stays on: $(state)"
echo "ok   Tailscale gives a page to sign in on"
