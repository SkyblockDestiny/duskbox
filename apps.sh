#!/usr/bin/env bash
# Adds more things for this PC to serve at home, each in its own Docker container.
#   bash apps.sh list            what there is, and what is running
#   bash apps.sh add NAME        install and start one
#   bash apps.sh update [NAME]   get the newest version of one, or of all
#   bash apps.sh tailscale on|off   reach this PC from anywhere, without opening your router
#   bash apps.sh remove NAME     stop one (its data stays in /srv/duskbox/NAME)
# The TV uses it too, as /usr/local/sbin/duskbox-apps. It runs as root there without asking for a password, so everything it starts
# is defined in this file or in /srv/duskbox, which only root can change.
set -Eeuo pipefail
root=/srv/duskbox
names=(adguard immich homeassistant paperless mealie kavita navidrome audiomuse audiobookshelf stirlingpdf freshrss linkding syncthing uptimekuma plex seerr radarr sonarr ombi lidarr prowlarr qbittorrent cockpit)
die() { echo "$*" >&2; exit 1; }
compose() { docker compose -f "$root/$1/compose.yaml" "${@:2}"; }

about() {   # sets title, port and what; for apps that need them, user (Duskbox makes the account) and tip. No quotes in here: it becomes JSON
  user="" tip=""
  case "$1" in
    adguard) title="AdGuard Home" port=3053 what="blocks ads on every device on your Wi-Fi" ;;
    homeassistant) title="Home Assistant" port=8123 what="controls lights, plugs, sensors and other smart home things" ;;
    navidrome) title="Navidrome" port=4533 what="your own music, on the TV and your phone"
      # Those from before Duskbox made the account have one that their owner chose
      if [ ! -d "$root/navidrome/data" ] || [ -f "$root/navidrome/password" ]; then user=duskbox; fi
      tip="Put your songs in Media > Music, with a folder for each album. It gets a tile under More apps, where you sign in once. On your phone, get a free app such as Amperfy for iPhone or Ultrasonic for Android, and give it this address, name and password." ;;
    audiomuse) title="AudioMuse-AI" port=8095 what="music suggestions from your own songs" user=duskbox
      tip="It listens to your songs on this PC, mostly at night, and sends nothing away. Every morning it fills the playlist Made for you, from what you played lately in Navidrome, and every Sunday it makes playlists by mood. It needs 8 GB of memory, and adds Navidrome if you don’t have it. The first time takes hours." ;;
    audiobookshelf) title="Audiobookshelf" port=13378 what="audiobooks and podcasts, remembering where you were" ;;
    immich) title="Immich" port=2283 what="backs up the photos on your phones" user=duskbox@home.local
      tip="Get the Immich app on your phone and give it this address. Photos are kept in Media > Phone photos: look, but don’t move or delete them there. Uses about 1 GB of memory. Finding people and things in photos is off, to leave room for games." ;;
    paperless) title="Paperless-ngx" port=8010 what="scans and letters you can search" user=duskbox
      tip="Files you put in Shared > Paperless inbox are taken in and leave that folder. Uses about 1 GB of memory." ;;
    mealie) title="Mealie" port=9925 what="recipes, meal plans and shopping lists" user=admin
      tip="Give it a web address, and it saves the recipe on that page." ;;
    kavita) title="Kavita" port=5050 what="reads books and comics on any device" user=duskbox
      tip="Put books in Media > Books and comics in Media > Comics, with a folder for each book or series." ;;
    stirlingpdf) title="Stirling PDF" port=8085 what="merges, splits, signs and converts PDFs" user=duskbox
      tip="Uses 1 to 3 GB of memory, so remove it if games need the room." ;;
    freshrss) title="FreshRSS" port=8086 what="news from the sites you choose" user=duskbox ;;
    linkding) title="linkding" port=9091 what="keeps your bookmarks in one place" user=duskbox ;;
    syncthing) title="Syncthing" port=8384 what="keeps folders the same on your computers and phones" ;;
    uptimekuma) title="Uptime Kuma" port=3001 what="watches websites and devices, and tells you when one is down" ;;
    plex) title="Plex" port=32400 what="plays your films and shows, with the Plex app on any device" ;;
    seerr) title="Seerr" port=5055 what="film and show requests you approve" ;;
    radarr) title="Radarr" port=7878 what="finds and sorts the films you approve" user=duskbox
      tip="Approved films arrive in Media > Movies. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads." ;;
    sonarr) title="Sonarr" port=8989 what="finds and sorts the shows you approve" user=duskbox
      tip="Approved shows arrive in Media > Shows. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads." ;;
    ombi) title="Ombi" port=3579 what="music requests you approve" user=duskbox
      tip="Anyone at home can ask for an artist or album, and you approve it. In Ombi, make accounts for them or let them sign in with Jellyfin. Duskbox connects it to Lidarr by itself." ;;
    lidarr) title="Lidarr" port=8686 what="finds and sorts the music you approve" user=duskbox
      tip="Approved music arrives in Media > Music, where Navidrome plays it. It also needs Prowlarr, which has the sources, and qBittorrent, which downloads." ;;
    prowlarr) title="Prowlarr" port=9696 what="download sources for films and music" user=duskbox
      tip="It starts with one free source, the Internet Archive, with old films and live concerts. Add others yourself, and only ones you’re allowed to download from. Radarr, Sonarr and Lidarr get them by themselves." ;;
    qbittorrent) title="qBittorrent" port=8088 what="downloads what you approve" user=duskbox
      tip="Radarr, Sonarr and Lidarr use it by themselves, so you rarely need to open it. It also uploads what it downloads to others, who can see your internet address. So only download what you’re allowed to share." ;;
    cockpit) title="Cockpit" port=9090 what="manages this PC from a browser: drives, logs, programs and a terminal" ;;
    *) die "There is no app called $1. See: bash apps.sh list" ;;
  esac
}

