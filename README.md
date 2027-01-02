<div align="center">

<img src="docs/banner.png" alt="Duskbox" width="100%">

<br><br>

[![Checks](https://github.com/SkyblockDestiny/duskbox/actions/workflows/check.yml/badge.svg)](https://github.com/SkyblockDestiny/duskbox/actions/workflows/check.yml)
![Debian 13](https://img.shields.io/badge/Debian-13-e58a72?logo=debian&logoColor=white)
![KDE Plasma 6](https://img.shields.io/badge/KDE_Plasma-6-6b4c86?logo=kdeplasma&logoColor=white)
[![MIT licence](https://img.shields.io/badge/licence-MIT-8d4f66)](LICENSE)
![Controller ready](https://img.shields.io/badge/controller-ready-1b2550)

### One quiet box under the TV: streaming, games, a desktop and a home server.

**[Download](https://github.com/SkyblockDestiny/duskbox/releases/tag/usb-image)** · **[Try it in your browser](https://skyblockdestiny.github.io/duskbox/)** · **[Install guide](docs/INSTALL.md)** · [Features](#features) · [Controls](#controls) · [Status](#status) · [Questions](#questions)

<br>

<img src="docs/demo.gif" alt="Moving around the Duskbox home screen" width="800">

</div>

## What is Duskbox?

Duskbox turns an ordinary PC into a TV box you control from the couch, and a server for the whole home. It installs on Debian 13, starts straight into its own home screen, and keeps serving your files, films and apps in the background, day and night. It is free, open source, and has no account, ads or tracking.

## Features

| On the TV | |
|---|---|
| **Streaming** | Jellyfin, YouTube, Netflix, Disney+, Prime Video, Spotify and more, with TV-style controller navigation and an on-screen keyboard |
| **Games** | Every installed game from Steam, Epic Games, RetroArch and Windows on one page, with favourites and a surprise pick. Your recent Steam games on the home screen, and a Rocket League tile |
| **Windows games** | Wine and Proton come installed. Steam's Windows games just work, and for others, copy the game or its installer to this PC and press A |
| **App library** | Thousands of apps from Flathub, with icons, categories and search. TV and streaming sites from many countries, such as ARTE, BBC iPlayer, ZDF and PBS |
| **Continue watching and search** | Pick up any Jellyfin film or episode, and search apps and your library at once |
| **Profiles** | Everyone gets their own home screen, wallpaper, weather, Jellyfin account and streaming site sign-ins |
| **Kids mode** | Only the apps you choose, a daily time limit, a bedtime, and a PIN for everything else |
| **Casting** | AirPlay from Apple devices, the cast button in the YouTube, Spotify and Jellyfin apps, and FCast on Android |
| **Phone remote** | D-pad, touchpad, live typing and volume, with no app to install |
| **Work mode** | A full Linux desktop, one tile away |
| **Claude** | The Claude app and Claude Code come installed. Sign in with your own account, or ignore them |
| **Your style** | Move or hide tiles, wallpapers that follow the day, a living screensaver, or your own photos |

| For the home | |
|---|---|
| **File sharing** | Shared and private folders for Windows, Mac, iPhone and Android, and Time Machine for Macs |
| **Drive pooling** | Drives of different sizes as one big folder, with recovery data that brings files back when one breaks |
| **Safe storage** | Mirrored drives, repair when one breaks, and hourly snapshots. Get deleted files back from the TV, with the controller |
| **Backups** | An encrypted copy every night on another drive, and a second one away from home if you like, set up and brought back from the TV, and a warning if one fails. Game saves are in it too, never whole games |
| **Home page** | One page for every phone and computer at home, with Jellyfin, your server apps and how to open the shared folders |
| **Choose your apps** | The setup asks which ones you want: Jellyfin, Steam, Immich, Uptime Kuma and more. Add or remove them on the TV at any time |
| **Server apps** | Immich for phone photos, Home Assistant, AdGuard Home, Paperless-ngx, Kavita, Mealie, Uptime Kuma, Cockpit and more, installed from the TV. Each in its own container, so one can't break another. Plex too, if you like it better than Jellyfin |
| **Your own music** | Put your songs in a folder and play them on the TV, on your phone and away from home, with Navidrome. No subscription and no ads. It makes playlists from what you play, such as Daily Mix, On Repeat and Rediscover |
| **New music** | [Newfoundland](https://github.com/SkyblockDestiny/newfoundland), made for Duskbox, suggests 30 songs you don't have every day, picked from what you play. Listen to a preview, and ask for the album with one press |
| **Film and music requests** | Anyone at home asks for a film, show or album on their phone, and you approve it, with Seerr. Ombi does the same for music. Radarr, Sonarr, Lidarr and Prowlarr can look for it and sort it for Jellyfin and Navidrome. qBittorrent downloads it. One free and legal source is included, the Internet Archive. Any others, and whether you may use them, are up to you |
| **Your own programs** | Run a bot or a scanner day and night in its own container, with its data in the backup. The TV shows how each is doing and warns you if one keeps crashing |
| **Phone alerts** | A failing drive, a backup that stopped or overheating reaches your phone through the free ntfy app. Off until you turn it on, and messages never contain names, files or addresses |
| **Ad blocking** | In the browser, and for every device on your Wi-Fi |
| **Virtual machines** | Run Windows or another Linux beside it, with a web control panel and nightly backups |
| **Away from home** | Turn on Tailscale on the TV, scan a code with your phone, and reach your films and files from anywhere. Nothing on your router is opened |
| **Remote access** | SSH, and game streaming with Sunshine and Moonlight |
| **Looks after itself** | Security updates, warnings about heat and failing drives, and updates that undo themselves if something goes wrong |

<table>
  <tr>
    <td width="50%"><img src="docs/continue.png" alt="Continue watching"><br><sub>Continue watching</sub></td>
    <td width="50%"><img src="docs/store.png" alt="App library"><br><sub>App library</sub></td>
  </tr>
  <tr>
    <td><img src="docs/games.png" alt="All games"><br><sub>All your games on one page</sub></td>
    <td><img src="docs/panel.png" alt="Control panel"><br><sub>Control panel</sub></td>
  </tr>
  <tr>
    <td><img src="docs/profiles.png" alt="Profiles"><br><sub>Profiles, with a kids mode</sub></td>
    <td><img src="docs/drives.png" alt="Drives and people"><br><sub>Drives and mirrors</sub></td>
  </tr>
  <tr>
    <td><img src="docs/sharing.png" alt="File sharing"><br><sub>File sharing</sub></td>
    <td><img src="docs/machines.png" alt="Virtual machines"><br><sub>Virtual machines</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screensaver.png" alt="Screensaver"><br><sub>Screensaver</sub></td>
    <td><img src="docs/settings.png" alt="Settings"><br><sub>Settings</sub></td>
  </tr>
  <tr>
    <td><img src="docs/programs.png" alt="Your programs"><br><sub>Your own programs, such as a bot</sub></td>
    <td><img src="docs/away.png" alt="Away from home"><br><sub>Reach it from anywhere</sub></td>
  </tr>
</table>

<div align="center"><img src="docs/remote.png" alt="Phone remote" width="240"><br><sub>Phone remote</sub></div>

## What you need

| | |
|---|---|
| **PC** | 64-bit Intel or AMD. Built for a Ryzen 7 7700X with an RTX 2080 Ti |
| **Memory** | 8 GB, or 16 GB for games and virtual machines |
| **Drive** | 64 GB or more, which will be erased. Games and films need far more |
| **Graphics** | NVIDIA GTX 16, RTX 20 or newer. AMD and Intel graphics should work, but are less tested |
| **Controls** | A keyboard for the install. After that, an Xbox, PlayStation or similar controller |
| **Internet** | Needed for the install |

## Install

1. Download [duskbox.iso](https://github.com/SkyblockDestiny/duskbox/releases/tag/usb-image) and put it on a USB stick with [balenaEtcher](https://etcher.balena.io).
2. Start the PC from the stick and choose **Install Duskbox**.
3. Follow the questions on the screen.

The **[step-by-step guide](docs/INSTALL.md)** explains every step for a first-timer.

<details>
<summary>Already have a fresh Debian 13?</summary>

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/SkyblockDestiny/duskbox.git
cd duskbox && bash install.sh
```

</details>

<details>
<summary>Run the demo on your own computer, with Python 3</summary>

```bash
git clone https://github.com/SkyblockDestiny/duskbox.git
cd duskbox && python3 server.py --demo
```

Then open http://127.0.0.1:8484. Nothing is installed or changed.

</details>

## Status

Duskbox is young. This is what is tested, and what isn't yet:

| | |
|---|---|
| ✅ **Tested automatically** | A complete install from the USB image on a virtual PC, up to the home screen. File sharing, mirrors with a broken drive, snapshots, backups and getting files back, server apps, Jellyfin's setup, virtual machine backups, window switching and a simulated controller, all on real Linux |
| 🧪 **Built, but not yet tried on real hardware** | A physical PC and TV, 4K and HDR, the NVIDIA driver, real controllers, Bluetooth, casting, games, and signed-in streaming services |
| ❌ **Can't work** | Fortnite, whose anti-cheat refuses this kind of system, and casting from the Netflix or Disney+ app, which needs a device certified by Google |

Until it has run on more PCs, use one with nothing to lose, and [report what you find](https://github.com/SkyblockDestiny/duskbox/issues).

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

**In streaming apps:** A plays and pauses, left and right skip, up and down show the player's buttons, **Y opens the on-screen keyboard** in a text field and elsewhere shows buttons that normally need a mouse, and LB / RB page up and down. "Skip intro" is highlighted by itself, so A presses it. On the on-screen keyboard, LB / RB move the cursor, Show reveals a password, and Next goes to the next field. If a site has something the D-pad can't reach, the right stick moves a pointer and pressing it clicks.

Games get the controller untouched. In the browser and on the desktop, the left stick is the mouse, A clicks, X right-clicks, B goes back and the right stick scrolls. When typing on the home screen, X deletes and Y adds a space. The same list is on the TV, under Settings > What the buttons do.

## Settings

Open the control panel, then **Settings**:

- **Jellyfin account:** shows a code to enter under Quick Connect in Jellyfin, so you never type a password on the TV.
- **Phone remote:** scan the QR code with your phone. It is off until you turn it on, works only on your home network, and each phone pairs with a one-time code. What you press and type is encrypted, but the page itself comes over plain HTTP, so use it on a network you trust. A paired phone can do whatever a keyboard and mouse on the TV could.
- **Ad blocker:** on by default in the browser, and off on streaming sites, because several refuse to play with one.
- **Home page:** turn it on under Settings > Home page, then open `http://<pc name>.local` on any device at home. Everyone on your home network can see it without a password, but it only shows what there is and how to open it.
- **Comfort:** larger text, high contrast, less motion, and a softer, warmer picture in the evening. Everyone's profile keeps its own. It also helps screen readers: see the [guide](docs/INSTALL.md#comfort-and-screen-readers).
- **Languages:** English, German and Spanish, and each profile can have its own. The last two were translated by a computer and need a native speaker's eye. Adding a language takes one text file and no code: see [Translate Duskbox](CONTRIBUTING.md#translate-duskbox).
- **Weather:** pick your town to see the temperature beside the clock, and a five-day forecast here, in Celsius or Fahrenheit. Only the town's coordinates are sent, to [Open-Meteo](https://open-meteo.com).
- **Clock:** 12 or 24 hours.
- **Controllers and headphones:** pair and connect Bluetooth devices.
- **File sharing:** shows how to open the shared folders from your other devices. **Drives and people** adds drives and mirrors, replaces a broken drive, turns sharing on and gives people their own login. `bash nas.sh` does the same in a terminal, and Time Machine: see the [guide](docs/INSTALL.md#5-share-files-at-home).
- **Cast to this TV:** how to send things here from each kind of phone.
- **Virtual machines:** start, stop and open them on the TV. Set them up with `bash vm.sh setup`.
- **Updates:** the TV says when there is a new version and shows what is new. You decide when to install it, or let it update by itself while nobody uses the TV. Only versions that passed every test on GitHub are offered, and the old one comes back if something goes wrong.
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
| `needs` | Hide the tile while this program isn't installed |
| `match` | Part of the window's class name, for programs that hand over to another process |

## Questions

**Is it an operating system?** It is Debian 13 with its own installer, interface and server tools on top. Everything underneath is standard Debian, and gets Debian's security updates.

**Is it safe to leave on?** The home screen can only be reached from the PC itself, shared files only from your home network and Tailscale, and the phone remote is off until you turn it on. The PC does sign in by itself, so anyone holding the controller is using your account.

**Is kids mode safe?** It's a fence, not a safe. It holds with a controller or the phone remote. But the PC signs in by itself, so someone with a keyboard who knows computers can get around it. Inside an app, that app's own rules apply.

**What does it send out?** Nothing about you to this project. It asks GitHub for updates, Flathub for apps, and [Open-Meteo](https://open-meteo.com) for the weather if you turn that on.

**Why isn't Netflix in 4K?** Netflix, Disney+ and similar services often limit Linux to 720p or 1080p. Jellyfin and YouTube have no such limit.

**How do I remove it?** Reinstall the PC. It is meant to have a PC to itself.

## How it works

| File | Job |
|---|---|
| `index.html` | The home screen |
| `server.py` | Opens apps, switches windows and reads server stats. Only this PC can reach it |
| `features.js`, `extras.py` | Search, Continue watching, sound, weather, layout |
| `alerts.py`, `alerts.js` | Phone alerts, and the frame rate display for games |
| `homepage.py`, `homepage.html`, `homepage.js` | The home page for phones and computers, and its setting on the TV |
| `languages/`, `languages.js`, `tools/languages.py` | Translations, what shows them, and what checks them |
| `comfort.js` | Text size, contrast, motion, evening dimming, and what a screen reader is told |
| `profiles.py`, `profiles.js` | Profiles for everyone at home, and kids mode |
| `remote.py`, `remote.html` | The phone remote |
| `pad.py` | Turns the controller into whatever each app understands |
| `games.js`, `games.py` | All games on one page, from Steam, Epic Games and RetroArch |
| `system.py`, `steam.py`, `bluetooth.py`, `bus.py` | Health, updates, your games, pairing, and news from KDE about open windows |
| `ambient.js` | The screensaver |
| `store.py`, `apps.sh` | Installing apps from the TV, and server apps |
| `adblock.sh` | The browser's ad blocker, uBlock Origin Lite |
| `duskbox-windows` | Starts a Windows game outside Steam with Proton |
| `duskbox` | The terminal command: `duskbox doctor` checks your setup and explains what to fix, and `duskbox report` makes a file to ask for help with, without your name and addresses |
| `recover.py` | Getting deleted files back from the TV |
| `nas.sh`, `nas-care` | File sharing, drives, mirrors and people in a terminal; hourly snapshots and drive checks |
| `storage.js`, `storage.py`, `nas-tool` | The same from the TV. `nas-tool` is the part that runs as root, for both |
| `backup.sh` | Encrypted nightly backups with restic, to one or two places, and getting files back |
| `pool.sh` | Drives of different sizes as one folder, with recovery data |
| `own.sh` | Your own programs, each in its own container |
| `vm.sh`, `vm-backup.sh`, `machines.py` | Virtual machines, containers and their backups |
| `controller/` | Chrome extension that adds TV navigation to streaming sites. It sends nothing anywhere |
| `install.sh` | Sets up Debian |
| `iso/` | Builds the USB image, and tests a complete install |

Run the tests with `python3 -m unittest`.

## Take part

**[Report a problem or share an idea](https://github.com/SkyblockDestiny/duskbox/issues/new/choose)** · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md)

Tried it on your PC? Tell us which hardware you have, whether it worked or not. That helps more than anything right now.

## Licence and names

Duskbox is free software under the [MIT licence](LICENSE).

It is an independent project. It is not made, sponsored or endorsed by Debian, Netflix, Google, Valve, Epic Games, Apple or any other company or project named here. Their names and logos belong to them, and streaming services need your own subscription.

<div align="center"><br><img src="logo.svg" width="56" alt=""></div>
