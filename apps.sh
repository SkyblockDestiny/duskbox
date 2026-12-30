#!/usr/bin/env bash
# Adds more things for this PC to serve at home, each in its own Docker container.
#   bash apps.sh list            what there is, and what is running
#   bash apps.sh add NAME        install and start one
#   bash apps.sh update [NAME]   get the newest version of one, or of all
#   bash apps.sh remove NAME     stop one (its data stays in /srv/duskbox/NAME)
# The TV uses it too, as /usr/local/sbin/duskbox-apps. It runs as root there without asking for a password, so everything it starts
# is defined in this file or in /srv/duskbox, which only root can change.
set -Eeuo pipefail
root=/srv/duskbox
names=(adguard homeassistant navidrome audiobookshelf syncthing uptimekuma)
die() { echo "$*" >&2; exit 1; }
compose() { docker compose -f "$root/$1/compose.yaml" "${@:2}"; }

about() {   # sets title, port, what
  case "$1" in
    adguard) title="AdGuard Home" port=3053 what="blocks ads and trackers for every device on your Wi-Fi" ;;
    homeassistant) title="Home Assistant" port=8123 what="controls lights, plugs, sensors and other smart home things" ;;
    navidrome) title="Navidrome" port=4533 what="streams the music in your Media folder to your phone" ;;
    audiobookshelf) title="Audiobookshelf" port=13378 what="audiobooks and podcasts, remembering where you were" ;;
    syncthing) title="Syncthing" port=8384 what="keeps folders the same on your computers and phones" ;;
    uptimekuma) title="Uptime Kuma" port=3001 what="watches websites and devices, and tells you when one is down" ;;
    *) die "There is no app called $1. See: bash apps.sh list" ;;
  esac
}

definition() {
  local me; me="$(id -u "$owner"):$(id -g "$owner")"
  case "$1" in
    adguard) cat <<S
services:
  adguard:
    image: adguard/adguardhome:latest
    # Only on the home network's address, so it doesn't get in the way of the virtual machines' own DNS
    ports: ["3053:3000", "$(address):53:53/tcp", "$(address):53:53/udp"]
    volumes: ["./private/conf:/opt/adguardhome/conf", "./private/work:/opt/adguardhome/work"]
    restart: unless-stopped
S
    ;;
    homeassistant) cat <<S
services:
  homeassistant:
    image: ghcr.io/home-assistant/home-assistant:stable
    network_mode: host   # it finds devices at home by itself this way
    environment: ["TZ=$(cat /etc/timezone 2>/dev/null || echo Etc/UTC)"]
    volumes: ["./private/config:/config"]
    restart: unless-stopped
S
    ;;
    navidrome) cat <<S
services:
  navidrome:
    image: deluan/navidrome:latest
    user: "$me"
    ports: ["4533:4533"]
    volumes: ["./data:/data", "$home/Media/Music:/music:ro"]
    restart: unless-stopped
S
    ;;
    audiobookshelf) cat <<S
services:
  audiobookshelf:
    image: ghcr.io/advplyr/audiobookshelf:latest
    user: "$me"
    ports: ["13378:80"]
    volumes: ["./config:/config", "./metadata:/metadata", "$home/Media/Audiobooks:/audiobooks", "$home/Media/Podcasts:/podcasts"]
    restart: unless-stopped
S
    ;;
    syncthing) cat <<S
services:
  syncthing:
    image: syncthing/syncthing:latest
    user: "$me"
    network_mode: host   # so that your devices find each other at home
    environment: ["STGUIADDRESS=127.0.0.1:8384"]   # its settings have no password, so only this PC can open them
    volumes: ["./data:/var/syncthing", "$home/Shared:/var/syncthing/Shared"]
    restart: unless-stopped
S
    ;;
    uptimekuma) cat <<S
services:
  uptimekuma:
    image: louislam/uptime-kuma:2
    ports: ["3001:3001"]
    volumes: ["./private/data:/app/data"]
    restart: unless-stopped
S
    ;;
  esac
}

address() { ip -4 route get 192.0.2.1 | grep -oP 'src \K[0-9.]+'; }

lock_adguard() {   # finishes its setup straight away, with a password, so nobody else on the network can
  local dir="$root/adguard" word
  [ ! -f "$dir/password" ] || return 0
  word=$(openssl rand -hex 6)
  for _ in $(seq 40); do
    # "printf" is part of the shell and curl reads from a pipe, so the password never shows in the process list
    if printf '{"web": {"ip": "0.0.0.0", "port": 3000}, "dns": {"ip": "0.0.0.0", "port": 53}, "username": "duskbox", "password": "%s"}' "$word" |
      curl -sf -m 10 -o /dev/null -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:3053/control/install/configure; then
      (umask 077; echo "$word" > "$dir/password")
      return 0
    fi
    sleep 1.5
  done
  compose adguard down
  die "AdGuard Home didn't start properly, so it was stopped again."
}