definition() {
  local me; me="$(id -u "$owner"):$(id -g "$owner")"
  # Each app is on its own network. These names lead them to each other through this PC, whatever its address is
  local muse=ghcr.io/neptunehub/audiomuse-ai:latest
  grep -qw avx2 /proc/cpuinfo || muse+=-noavx2   # for older processors
  local films='"jellyfin:host-gateway", "radarr:host-gateway", "sonarr:host-gateway", "lidarr:host-gateway", "prowlarr:host-gateway", "qbittorrent:host-gateway"'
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
    environment: ["TZ=$(zone)"]
    volumes: ["./private/config:/config"]
    restart: unless-stopped
S
    ;;
    navidrome) cat <<S
services:
  navidrome:
    image: deluan/navidrome:latest
    user: "$me"
    ports: ["\${LISTEN}:4533:4533"]
    extra_hosts: ["audiomuse:host-gateway"]
    environment:
      TZ: "$(zone)"
      ND_ENABLEINSIGHTSCOLLECTOR: "false"   # it would tell its makers how it is used
      ND_AGENTS: "audiomuseai,deezer,listenbrainz"   # the first one is there once AudioMuse-AI is added
    volumes: ["./data:/data", "$home/Media/Music:/music:ro"]
    restart: unless-stopped
S
    ;;
    # The worker does the listening. It gives way to everything else on this PC, such as games
    audiomuse) cat <<S
x-settings: &settings
  TZ: "$(zone)"
  POSTGRES_USER: audiomuse
  POSTGRES_PASSWORD: "\${KEY}"
  POSTGRES_DB: audiomusedb
  POSTGRES_HOST: database
  POSTGRES_PORT: "5432"
  TEMP_DIR: /app/temp_audio
  MEDIASERVER_TYPE: navidrome
  NAVIDROME_URL: http://navidrome:4533
  NAVIDROME_USER: duskbox
  NAVIDROME_PASSWORD: "\${NAVIDROME}"
  AUDIOMUSE_USER: duskbox
  AUDIOMUSE_PASSWORD: "\${PASSWORD}"
  API_TOKEN: "\${KEY}"
  LYRICS_ENABLED: "false"   # writing down the words of every song would take days
  SONIC_FINGERPRINT_CRON_PLAYLIST_NAME: "Made for you"
services:
  database:
    image: postgres:15
    user: "$me"
    environment: {POSTGRES_USER: audiomuse, POSTGRES_PASSWORD: "\${KEY}", POSTGRES_DB: audiomusedb}
    volumes: ["./postgres:/var/lib/postgresql/data"]
    restart: unless-stopped
  app:
    image: $muse
    depends_on: [database]
    ports: ["\${LISTEN}:8095:8000"]
    extra_hosts: ["navidrome:host-gateway"]
    environment: {<<: *settings, SERVICE_TYPE: flask}
    restart: unless-stopped
  worker:
    image: $muse
    depends_on: [database]
    extra_hosts: ["navidrome:host-gateway"]
    environment: {<<: *settings, SERVICE_TYPE: worker}
    cpu_shares: 64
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
    # From Immich's own compose file for running without root. Its Postgres image has the search extension it needs
    immich) cat <<S
services:
  server:
    image: ghcr.io/immich-app/immich-server:v4
    user: "$me"
    depends_on: [redis, database]
    ports: ["\${LISTEN}:2283:2283"]
    environment:
      TZ: "$(zone)"
      DB_PASSWORD: "\${KEY}"
      IMMICH_CONFIG_MACHINE_LEARNING_ENABLED: "false"   # it would need another container and several GB of memory
      IMMICH_CONFIG_STORAGE_TEMPLATE_ENABLED: "true"    # keeps photos in folders by date
    volumes: ["$home/Media/Phone photos:/data", "./thumbs:/data/thumbs", "./encoded-video:/data/encoded-video", "./cache:/cache"]
    restart: unless-stopped
  redis:
    image: valkey/valkey:9
    user: "$me"
    volumes: ["./redis:/data"]
    restart: unless-stopped
  database:
    image: ghcr.io/immich-app/postgres:19-vectorchord1.5.0
    user: "$me"
    environment: {POSTGRES_USER: postgres, POSTGRES_PASSWORD: "\${KEY}", POSTGRES_DB: immich, POSTGRES_INITDB_ARGS: "--data-checksums"}
    volumes: ["./postgres:/var/lib/postgresql/data"]
    shm_size: 128mb
    restart: unless-stopped
S
    ;;
    paperless) cat <<S
services:
  broker:
    image: valkey/valkey:9-alpine
    user: "$me"
    volumes: ["./redis:/data"]
    restart: unless-stopped
  paperless:
    image: ghcr.io/paperless-ngx/paperless-ngx:latest
    user: "$me"
    depends_on: [broker]
    ports: ["8010:8000"]
    environment:
      PAPERLESS_REDIS: redis://broker:6379
      PAPERLESS_DBENGINE: sqlite
      PAPERLESS_TIME_ZONE: "$(zone)"
      PAPERLESS_SECRET_KEY: "\${KEY}"
      PAPERLESS_ADMIN_USER: duskbox
      PAPERLESS_ADMIN_PASSWORD: "\${PASSWORD}"
    volumes: ["./data:/usr/src/paperless/data", "./media:/usr/src/paperless/media", "./export:/usr/src/paperless/export", "$home/Shared/Paperless inbox:/usr/src/paperless/consume"]
    restart: unless-stopped
