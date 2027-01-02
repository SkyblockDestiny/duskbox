#!/usr/bin/env bash
# Turns a minimal Debian 13 install into the Duskbox PC. Safe to run again, for example to update.
#   ./install.sh            everything. Asks a few questions first, then works by itself
#   ./install.sh --yes      everything, without asking anything, and with all output on the screen
#   ./install.sh --ui-only  only update the TV interface (add --no-root to do it without sudo, as the in-app updater does)
set -Eeuo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
app="$HOME/.local/share/duskbox"
log="$HOME/duskbox-install.log"
# shellcheck disable=SC2088  # the ~ is only shown
if [ "$here" = "$HOME/duskbox" ]; then folder="~/duskbox"; else folder="\"$here\""; fi   # short, because people type it over
unfinished="$HOME/.config/duskbox-unfinished"   # there while a setup hasn't reached its end, so the first sign-in offers it again
quiet="" screen=1 level=0 changing="" doing="" notes="" spinner="" awake=""
say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { trap - ERR; echo "$*" >&2; exit 1; }
warn() { echo "WARNING: $*"; notes+="  - $*"$'\n'; }   # goes by in the log, and is shown again at the end
fetch() { curl -fsSL --connect-timeout 20 --retry 4 --retry-all-errors --speed-limit 500 --speed-time 90 "$@"; }   # gives up instead of hanging
again() {   # tries something up to three times, for downloads that break off
  local try
  for try in 1 2 3; do
    if "$@"; then return 0; fi
    [ "$try" = 3 ] || { echo "That didn't work. Trying again soon."; sleep $((try * 10)); }
  done
  return 1
}
# Never asks anything: settings files that were changed by hand stay as they are, and it waits if Debian is updating itself
apt_get() {
  sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" APT_LISTCHANGES_FRONTEND=none apt-get -o DPkg::Lock::Timeout=600 -o Acquire::Retries=5 \
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$@"
}
apt_install() { apt_get install -y --no-install-recommends ${SIMULATE:+--simulate} "$@"; }

# ---------- what a person sees ----------
tidy() {   # on every way out
  trap - ERR
  stop_spinner
  if [ -n "$awake" ]; then kill "$awake" 2>/dev/null || true; fi
  if [ -t 0 ]; then stty echo || true; fi   # in case it stopped while a password was typed
}
trouble() {   # exit code, line. Something failed: say what, and what to do about it
  trap - ERR
  [ "$BASH_SUBSHELL" -le "$level" ] || exit "$1"   # the main script tells it, once
  if [ -z "$quiet" ]; then
    printf '\nStopped at line %s. Fix the problem above and run this again; finished steps are safe to repeat.\n' "$2" >&2
    exit "$1"
  fi
  local why="Something on the way didn't work. Often it's a download that broke off, and
  trying once more is enough."
  echo "Stopped at line $2 with code $1, during: $doing"
  stop_spinner
  if ! online; then why="The internet connection isn't working. Check the cable or Wi-Fi first."
  elif [ "$(free_gb /var)" -lt 2 ]; then why="The drive is full. Remove something big first."; fi
  cat >&"$screen" <<S

  PROBLEM: "$doing" didn't finish.

  $why

  What to do: type this and press Enter. It continues safely, and what is
  already installed isn't downloaded again.

    bash $folder/install.sh

  If it stops at the same place again, the reason is at the end of this file:

    tail -n 30 ~/duskbox-install.log
S
  exit "$1"
}
interrupted() {
  trap - ERR INT
  if [ -n "$changing" ]; then printf '\n\n  Stopped. To continue later, type: bash %s/install.sh\n' "$folder" >&"$screen"
  else printf '\n\n  Stopped. Nothing was changed.\n' >&"$screen"; fi
  exit 130
}
trap 'trouble $? $LINENO' ERR

clock() { if [ "$1" -lt 60 ]; then echo "$1 s"; else echo "$(($1 / 60)) min $(($1 % 60)) s"; fi; }
stop_spinner() {
  [ -n "$spinner" ] || return 0
  kill "$spinner" 2>/dev/null || true
  wait "$spinner" 2>/dev/null || true
  spinner=""
  printf '\r\033[K' >&"$screen"
}
start_spinner() {   # moves once a second, to show that the PC is still busy
  [ -t "$screen" ] || return 0
  ( trap - ERR EXIT INT; set +e
    marks='|/-\' at=0
    while kill -0 $$ 2>/dev/null; do
      printf '\r  %s  Working, %s so far ' "${marks:$((at % 4)):1}" "$(clock "$at")" >&"$screen"
      at=$((at + 1)); sleep 1
    done ) 2>/dev/null &
  spinner=$!
}
step() {   # title, a note or nothing, then what to run
  local began=$SECONDS note=$2
  now=$((now + 1)) doing=$1
  shift 2
  if [ -z "$quiet" ]; then say "Step $now of $steps: $doing"; "$@"; return; fi
  printf '\n%sStep %s of %s: %s%s\n' "$bold" "$now" "$steps" "$doing" "$plain" >&"$screen"
  if [ -n "$note" ]; then printf '  %s\n' "$note" >&"$screen"; fi
  printf '\n===== Step %s: %s, %s\n' "$now" "$doing" "$(date)" >> "$log"
  start_spinner
  "$@" >> "$log" 2>&1 </dev/null
  stop_spinner
  printf '  Done in %s.\n' "$(clock $((SECONDS - began)))" >&"$screen"
}

