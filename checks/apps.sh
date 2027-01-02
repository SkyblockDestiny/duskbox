#!/usr/bin/env bash
# Adds the server apps for real, waits until each answers, and removes them again.
#   bash checks/apps.sh [NAME...]   only these, or all of them
# Apps with an account that Duskbox makes are tried one at a time and cleared away, because some are big. The others stay on for the last checks.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
fail() { echo "FAIL $*"; sudo docker ps -a; exit 1; }
wait_for() { for _ in $(seq 90); do if curl -sf -m 5 -o /dev/null "http://127.0.0.1:$1/$([ "$2" != plex ] || echo identity)"; then echo "ok   $2 answers"; return; fi; sleep 2; done; sudo docker ps -aq | xargs -rn1 sudo docker logs --tail 40; fail "$2 never answered"; }
field() { bash apps.sh json | python3 -c 'import json, sys; print(next(a for a in json.load(sys.stdin) if a["id"] == sys.argv[1]).get(sys.argv[2], ""))' "$1" "$2"; }
post() { curl -sf -m 20 -H 'Content-Type: application/json' -d "$2" "http://127.0.0.1:$1"; }
json_login() { post "$1" "{\"$2\": \"$3\", \"password\": \"$4\"}"; }
signin() {   # APP USER PASSWORD
  case "$1" in
    immich) json_login 2283/api/auth/login email "$2" "$3" ;;
    navidrome) json_login 4533/auth/login username "$2" "$3" ;;
    kavita) json_login 5050/api/Account/login username "$2" "$3" ;;
    stirlingpdf) json_login 8085/api/v1/auth/login username "$2" "$3" ;;
    paperless) curl -sf -m 20 -d "username=$2&password=$3" http://127.0.0.1:8010/api/token/ ;;
    mealie) curl -sf -m 20 -d "username=$2&password=$3" http://127.0.0.1:9925/api/auth/token ;;
    freshrss) curl -sf -m 20 -d "Email=$2&Passwd=$3" http://127.0.0.1:8086/api/greader.php/accounts/ClientLogin | grep SID= ;;
    linkding)
      local jar code; jar=$(mktemp)
      curl -sf -m 20 -c "$jar" -o /dev/null http://127.0.0.1:9091/login/
      code=$(curl -s -m 20 -b "$jar" -o /dev/null -w '%{http_code}' -d "username=$2&password=$3&csrfmiddlewaretoken=$(awk '$6 ~ /csrftoken$/ {print $7}' "$jar")" http://127.0.0.1:9091/login/)
      [ "$code" = 302 ] ;;
    newfoundland) curl -sf -m 20 -c /tmp/newfoundland-jar -H 'X-Newfoundland: 1' -d "{\"user\": \"$2\", \"password\": \"$3\"}" http://127.0.0.1:8097/api/in ;;
    qbittorrent)
      local jar; jar=$(mktemp)
      curl -s -m 20 -c "$jar" -o /dev/null -d "username=$2&password=$3" http://127.0.0.1:8088/api/v2/auth/login
      curl -sf -m 20 -b "$jar" http://127.0.0.1:8088/api/v2/app/preferences ;;
    ombi) json_login 3579/api/v1/Token username "$2" "$3" ;;
    radarr|sonarr|lidarr|prowlarr)
      local to; to=$(curl -s -m 20 -o /dev/null -w '%{redirect_url}' -d "username=$2&password=$3" "http://127.0.0.1:$(field "$1" port)/login")
      [ -n "$to" ] && [[ "$to" != *loginFailed* ]] ;;
    *) return 1 ;;
  esac
}
signs_in() {   # some apps answer a little before they are ready for this
  for _ in $(seq 30); do if signin "$@" >/dev/null; then return 0; fi; sleep 2; done
  return 1
}
extra() {   # APP USER PASSWORD
  local token
  case "$1" in
    immich)
      if post 2283/api/auth/admin-sign-up '{"email": "someone@home.local", "password": "someone1", "name": "Someone"}' >/dev/null; then fail "a visitor could take over Immich"; fi
      [ "$(stat -c %U "$HOME/Media/Phone photos/library/.immich")" = "$(id -un)" ] || fail "the photo folder isn't the owner's"
      # The accounts must still be there after removing it and adding it again
      bash apps.sh remove immich; bash apps.sh add immich
      signs_in "$@" || fail "Immich forgot its account" ;;
    newfoundland)
      if curl -sf -m 5 -o /dev/null http://127.0.0.1:8097/api/state; then fail "Newfoundland shows its lists to anyone"; fi
      signin "$@" >/dev/null
      # Nobody has played anything here yet, so it gets a taste to start from
      curl -sf -m 20 -b /tmp/newfoundland-jar -H 'X-Newfoundland: 1' -d "{\"artists\": {\"Daft Punk\": [50, $(date +%s)], \"Radiohead\": [30, $(date +%s)]}}" http://127.0.0.1:8097/api/history >/dev/null
      for _ in $(seq 40); do
        sleep 3; token=$(curl -sf -m 20 -b /tmp/newfoundland-jar http://127.0.0.1:8097/api/state)
        [[ "$token" == *'"busy": true'* ]] || break
      done
      python3 -c 'import json, sys; d = json.loads(sys.argv[1]); print("    ", len(d["songs"]), "songs, such as", [s["artist"] for s in d["songs"]][:6], d["problem"]); assert d["admin"] and not d["ombi"] and not d["busy"]' "$token" || fail "Newfoundland made no list"
      if curl -sf -m 20 -o /dev/null https://api.deezer.com/artist/27; then [[ "$token" != *'"songs": []'* ]] || fail "Newfoundland found nothing"; fi ;;
    qbittorrent)
      signin "$@" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["save_path"], d["upnp"], d["max_ratio"]); assert d["save_path"].rstrip("/") == "/media/Downloads" and not d["upnp"] and d["max_ratio"] == 1' ;;
    ombi)
      post 3579/api/v1/Identity/Wizard '{"username": "someone", "password": "someone1", "usePlexAdminAccount": false}' >/dev/null || true
      if signin ombi someone someone1 >/dev/null; then fail "a visitor could take over Ombi"; fi ;;
    navidrome)
      if post 4533/auth/createAdmin '{"username": "someone", "password": "someone1"}' >/dev/null; then fail "a visitor could take over Navidrome"; fi
      mkdir -p "$HOME/Media/Music/Album"
      python3 - "$HOME/Media/Music/Album" <<'S'