S
    ;;
    mealie) cat <<S
services:
  mealie:
    image: ghcr.io/mealie-recipes/mealie:latest
    ports: ["\${LISTEN}:9925:9000"]
    environment: {TZ: "$(zone)", PUID: "${me%:*}", PGID: "${me#*:}", ALLOW_SIGNUP: "false", BASE_URL: "http://$(address):9925"}
    volumes: ["./private/data:/app/data"]
    mem_limit: 1000m   # its makers advise this, because it takes more than it needs otherwise
    restart: unless-stopped
S
    ;;
    kavita) cat <<S
services:
  kavita:
    image: jvmilazz0/kavita:latest
    user: "$me"
    ports: ["\${LISTEN}:5050:5000"]
    environment: ["TZ=$(zone)"]
    volumes: ["./config:/kavita/config", "$home/Media/Books:/books:ro", "$home/Media/Comics:/comics:ro"]
    restart: unless-stopped
S
    ;;
    stirlingpdf) cat <<S
services:
  stirlingpdf:
    image: stirlingtools/stirling-pdf:latest
    ports: ["8085:8080"]
    environment:
      PUID: "${me%:*}"
      PGID: "${me#*:}"
      SECURITY_ENABLELOGIN: "true"
      SECURITY_INITIALLOGIN_USERNAME: duskbox
      SECURITY_INITIALLOGIN_PASSWORD: "\${PASSWORD}"
      SYSTEM_ENABLEANALYTICS: "false"
    volumes: ["./private/configs:/configs", "./private/storage:/storage"]
    mem_limit: 3g   # it sizes itself by this
    restart: unless-stopped
S
    ;;
    freshrss) cat <<S
services:
  freshrss:
    image: freshrss/freshrss:1
    ports: ["8086:80"]
    environment:
      TZ: "$(zone)"
      CRON_MIN: "7,37"   # looks for news twice an hour
      FRESHRSS_INSTALL: "--api-enabled --db-type sqlite --default-user duskbox --language en"
      FRESHRSS_USER: "--user duskbox --language en --password-file /run/password --api-password-file /run/password"
    volumes: ["./private/data:/var/www/FreshRSS/data", "./private/extensions:/var/www/FreshRSS/extensions", "./password:/run/password:ro"]
    restart: unless-stopped
S
    ;;
    linkding) cat <<S
services:
  linkding:
    image: sissbruecker/linkding:latest
    ports: ["9091:9090"]
    environment: {LD_SUPERUSER_NAME: duskbox, LD_SUPERUSER_PASSWORD: "\${PASSWORD}"}
    volumes: ["./private/data:/etc/linkding/data"]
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
    # A server without an account can only be set up from the home network, and Plex sees that only on the host's own network
    plex) cat <<S
services:
  plex:
    image: plexinc/pms-docker:latest
    network_mode: host
    environment: {TZ: "$(zone)", PLEX_UID: "${me%:*}", PLEX_GID: "${me#*:}", CHANGE_CONFIG_DIR_OWNERSHIP: "false"}
    volumes: ["./config:/config", "./transcode:/transcode", "$home/Media:/media:ro", "$home/Drives:/drives:ro,rslave"]
    restart: unless-stopped
S
    ;;
    seerr) cat <<S
services:
  seerr:
    image: ghcr.io/seerr-team/seerr:latest
    init: true
    user: "$me"
    ports: ["5055:5055"]
    extra_hosts: [$films]
    environment: ["TZ=$(zone)"]
    volumes: ["./config:/app/config"]
    restart: unless-stopped
S
    ;;
    # Their folders have the same names as in Jellyfin
    radarr) cat <<S
services:
  radarr:
    image: lscr.io/linuxserver/radarr:latest
    user: "$me"
    ports: ["\${LISTEN}:7878:7878"]
    extra_hosts: [$films]
    environment: {TZ: "$(zone)", RADARR__AUTH__METHOD: Forms, RADARR__AUTH__REQUIRED: Enabled, RADARR__AUTH__APIKEY: "\${KEY}"}
    volumes: ["./config:/config", "$home/Media:/media", "$home/Drives:/drives:rslave"]
    restart: unless-stopped
S
    ;;
    sonarr) cat <<S
services:
  sonarr:
    image: lscr.io/linuxserver/sonarr:latest
    user: "$me"
    ports: ["\${LISTEN}:8989:8989"]
    extra_hosts: [$films]
    environment: {TZ: "$(zone)", SONARR__AUTH__METHOD: Forms, SONARR__AUTH__REQUIRED: Enabled, SONARR__AUTH__APIKEY: "\${KEY}"}
    volumes: ["./config:/config", "$home/Media:/media", "$home/Drives:/drives:rslave"]
    restart: unless-stopped
S
    ;;
    lidarr) cat <<S
services:
  lidarr:
    image: lscr.io/linuxserver/lidarr:latest
    user: "$me"
    ports: ["\${LISTEN}:8686:8686"]
    extra_hosts: [$films]
    environment: {TZ: "$(zone)", LIDARR__AUTH__METHOD: Forms, LIDARR__AUTH__REQUIRED: Enabled, LIDARR__AUTH__APIKEY: "\${KEY}"}
    volumes: ["./config:/config", "$home/Media:/media", "$home/Drives:/drives:rslave"]
    restart: unless-stopped
