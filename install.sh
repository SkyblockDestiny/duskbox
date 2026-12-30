#!/usr/bin/env bash
# Turns a minimal Debian 13 install into the Duskbox PC. Safe to run again, for example to update.
#   ./install.sh            everything
#   ./install.sh --ui-only  only update the TV interface
set -Eeuo pipefail
trap 'echo; echo "Stopped at line $LINENO. Fix the problem above and run this again; finished steps are safe to repeat." >&2' ERR

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
app="$HOME/.local/share/duskbox"
say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { trap - ERR; echo "$*" >&2; exit 1; }
apt_install() { sudo DEBIAN_FRONTEND="${DEBIAN_FRONTEND:-readline}" apt-get install -y --no-install-recommends ${SIMULATE:+--simulate} "$@"; }

check_system() {
  [ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not root. It asks for your password when needed."
  command -v sudo >/dev/null || die "sudo is missing. As root run: apt install sudo && adduser $USER sudo   then log in again."
  . /etc/os-release
  [ "${ID:-}" = debian ] && [ "${VERSION_ID:-}" = 13 ] || die "This is made for Debian 13. This system is ${PRETTY_NAME:-unknown}."
  [ "$(dpkg --print-architecture)" = amd64 ] || die "This needs a 64-bit Intel or AMD PC."
}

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
  sudo apt-get update
  sudo apt-get full-upgrade -y
  apt_install ca-certificates curl openssh-server unattended-upgrades pciutils mokutil \
    linux-headers-amd64 amd64-microcode firmware-amd-graphics firmware-misc-nonfree mesa-va-drivers mesa-vulkan-drivers \
    plasma-desktop plasma-workspace kwin-wayland xwayland sddm sddm-theme-breeze kde-config-sddm systemsettings kscreen \
    libkscreen-bin libkf6config-bin powerdevil plasma-pa bluedevil bluez pipewire-audio wireplumber xdg-desktop-portal-kde \
    konsole dolphin kio-extras fonts-inter fonts-noto-core fonts-noto-color-emoji \
    openssl python3 python3-evdev playerctl pulseaudio-utils qrencode steam-devices flatpak mpv
}

install_nvidia() {
  lspci | grep -Ei 'vga|3d' | grep -qi nvidia || { say "No NVIDIA card found, skipping its driver"; return; }
  say "NVIDIA driver, from NVIDIA's Debian repository"
  if [ ! -f /usr/share/keyrings/cuda-archive-keyring.gpg ]; then
    local tmp; tmp=$(mktemp -d)
    curl -fsSL -o "$tmp/keyring.deb" https://developer.download.nvidia.com/compute/cuda/repos/debian13/x86_64/cuda-keyring_1.1-1_all.deb
    sudo dpkg -i "$tmp/keyring.deb"
    rm -r "$tmp"
  fi
  sudo apt-get update
  apt_install nvidia-driver-pinning-595   # stay on one driver series, so updates bring no surprises
  apt_install nvidia-open nvidia-driver-libs:i386
  if mokutil --sb-state 2>/dev/null | grep -qi enabled; then
    echo "WARNING: Secure Boot is on, so the NVIDIA driver won't load. Turn Secure Boot off in the BIOS."
  fi
}

install_apps() {
  say "Google Chrome (needed for Netflix and the home screen)"
  if ! command -v google-chrome-stable >/dev/null; then
    local tmp; tmp=$(mktemp -d); chmod 755 "$tmp"
    curl -fL -o "$tmp/chrome.deb" https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
    apt_install "$tmp/chrome.deb"
    rm -r "$tmp"
  fi
  say "Steam"
  apt_install steam-installer
  say "Jellyfin, YouTube and RetroArch apps"
  sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  sudo flatpak install -y --noninteractive flathub org.jellyfin.JellyfinDesktop rocks.shy.VacuumTube org.libretro.RetroArch
}

install_server() {
  say "Jellyfin server"
  apt_install docker.io docker-cli docker-compose
  local dir="$HOME/server/jellyfin"
  mkdir -p "$dir/config" "$dir/cache" "$HOME/Media/Movies" "$HOME/Media/Shows" "$HOME/Media/Music"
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
      # Add one line like this for each extra drive:
      - $HOME/Media:/media:ro
    devices: ["/dev/dri:/dev/dri"]
    restart: unless-stopped
S
  fi
  sudo docker compose -f "$dir/compose.yaml" up -d ||
    echo "WARNING: Jellyfin didn't start. Restart the PC and run this script again."
}

install_remote() {
  say "Remote access: Tailscale and Sunshine"
  sudo curl -fsSL -o /usr/share/keyrings/tailscale-archive-keyring.gpg https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg
  echo "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] https://pkgs.tailscale.com/stable/debian trixie main" |
    sudo tee /etc/apt/sources.list.d/tailscale.list >/dev/null
  sudo apt-get update
  apt_install tailscale
  local url tmp
  url=$(curl -fsSL https://api.github.com/repos/LizardByte/Sunshine/releases/latest |
    grep -o 'https://[^"]*debiantrixie_amd64\.deb' | head -n1) || true
  if [ -n "$url" ]; then
    tmp=$(mktemp -d); chmod 755 "$tmp"
    curl -fL -o "$tmp/sunshine.deb" "$url"
    apt_install "$tmp/sunshine.deb"
    rm -r "$tmp"
    systemctl --user enable app-dev.lizardbyte.app.Sunshine.service || echo "WARNING: couldn't set Sunshine to start on its own."
  else
    echo "WARNING: no Sunshine download found for Debian 13, skipped. SSH and Tailscale still work."
  fi
}

install_ui() {
  say "TV interface"
  mkdir -p "$app" "$HOME/.config/duskbox" "$HOME/.config/systemd/user" "$HOME/.local/share/applications" "$HOME/Desktop" "$HOME/Pictures/Duskbox"
  install -m644 "$here"/{server.py,pad.py,extras.py,remote.py,index.html,features.js,remote.html,apps.json,logo.svg} "$app/"
  # The controller extension for streaming sites, installed through Chrome's own policy system
  local ext="$HOME/.local/share/duskbox-data/controller"
  python3 "$here/controller/build.py" "$ext" >/dev/null
  sudo install -Dm644 "$ext/policy.json" /etc/opt/chrome/policies/managed/duskbox.json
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

main() {
  check_system
  if [ "${1:-}" = --ui-only ]; then install_ui; exit; fi
  cat <<S
This sets up Duskbox for the user "$USER":
  - a minimal KDE desktop, the NVIDIA driver, Chrome, Steam, Jellyfin, YouTube and RetroArch
  - Jellyfin server, SSH, Tailscale and Sunshine for remote access
  - signs in to "$USER" automatically at boot, with no password and no lock screen
  - turns off sleep

It is meant for a fresh Debian 13 install.
S
  read -rp "Continue? [y/N] " yes
  [[ "$yes" =~ ^[Yy] ]] || exit 0
  install_base; install_nvidia; install_apps; install_server; install_remote; install_ui; configure_system
  cat <<S

Done. Next:
  1. Restart:                 sudo reboot
  2. Finish Jellyfin's setup: http://$(hostname -I | cut -d' ' -f1):8096   (do this first: whoever opens it first becomes admin)
  3. Remote access:           sudo tailscale up
See README.md for HDR, controllers and remote desktop.
S
}
# Sourcing this file (as the GitHub check does) only loads the functions
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
