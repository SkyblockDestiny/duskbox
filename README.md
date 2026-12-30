<div align="center">

<img src="docs/banner.png" alt="Duskbox" width="100%">

<br><br>

[![Checks](https://github.com/SkyblockDestiny/duskbox/actions/workflows/check.yml/badge.svg)](https://github.com/SkyblockDestiny/duskbox/actions/workflows/check.yml)
![Debian 13](https://img.shields.io/badge/Debian-13-e58a72?logo=debian&logoColor=white)
![KDE Plasma 6](https://img.shields.io/badge/KDE_Plasma-6-6b4c86?logo=kdeplasma&logoColor=white)
[![MIT licence](https://img.shields.io/badge/licence-MIT-8d4f66)](LICENSE)
![Controller ready](https://img.shields.io/badge/controller-ready-1b2550)

**One quiet box under the TV: streaming, games, a desktop and a home server.**

[Install](docs/INSTALL.md) · [Controls](#controls) · [Change the apps](#change-the-apps) · [How it works](#how-it-works)

<br>

<img src="docs/demo.gif" alt="Moving around the Duskbox home screen" width="800">

</div>

## What it does

- 🎬 **Streaming:** Jellyfin, YouTube, Netflix, Disney+, Prime Video, Spotify and more
- ⏯️ **Continue watching:** pick up any Jellyfin movie or episode from the home screen
- 🔎 **Search:** apps and your whole library at once
- 🎮 **Games:** your recent Steam games on the home screen, Epic Games with a Rocket League tile, and RetroArch
- 📡 **Cast to it:** AirPlay from iPhone, iPad and Mac, the cast button in the YouTube, Spotify and Jellyfin apps, and FCast on Android
- 🌄 **A living screensaver:** drifting hills under a changing sky, or your own photos
- 🛍️ **Get apps from the couch:** search Flathub and install with the controller; each app gets its own tile
- 🏠 **Server apps:** add Home Assistant, Navidrome, Audiobookshelf, Syncthing or Uptime Kuma from the TV
- 🗂️ **A home NAS:** shared folders for Windows, Mac, iPhone and Android, private folders for each person, and Time Machine backups for Macs
- 🛟 **Files that survive:** mirror two drives, repair the mirror when one breaks, and get deleted files back from hourly snapshots
- 🧪 **Virtual machines and containers:** run Windows, Home Assistant or anything else beside it, with a web control panel, snapshots and nightly backups
- 🎧 **Pair from the couch:** Bluetooth controllers and headphones, with battery levels
- 🔔 **Quiet warnings:** when a disk fills up, something overheats or a restart is due
- ⬆️ **Updates from the couch:** the old version comes back by itself if something goes wrong
- 🕹️ **A controller for everything:** streaming sites get TV-style navigation and an on-screen keyboard
- 📱 **Phone remote:** D-pad, touchpad, live typing, apps, volume and sleep timer, with no app to install
- 🎨 **Make it yours:** move or hide tiles, six wallpaper modes, or your own photos
- 🖥️ **Work mode:** a full Linux desktop, one tile away
- 🖧 **Home server:** Jellyfin keeps serving your other devices in the background
- 🔐 **Remote access:** SSH, Tailscale and game streaming with Sunshine

<table>
  <tr>
    <td width="50%"><img src="docs/continue.png" alt="Continue watching"></td>
    <td width="50%"><img src="docs/search.png" alt="Search"></td>
  </tr>
  <tr>
    <td><img src="docs/panel.png" alt="Control panel"></td>
    <td><img src="docs/apps.png" alt="More apps"></td>
  </tr>
  <tr>
    <td><img src="docs/games.png" alt="Recent Steam games"></td>
    <td><img src="docs/sharing.png" alt="File sharing"></td>
  </tr>
  <tr>
    <td><img src="docs/screensaver.png" alt="Screensaver"></td>
    <td><img src="docs/airplay.png" alt="AirPlay"></td>
  </tr>
  <tr>
    <td><img src="docs/store.png" alt="Get apps"></td>
    <td><img src="docs/machines.png" alt="Virtual machines"></td>
  </tr>
  <tr>
    <td colspan="2" align="center"><img src="docs/settings.png" alt="Settings" width="50%"></td>
  </tr>
</table>

<div align="center"><img src="docs/remote.png" alt="Phone remote" width="260"></div>

## Install

On a fresh, minimal Debian 13 PC:

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/SkyblockDestiny/duskbox.git
cd duskbox && bash install.sh
```

First time? The **[step-by-step guide](docs/INSTALL.md)** starts from an empty PC and a USB stick.

> [!NOTE]
> The interface and its logic are tested, and GitHub checks the installer's packages, a simulated controller, KDE window switching, file sharing, drive mirrors and server apps on real Linux, but the whole setup has not yet run on a real PC. Use a fresh install with nothing to lose.

## Controls

| | Controller | Keyboard |
|---|---|---|
| Move | D-pad or left stick | Arrows |
| Open | A | Enter |
| Back | B | Esc |
| Close a running app | X | Delete |
| Move or hide a tile | Y | E |
| Volume | LB / RB | − / + |
| Search | The magnifier, top right | / |
| Control panel | Menu | M |
| **Home, from any app** | Hold B (not in games), hold View + Menu, or Guide | Windows key + H |
| Close the app you're in | Keep holding View + Menu | |

**In streaming apps:** A plays and pauses, left and right skip, up and down show the player's buttons, **Y opens the on-screen keyboard**, and LB / RB page up and down. If a site has something the D-pad can't reach, the right stick moves a pointer and pressing it clicks.

Games get the controller untouched. In the browser and on the desktop, the left stick is the mouse, A clicks, X right-clicks, B goes back and the right stick scrolls. When typing on the home screen, X deletes and Y adds a space.

## Set up the extras

Open the control panel, then **Settings**:

- **Jellyfin account:** shows a code to enter under Quick Connect in Jellyfin, so you never type a password on the TV.
- **Phone remote:** scan the QR code with your phone. It is off until you turn it on, works only on your home network, and each phone pairs with a one-time code. What you press and type is encrypted, but the page itself comes over plain HTTP, so use it on a network you trust. A paired phone can do whatever a keyboard and mouse on the TV could.
- **Weather:** pick your town. Only its coordinates are sent, to [Open-Meteo](https://open-meteo.com).
- **Controllers and headphones:** pair and connect Bluetooth devices.
- **File sharing:** shows how to open the shared folders from your other devices. `bash nas.sh` also adds drives, mirrors, people and Time Machine: see the [guide](docs/INSTALL.md#6-share-files-at-home).
- **Cast to this TV:** how to send things here from each kind of phone.
- **Virtual machines:** start, stop and open them on the TV. Set them up with `bash vm.sh setup`.
- **Updates:** see what's new and install it. Duskbox looks for updates on GitHub twice a day.
- **Your own wallpapers:** put pictures in `Pictures/Duskbox`, then choose Your photos under Wallpaper.

The control panel also has a sleep timer, what's playing, and a switch between sound outputs.

## Change the apps

```bash
mkdir -p ~/.config/duskbox && cp ~/.local/share/duskbox/apps.json ~/.config/duskbox/
```

Edit that copy, then restart. The first five apps go in the dock.

| Key | Meaning |
|---|---|
| `cmd` or `url` | Program to run, or website to open |
| `more` | Put it on the More apps page |
| `pad` | `web` for streaming sites, `keys` for arrow-key apps, `mouse`, or `native` for games |
| `background` | Keep it playing when you go home |
| `fullscreen` | Make its first window full screen |
| `match` | Part of the window's class name, for programs that hand over to another process |

## How it works

| File | Job |
|---|---|
| `index.html` | The home screen |
| `server.py` | Opens apps, switches windows and reads server stats. Only this PC can reach it |
| `features.js`, `extras.py` | Search, Continue watching, sound, weather, layout |
| `remote.py`, `remote.html` | The phone remote |
| `pad.py` | Turns the controller into whatever each app understands |
| `system.py`, `steam.py`, `bluetooth.py`, `bus.py` | Health, updates, your games, pairing, and news from KDE about open windows |
| `ambient.js` | The screensaver |
| `store.py`, `apps.sh` | Installing apps from the TV, and server apps |
| `duskbox` | The terminal command: `duskbox doctor` checks your setup and explains what to fix |
| `nas.sh`, `nas-care` | File sharing, drives, mirrors and people; hourly snapshots and drive checks |
| `vm.sh`, `vm-backup.sh`, `machines.py` | Virtual machines, containers and their backups |
| `controller/` | Chrome extension that adds TV navigation to streaming sites. It sends nothing anywhere |
| `install.sh` | Sets up Debian |

Try it on any computer with `python3 server.py --demo`, then open http://127.0.0.1:8484. Run the tests with `python3 -m unittest`.

## Licence

[MIT](LICENSE). Service names and logos belong to their owners; Duskbox isn't connected to any of them.

<div align="center"><br><img src="logo.svg" width="56" alt=""></div>
