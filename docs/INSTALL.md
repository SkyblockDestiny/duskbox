# Install Duskbox

From an empty PC to the home screen. You need a USB stick (2 GB or more, **it will be erased**), a keyboard, an internet cable if possible, and your phone.

## 1. Make the Debian USB stick

On any computer:

1. Download Debian 13 from [debian.org/download](https://www.debian.org/download). The file ends in `amd64-netinst.iso`.
2. Get [balenaEtcher](https://etcher.balena.io), open it, pick the Debian file, pick the USB stick, and press **Flash**.

## 2. Set up the BIOS

Turn the new PC on while tapping **Delete**, then set:

| Setting | Value | Why |
|---|---|---|
| Secure Boot | Off | The NVIDIA driver needs this |
| Integrated graphics | On | Jellyfin uses it, leaving the graphics card free for games |
| EXPO | On | Runs the RAM at its full 6000 MHz |
| Restore on AC power loss | On | The server comes back after a power cut |

Plug the TV into the **graphics card**, not the motherboard.

## 3. Install Debian

Start from the USB stick (usually **F8, F11 or F12** for the boot menu) and choose **Install**. The defaults are fine except:

- **Root password:** leave it **empty**. This gives your own user permission to install things.
- **Partitioning:** "Guided - use entire disk". This erases that disk.
- **Software selection:** untick everything except **SSH server** and **standard system utilities**.

When it restarts, remove the stick and sign in. You'll see only text, which is right.

## 4. Install Duskbox

Type these one at a time:

```bash
sudo apt update && sudo apt install -y git
```

```bash
git clone https://github.com/SkyblockDestiny/duskbox.git
```

```bash
cd duskbox && bash install.sh
```

Answer `y`, choose a password for shared files, and accept Steam's licence if it asks. When it finishes:

```bash
sudo reboot
```

The home screen opens by itself.

## 5. Finish setting up

1. **Jellyfin, straight away:** on any device at home, open `http://<pc address>:8096`. The address is in the control panel under Server. The first person to open it becomes its admin.
2. **Picture:** Settings > Display. Choose 3840x2160 at 60 Hz and turn on HDR. Turn on your TV's enhanced HDMI mode for that port too.
3. **Jellyfin video conversion:** Dashboard > Playback > VAAPI, then pick the AMD device. `ls -l /dev/dri/by-path` shows which `renderD` number is which graphics chip.
4. **Continue watching:** in the control panel, open Settings > Jellyfin account and enter the code it shows in Jellyfin under your profile > Quick Connect.
5. **Phone remote:** Settings > Phone remote, then scan the code with your phone.
6. **Streaming apps:** open each one and sign in. Press **Y** for the on-screen keyboard, or use a real one.
7. **Media:** goes in the shared **Media** folder. See the next step.

The first start also walks you through the controls. You can skip it.

## 6. Share files at home

The PC has three shared folders: **Shared** for anything, **Media** for Jellyfin, and **Drives** for extra disks. Sign in as **family** with the password you chose.

| From | Do this |
|---|---|
| Windows | In File Explorer's address bar, type `\\<pc name>` |
| Mac | Finder > Go > Connect to Server, then `smb://<pc name>.local` |
| iPhone, iPad | Files > ... > Connect to Server, then `smb://<pc name>.local` |
| Android | Any file manager that can open network (SMB) folders |

Settings > File sharing on the TV shows the exact address.

- **More space:** plug in a drive and run `bash nas.sh add-drive`. It uses what is already on the drive, and only ever prepares a drive that is completely empty. In Jellyfin, add it as a library from `/drives/<name>`.
- **A mirror:** with two empty drives, `bash nas.sh mirror` keeps every file on both. If one breaks, the TV tells you. Swap it and run `bash nas.sh replace-drive`.
- **A login for each person:** `bash nas.sh add-person` gives someone their own password and a private folder, next to the shared ones. `bash nas.sh remove-person` takes the login away and keeps the files.
- **Mac backups:** `bash nas.sh time-machine`, then choose TimeMachine on the Mac under System Settings > General > Time Machine.
- **New password:** `bash nas.sh password`
- **Away from home:** works through Tailscale, using the PC's Tailscale address.

### Get a deleted file back

- **From Shared, Media or your own folder:** look in **Deleted files** inside it. Things deleted over the network wait there for 30 days.
- **From a drive in Drives:** in Windows, right-click the folder and choose **Restore previous versions**. On the PC itself, look in `~/Drives/<name>/.snapshots`. A snapshot is taken every hour and kept for a day, then one a day for two weeks and one a week for two months. This works on drives that Duskbox prepared, not on ones that already had files.

Mirrors and snapshots don't help against fire, theft or a power surge. Keep a copy of anything you can't lose somewhere else too.

### Add apps

On the TV, open **More apps > Get apps**. **Apps for the TV** come from [Flathub](https://flathub.org) and get their own tile. **Apps for the server** run in the background for all your devices.

In a terminal, `bash apps.sh list` shows the server apps, and `bash apps.sh add homeassistant` installs one. Open each new app soon after adding it, because whoever opens it first chooses its password.

| Name | What it does |
|---|---|
| `homeassistant` | Lights, plugs, sensors and other smart home things |
| `navidrome` | Your own music, streamed to your phone |
| `audiobookshelf` | Audiobooks and podcasts |
| `syncthing` | Keeps folders the same on your devices |
| `uptimekuma` | Tells you when a website or device is down |

Control panel > Server on the TV shows whether they're running.

### Cast from your phone

- **iPhone, iPad, Mac:** open **AirPlay** on the TV, then choose Duskbox under Screen Mirroring and enter the code.
- **YouTube:** open it on the TV, then use the cast button in the phone's YouTube app. If the TV isn't listed, turn on Device Discoverability in the TV app's settings.
- **Spotify and Jellyfin:** open them on the TV, then choose it from the devices list in the phone's app.
- **Android:** open **FCast** on the TV, and use the FCast or Grayjay app on the phone.

Netflix, Disney+ and similar only cast to devices Google has approved, which a home-built PC can't be.

## 7. Virtual machines and containers

If you know Proxmox, this covers the same everyday jobs, but beside the TV interface instead of in place of it. If you skipped it during the install:

```bash
bash vm.sh setup
```

Turn on **SVM** in the BIOS first, then restart after the setup.

- **Make and manage machines:** on a computer, open `https://<pc address>:9090` and sign in with your Linux name and password. Your browser warns once, because the PC made its own certificate. Virtual machines, snapshots, containers, drives, logs and a terminal are all in there.
- **On the TV:** Settings > Virtual machines starts, stops and opens them.
- **Back up now:** `bash vm.sh backup`
- **Back up every night at 4:00:** `bash vm.sh nightly ~/Drives/<name>`. It keeps the last 3 copies. A running machine shuts down for its copy and then starts again.
- **Go back to the newest backup:** `bash vm.sh restore <machine>`

With 16 GB of memory, plan on one or two small machines while you also play games. Machines can reach the internet, but other devices at home can't reach into them unless you set up a network bridge, which needs a cable rather than Wi-Fi.

Not included from Proxmox: clusters of several PCs, moving running machines between PCs, and ZFS.

## 8. Reach it from elsewhere

- **Anywhere:** run `sudo tailscale up`, sign in, and install [Tailscale](https://tailscale.com/download) on your other devices. Don't open ports on your router.
- **Terminal:** `ssh you@<pc address>`
- **Full desktop and games:** open `https://localhost:47990` in the PC's browser, create a Sunshine login, then pair the [Moonlight](https://moonlight-stream.org) app on the other device.

### Rocket League and other Epic games

1. Open **More apps > Epic Games** and sign in. A keyboard and mouse make this part easier.
2. Install Rocket League. The first Windows game also downloads Proton, which takes a while once.
3. From then on, **More apps > Rocket League** starts it directly. In the launcher the controller moves the mouse; in a game it works as a normal controller. Hold View + Menu to come back.

This is Epic's own Linux launcher, which is still a preview, so expect the odd bug. If you own Rocket League on Steam, playing it there works too.

Fortnite won't run on this setup: its anti-cheat needs Secure Boot and an NVIDIA driver signed by a company it knows, and this one is built on your own PC.

### Play on a Steam Deck

1. On the PC, set up Sunshine as above.
2. On the Deck, switch to desktop mode, install **Moonlight** from Discover, and add it to Steam so it also shows in gaming mode.
3. Open Moonlight, pick the PC and enter the code it shows on Sunshine's PIN page.
4. In Moonlight, start with 1280x800, 60 FPS and 30 Mbps, with HEVC. Raise them once it's smooth.

For the least delay, connect the PC to the router with a cable. If it has to use Wi-Fi, use the 5 or 6 GHz band for both devices and keep them close to the router. Both being on Wi-Fi makes every frame travel through the air twice.

Leave the TV on while streaming. Sunshine shows what the PC sends to its screen, so with the TV off there may be nothing to show. A cheap HDMI dummy plug gets round that.

## Updating

```bash
cd ~/duskbox && git pull && bash install.sh --ui-only
```

Restart afterwards. Or open the control panel, then Settings > Updates. For everything else: `sudo apt update && sudo apt full-upgrade && sudo flatpak update`.

## If something goes wrong

Start with this, on the PC or over SSH. It checks everything and says what to do:

```bash
duskbox doctor
```

| Problem | Try |
|---|---|
| The installer stopped | Read the last lines, then run `bash install.sh` again. Repeating it is safe |
| Black screen after restarting | Press Ctrl + Alt + F3, sign in, run `nvidia-smi`. If that fails, check that Secure Boot is off |
| The home screen doesn't appear | `journalctl --user -u duskbox` |
| An app doesn't open | `tail ~/.local/share/duskbox-data/apps.log` |
| The D-pad does nothing in a streaming app | Close and reopen the app. Chrome adds the controller extension on its first start |

## Good to know

- The PC signs in by itself with no password, so anyone holding the controller is using your account. Browser logins are stored without a separate password.
- A paired phone can do anything a keyboard and mouse on the PC could, so only pair phones you trust. If the PC's address changes, phones must pair again; reserving its address in your router avoids that.
- YouTube uses [VacuumTube](https://flathub.org/apps/rocks.shy.VacuumTube), an unofficial app that shows YouTube's TV interface.
- Netflix, Disney+ and similar services often limit Linux to 720p or 1080p.