mine() { local d; for d; do install -d -o "$owner" -g "$(id -g "$owner")" "$dir/$d"; done; }   # this app runs as the owner
# These apps run as root in their container. Nobody else on this PC may enter the folder above their files, whatever they do inside it
hidden() { local d; install -d -m700 "$dir/private"; for d; do mkdir -p "$dir/private/$d"; done; }
theirs() { local d; for d; do runuser -u "$owner" -- mkdir -p "$home/$d"; done; }

add() {
  local title port what dir="$root/$1"
  about "$1"
  install -d -m755 "$root" "$dir"
  case "$1" in
    homeassistant) hidden config ;;
    navidrome) mine data; theirs Media/Music ;;
    audiobookshelf) mine config metadata; theirs Media/Audiobooks Media/Podcasts ;;
    syncthing) mine data; theirs Shared ;;
    uptimekuma) hidden data ;;
    adguard) hidden conf work ;;
  esac
  [ -f "$dir/compose.yaml" ] || definition "$1" > "$dir/compose.yaml"   # never undoes changes you made to it
  compose "$1" up -d
  if [ "$1" = adguard ]; then lock_adguard; fi
  printf '{"name": "%s", "port": %s}\n' "$title" "$port" > "$dir/duskbox.json"   # lets the TV's Server page show it
  echo
  echo "$title is starting. Open http://$(hostname -I | cut -d' ' -f1):$port in a minute."
  if [ "$1" = adguard ]; then
    echo "Sign in as duskbox with the password $(cat "$dir/password")"
    echo "To use it, set your router's DNS server to $(address), and have the router always give this PC that address."
    echo "While this PC is off, devices that use it have no internet. To undo it, set the router's DNS back to automatic."
  elif [ "$1" = syncthing ]; then
    echo "Only this PC can open its settings: go to http://127.0.0.1:$port in the browser on the TV."
  else
    echo "Do it soon: whoever opens it first chooses its password."
  fi
}

list() {
  local n title port what
  for n in "${names[@]}"; do
    about "$n"
    if [ -f "$root/$n/duskbox.json" ]; then printf '  %-15s installed, port %s\n' "$n" "$port"; else printf '  %-15s %s\n' "$n" "$what"; fi
  done
}

json() {
  local n title port what up more sep=""
  printf '['
  for n in "${names[@]}"; do
    about "$n"
    up=false; [ ! -f "$root/$n/duskbox.json" ] || up=true
    more=""
    if [ "$n" = adguard ] && [ -f "$root/adguard/password" ]; then more=", \"password\": \"$(cat "$root/adguard/password")\", \"address\": \"$(address)\""; fi
    if [ "$n" = syncthing ]; then more=', "local": true'; fi
    printf '%s{"id": "%s", "name": "%s", "sub": "%s", "port": %s, "installed": %s%s}' "$sep" "$n" "$title" "${what^}" "$port" "$up" "$more"
    sep=", "
  done
  echo ']'
}

main() {
  if [ "$(id -u)" -ne 0 ]; then exec sudo bash "$0" "$@"; fi
  owner=${SUDO_USER:-}
  [ -n "$owner" ] && [ "$(id -u "$owner")" -ge 1000 ] || die "Run this as your normal user."
  home=$(getent passwd "$owner" | cut -d: -f6)
  # Docker, curl and others run or obey files in $HOME, so it must never be the owner's here
  export HOME=/root DOCKER_CONFIG=/root/.docker
  local n
  case "${1:-list}" in
    list) list ;;
    json) json ;;
    add) add "${2:?Which one? See: bash apps.sh list}" ;;
    remove)
      about "${2:?Which one? See: bash apps.sh list}"
      [ -f "$root/$2/compose.yaml" ] || die "$2 isn't installed."
      compose "$2" down
      rm -f -- "${root:?}/${2:?}/duskbox.json"
      echo "Stopped. Its data is still in $root/$2." ;;
    update)
      for n in "$root"/*/compose.yaml; do
        [ -f "$n" ] || continue
        n=$(basename "$(dirname "$n")")
        if [ -z "${2:-}" ] || [ "$2" = "$n" ]; then echo "== $n"; compose "$n" pull; compose "$n" up -d; fi
      done ;;
    *) sed -n '2,6p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