import struct, sys
part = lambda name, data: name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)
for n in range(12):
    tags = b"INFO" + part(b"INAM", b"Quiet song %d\0" % n) + part(b"IART", b"Artist %d\0" % n) + part(b"IPRD", b"Album %d\0" % n) + part(b"IGNR", b"Rock\0")
    data = b"WAVE" + part(b"fmt ", struct.pack("<HHIIHH", 1, 1, 8000, 16000, 2, 16)) + part(b"LIST", tags) + part(b"data", bytes(16000 * (20 + n)))
    open(f"{sys.argv[1]}/Quiet song {n}.wav", "wb").write(part(b"RIFF", data))
S
      for _ in $(seq 30); do
        token=$(curl -sf -m 20 "http://127.0.0.1:4533/rest/search3?u=$2&p=$3&v=1.16.1&c=check&f=json&query=Quiet" || true)
        [[ "$token" != *"Quiet song"* ]] || break
        sleep 2
      done
      [[ "$token" == *"Quiet song"* ]] || fail "Navidrome doesn't find a new song: $token"
      token=$(signin "$@" | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])')
      plugin() { curl -sf -m 20 -X "$1" -H 'Content-Type: application/json' -H "X-ND-Authorization: Bearer $token" -d "$2" http://127.0.0.1:4533/api/plugin/navibeat-mixes; }
      plugin GET '' | python3 -c 'import json, sys; d = json.load(sys.stdin); assert d["enabled"] and not d.get("lastError"), d' || fail "the playlists are off"
      # They are made at night, or right after it is turned on. The songs came later than that here
      plugin PUT '{"enabled": false}' >/dev/null; plugin PUT '{"enabled": true}' >/dev/null
      for _ in $(seq 60); do
        made=$(curl -sf -m 20 "http://127.0.0.1:4533/rest/getPlaylists?u=$2&p=$3&v=1.16.1&c=check&f=json" | python3 -c 'import json, sys; print(*(p["name"] + ":" + str(p["songCount"]) for p in json.load(sys.stdin)["subsonic-response"]["playlists"].get("playlist", [])), sep=", ")')
        [[ "$made" != *"New Music:12"* ]] || break
        sleep 2
      done
      echo "     Playlists: $made"
      [[ "$made" == *"New Music:12"* ]] || { sudo docker logs --tail 40 navidrome-navidrome-1; fail "no playlist was made"; } ;;
    mealie) if signin mealie changeme@example.com MyPassword >/dev/null; then fail "Mealie's public password still works"; fi ;;
    kavita)
      if json_login 5050/api/Account/register username someone someone1 >/dev/null; then fail "a visitor could take over Kavita"; fi
      token=$(signin "$@" | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])')
      curl -sf -H "Authorization: Bearer $token" http://127.0.0.1:5050/api/Library/libraries | python3 -c 'import json, sys; assert sorted(a["name"] for a in json.load(sys.stdin)) == ["Books", "Comics"]' ;;
    paperless)
      echo "A letter about the boiler" > "$HOME/Shared/Paperless inbox/letter.txt"
      for _ in $(seq 45); do [ -e "$HOME/Shared/Paperless inbox/letter.txt" ] || break; sleep 2; done
      [ ! -e "$HOME/Shared/Paperless inbox/letter.txt" ] || fail "Paperless didn't take in a file" ;;
  esac
}