S
    ;;
    qbittorrent) cat <<S
services:
  qbittorrent:
    image: lscr.io/linuxserver/qbittorrent:latest
    user: "$me"
    ports: ["8088:8088"]
    environment: {TZ: "$(zone)", WEBUI_PORT: "8088"}
    volumes: ["./config:/config", "$home/Media/Downloads:/media/Downloads"]
    restart: unless-stopped
S
    ;;
    ombi) cat <<S
services:
  ombi:
    image: lscr.io/linuxserver/ombi:latest
    ports: ["\${LISTEN}:3579:3579"]
    extra_hosts: [$films]
    environment: {TZ: "$(zone)", PUID: "${me%:*}", PGID: "${me#*:}"}
    volumes: ["./private/config:/config"]
    restart: unless-stopped
S
    ;;
    prowlarr) cat <<S
services:
  prowlarr:
    image: lscr.io/linuxserver/prowlarr:latest
    user: "$me"
    ports: ["\${LISTEN}:9696:9696"]
    extra_hosts: [$films]
    environment: {TZ: "$(zone)", PROWLARR__AUTH__METHOD: Forms, PROWLARR__AUTH__REQUIRED: Enabled, PROWLARR__AUTH__APIKEY: "\${KEY}"}
    volumes: ["./config:/config"]
    restart: unless-stopped
S
    ;;
  esac
}

panel_on() {   # Cockpit belongs to the system itself, so it is a package and not a container
  local drop=/etc/systemd/system/cockpit.socket.d
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=600 install -y --no-install-recommends cockpit cockpit-storaged </dev/null ||
    die "Cockpit couldn't be installed. Check the internet connection and try again."
  install -d "$drop"
  printf '[Socket]\n# Only home networks and Tailscale\nIPAddressDeny=any\nIPAddressAllow=%s\n' \
    "localhost link-local 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 fc00::/7" > "$drop/duskbox.conf"
  systemctl daemon-reload
  systemctl enable cockpit.socket
  systemctl restart cockpit.socket
}

tailscale_() {   # signing in happens on a page whose address the TV shows. Nothing of your network is offered to others
  command -v tailscale >/dev/null || die "Tailscale isn't installed. Run the installer again."
  systemctl stop duskbox-tailscale 2>/dev/null || true
  case "$1" in
    on)
      systemctl enable --now tailscaled
      systemd-run --quiet --collect --unit=duskbox-tailscale --property=RuntimeMaxSec=900 tailscale up ;;   # waits until someone has signed in
    off) tailscale down || true ;;
    *) die "Use on or off." ;;
  esac
}

zone() { local z; z=$(readlink -f /etc/localtime); case "$z" in */zoneinfo/*) echo "${z#*/zoneinfo/}" ;; *) echo Etc/UTC ;; esac; }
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

