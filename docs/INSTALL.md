# Install Duskbox

From an empty PC to the home screen. You don't need to know Linux. You need:

- a USB stick of 2 GB or more. **Everything on it will be erased**
- a keyboard, for the setup only
- an internet cable to your router if possible. Wi-Fi can work too
- another computer to make the USB stick, and your phone

**The drive you choose in the new PC is erased too.** Copy anything you want to keep first.

## 1. Make the USB stick

On any computer:

1. Download **duskbox.iso** from the [download page](https://github.com/SkyblockDestiny/duskbox/releases/tag/usb-image). It is Debian, the Linux system underneath, with Duskbox added.
2. Get [balenaEtcher](https://etcher.balena.io) and open it.
3. Pick the file you downloaded, pick the USB stick, and press **Flash**.

## 2. Change four settings in the BIOS

The BIOS is the PC's own settings screen. Turn the new PC on while tapping **Delete**, and look for these. The names differ a little on each PC.

| Setting | Value | Why |
|---|---|---|
| Secure Boot | Off | The NVIDIA driver needs this |
| Integrated graphics | On | Jellyfin uses it, leaving the graphics card free for games |
| EXPO | On | Runs the memory at its full speed |
| Restore on AC power loss | On | The PC comes back after a power cut |

Save and exit, usually with **F10**. Plug the TV into the **graphics card**, not the motherboard.

## 3. Install

### Part one: Debian

1. Put the USB stick in and turn the PC on while tapping the key for the boot menu, usually **F8, F11 or F12**. Choose the USB stick.
2. **Install Duskbox** is already selected. Press **Enter**.
3. Answer its questions: your language, your Wi-Fi if you don't use a cable, a name and a password. **Write the user name and password down.** You need them in part two.
4. When it asks about the drive, choose **Guided - use entire disk**, then the right drive. Check its name and size, because **that drive is erased**. The last question asks if it may write the changes. Only there choose **Yes**.
5. When it says it's done, take the USB stick out and let it restart.

### Part two: Duskbox

You now see only text. That's how it should look.

1. Type your user name and press **Enter**, then your password and press **Enter**. Nothing shows while you type a password.
2. Press **Enter** to start. If there is no internet yet, it explains how to connect.
3. Answer the questions. Just pressing Enter picks the suggested answer.

   | Question | What it means | Suggested |
   |---|---|---|
   | Shared folders | Phones and computers at home can open and save files on this PC. You choose a password | Yes |
   | Films and shows | You choose a password for Jellyfin, which plays your own films | A different password |
   | Steam | For PC games. Steam shows its maker's agreement when you make an account | Yes |
   | Virtual machines | Runs other systems, such as Windows, in a window. Most people don't need it | No |

4. Check the list of your choices and press **Enter**. Nothing is changed before this. Then type the password you sign in with once more.
5. Wait. It shows which step it's at, and a counter that keeps moving. The downloads are big, so on a slow connection this can take more than an hour.
6. At the end it shows **this PC's address**. Write it down, then press **Enter** to restart. The home screen opens by itself.

If it stops with a problem, it says what to do. Running it again is safe, and it continues with what is missing.

<details>
<summary><b>Or start from plain Debian</b></summary>

Use the `amd64-netinst.iso` from [debian.org/download](https://www.debian.org/download) and choose **Install**. The defaults are fine except:

- **Root password:** leave it **empty**. This gives your own user permission to install things.
- **Partitioning:** "Guided - use entire disk" and "All files in one partition". This erases that disk.
- **Software selection:** untick everything except **SSH server** and **standard system utilities**.

After the restart, sign in and type these one at a time:

```bash
sudo apt update && sudo apt install -y git
```

```bash
git clone https://github.com/SkyblockDestiny/duskbox.git
```

```bash
bash ~/duskbox/install.sh
```

Then continue with step 3 of part two. Use a cable, because plain Debian has no simple way to change the Wi-Fi from here.

</details>

## 4. Finish setting up

1. **Jellyfin:** open `http://<pc address>:8096` on any device at home and sign in with your user name and the Jellyfin password you chose. The installer showed the address at the end, and the control panel shows it under Server. If the page asks you to set it up instead, do that straight away, because the first person to open it becomes its admin.
2. **Picture:** Settings > Display. Choose 3840x2160 at 60 Hz and turn on HDR. Turn on your TV's enhanced HDMI mode for that port too.
3. **Jellyfin video conversion:** already on for AMD graphics. To check or change it: Dashboard > Playback > VAAPI, then pick the AMD device. `ls -l /dev/dri/by-path` shows which `renderD` number is which graphics chip.
4. **Continue watching:** in the control panel, open Settings > Jellyfin account and enter the code it shows in Jellyfin under your profile > Quick Connect.
5. **Phone remote:** Settings > Phone remote, then scan the code with your phone.
6. **Streaming apps:** open each one and sign in. Press **Y** for the on-screen keyboard, or use a real one.
7. **Media:** goes in the shared **Media** folder. See the next step.

The first start also walks you through the controls. You can skip it.

## 5. Share files at home

The PC has three shared folders: **Shared** for anything, **Media** for Jellyfin, and **Drives** for extra disks. Sign in as **family** with the password you chose.

| From | Do this |
|---|---|
| Windows | In File Explorer's address bar, type `\\<pc name>` |
| Mac | Finder > Go > Connect to Server, then `smb://<pc name>.local` |
| iPhone, iPad | Files > ... > Connect to Server, then `smb://<pc name>.local` |
| Android | Any file manager that can open network (SMB) folders |

Settings > File sharing on the TV shows the exact address.

- **On the TV:** Settings > File sharing > **Drives and people** does most of this with the controller. The commands below do the same from a terminal.
- **More space:** plug in a drive and run `bash nas.sh add-drive`. It uses what is already on the drive, and only ever prepares a drive that is completely blank. A used drive that you no longer need has to be cleared first, on any computer, with a tool that writes zeros over at least its beginning and end. In Jellyfin, add it as a library from `/drives/<name>`.
- **A mirror:** with two empty drives, `bash nas.sh mirror` keeps every file on both. If one breaks, the TV tells you. Swap it and run `bash nas.sh replace-drive`.
- **A login for each person:** `bash nas.sh add-person` gives someone their own password and a private folder, next to the shared ones. `bash nas.sh remove-person` takes the login away and keeps the files.
- **Mac backups:** `bash nas.sh time-machine`, then choose TimeMachine on the Mac under System Settings > General > Time Machine.
- **New password:** `bash nas.sh password`
- **Away from home:** works through Tailscale, using the PC's Tailscale address.

### Get a deleted file back

**On the TV:** open the control panel, then Settings > File sharing > **Get a file back**. Pick where it was and from when, and choose **Put it back**. It never replaces a file you have now.

Or from a computer:

- **From Shared, Media or your own folder:** look in **Deleted files** inside it. Things deleted over the network wait there for 30 days.
- **From a drive in Drives:** in Windows, right-click the folder and choose **Restore previous versions**. On the PC itself, look in `~/Drives/<name>/.snapshots`. A snapshot is taken every hour and kept for a day, then one a day for two weeks and one a week for two months. This works on drives that Duskbox prepared, not on ones that already had files.

Mirrors and snapshots don't help against fire, theft or a power surge. For that, make backups.

### Back up your files

You need a second drive (`bash nas.sh add-drive`) or another computer that allows SSH. Then run:

```bash
bash backup.sh setup
```

It asks where the copies go and what to include, then shows a **key**. Write it down on paper: if this PC breaks, nobody can open the backup without it. From then on it backs up every night at 2:30, and the TV tells you if that fails. Photos from your phones are always included; movies only if you want.

- **Get files back:** `bash backup.sh restore`. Pick a day, then everything or one folder. It all goes into a new folder, so nothing you have is overwritten. Try it once, so you know how.
- **Back up now:** `bash backup.sh now`
- **Game saves:** those from Steam, Epic Games and RetroArch are included unless you say no; the games themselves never are. Games that save in their own install folder, and Linux games that save elsewhere, are not covered. If you set up backups before this was added, game saves are now included too. To leave them out, run `bash backup.sh setup` again.
- **See how it's going:** `bash backup.sh status`, or Settings > File sharing on the TV
- **Stop:** `bash backup.sh off`. The backups you have stay.
- **On a new PC:** install Duskbox, add the backup drive with `bash nas.sh add-drive`, run `bash backup.sh setup`, choose that drive and type your key. Then restore.

It keeps one backup a day for a week, one a week for five weeks and one a month for a year. A drive in the same PC doesn't help against fire or theft, but a computer somewhere else does. Server apps pause for a few seconds while their databases are copied, and with AdGuard Home the internet can stall for that moment.

### Add apps

On the TV, open **More apps > Get apps**. Pick a category or search. Apps come from [Flathub](https://flathub.org) and get their own tile under More apps. The ones under **For the server** run in the background for all your devices.

In a terminal, `bash apps.sh list` shows the server apps, and `bash apps.sh add homeassistant` installs one. For most apps Duskbox makes the first account, and the TV shows its name and password. Open Home Assistant, Navidrome, Audiobookshelf and Uptime Kuma soon after adding them, because whoever opens those first chooses the password.

| Name | What it does |
|---|---|
| `adguard` | Blocks ads and trackers for every device on your Wi-Fi |
| `homeassistant` | Lights, plugs, sensors and other smart home things |
| `immich` | Backs up the photos on your phones, into Media > Phone photos |
| `paperless` | Scans and letters you can search. Put files in Shared > Paperless inbox |
| `mealie` | Recipes, meal plans and shopping lists |
| `kavita` | Books and comics, from Media > Books and Media > Comics |
| `stirlingpdf` | Merges, splits, signs and converts PDFs. Uses 1 to 3 GB of memory |
| `freshrss` | News from the sites you choose |
| `linkding` | Your bookmarks in one place |
| `navidrome` | Your own music, streamed to your phone |
| `audiobookshelf` | Audiobooks and podcasts |
| `syncthing` | Keeps folders the same on your devices |
| `uptimekuma` | Tells you when a website or device is down |

Control panel > Server on the TV shows whether they're running.

Look at your photos in Media > Phone photos, but don't move, rename or delete them there: Immich loses track of them. Delete them in Immich instead. Paperless removes files from its inbox once it has taken them in. Kavita wants a folder for each book or series. Removing an app keeps its data and password.

### Block ads on your whole network

1. On the TV, open **More apps > Get apps > For the server > AdGuard Home** and install it.
2. In your router's settings, reserve this PC's address, so it never changes.
3. Set the router's **DNS server** to that address. The TV shows it, along with AdGuard's password.

While the PC is off, devices that use it have no internet. Setting the router's DNS back to automatic undoes everything. It can't block ads that come from the same servers as the videos, such as YouTube's and most in streaming apps.

### Cast from your phone

- **iPhone, iPad, Mac:** open **AirPlay** on the TV, then choose Duskbox under Screen Mirroring and enter the code.
- **YouTube:** open it on the TV, then use the cast button in the phone's YouTube app. If the TV isn't listed, turn on Device Discoverability in the TV app's settings.
- **Spotify and Jellyfin:** open them on the TV, then choose it from the devices list in the phone's app.
- **Android:** open **FCast** on the TV, and use the FCast or Grayjay app on the phone.

Netflix, Disney+ and similar only cast to devices Google has approved, which a home-built PC can't be.


### A home page for phones and computers

**Settings > Home page > Turn on**, then open `http://<pc name>.local` on a phone or computer. If another program already uses port 80, the TV shows an address that ends in `:8486`. Open new server apps once first, because some let their first visitor choose the password. If it says "Not set up", run `bash install.sh --ui-only` in the duskbox folder.

### Profiles and kids mode

Open the control panel, then **Settings > Profiles > Add someone**. Everyone gets their own home screen, wallpaper, weather, Jellyfin account and sign-ins for streaming sites. What you have now stays with the first profile. Switch with **Profile** in the control panel. After an hour without use, the TV asks who's watching.

For a child, open their profile and turn on **Kids profile**. Choose a PIN, the allowed apps and, if you like, a time for each day. Five minutes before the end there is a message, and at the end apps close. The PIN gives 30 more minutes.

- Settings, the desktop, the browser, Get apps, restarting and other profiles need the PIN.
- **It's a fence, not a safe.** The PC signs in by itself, so someone with a keyboard who knows computers can get around it.
- Inside an app, its own rules apply. YouTube shows all of YouTube, so use the kids settings in the apps too.
- The Jellyfin player, YouTube, Steam and Epic have one sign-in for everyone. Only streaming sites are separate.
- Switch to the child's profile before you hand over the controller.
- **Forgot the PIN?** Run `duskbox forget-pin` on the PC or over SSH. Open apps close, and you can choose a new one.


### Language

Duskbox asks for your language at the first start. To change it, open the control panel, then **Settings > Language**. Each profile has its own. The phone remote, phone alerts and the installer are only in English.

### Comfort and screen readers

**Settings > Comfort** has larger text, high contrast, less motion and evening dimming. In a kids profile it is in the control panel. Everyone's profile keeps its own choices. Dimming only changes Duskbox's own pages, not videos, games or other apps.

**Screen reader (not tested yet on a real PC):** Duskbox's pages are prepared for Orca, the screen reader for Linux.

1. With a keyboard, open the **Desktop** tile and a terminal, and run:
   ```bash
   sudo apt install orca
   mkdir -p ~/.config/environment.d && echo ACCESSIBILITY_ENABLED=1 > ~/.config/environment.d/accessibility.conf
   ```
   The second line tells Chrome, which shows the home screen, to work with a screen reader.
2. Open System Settings > Accessibility > Screen Reader and turn it on. **Windows key + Alt + S** also turns it on and off.
3. Restart the PC, because Chrome only checks this when it starts.

Orca should then read what you select, with the controller too. Its own key commands probably don't work yet: KDE added the support they need in Plasma 6.4, and Debian 13 has 6.3. Please tell us how it goes.

### Alerts on your phone

Install the free ntfy app, then on the TV open **Settings > Phone alerts > Turn on**. Scan the code (Android) or type the name shown (iPhone), and choose **Send a test**. Keep the name to yourself: anyone who knows it can read the messages. They pass through the public server ntfy.sh, unless you enter your own. With your own server and an iPhone, set `upstream-base-url` in ntfy's settings, or messages can take hours.

### Frame rate in games

**Settings > Performance overlay.** If Duskbox was installed before this existed, first run `sudo apt install mangohud mangohud:i386`.

## 6. Virtual machines and containers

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

## 7. Reach it from elsewhere

- **Anywhere:** run `sudo tailscale up`, sign in, and install [Tailscale](https://tailscale.com/download) on your other devices. Don't open ports on your router.
- **Terminal:** `ssh you@<pc address>`
- **Full desktop and games:** open `https://localhost:47990` in the PC's browser, create a Sunshine login, then pair the [Moonlight](https://moonlight-stream.org) app on the other device.

### All your games on one page

Open **More apps > All games**, or the last card above the Steam tile. **A** starts a game and **Y** shows its details. RetroArch games show up once you have scanned your own files there. If one doesn't start, open it once in RetroArch and choose a core.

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

Duskbox updates itself. Every 15 minutes it looks for a new version that passed all its tests, and installs it once the screensaver is on and no app is open. If the new version doesn't start, the old one comes back. To turn this off, or to update right away, open the control panel, then Settings > Updates.

By hand, in the duskbox folder:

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
| The installer stopped | Do what it says on the screen, then run `bash ~/duskbox/install.sh` again. Repeating it is safe |
| It stops at the same step again | `tail -n 30 ~/duskbox-install.log` shows the reason at the end |
| No internet during the setup | Use a cable, or run `sudo nmtui connect` and choose your Wi-Fi |
| Black screen after restarting | Press Ctrl + Alt + F3, sign in, run `nvidia-smi`. If that fails, check that Secure Boot is off |
| The home screen doesn't appear | `journalctl --user -u duskbox` |
| An app doesn't open | `tail ~/.local/share/duskbox-data/apps.log` |
| The D-pad does nothing in a streaming app | Close and reopen the app. Chrome adds the controller extension on its first start |

## Good to know

- The PC signs in by itself with no password, so anyone holding the controller is using your account. Browser logins are stored without a separate password.
- A paired phone can do anything a keyboard and mouse on the PC could, so only pair phones you trust. If the PC's address changes, phones must pair again; reserving its address in your router avoids that.
- YouTube uses [VacuumTube](https://flathub.org/apps/rocks.shy.VacuumTube), an unofficial app that shows YouTube's TV interface.
- Netflix, Disney+ and similar services often limit Linux to 720p or 1080p.