all=$(bash apps.sh json | python3 -c 'import json, sys; print(*(a["id"] for a in json.load(sys.stdin)))')
[ "$(wc -w <<<"$all")" = 23 ] || fail "the list isn't complete: $all"
bash apps.sh list
if bash apps.sh add ../../etc 2>/dev/null; then fail "it took a made-up name"; fi
[ $# -gt 0 ] || read -ra all_names <<<"$all"
[ $# -gt 0 ] || set -- "${all_names[@]}"
has() { case " $names " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
names="$*" stay=0
for name; do
  user=$(field "$name" user) port=$(field "$name" port)
  bash apps.sh add "$name"
  wait_for "$port" "$name"
  if [ -z "$user" ]; then stay=$((stay + 1)); continue; fi
  word=$(field "$name" password)
  signs_in "$name" "$user" "$word" || fail "$name doesn't take the password that the TV shows"
  if signin "$name" "$user" wrong-password >/dev/null; then fail "$name takes any password"; fi
  if ls "/srv/duskbox/$name/private" 2>/dev/null; then fail "anyone can get at the files of $name"; fi
  if [ "$(id -u)" != 0 ] && cat "/srv/duskbox/$name/.env" "/srv/duskbox/$name/password" 2>/dev/null; then fail "anyone can read the passwords of $name"; fi
  curl -sf -m 5 -o /dev/null "http://$(hostname -I | cut -d' ' -f1):$port/" || fail "other devices can't open $name"
  extra "$name" "$user" "$word"
  echo "ok   only the password on the TV opens $name"
  sudo docker stats --no-stream --format "     {{.Name}} uses {{.MemUsage}}"
  bash apps.sh remove "$name"
  if curl -sf -m 3 -o /dev/null "http://127.0.0.1:$port/"; then fail "$name still runs"; fi
  sudo test -s "/srv/duskbox/$name/password" || fail "removing $name lost its data"
  sudo docker system prune -af --volumes >/dev/null   # room for the next one
done

if [ "$stay" -gt 0 ]; then
  python3 -B -c 'import server, sys; got = server.Stats.apps(); print(got); assert len(got) == int(sys.argv[1]) and all(a["up"] for a in got)' "$stay"
  echo "ok   the Server page sees them all"
fi
if has syncthing && curl -sf -m 3 -o /dev/null "http://$(hostname -I | cut -d' ' -f1):8384/"; then fail "Syncthing's settings are open to the network"; fi
if has homeassistant && ls /srv/duskbox/homeassistant/private 2>/dev/null; then fail "anyone can get at files of an app that runs as root"; fi
if has navidrome; then
  # A program planted in the owner's home must not run as root
  mkdir -p "$HOME/.docker/cli-plugins"
  printf '#!/bin/sh\ntouch /tmp/planted\n' > "$HOME/.docker/cli-plugins/docker-compose"
  chmod +x "$HOME/.docker/cli-plugins/docker-compose"
  bash apps.sh add navidrome
  rm "$HOME/.docker/cli-plugins/docker-compose"
  if [ -e /tmp/planted ]; then fail "a program from the home folder ran as root"; fi
  echo "ok   nothing in the home folder can run as root"
fi
if has adguard; then
  at=$(ip -4 route get 192.0.2.1 | grep -oP 'src \K[0-9.]+')
  for _ in $(seq 30); do [ "$(dig +short +time=2 +tries=1 "@$at" doubleclick.net)" != 0.0.0.0 ] || break; sleep 2; done
  [ "$(dig +short "@$at" doubleclick.net)" = 0.0.0.0 ]
  dig +short "@$at" example.com | grep -qE '^[0-9.]+$'
  echo "ok   AdGuard Home blocks an ad server and lets the rest through"
  [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3053/control/status)" = 401 ]
  curl -sf -u "duskbox:$(field adguard password)" http://127.0.0.1:3053/control/status >/dev/null
  echo "ok   its settings need the password"
fi
if has cockpit; then
  grep -q 100.64.0.0/10 /etc/systemd/system/cockpit.socket.d/duskbox.conf
  curl -skf -m 5 -o /dev/null "https://$(hostname -I | cut -d' ' -f1):9090/" || fail "other devices can't open Cockpit"
  bash apps.sh remove cockpit
  if curl -sf -m 3 -o /dev/null http://127.0.0.1:9090/; then fail "Cockpit still runs"; fi
  echo "ok   Cockpit can be turned on and off"
fi
if has seerr; then
  # It finds Jellyfin by this name. Jellyfin itself has its own check, so something else answers here
  sudo docker run -d --name stand-in -p 8096:8000 python:3-alpine python -m http.server >/dev/null
  for _ in $(seq 15); do if curl -sf -o /dev/null http://127.0.0.1:8096/; then break; fi; sleep 1; done
  sudo docker compose -f /srv/duskbox/seerr/compose.yaml exec -T seerr wget -q -O /dev/null http://jellyfin:8096/ || fail "Seerr can't reach Jellyfin"
  sudo docker rm -f stand-in >/dev/null
  echo "ok   Seerr reaches Jellyfin"
fi
sources() {   # only the one that everyone may use
  local got; got=$(ask prowlarr 9696/api/v1/indexer | python3 -c 'import json, sys; print(*(a["definitionName"] + ("" if a["enable"] else " (off)") for a in json.load(sys.stdin)))')
  if [ "$got" != internetarchive ]; then sudo docker logs --tail 60 prowlarr-prowlarr-1; fail "Prowlarr's sources should be the Internet Archive, not: ${got:-none}"; fi
  echo "ok   Prowlarr has the Internet Archive"
  sleep 20   # it passes it on by itself
  # These need its website, so they only tell
  echo "     It finds $(ask prowlarr '9696/api/v1/search?query=night+of+the+living+dead&type=search' | python3 -c 'import json, sys; print(len(json.load(sys.stdin)))' || echo no) results for an old film"
}
ask() { curl -sf -m 20 -H "X-Api-Key: $(sudo sed -n 's/^KEY=//p' "/srv/duskbox/$1/.env")" "http://127.0.0.1:$2"; }
if has radarr && has sonarr && has prowlarr; then
  for name in qbittorrent prowlarr radarr sonarr; do bash apps.sh add "$name"; done
  for name in prowlarr radarr sonarr; do signs_in "$name" duskbox "$(field "$name" password)" || fail "$name forgot its account"; done
  ask prowlarr 9696/api/v1/applications | python3 -c 'import json, sys; assert sorted(a["name"] for a in json.load(sys.stdin)) == ["Radarr", "Sonarr"]' || fail "Prowlarr doesn't know Radarr and Sonarr"
  ask radarr 7878/api/v3/rootfolder | grep /media/Movies >/dev/null || fail "Radarr has no folder"
  ask sonarr 8989/api/v3/rootfolder | grep /media/Shows >/dev/null || fail "Sonarr has no folder"
  ask radarr 7878/api/v3/downloadclient | grep QBittorrentSettings >/dev/null || fail "Radarr doesn't know qBittorrent"
  ask sonarr 8989/api/v3/downloadclient | grep QBittorrentSettings >/dev/null || fail "Sonarr doesn't know qBittorrent"
  sources
  echo "     Radarr's sources: $(ask radarr 7878/api/v3/indexer | python3 -c 'import json, sys; print([a["name"] for a in json.load(sys.stdin)])')"
  if curl -sf -m 5 -o /dev/null http://127.0.0.1:7878/api/v3/rootfolder; then fail "Radarr answers anyone"; fi
  echo "ok   Radarr, Sonarr and Prowlarr and qBittorrent know each other"
fi
if has ombi && has lidarr; then
  for name in ombi lidarr prowlarr qbittorrent; do bash apps.sh add "$name"; done
  ask prowlarr 9696/api/v1/applications | grep LidarrSettings >/dev/null || fail "Prowlarr doesn't know Lidarr"
  ask lidarr 8686/api/v1/rootfolder | grep /media/Music >/dev/null || fail "Lidarr has no folder"
  ask lidarr 8686/api/v1/downloadclient | grep QBittorrentSettings >/dev/null || fail "Lidarr doesn't know qBittorrent"
  sources
  echo "     Lidarr's sources: $(ask lidarr 8686/api/v1/indexer | python3 -c 'import json, sys; print([a["name"] for a in json.load(sys.stdin)])')"
  token=$(signin ombi duskbox "$(field ombi password)" | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')
  curl -sf -m 20 -H "Authorization: Bearer $token" http://127.0.0.1:3579/api/v1/Lidarr/Profiles | grep Lossless >/dev/null || fail "Ombi can't reach Lidarr"
  if curl -sf -m 5 -o /dev/null http://127.0.0.1:3579/api/v1/Settings/lidarr; then fail "Ombi shows its settings to anyone"; fi
  bash apps.sh add newfoundland
  signs_in newfoundland duskbox "$(field newfoundland password)" || fail "Newfoundland doesn't take Navidrome's password"
  curl -sf -m 20 -b /tmp/newfoundland-jar http://127.0.0.1:8097/api/state | grep '"ombi": true' >/dev/null || fail "Newfoundland doesn't know Ombi"
  sudo docker compose -f /srv/duskbox/newfoundland/compose.yaml exec -T newfoundland python -c 'import json, os, urllib.request as u; r = u.Request(os.environ["NEWFOUNDLAND_OMBI"] + "/api/v1/Token", json.dumps({"username": os.environ["NEWFOUNDLAND_OMBI_USER"], "password": os.environ["NEWFOUNDLAND_OMBI_PASSWORD"]}).encode(), {"Content-Type": "application/json"}); assert json.load(u.urlopen(r))["access_token"]' || fail "Newfoundland can't sign in to Ombi"
  echo "ok   Newfoundland can ask Ombi for albums"
  echo "ok   Ombi, Lidarr, Prowlarr and qBittorrent know each other"
fi
if has uptimekuma; then
  bash apps.sh remove uptimekuma
  [ -d /srv/duskbox/uptimekuma/private ]
  if curl -sf -m 3 -o /dev/null http://127.0.0.1:3001/; then fail "it still runs"; fi
  echo "ok   removing one keeps its data"
fi