# Makes the app's password and keys, once. compose reads .env by itself. Apps whose first visitor would become the owner
# only listen on this PC (LISTEN) until claim has made the account
secrets() {
  [ ! -f "$dir/.env" ] || return 0
  local word; word=$(openssl rand -hex 6)
  (umask 077; echo "$word" > "$dir/password"
    printf 'LISTEN=127.0.0.1\nPASSWORD=%s\nKEY=%s\n' "$word" "$(openssl rand -hex 32)" > "$dir/.env")
}
# send METHOD URL JSON [TOKEN]. Passwords go through pipes, so they never show in the process list
send() {
  curl -sf -m 20 -X "$1" -H 'Content-Type: application/json' -H @<(printf '%s' "${4:+Authorization: Bearer $4}") --data-binary @<(printf '%s' "$3") "http://127.0.0.1:$2"
}
# Each of these makes the account if it isn't there yet, and only succeeds once signing in with the new password works
claim_immich() {
  send POST 2283/api/auth/admin-sign-up "{\"email\": \"$user\", \"password\": \"$1\", \"name\": \"Duskbox\"}" >/dev/null || true
  send POST 2283/api/auth/login "{\"email\": \"$user\", \"password\": \"$1\"}" >/dev/null
}
claim_navidrome() {
  local me="{\"username\": \"$user\", \"password\": \"$1\"}"
  send POST 4533/auth/createAdmin "$me" >/dev/null || true
  send POST 4533/auth/login "$me" >/dev/null
}
# muse METHOD PATH JSON: asks AudioMuse-AI something
muse() { send "$1" "8095/api/$2" "${3:-}" "$(key_of audiomuse)"; }
claim_audiomuse() { muse GET cron >/dev/null; }   # its account comes from its settings
suggest_music() {
  local plugin="$dir/audiomuseai.ndp" token key
  # When it learns new songs, sorts them by mood, and makes the playlist. The backups are done by then
  muse POST cron '{"name": "New songs", "task_type": "analysis", "cron_expr": "10 4 * * *", "enabled": true}' >/dev/null
  muse POST cron '{"name": "Moods", "task_type": "clustering", "cron_expr": "40 4 * * 0", "enabled": true}' >/dev/null
  muse POST cron '{"name": "Made for you", "task_type": "sonic_fingerprint", "cron_expr": "40 6 * * *", "enabled": true}' >/dev/null
  muse POST analysis/start '{}' >/dev/null || true   # it may be busy with that already
  # Instant Mix and artist radio, in Navidrome and its phone apps
  curl -fsSL --retry 4 -m 120 -o "$plugin" https://github.com/NeptuneHub/AudioMuse-AI-NV-plugin/releases/download/v12/audiomuseai.ndp || return 1
  echo "da8512c4f3b2d3a58fea611e3ab36c7ad53e7ddc7c9d9b16231101ae98809ed8  $plugin" | sha256sum -c --quiet || return 1
  install -d -m700 -o "$owner" -g "$(id -g "$owner")" "$root/navidrome/data/plugins"
  install -m600 -o "$owner" -g "$(id -g "$owner")" "$plugin" "$root/navidrome/data/plugins/audiomuseai.ndp"
  key=$(key_of audiomuse)
  token=$(send POST 4533/auth/login "{\"username\": \"duskbox\", \"password\": \"$(cat "$root/navidrome/password")\"}" | grep -oP '"token": ?"\K[^"]+') || return 1
  navidrome_ POST plugin/rescan '{}' && navidrome_ PUT plugin/audiomuseai \
    "{\"config\": \"{\\\"apiUrl\\\": \\\"http://audiomuse:8095\\\", \\\"apiToken\\\": \\\"$key\\\"}\", \"enabled\": true}"
}
navidrome_() {
  curl -sf -m 60 -o /dev/null -X "$1" -H 'Content-Type: application/json' -H @<(printf 'X-ND-Authorization: Bearer %s' "$token") --data-binary @<(printf '%s' "$3") "http://127.0.0.1:4533/api/$2"
}
mealie_token() { printf 'username=%s&password=%s' "$1" "$2" | curl -sf -m 20 --data-binary @- http://127.0.0.1:9925/api/auth/token | grep -oP '"access_token": ?"\K[^"]+'; }
claim_mealie() {   # it always starts with this same public password
  local token
  if token=$(mealie_token changeme@example.com MyPassword); then
    send PUT 9925/api/users/password "{\"currentPassword\": \"MyPassword\", \"newPassword\": \"$1\"}" "$token" >/dev/null || return 1
  fi
  mealie_token "$user" "$1" >/dev/null
}
claim_kavita() {
  local token me="{\"username\": \"$user\", \"password\": \"$1\"}"
  send POST 5050/api/Account/register "$me" >/dev/null || true
  token=$(send POST 5050/api/Account/login "$me" | grep -oP '"token": ?"\K[^"]+' | head -1) || return 1
  # Name, folder, type of library, where to look up details, and the kinds of file in it
  kavita_library Books /books 2 2 '2, 3' && kavita_library Comics /comics 1 4 '1, 3, 4'
}
kavita_library() {
  if send GET 5050/api/Library/libraries "" "$token" | grep "\"name\": \?\"$1\"" >/dev/null; then return 0; fi
  send POST 5050/api/Library/create "{\"id\": 0, \"name\": \"$1\", \"folders\": [\"$2\"], \"type\": $3, \"metadataProvider\": $4, \"fileGroupTypes\": [$5], \"excludePatterns\": [],
    \"folderWatchMode\": 1, \"includeInDashboard\": true, \"includeInSearch\": true, \"manageCollections\": true, \"manageReadingLists\": true, \"allowScrobbling\": false,
    \"allowMetadataMatching\": false, \"enableMetadata\": true, \"removePrefixForSortName\": false, \"inheritWebLinksFromFirstChapter\": false}" "$token" >/dev/null
}
# servarr NAME METHOD PATH: asks Radarr, Sonarr, Lidarr or Prowlarr something. What to send comes from stdin
servarr() {
  local at
  case "$1" in radarr) at=7878/api/v3 ;; sonarr) at=8989/api/v3 ;; lidarr) at=8686/api/v1 ;; prowlarr) at=9696/api/v1 ;; esac
  curl -sf -m 30 -X "$2" -H 'Content-Type: application/json' -H @<(printf 'X-Api-Key: %s' "$(key_of "$1")") --data-binary @- "http://127.0.0.1:$at/$3"
}
key_of() { sed -n 's/^KEY=//p' "$root/$1/.env"; }
claim_servarr() {   # NAME PASSWORD
  local new to
  new=$(servarr "$1" GET config/host </dev/null | PASSWORD="$2" python3 -I -c 'import json, os, sys
d, word = json.load(sys.stdin), os.environ["PASSWORD"]
d.update(username="duskbox", password=word, passwordConfirmation=word, authenticationMethod="forms", authenticationRequired="enabled", analyticsEnabled=False)
print(json.dumps(d))' 2>/dev/null) || return 1   # it is asked until the app has started
  servarr "$1" PUT config/host/1 <<<"$new" >/dev/null || return 1
  to=$(printf 'username=duskbox&password=%s' "$2" | curl -s -m 20 -o /dev/null -w '%{redirect_url}' --data-binary @- "http://127.0.0.1:$port/login")
  [ -n "$to" ] && [[ "$to" != *loginFailed* ]]
}
claim_radarr() { claim_servarr radarr "$1"; }
claim_sonarr() { claim_servarr sonarr "$1"; }
claim_lidarr() { claim_servarr lidarr "$1"; }
claim_prowlarr() { claim_servarr prowlarr "$1"; }

folder_for() {   # gives one of them its folder, unless it has one. NAME FOLDER [WHAT ELSE IT WANTS TO KNOW]
  local have; have=$(servarr "$1" GET rootfolder </dev/null) || return 1
  [[ "$have" == *'"path"'* ]] || servarr "$1" POST rootfolder <<<"{\"path\": \"$2\"${3:-}}" >/dev/null
}
introduce() {   # lets Prowlarr pass its sources on. NAME TITLE PORT CATEGORIES
  local have; have=$(servarr prowlarr GET applications </dev/null) || return 1
  [[ "$have" != *"\"$2Settings\""* ]] || return 0
  servarr prowlarr POST applications >/dev/null <<<"{\"name\": \"$2\", \"syncLevel\": \"fullSync\", \"implementation\": \"$2\", \"configContract\": \"$2Settings\", \"tags\": [],
    \"fields\": [{\"name\": \"prowlarrUrl\", \"value\": \"http://prowlarr:9696\"}, {\"name\": \"baseUrl\", \"value\": \"http://$1:$3\"},
      {\"name\": \"apiKey\", \"value\": \"$(key_of "$1")\"}, {\"name\": \"syncCategories\", \"value\": [$4]}]}"
}
ombi_token() { send POST 3579/api/v1/Token "{\"username\": \"$user\", \"password\": \"$1\"}" | grep -oP '"access_token": ?"\K[^"]+'; }
claim_ombi() {
  send POST 3579/api/v1/Identity/Wizard "{\"username\": \"$user\", \"password\": \"$1\", \"usePlexAdminAccount\": false}" >/dev/null || true
  ombi_token "$1" >/dev/null
}
introduce_ombi() {   # to Lidarr, unless someone has set that up already or changed the password
  local token have user=duskbox
  token=$(ombi_token "$(cat "$root/ombi/password")") || return 1
  have=$(send GET 3579/api/v1/Settings/lidarr "" "$token") || return 1
  ! grep -i '"enabled": \?true' <<<"$have" >/dev/null || return 0
  send POST 3579/api/v1/Settings/lidarr "{\"enabled\": true, \"apiKey\": \"$(key_of lidarr)\", \"ip\": \"lidarr\", \"port\": 8686, \"ssl\": false, \"defaultQualityProfile\": \"1\",
    \"defaultRootPath\": \"/media/Music\", \"metadataProfileId\": 1, \"albumFolder\": true, \"addOnly\": false}" "$token" | grep true >/dev/null
}
prepare_qbittorrent() {   # its password and folder are there before it starts, so it is never open to others
  local file="$dir/config/qBittorrent/qBittorrent.conf"
  [ ! -f "$file" ] || return 0
  PASSWORD=$(cat "$dir/password") python3 -I -c 'import base64, hashlib, os
salt = os.urandom(16)
code = ":".join(base64.b64encode(x).decode() for x in (salt, hashlib.pbkdf2_hmac("sha512", os.environ["PASSWORD"].encode(), salt, 100000)))
print(f"""[BitTorrent]
Session\\DefaultSavePath=/media/Downloads
Session\\GlobalMaxRatio=1

[LegalNotice]
Accepted=true

[Network]
PortForwardingEnabled=false

[Preferences]
WebUI\\Address=*
WebUI\\ServerDomains=*
WebUI\\Username=duskbox
WebUI\\Password_PBKDF2="@ByteArray({code})\"""")' > "$dir/qBittorrent.conf"
  install -d -m700 -o "$owner" -g "$(id -g "$owner")" "$dir/config/qBittorrent"
  install -m600 -o "$owner" -g "$(id -g "$owner")" "$dir/qBittorrent.conf" "$file"
  rm "$dir/qBittorrent.conf"
}
give_downloader() {   # lets Radarr, Sonarr or Lidarr use qBittorrent. NAME CATEGORY_FIELD
  local have; have=$(servarr "$1" GET downloadclient </dev/null) || return 1
  [[ "$have" != *'"QBittorrentSettings"'* ]] || return 0
  servarr "$1" POST downloadclient >/dev/null <<<"{\"name\": \"qBittorrent\", \"enable\": true, \"protocol\": \"torrent\", \"priority\": 1, \"removeCompletedDownloads\": true, \"removeFailedDownloads\": true,
    \"implementation\": \"QBittorrent\", \"configContract\": \"QBittorrentSettings\", \"tags\": [], \"fields\": [{\"name\": \"host\", \"value\": \"qbittorrent\"}, {\"name\": \"port\", \"value\": 8088},
      {\"name\": \"username\", \"value\": \"duskbox\"}, {\"name\": \"password\", \"value\": \"$(cat "$root/qbittorrent/password")\"}, {\"name\": \"$2\", \"value\": \"$1\"}]}"
}
free_source() {   # the Internet Archive, once. Whoever removes it doesn't get it back
  local new
  [ ! -f "$root/prowlarr/source" ] || return 0
  patiently servarr prowlarr GET system/status </dev/null >/dev/null || return 1
  new=$(servarr prowlarr GET indexer/schema </dev/null | python3 -I -c 'import json, sys
d = next(x for x in json.load(sys.stdin) if x.get("definitionName") == "internetarchive")
blank = {"select": 0, "checkbox": False}
for f in d["fields"]:
    if f["name"] == "baseUrl": f["value"] = d["indexerUrls"][0]
    elif f.get("value") is None and f.get("type") in blank: f["value"] = blank[f["type"]]
d.update(enable=False, appProfileId=1, priority=25)
print(json.dumps(d))' 2>/dev/null) || return 1
  # Turned on afterwards, because Prowlarr only adds one that is on if its website answers that very moment
  new=$(servarr prowlarr POST "indexer?forceSave=true" <<<"$new" | python3 -I -c 'import json, sys
d = json.load(sys.stdin); d["enable"] = True; print(d["id"]); print(json.dumps(d))' 2>/dev/null) || return 1
  servarr prowlarr PUT "indexer/${new%%$'\n'*}?forceSave=true" <<<"${new#*$'\n'}" >/dev/null || return 1
  touch "$root/prowlarr/source"
}
patiently() { for _ in $(seq 30); do if "$@"; then return 0; fi; sleep 2; done; return 1; }   # they have just started
connect() {   # whichever of them are there, in whatever order they were added
  local good=1
  there() { [ -f "$root/$1/duskbox.json" ]; }
  if there radarr; then patiently folder_for radarr /media/Movies || good=0; fi
  if there sonarr; then patiently folder_for sonarr /media/Shows || good=0; fi
  if there lidarr; then
    patiently folder_for lidarr /media/Music ', "name": "Music", "defaultQualityProfileId": 1, "defaultMetadataProfileId": 1, "defaultMonitorOption": "all", "defaultNewItemMonitorOption": "all", "defaultTags": []' || good=0
    if there ombi; then patiently introduce_ombi || good=0; fi
  fi
  if there qbittorrent; then
    if there radarr; then patiently give_downloader radarr movieCategory || good=0; fi
    if there sonarr; then patiently give_downloader sonarr tvCategory || good=0; fi
    if there lidarr; then patiently give_downloader lidarr musicCategory || good=0; fi
  fi
  if there prowlarr; then
    free_source || echo "The Internet Archive couldn't be added, so Prowlarr has no source yet. Add $title again later to retry."
    if there radarr; then patiently introduce radarr Radarr 7878 "2000, 2010, 2020, 2030, 2040, 2045, 2050, 2060, 2070, 2080" || good=0; fi
    if there sonarr; then patiently introduce sonarr Sonarr 8989 "5000, 5010, 5020, 5030, 5040, 5045, 5050" || good=0; fi
    if there lidarr; then patiently introduce lidarr Lidarr 8686 "3000, 3010, 3030, 3040, 3050, 3060" || good=0; fi
  fi
  [ "$good" = 1 ] || echo "These apps couldn't be connected to each other. Add $title again in a few minutes to retry."
}

claim() {   # makes the account, then opens the app to the network
  grep -q '^LISTEN=127' "$dir/.env" || return 0
  for _ in $(seq 90); do
    if "claim_$1" "$(cat "$dir/password")"; then
      sed -i 's/^LISTEN=.*/LISTEN=0.0.0.0/' "$dir/.env"
      compose "$1" up -d
      return 0
    fi
    sleep 2
  done
  compose "$1" down
  die "$title didn't start properly, so it was stopped again."
}

mine() { local d; for d; do install -d -m700 -o "$owner" -g "$(id -g "$owner")" "$dir/$d"; done; }   # this app runs as the owner
# These apps run as root in their container. Nobody else on this PC may enter the folder above their files, whatever they do inside it
hidden() { local d; install -d -m700 "$dir/private"; for d; do mkdir -p "$dir/private/$d"; done; }
theirs() { local d; for d; do runuser -u "$owner" -- mkdir -p "$home/$d"; done; }

add() {
  local title port what user tip dir="$root/$1"
  about "$1"
  install -d -m755 "$root" "$dir"
  if [ "$1" = cockpit ]; then
    panel_on
    printf '{"name": "%s", "port": %s}\n' "$title" "$port" > "$dir/duskbox.json"
    echo "Open https://$(hostname -I | cut -d' ' -f1):$port and sign in with your Linux name and password."
    echo "Your browser will warn once, because this PC made the certificate itself."
    return
  fi
  if [ "$1" = audiomuse ]; then
    [ -f "$root/navidrome/duskbox.json" ] || add navidrome
    [ -f "$root/navidrome/password" ] && grep -q audiomuseai "$root/navidrome/compose.yaml" ||
      die "Your Navidrome is from before Duskbox could connect it. Ask for help on the project page before you change it, so your playlists are kept."
  fi
  [ -z "$user" ] || secrets
  if [ "$1" = audiomuse ] && ! grep -q '^NAVIDROME=' "$dir/.env"; then echo "NAVIDROME=$(cat "$root/navidrome/password")" >> "$dir/.env"; fi
  case "$1" in
    homeassistant) hidden config ;;
    navidrome) mine data; theirs Media/Music ;;
    audiomuse) mine postgres ;;
    audiobookshelf) mine config metadata; theirs Media/Audiobooks Media/Podcasts ;;
    syncthing) mine data; theirs Shared ;;
    uptimekuma) hidden data ;;
    plex) mine config transcode; theirs Media Drives ;;
    seerr|prowlarr) mine config ;;
    ombi) hidden config ;;
    qbittorrent) mine config; theirs Media/Downloads; prepare_qbittorrent ;;
    lidarr) mine config; theirs Media/Music Drives ;;
    radarr|sonarr) mine config; theirs Media/Movies Media/Shows Drives ;;
    adguard) hidden conf work ;;
    immich) mine thumbs encoded-video cache redis postgres; theirs "Media/Phone photos/thumbs" "Media/Phone photos/encoded-video" ;;
    paperless) mine data media export redis; theirs "Shared/Paperless inbox" ;;
    mealie|linkding) hidden data ;;
    kavita) mine config; theirs Media/Books Media/Comics ;;
    stirlingpdf) hidden configs storage ;;
    freshrss) hidden data extensions ;;
  esac
  [ -f "$dir/compose.yaml" ] || definition "$1" > "$dir/compose.yaml"   # never undoes changes you made to it
  local try
  for try in 1 2 3; do   # downloads sometimes break off
    if compose "$1" up -d; then break; fi
    [ "$try" -lt 3 ] || die "$title couldn't be downloaded or started. Check the internet connection and try again."
    sleep 10
  done
  case "$1" in adguard) lock_adguard ;; immich|mealie|kavita|radarr|sonarr|ombi|lidarr|prowlarr|audiomuse) claim "$1" ;; navidrome) [ -z "$user" ] || claim "$1" ;; esac
  printf '{"name": "%s", "port": %s}\n' "$title" "$port" > "$dir/duskbox.json"   # lets the TV's Server page show it
  case "$1" in radarr|sonarr|ombi|lidarr|prowlarr|qbittorrent) connect ;;
    audiomuse) patiently claim_audiomuse && suggest_music || echo "It couldn't be connected to Navidrome completely. Add it again in a few minutes to retry." ;; esac
  echo
  echo "$title is starting. Open http://$(hostname -I | cut -d' ' -f1):$port in a minute."
  if [ "$1" = adguard ]; then
    echo "Sign in as duskbox with the password $(cat "$dir/password")"
    echo "To use it, set your router's DNS server to $(address), and have the router always give this PC that address."
    echo "While this PC is off, devices that use it have no internet. To undo it, set the router's DNS back to automatic."
  elif [ "$1" = syncthing ]; then
    echo "Only this PC can open its settings: go to http://127.0.0.1:$port in the browser on the TV."
  elif [ "$1" = seerr ]; then
    echo "Choose Jellyfin, with the address jellyfin and port 8096, and sign in with your Jellyfin name and password."
    echo "Do it soon: whoever does this first is in charge of it."
  elif [ -n "$user" ]; then
    echo "Sign in as $user with the password $(cat "$dir/password")"
    [ -z "$tip" ] || echo "$tip"
  else
    echo "Do it soon: whoever opens it first chooses its password."
  fi
}