hear() { IFS= read -r reply || die "
  No answer came in, so the setup stopped. Run it again and answer
  with the keyboard."; }
ask_yes() {   # question, yes or no for just Enter. Leaves yes or no in $answer
  while :; do
    printf '  %s Type y or n (Enter = %s): ' "$1" "$2"
    hear
    case "$(printf %s "$reply" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]')" in
      "") answer=$2; return ;;
      y | yes) answer=yes; return ;;
      n | no) answer=no; return ;;
    esac
    echo "  That wasn't clear. Type the letter y for yes or n for no, then press Enter."
  done
}
question() { asked=$((asked + 1)); printf '\n%sQuestion %s of %s: %s%s\n' "$bold" "$asked" "$questions" "$1" "$plain"; }

# ---------- checks before anything else ----------
check_system() {
  [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not as root and without sudo.
It asks for your password when needed."
  command -v sudo >/dev/null || die "$(no_sudo)"
  . /etc/os-release
  [ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 13 ] || die "Duskbox needs Debian 13. This PC has ${PRETTY_NAME:-something else}.
Nothing was changed."
  [ "$(dpkg --print-architecture)" = amd64 ] || die "Duskbox needs a normal 64-bit PC with an Intel or AMD processor.
Nothing was changed."
}
no_sudo() {
  cat <<S
Your user "$USER" may not install things yet. To allow it, type these lines
one at a time. The first asks for the root password from installing Debian.

  su -
  apt install sudo && adduser $USER sudo
  reboot

Then sign in and start the setup again.
S
}
free_gb() { df -Pk "$1" | awk 'NR == 2 { print int($4 / 1048576) }'; }
check_space() {
  local need=20 have
  if [ -f "$unfinished" ] || [ -f "$app/server.py" ]; then need=5; fi   # most of it is there already
  have=$(free_gb /var)
  [ "$have" -ge "$need" ] || die "
  There isn't enough free space: Duskbox needs about $need GB and this PC has $have GB
  left. Free some space or use a bigger drive, then run this again.
  Nothing was changed."
}
nvidia_card() {
  local card
  for card in /sys/bus/pci/devices/*; do
    case "$(cat "$card/class" 2>/dev/null) $(cat "$card/vendor" 2>/dev/null)" in 0x03*" 0x10de") return 0 ;; esac
  done
  return 1
}
old_nvidia_card() {   # true if every NVIDIA card is from before Turing (GTX 16, RTX 20), whose numbers start at 1e02
  local card id old=""
  for card in "${DUSKBOX_SYS:-/sys}"/bus/pci/devices/*; do
    case "$(cat "$card/class" 2>/dev/null) $(cat "$card/vendor" 2>/dev/null)" in 0x03*" 0x10de") ;; *) continue ;; esac
    id=$(cat "$card/device" 2>/dev/null) || return 1
    [[ $id =~ ^0x[0-9a-fA-F]{4}$ ]] && [ $((id)) -lt $((0x1e00)) ] || return 1
    old=1
  done
  [ -n "$old" ]
}
secure_boot() { [ "$(od -An -tu1 /sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c 2>/dev/null | awk 'NR == 1 { print $5 }')" = 1 ]; }
online() { timeout 8 bash -c ': </dev/tcp/deb.debian.org/80' 2>/dev/null; }
wait_for_internet() {   # also used by iso/firstrun.sh. Explains how to connect until it works
  local try reply
  for try in 1 2 3; do if online; then return; fi; [ "$try" = 3 ] || sleep 3; done   # it may still be connecting
  [ -z "${unattended:-}" ] || die "There is no internet connection."
  while :; do
    printf '\n  This PC has no internet yet, and the setup needs it.\n\n'
    printf '  With a cable (easiest): plug it into the PC and your router, wait 10 seconds,\n  then press Enter.\n\n'
    if command -v nmtui >/dev/null; then
      printf '  With Wi-Fi: type w and press Enter. In the list, use the arrow keys to choose\n  your network, press Enter and type its password. Then choose Back.\n\n'
    else printf "  Wi-Fi can't be set up from here on this PC, so use a cable for now.\n\n"; fi
    printf '  To stop for now, type q and press Enter.\n\n  Your choice (Enter = try again): '
    hear
    case "$reply" in
      [Ww]*) if command -v nmtui >/dev/null; then sudo -p "  The password you sign in with (nothing shows while you type): " nmtui connect || true; fi ;;
      [Qq]*) die "  Stopped. Nothing was changed." ;;
    esac
    echo "  Checking the connection..."
    for try in 1 2 3; do if online; then echo "  Connected."; return; fi; [ "$try" = 3 ] || sleep 3; done
  done
}
get_permission() {   # once, and kept until the end, so it can't stop halfway to ask for a password nobody sees
  sudo -p "  The password you sign in with (nothing shows while you type): " true || {
    if id -nG | grep -qw sudo; then die "
  That password wasn't accepted. It's the one you sign in to this PC with.
  Nothing was changed. Run this again to retry."
    else die "$(no_sudo)"; fi; }
  ( trap - ERR EXIT INT; while kill -0 $$ && sudo -n true; do sleep 50; done ) >/dev/null 2>&1 3>&- </dev/null &
  awake=$!
  disown "$awake"   # or bash mentions its end
}

# ---------- the installation itself ----------
install_base() {
  say "Desktop, sound and Bluetooth (minimal set)"
  # apt refuses two entries for one server with different Signed-By values, so copy what Debian's own entry has
  local signed
  signed=$(find /etc/apt/sources.list.d -name '*.sources' ! -name duskbox.sources \
    -exec grep -q 'deb.debian.org/debian/*$' {} \; -exec grep -hi -m1 '^Signed-By: */' {} \; | head -n1) || true
  sudo tee /etc/apt/sources.list.d/duskbox.sources >/dev/null <<S
Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie trixie-updates
Components: contrib non-free non-free-firmware
$signed
S
  sudo dpkg --add-architecture i386
  # In case an earlier try was cut off halfway through a package
  sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" dpkg --force-confdef --force-confold --configure -a
  apt_get update
  apt_install --fix-broken
  apt_get full-upgrade -y
  apt_install ca-certificates curl git iw udisks2 openssh-server unattended-upgrades gnupg pciutils mokutil \
    linux-headers-amd64 amd64-microcode firmware-amd-graphics firmware-misc-nonfree mesa-va-drivers mesa-vulkan-drivers \
    plasma-desktop plasma-workspace kwin-wayland xwayland sddm sddm-theme-breeze kde-config-sddm systemsettings kscreen \
    libkscreen-bin libkf6config-bin powerdevil plasma-pa plasma-nm bluedevil bluez pipewire-audio wireplumber xdg-desktop-portal-kde \
    konsole dolphin kio-extras fonts-inter fonts-noto-core fonts-noto-color-emoji \
    openssl python3 python3-evdev playerctl pulseaudio-utils qrencode steam-devices flatpak mpv
}

install_nvidia() {
  lspci | grep -Ei 'vga|3d' | grep -qi nvidia || { say "No NVIDIA card found, skipping its driver"; return; }
  say "NVIDIA driver, from NVIDIA's Debian repository"
  if [ ! -f /usr/share/keyrings/cuda-archive-keyring.gpg ]; then
    local tmp; tmp=$(mktemp -d)
    fetch -o "$tmp/keyring.deb" https://developer.download.nvidia.com/compute/cuda/repos/debian13/x86_64/cuda-keyring_1.1-1_all.deb
    sudo dpkg -i "$tmp/keyring.deb"
    rm -r "$tmp"
  fi
  apt_get update
  apt_install nvidia-driver-pinning-595   # stay on one driver series, so updates bring no surprises
  apt_install nvidia-open nvidia-driver-libs:i386
  if mokutil --sb-state 2>/dev/null | grep -qi enabled; then
    warn "Secure Boot is on, so the graphics driver won't load and the TV may stay black. Turn Secure Boot off in the PC's BIOS."
  fi
}

install_apps() { install_chrome; install_games; install_media; }
install_chrome() {
  say "Google Chrome (needed for Netflix and the home screen)"
  if ! command -v google-chrome-stable >/dev/null; then
    local tmp; tmp=$(mktemp -d); chmod 755 "$tmp"
    fetch -o "$tmp/chrome.deb" https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
    apt_install "$tmp/chrome.deb"
    rm -r "$tmp"
  fi
}
install_games() {
  say "Epic Games Launcher (Epic's own Linux version, still a preview)"
  if ! command -v EpicGamesLauncher >/dev/null; then   # it updates itself after this
    local tmp; tmp=$(mktemp -d); chmod 755 "$tmp"
    if fetch -o "$tmp/epic.deb" https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.deb; then
      apt_install "$tmp/epic.deb" || warn "The Epic Games Launcher didn't install. Everything else still works."
    else
      warn "The Epic Games Launcher couldn't be downloaded. Run this setup again later to retry."
    fi
    rm -r "$tmp"
  fi
  say "MangoHud, which can show the frame rate in games"   # only works once it is turned on in Settings. i386 is for older games
  apt_install mangohud mangohud:i386 || warn "MangoHud, which shows the frame rate in games, didn't install. Everything else still works."
  install_windows
  if [ "${steam:-yes}" = no ]; then return; fi
  say "Steam"   # Debian's package asks nothing. Steam itself shows Valve's agreement when you make an account
  apt_install steam-installer
}
install_windows() {   # for Windows games that don't come from Steam, which brings a Proton of its own
  say "Wine and Proton, for Windows games and programs"
  local tmp ge=GE-Proton11-20 umu=https://github.com/Open-Wine-Components/umu-launcher/releases/download/1.4.4
  apt_install wine wine32:i386 winetricks kdialog || warn "Wine didn't install. Everything else still works. Run this setup again later to retry."
  tmp=$(mktemp -d); chmod 755 "$tmp"
  # umu starts Proton without Steam. Exactly these files, whatever happens on their pages
  if fetch -o "$tmp/umu.deb" "$umu/umu-launcher_1.4.4-1_all_debian-13.deb" && fetch -o "$tmp/python3-umu.deb" "$umu/python3-umu-launcher_1.4.4-1_amd64_debian-13.deb" &&
    printf '%s\n' "11a22c8125787e861355bf93953783f61420840fae6e9c0fd43c28dc01e0a947  $tmp/umu.deb" "602c4ac7210a54b835530f927b10c2781e51e294b1cf46448006e48fae66f232  $tmp/python3-umu.deb" | sha256sum -c --quiet &&
    apt_install "$tmp/umu.deb" "$tmp/python3-umu.deb" && proton "$tmp" "$ge"; then
    sudo install -m755 "$here/duskbox-windows" /usr/local/bin/duskbox-windows
    mkdir -p "$HOME/Shared/Windows games" "$HOME/.local/share/applications"
    printf '%s\n' "[Desktop Entry]" Type=Application "Name=Windows program" "Exec=duskbox-windows --ask %f" Icon=wine NoDisplay=true \
      "MimeType=application/x-ms-dos-executable;application/x-msdownload;application/vnd.microsoft.portable-executable;application/x-msi;" > "$HOME/.local/share/applications/duskbox-windows.desktop"
    if [ -z "${SIMULATE:-}" ]; then
      xdg-mime default duskbox-windows.desktop application/x-ms-dos-executable application/x-msdownload application/vnd.microsoft.portable-executable application/x-msi || true
      timeout 900 duskbox-windows --prepare </dev/null || echo "The first Windows game will prepare itself."
    fi
  else warn "Proton for Windows games outside Steam didn't install. Everything else still works. Run this setup again later to retry."; fi
  rm -r "$tmp"
}
proton() {   # FOLDER VERSION. Steam finds it too, under a game's Properties > Compatibility
  if [ -n "${SIMULATE:-}" ] || [ -x "/opt/duskbox/$2/proton" ]; then return 0; fi
  fetch -o "$1/proton.tar.gz" "https://github.com/GloriousEggroll/proton-ge-custom/releases/download/$2/$2-x86_64.tar.gz" &&
    echo "8cc9094e25aebf227393b50ebcc4810758f45b39c7361031a063e0c4f91d718b38d1738abbadf52cfd5e0efa50bbaedb349e360b05c4d6ed7f493d5af1a08e0f  $1/proton.tar.gz" | sha512sum -c --quiet || return 1
  sudo rm -rf /opt/duskbox/unpacking && sudo mkdir -p /opt/duskbox/unpacking /usr/share/steam/compatibilitytools.d &&
    sudo tar -xzf "$1/proton.tar.gz" -C /opt/duskbox/unpacking --strip-components=1 --no-same-owner && sudo mv -T /opt/duskbox/unpacking "/opt/duskbox/$2" &&
    sudo ln -sfn "/opt/duskbox/$2" /opt/duskbox/proton && sudo ln -sfn "/opt/duskbox/$2" "/usr/share/steam/compatibilitytools.d/$2"
}
install_media() {
  say "AirPlay"   # avahi is how iPhones and Macs find it
  apt_install uxplay gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav gstreamer1.0-gl avahi-daemon
  say "Jellyfin, YouTube, RetroArch and FCast apps"
  again sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  local app
  for app in org.jellyfin.JellyfinDesktop rocks.shy.VacuumTube org.libretro.RetroArch org.fcast.Receiver; do   # one that is missing doesn't stop the rest
    if flatpak info "$app" >/dev/null 2>&1 || again sudo flatpak install -y --noninteractive flathub "$app"; then continue; fi
    online || return 1
    warn "The app ${app##*.} didn't install. Everything else still works. Run this setup again later to retry."
  done
}

install_claude() {   # the app and Claude Code, from Anthropic's own Debian packages. Each person signs in with their own account
  say "Claude, the app and Claude Code"
  local key=/usr/share/keyrings/anthropic-archive-keyring.asc list=/etc/apt/sources.list.d tmp
  tmp=$(mktemp)
  if fetch -o "$tmp" https://downloads.claude.ai/claude-desktop/key.asc &&
    [ "$(gpg --show-keys --with-colons "$tmp" 2>/dev/null | awk -F: '$1 == "fpr" { print $10; exit }')" = 31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE ]; then
    sudo install -m644 "$tmp" "$key"
    echo "deb [arch=amd64 signed-by=$key] https://downloads.claude.ai/claude-desktop/apt/stable stable main" | sudo tee "$list/claude-desktop.list" >/dev/null
    echo "deb [arch=amd64 signed-by=$key] https://downloads.claude.ai/claude-code/apt/stable stable main" | sudo tee "$list/claude-code.list" >/dev/null
    printf 'CLAUDE_DESKTOP_ADD_REPO="false"\n' | sudo tee /etc/default/claude-desktop >/dev/null   # it is there already
    # They don't update themselves on Linux, so Debian does it together with its security updates
    printf 'Unattended-Upgrade::Origins-Pattern:: "origin=Anthropic";\n' | sudo tee /etc/apt/apt.conf.d/52duskbox-claude >/dev/null
    # kwallet6 keeps the sign-in
    if apt_get update && apt_install claude-desktop claude-code kwallet6; then rm "$tmp"; return; fi
    sudo rm -f "$list/claude-desktop.list" "$list/claude-code.list"   # a broken source would get in the way of every other update
  fi
  rm -f "$tmp"
  warn "Claude didn't install. Everything else still works. Run this setup again later to retry."
}

install_server() {
  say "Jellyfin server"
  apt_install docker.io docker-cli docker-compose
  local dir="$HOME/server/jellyfin"
  mkdir -p "$dir/config" "$dir/cache" "$HOME/Media/Movies" "$HOME/Media/Shows" "$HOME/Media/Music" "$HOME/Drives"
  if [ ! -f "$dir/compose.yaml" ]; then
    cat > "$dir/compose.yaml" <<S
services:
  jellyfin:
    image: jellyfin/jellyfin:latest
    container_name: jellyfin
    user: "$(id -u):$(id -g)"
    group_add: ["$(getent group render | cut -d: -f3)", "$(getent group video | cut -d: -f3)"]
    ports: ["8096:8096"]
    volumes:
      - ./config:/config
      - ./cache:/cache
      - $HOME/Media:/media:ro
      - $HOME/Drives:/drives:ro,rslave   # drives added with nas.sh
    devices: ["/dev/dri:/dev/dri"]
    restart: unless-stopped
S
  fi
  again sudo docker compose -f "$dir/compose.yaml" up -d ||
    warn "Jellyfin didn't start. Restart the PC and run this setup again."
}
# Small root-owned tools the TV may run without a password: server apps from apps.sh's list, the browser's ad blocker, drives and people, the home page, and updating these tools
tv_tools() {
  local first="" rule
  [ -f /usr/local/sbin/duskbox-adblock ] || first=1
  sudo install -m755 "$here/apps.sh" /usr/local/sbin/duskbox-apps
  sudo install -m755 "$here/adblock.sh" /usr/local/sbin/duskbox-adblock
  if [ -n "$first" ] || [ "$(/usr/local/sbin/duskbox-adblock status)" = on ]; then sudo /usr/local/sbin/duskbox-adblock on; fi   # stays off if you turned it off
  sudo install -m755 "$here/backup.sh" /usr/local/sbin/duskbox-backup   # does nothing until backups are set up
  sudo install -m755 "$here/nas-tool" /usr/local/sbin/duskbox-storage   # drives, people and file sharing
  sudo install -m755 "$here/nas-care" /usr/local/sbin/duskbox-care
  sudo install -Dm644 "$here/homepage.html" /usr/local/lib/duskbox/homepage.html
  sudo install -m755 "$here/homepage.py" /usr/local/sbin/duskbox-homepage   # the page for phones and computers at home, off until turned on
  if [ "$(/usr/local/sbin/duskbox-homepage status)" != off ]; then sudo /usr/local/sbin/duskbox-homepage on || warn "The home page didn't start. Turn it on again in Settings on the TV."; fi
  sudo install -m755 "$here/root-update" /usr/local/sbin/duskbox-root-update   # keeps these tools up to date too
  rule=$(mktemp)
  echo "$USER ALL=(root) NOPASSWD: /usr/local/sbin/duskbox-apps, /usr/local/sbin/duskbox-adblock, /usr/local/sbin/duskbox-storage, /usr/local/sbin/duskbox-homepage on, /usr/local/sbin/duskbox-homepage off, /usr/local/sbin/duskbox-root-update \"\"" > "$rule"
  sudo visudo -cqf "$rule" && sudo install -m440 "$rule" /etc/sudoers.d/duskbox-apps
  rm "$rule"
}

install_remote() {
  say "Remote access: Tailscale and Sunshine"
  local url tmp
  tmp=$(mktemp)
  fetch -o "$tmp" https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg
  sudo install -m644 "$tmp" /usr/share/keyrings/tailscale-archive-keyring.gpg
  rm "$tmp"
  echo "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] https://pkgs.tailscale.com/stable/debian trixie main" |
    sudo tee /etc/apt/sources.list.d/tailscale.list >/dev/null
  apt_get update
  apt_install tailscale
  url=$(fetch https://api.github.com/repos/LizardByte/Sunshine/releases/latest |
    grep -o 'https://[^"]*debiantrixie_amd64\.deb' | head -n1) || true
  if [ -n "$url" ]; then
    tmp=$(mktemp -d); chmod 755 "$tmp"
    if fetch -o "$tmp/sunshine.deb" "$url" && apt_install "$tmp/sunshine.deb"; then
      systemctl --user enable app-dev.lizardbyte.app.Sunshine.service || warn "Sunshine, for playing on other devices, couldn't be set to start on its own."
    else warn "Sunshine, for playing on other devices, didn't install. Everything else still works. Run this setup again later to retry."; fi
    rm -r "$tmp"
  else
    warn "Sunshine, for playing on other devices, couldn't be found and was skipped. Everything else still works."
  fi
}

install_ui() {
  say "TV interface"
  mkdir -p "$app" "$HOME/.config/duskbox" "$HOME/.config/systemd/user" "$HOME/.local/share/applications" "$HOME/Desktop" "$HOME/Pictures/Duskbox"
  local f name keep=" source version "
  for f in "$here"/*.{py,html,js,json,svg}; do
    name=$(basename "$f")
    case "$name" in test_*) continue ;; esac
    install -m644 "$f" "$app/$name.new"
    # A power cut must never leave half of this one, because it is what repairs an update that was cut off
    if [ "$name" = server.py ]; then sync "$app/$name.new"; fi
    mv -f "$app/$name.new" "$app/$name"
    keep+="$name "
  done
  install -m755 "$here/duskbox" "$app/duskbox"   # the terminal command
  keep+="duskbox "
  mkdir -p "$HOME/.local/bin"   # Debian looks for commands here from the next sign-in on
  ln -sf "$app/duskbox" "$HOME/.local/bin/duskbox"
  if [ -d "$here/icons" ]; then
    mkdir -p "$app/icons"
    install -m644 "$here"/icons/* "$app/icons/"
  fi
  rm -rf "$app/languages"   # also takes out the ones that this version no longer has
  mkdir -p "$app/languages"
  install -m644 "$here"/languages/*.json "$app/languages/"
  for f in "$app"/*; do   # files that this version no longer has
    if [ -f "$f" ] && [[ "$keep" != *" $(basename "$f") "* ]]; then rm -- "$f"; fi
  done
  # The in-app updater needs to know where this copy came from, and which version it is
  echo "$here" > "$app/source"
  git -C "$here" rev-parse HEAD > "$app/version" 2>/dev/null || rm -f "$app/version"
  # The controller extension for streaming sites, installed through Chrome's own policy system
  local ext="$HOME/.local/share/duskbox-data/controller"
  python3 "$here/controller/build.py" "$ext" >/dev/null
  if [ -z "${no_root:-}" ]; then tv_tools; fi
  # The policy only names the extension, which keeps its id, so updates without sudo can leave it alone
  if [ -z "${no_root:-}" ]; then sudo install -Dm644 "$ext/policy.json" /etc/opt/chrome/policies/managed/duskbox.json; fi
  cat > "$HOME/.config/systemd/user/duskbox.service" <<S
[Unit]
Description=Duskbox
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=/usr/bin/python3 $app/server.py
Restart=always
RestartSec=3

[Install]
WantedBy=graphical-session.target
S
  systemctl --user daemon-reload
  systemctl --user enable duskbox.service
  # A desktop icon and a Meta+H shortcut that go back to the home screen
  cat > "$HOME/.local/share/applications/duskbox-go.desktop" <<S
[Desktop Entry]
Type=Application
Name=Duskbox
Icon=$app/logo.svg
Exec=/usr/bin/python3 $app/server.py home
X-KDE-Shortcuts=Meta+H
S
  install -m755 "$HOME/.local/share/applications/duskbox-go.desktop" "$HOME/Desktop/"
  kwriteconfig6 --file kglobalshortcutsrc --group services --group duskbox-go.desktop --key _launch "Meta+H"
  # Set up by hand, so there is no update left to repair. The in-app updater still needs its note until it has tried the new version
  if [ -z "${no_root:-}" ]; then rm -f "$HOME/.local/share/duskbox-data/installing"; fi
  if systemctl --user is-active -q duskbox.service; then
    echo "The new version loads the next time the PC restarts, so open apps aren't interrupted."
  fi
}

configure_system() {
  say "Start on boot, never sleep, no lock screen"
  sudo mkdir -p /etc/sddm.conf.d
  printf '[Autologin]\nUser=%s\nSession=plasma\n' "$USER" | sudo tee /etc/sddm.conf.d/duskbox.conf >/dev/null
  sudo systemctl set-default graphical.target
  sudo systemctl enable sddm
  # Wi-Fi power saving adds stutter to game streaming, and this PC isn't on a battery
  echo 'ACTION=="add", SUBSYSTEM=="net", KERNEL=="wl*", RUN+="/usr/sbin/iw dev $name set power_save off"' |
    sudo tee /etc/udev/rules.d/70-duskbox-wifi.rules >/dev/null
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
  kwriteconfig6 --file kscreenlockerrc --group Daemon --key Autolock false
  kwriteconfig6 --file kscreenlockerrc --group Daemon --key LockOnResume false
  kwriteconfig6 --file powerdevilrc --group AC --group Display --key TurnOffDisplayWhenIdle false
  kwriteconfig6 --file powerdevilrc --group AC --group Display --key DimDisplayWhenIdle false
  kwriteconfig6 --file powerdevilrc --group AC --group SuspendAndShutdown --key AutoSuspendAction 0
  kwriteconfig6 --file baloofilerc --group "Basic Settings" --key Indexing-Enabled false   # saves CPU and disk
  # Security updates install themselves; restarts are left to you
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' |
    sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null
}

jellyfin_ready() { curl -s -m 5 http://127.0.0.1:8096/System/Info/Public 2>/dev/null | grep -q '"StartupWizardCompleted":true'; }
films_server() {
  install_server
  [ -n "$films" ] || return 0
  # Straight away, before anyone else at home can open it and become its admin
  if printf '%s\n' "$films" | python3 "$here/jellyfin-setup.py" "$USER"; then films_state=new
  else warn "The Jellyfin account wasn't made. See the list below for how to finish it."; fi
}
share_files() { printf '%s\n' "$files" | bash "$here/nas.sh" setup --password-stdin; }
add_machines() {
  [ -e /dev/kvm ] || warn "Virtual machines will be very slow until you turn on SVM (AMD) or VT-x (Intel) in the PC's BIOS."
  bash "$here/vm.sh" setup
}
add_apps() {   # the ones that were chosen. One that fails doesn't stop the rest
  local app
  for app in $apps; do
    add_app "$app" || warn "The app $app didn't install. Add it later on the TV, under Get apps."
  done
}
add_app() { bash "$here/apps.sh" add "$1"; }
address() { ip -4 route get 192.0.2.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n1; }

ask_everything() {
  local password=""
  cat <<S

${bold}Welcome to Duskbox${plain}

  This turns this PC into a TV box and home server. It is meant for a PC with a
  fresh Debian 13, not one you already use for something else.

  First come $questions short questions. For each one, type your answer and press Enter.
  Pressing only Enter picks the suggested answer. Nothing changes until you
  say so at the end. To stop, hold Ctrl and press C.
S
  question "Shared folders"
  printf "  Lets phones and computers at home open and save files on this PC. It gets a\n  password, so only people you tell it to can get in.\n\n"
  ask_yes "Share folders at home?" yes
  if [ "$answer" = yes ]; then echo; ask_password "the shared folders" || exit 1; files=$password; fi

  if [ "$films_state" != old ]; then
    question "Films and shows"
    printf '  Jellyfin plays your own films on the TV and your other devices. It gets an\n  account named "%s", which needs a password. Family who only open the shared\n  folders do not need to know this one.\n\n' "$USER"
    ask_yes "Install Jellyfin?" yes
    if [ "$answer" = no ]; then films_state=none; fi
  fi
  if [ -z "$films_state" ]; then
    answer=no
    if [ -n "$files" ]; then ask_yes "Use the same password as for the shared folders?" no; fi
    if [ "$answer" = yes ]; then films=$files; else echo; ask_password "Jellyfin" || exit 1; films=$password; fi
  fi

  question "Steam"
  printf "  Steam is a shop and player for PC games. To use it, you have to accept the\n  agreement of its maker, Valve. Steam shows it when you make an account.\n  To read it now, open this on your phone:\n  store.steampowered.com/subscriber_agreement\n\n"
  ask_yes "Install Steam?" yes
  steam=$answer

  question "Virtual machines"
  printf "  These let this PC run other systems, such as Windows, in a window. Most people\n  don't need them, and you can add them later.\n\n"
  ask_yes "Add virtual machines?" no
  machines=$answer

  question "More apps for your home"
  choose_apps
}

choose_apps() {   # leaves their names in $apps
  local name n line word title port what user tip all=()
  while read -r line; do all+=("$line"); done < <(source "$here/apps.sh"; for name in "${names[@]}"; do about "$name"; echo "$name|$title|$what"; done)
  printf "  These run in the background for every phone and computer at home. You can add\n  and remove them on the TV at any time, so choosing none is fine.\n\n"
  n=0
  for line in "${all[@]}"; do
    n=$((n + 1)); IFS='|' read -r name title what <<<"$line"
    printf '  %2s) %s: %s\n' "$n" "$title" "$what" | fold -s -w 78 | sed '2,$s/^/      /'
  done
  while :; do
    printf '\n  Type the numbers you want, with spaces between them (Enter = none): '
    hear
    apps=""
    for word in ${reply//,/ }; do
      if ! [[ "$word" =~ ^[0-9]{1,2}$ ]] || [ "$((10#$word))" -lt 1 ] || [ "$((10#$word))" -gt "$n" ]; then
        echo "  There is no app with the number $word. Try again."; continue 2
      fi
      name=${all[$((10#$word - 1))]%%|*}
      case " $apps " in *" $name "*) ;; *) apps+="${apps:+ }$name" ;; esac
    done
    return
  done
}

summary() {
  local shared='no' account="already set up, stays as it is" same="with its own password"
  if [ -n "$files" ]; then shared='yes. Name to sign in with: family'; fi
  if [ "$films" = "$files" ]; then same="same password as the shared folders"; fi
  if [ -z "$films_state" ]; then account="name $USER, $same"; fi
  if [ "$films_state" = none ]; then account="no Jellyfin"; fi
  cat <<S

${bold}Your choices${plain}
  Shared folders:     $shared
  Jellyfin account:   $account
  Steam:              $steam
  Virtual machines:   $machines
  More apps:          ${apps:-none}

${bold}Also good to know${plain}
  - You also get a desktop, Chrome, Epic Games, YouTube, RetroArch and
    tools to reach this PC from elsewhere.
  - When this PC turns on, it signs in as "$USER" by itself, with no password and
    no lock screen. Anyone who can use the TV can use your account.
  - It no longer goes to sleep by itself, so it can always serve your files.
  - It downloads a lot. On a slow connection this can take more than an hour.

S
  if old_nvidia_card; then   # comes first, because turning Secure Boot off wouldn't help such a card
    cat <<S
${bold}Stop here: your NVIDIA graphics card is too old${plain}
  Duskbox needs a GTX 16, an RTX 20 or newer. NVIDIA's driver that it installs
  doesn't work with older cards, such as a GTX 10. The TV would probably stay
  black, or the picture would be very slow.
  Type n below, put a newer card in this PC, then start the setup again.

S
  elif nvidia_card && secure_boot; then
    cat <<S
${bold}Fix this first: Secure Boot is on${plain}
  With it on, your NVIDIA graphics card won't work and the TV may stay black.
  Type n below, then: sudo reboot
  Tap Delete while the PC starts, turn Secure Boot off, save, and sign in again.

S
  fi
}

ending() {
  local at; at=$(address) || true
  at=${at:-$(hostname -I | cut -d' ' -f1)}
  if [ -n "$notes" ]; then printf '\n%sPlease check%s\n%s' "$bold" "$plain" "$notes"; fi
  cat <<S

${bold}It worked: Duskbox is installed.${plain}

  This PC's address is $at   Write it down, you need it below.

${bold}What to do next, in this order${plain}
  1. Restart the PC. The home screen then opens on the TV by itself.
S
  if [ "$films_state" = none ]; then printf "  2. Without Jellyfin, there is nothing to do for films. Run this setup again to\n     add it later.\n"
  elif [ -n "$films_state" ]; then
    printf '  2. For films: on a phone or computer at home, open http://%s:8096\n     and sign in as %s with ' "$at" "$USER"
    if [ "$films_state" = new ]; then echo "the Jellyfin password you chose."; else echo "the Jellyfin password you already had."; fi
  else
    printf '  2. For films: right after the restart, on a phone or computer at home, open\n     http://%s:8096 and make an account. Do this soon, because\n     whoever opens it first is in charge of it.\n' "$at"
  fi
  if [ -n "$files" ]; then
    printf '  3. For your files, sign in as family with the password for the shared folders.\n     Windows: type \\\\%s in File Explorer, at the top\n     Mac: Finder > Go > Connect to Server > smb://%s\n' "$at" "$at"
  else echo "  3. To share folders later, type: bash $folder/nas.sh setup"; fi
  cat <<S
  4. Only if you want to reach this PC when you're away, on the TV:
     Settings > Away from home
  5. To back up your files every night to a second drive, on the TV:
     Settings > File sharing > Drives and people > Backups

${apps:+  The apps you chose show their address and password on the TV, under
  More apps > Get apps > For the server.

}  If anything seems off, type: duskbox doctor
S
}

main() {
  check_system
  local arg only="" no_root="" unattended=""
  for arg in "$@"; do
    case "$arg" in
      --ui-only) only=1 ;;
      --no-root) no_root=1 ;;
      --yes) unattended=1 ;;   # no questions, and without the optional parts
      *) die "Unknown option: $arg" ;;
    esac
  done
  if [ -n "$only" ]; then install_ui; exit; fi
  [ -z "$no_root" ] || die "--no-root only works together with --ui-only."

  local files="" films="" films_state="" steam=yes machines=no apps="" answer="" reply="" asked=0 questions=5 now=0 steps=10 bold="" plain="" run
  exec 3>&1
  screen=3 level=$BASH_SUBSHELL
  if [ -t 1 ]; then bold=$'\033[1m' plain=$'\033[0m'; fi
  trap tidy EXIT
  trap interrupted INT
  check_space
  wait_for_internet
  if jellyfin_ready; then films_state=old questions=4; fi   # a second run. Its password can't be chosen again here
  if [ -z "$unattended" ]; then
    source "$here/nas.sh"   # for ask_password
    ask_everything
    summary
    if old_nvidia_card || { nvidia_card && secure_boot; }; then ask_yes "Start the setup anyway?" no; else ask_yes "Start the setup now?" yes; fi
    [ "$answer" = yes ] || die "
  Nothing was changed. To start later, type: bash $folder/install.sh"
    printf '\n  This PC now needs your password once, to be allowed to install things. The\n  first time, Linux may show a short standard warning. That is normal.\n\n'
  fi
  get_permission
  export DEBIAN_FRONTEND=noninteractive   # packages use their standard answers instead of waiting for one
  changing=1
  mkdir -p "$(dirname "$unfinished")"; touch "$unfinished"
  if [ -z "$unattended" ]; then
    quiet=1
    (umask 077; touch "$log"); chmod 600 "$log"
    printf '\n  Thank you, that was everything. You can leave it alone now. If a step takes\n  long but the counter moves, it is still working. Keep the PC turned on.\n'
  fi
  if [ -n "$files" ]; then steps=$((steps + 1)); fi
  if [ "$machines" = yes ]; then steps=$((steps + 1)); fi
  if [ -n "$apps" ]; then steps=$((steps + 1)); fi
  if [ "$films_state" = none ]; then steps=$((steps - 1)); fi

  local big="This is a big download, so it can take a while."
  step "Desktop, sound and Bluetooth" "$big" install_base
  step "Graphics driver" "With an NVIDIA card this is a big download." install_nvidia
  step "Chrome, for streaming sites" "" install_chrome
  run="Steam and games"; if [ "$steam" = no ]; then run="Games"; fi
  step "$run" "$big" install_games
  step "Jellyfin, YouTube, retro games and casting" "$big" install_media
  if [ "$films_state" != none ]; then step "Film server" "$big" films_server; fi
  step "Claude" "" install_claude
  step "Reaching this PC from elsewhere" "" install_remote
  if [ -n "$files" ]; then step "Shared folders" "" share_files; fi
  if [ "$machines" = yes ]; then step "Virtual machines" "$big" add_machines; fi
  if [ -n "$apps" ]; then step "Your apps" "$big" add_apps; fi
  step "The TV home screen" "" install_ui
  step "Starting by itself" "" configure_system   # last, so the PC only signs in by itself once everything is there
  rm -f "$unfinished"
  quiet="" changing=""
  ending
  if [ -n "$unattended" ]; then return; fi
  echo
  ask_yes "Restart now?" yes
  if [ "$answer" = yes ]; then sudo systemctl reboot
  else printf '\n  When you are ready, type: sudo reboot\n'; fi
}
# Sourcing this file (as the GitHub check does) only loads the functions
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