list() {
  local n title port what user tip
  for n in "${names[@]}"; do
    about "$n"
    if [ -f "$root/$n/duskbox.json" ]; then printf '  %-15s installed, port %s\n' "$n" "$port"; else printf '  %-15s %s\n' "$n" "$what"; fi
  done
}

json() {
  local n title port what user tip up more sep=""
  printf '['
  for n in "${names[@]}"; do
    about "$n"
    up=false; [ ! -f "$root/$n/duskbox.json" ] || up=true
    more=""
    if [ "$n" = adguard ] && [ -f "$root/adguard/password" ]; then more=", \"password\": \"$(cat "$root/adguard/password")\", \"address\": \"$(address)\""; fi
    if [ -n "$user" ]; then more=", \"user\": \"$user\", \"tip\": \"$tip\""; fi
    if [ -n "$user" ] && [ "$up" = true ]; then more+=", \"password\": \"$(cat "$root/$n/password")\""; fi
    if [ "$n" = syncthing ]; then more=', "local": true'; fi
    printf '%s{"id": "%s", "name": "%s", "sub": "%s", "port": %s, "installed": %s%s}' "$sep" "$n" "$title" "${what^}" "$port" "$up" "$more"
    sep=", "
  done
  echo ']'
}

# What own.sh started, for the TV. It can only look, and stop or start what is there: adding something needs a terminal and a password
programs() {
  local d n id state sep=""
  printf '['
  for d in "$root"/*/own; do
    n=$(basename "$(dirname "$d")")
    if [ ! -f "$d" ] || ! [[ "$n" =~ ^[a-z][a-z0-9-]{1,19}$ ]]; then continue; fi
    state=stopped
    for id in $(compose "$n" ps -aq 2>/dev/null); do   # the worst of its containers counts
      case "$(docker inspect -f '{{.State.Status}}' "$id" 2>/dev/null)" in
        restarting) state=failing; break ;;
        running) state=running ;;
      esac
    done
    printf '%s{"id": "%s", "state": "%s", "port": %s}' "$sep" "$n" "$state" "$(grep -oP '^port=\K[0-9]+$' "$d" || echo 0)"
    sep=", "
  done
  echo ']'
}
program() {   # start, stop, restart or log, and its name
  [[ "${2:-}" =~ ^[a-z][a-z0-9-]{1,19}$ ]] && [ -f "$root/$2/own" ] || die "There is no such program."
  case "$1" in
    start) compose "$2" up -d ;;
    stop) compose "$2" stop ;;
    restart) compose "$2" restart ;;
    log) compose "$2" logs --no-color --no-log-prefix --tail 40 2>&1 | tail -c 6000 ;;
    *) die "Use start, stop, restart or log." ;;
  esac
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
    programs) programs ;;
    program) program "${2:-}" "${3:-}" ;;
    add) add "${2:?Which one? See: bash apps.sh list}" ;;
    tailscale) tailscale_ "${2:-on}" ;;
    remove)
      about "${2:?Which one? See: bash apps.sh list}"
      if [ "$2" = cockpit ]; then systemctl disable --now cockpit.socket; systemctl stop cockpit
      else
        [ -f "$root/$2/compose.yaml" ] || die "$2 isn't installed."
        compose "$2" down
      fi
      rm -f -- "${root:?}/${2:?}/duskbox.json"
      echo "Stopped. Its data is still in $root/$2." ;;
    update)
      for n in "$root"/*/compose.yaml; do
        # One that was removed keeps its file, and must not come back. Programs from own.sh are updated there
        if [ ! -f "$n" ] || [ ! -f "$(dirname "$n")/duskbox.json" ] || [ -f "$(dirname "$n")/own" ]; then continue; fi
        n=$(basename "$(dirname "$n")")
        if [ -z "${2:-}" ] || [ "$2" = "$n" ]; then echo "== $n"; compose "$n" pull; compose "$n" up -d; fi
      done ;;
    *) sed -n '2,7p' "$0" ;;
  esac
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
