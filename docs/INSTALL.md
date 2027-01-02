# Install Duskbox

From an empty PC to the home screen. You don't need to know Linux. You need:

- a USB stick of 2 GB or more. **Everything on it will be erased**
- a keyboard, for the setup only
- an internet cable to your router if possible. Wi-Fi can work too
- another computer to make the USB stick, and your phone

With an NVIDIA graphics card, it has to be a GTX 16, an RTX 20 or newer. The driver doesn't work with older ones, such as a GTX 10. The setup tells you before it installs anything if yours is too old.

**The drive you choose in the new PC is erased too.** Copy anything you want to keep first.

## 1. Make the USB stick

On any computer:

1. Download **duskbox.iso** from the [download page](https://github.com/SkyblockDestiny/duskbox/releases/tag/usb-image). It is Debian, the Linux system underneath, with Duskbox added.
2. Get [balenaEtcher](https://etcher.balena.io) and open it.
3. Pick the file you downloaded, pick the USB stick, and press **Flash**. Check the stick's name and size first.
4. Wait until it says it's done. It also checks the stick by itself.

- **On Windows:** choose the Etcher for Windows and say Yes when Windows asks for permission. Afterwards Windows may say that you need to format the disk. Choose **Cancel**: the stick is fine, Windows just can't read it.
- **On a Mac:** the Etcher for "arm64" is for Macs with an Apple chip, "x64" for Intel. It asks for your Mac's password. Afterwards the Mac may say that the disk isn't readable. Choose **Eject**.
- **If it fails:** try another USB port or another stick. That is the usual reason.

## 2. Change four settings in the BIOS

The BIOS is the PC's own settings screen. Turn the new PC on while tapping **Delete** (on some PCs **F2**), and look for these. The names differ a little on each PC. If it shows only a few settings, look for **Advanced Mode**, often **F7** or **F2**.

| Setting | Value | Why |
|---|---|---|
| Secure Boot | Off | The NVIDIA driver needs this |
| Integrated graphics | On | Jellyfin uses it, leaving the graphics card free for games |
| EXPO | On | Runs the memory at its full speed |
| Restore on AC power loss | On | The PC comes back after a power cut |

**Where is Secure Boot?** Usually under **Boot** or **Security**. On ASUS boards there is no plain Off: set **OS Type** to **Other OS**. If you see "Secure Boot state", that line only shows how it is now.

Save and exit, usually with **F10**. On a Ryzen 7000 or newer, the screen can stay black for several minutes after you turn EXPO on, because the PC is testing its memory. Leave it on and wait. If the PC doesn't start well afterwards, turn EXPO off again. Everything works without it.

Plug the TV into the **graphics card**, not the motherboard. Its connectors are lower down on the back, and lie sideways.

## 3. Install

### Part one: Debian

1. Put the USB stick in and turn the PC on while tapping the key for the boot menu, usually **F8** (ASUS), **F11** (MSI, ASRock) or **F12** (Gigabyte). Choose the USB stick. If it's in the list twice, take the one with **UEFI** in front.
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
   | Films and shows | Jellyfin plays your own films on the TV and every other device. You choose a password for it | Yes, with a different password |
   | Steam | For PC games. Steam shows its maker's agreement when you make an account | Yes |
   | Virtual machines | Runs other systems, such as Windows, in a window. Most people don't need it | No |
   | More apps for your home | A list to pick from, such as Immich for phone photos, Uptime Kuma, Plex or Cockpit. Type the numbers you want | None |

4. Check the list of your choices and press **Enter**. Nothing is changed before this. Then type the password you sign in with once more.
5. Wait. It shows which step it's at, and a counter that keeps moving. The downloads are big, so on a slow connection this can take more than an hour.
6. At the end it shows **this PC's address**. Write it down, then press **Enter** to restart. The home screen opens by itself.

**If it stops with a problem**, it says what to do. Running it again is safe, and what is already there isn't downloaded again. It asks its questions again, so give the same answers.

**If the power went out or you turned the PC off:** turn it on and sign in. It offers to continue. If you see a sign-in screen with a picture instead of only text, press **Ctrl + Alt + F3** first and sign in there.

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

1. **Controller:** the easiest start is a USB cable. For Bluetooth, open the control panel, then **Settings > Controllers and headphones**, and put the controller in pairing mode:
   - **Xbox:** turn it on, then hold the small button beside the USB port until the logo blinks quickly.
   - **PlayStation:** with the controller off, hold **PS** and **Create** (on a PS4 controller **Share**) until the light blinks quickly.
   - If it isn't found, unpair it from the console or phone it was used with, and move closer. Many motherboards need their Wi-Fi antennas screwed on for Bluetooth too.
2. **Jellyfin:** open `http://<pc address>:8096` on any device at home and sign in with your user name and the Jellyfin password you chose. The installer showed the address at the end, and the control panel shows it under Server. If the page asks you to set it up instead, do that straight away, because the first person to open it becomes its admin.
3. **Picture:** open the **Settings** tile, then its display page. Choose 3840x2160 at 60 Hz. For HDR, first turn on the TV's enhanced mode for that HDMI port, then turn on HDR on the same page. See [Picture and sound](#picture-and-sound) if a choice is missing.
4. **Jellyfin video conversion:** already on for AMD graphics. To check or change it: Dashboard > Playback > VAAPI, then pick the AMD device. `ls -l /dev/dri/by-path` shows which `renderD` number is which graphics chip.
5. **Continue watching:** in the control panel, open Settings > Jellyfin account and enter the code it shows in Jellyfin under your profile > Quick Connect.
6. **Phone remote:** Settings > Phone remote, then scan the code with your phone.
7. **Streaming apps:** open each one and sign in. Press **Y** for the on-screen keyboard, or use a real one.
8. **Media:** goes in the shared **Media** folder. See the next step.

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

### One big folder from several drives

Two drives of the same size? Use a mirror, above: it is simpler and always up to date. For three or more drives of **different sizes**:

```bash
bash pool.sh setup
```

It shows them as one folder, `Drives/Pool`. The biggest drive holds recovery data instead of files, so if any one drive breaks, its files come back.

- **Know the limit:** the recovery data is updated every night at 5:00. Files you added or changed since then aren't safe yet. That suits films and photos, not files that change all day.
- **A drive broke:** put in a new one, add it with `bash nas.sh add-drive`, then run `bash pool.sh replace OLD NEW` with their names.
- **Many files gone at once:** the nightly update stops and the TV tells you, so a mistake can still be undone.
- **How it's doing:** on the TV, under **Drives and people > The drive pool**.
- **Take it apart:** `bash pool.sh off`. Every file stays on the drive it is on.

Duskbox doesn't use ZFS. Its mirrors use btrfs, which also repairs damaged files and keeps snapshots, and is part of Linux itself.

### Back up your files

**On the TV:** add an empty second drive under **Settings > File sharing > Drives and people > Add a drive**, then choose **Backups > Set up backups** on the same page. **Get files back** is there too: pick a day and what you want, and it arrives in a new folder in your home folder.

**In a terminal** you can also back up to another computer that allows SSH, get back a single file, or put what comes back on another drive:

```bash
bash backup.sh setup
```

It asks where the copies go and what to include, then shows a **key**, like the TV does. Write it down on paper: if this PC breaks, nobody can open the backup without it. From then on it backs up every night at 2:30, and the TV tells you if that fails. Photos from your phones are always included; movies only if you want.

- **Get files back:** `bash backup.sh restore`. Pick a day, then everything or one folder. It all goes into a new folder, so nothing you have is overwritten. Try it once, so you know how.
- **Back up now:** `bash backup.sh now`, or **Back up now** on the TV
- **Game saves:** those from Steam, Epic Games and RetroArch are included unless you say no; the games themselves never are. Games that save in their own install folder, and Linux games that save elsewhere, are not covered. If you set up backups before this was added, game saves are now included too. To leave them out, run `bash backup.sh setup` again.
- **See how it's going:** `bash backup.sh status`, or the same page on the TV
- **Stop:** `bash backup.sh off`. The backups you have stay.
- **A second place, such as away from home:** `bash backup.sh offsite setup`. It runs beside the first backup, with its own key, every night at 3:30. All the commands work with `offsite` in front. The other computer has to be a Linux PC, a NAS or a Mac that is on at night and allows SSH. If it isn't at your home, put [Tailscale](https://tailscale.com/download) on both and give its Tailscale address.
- **On a new PC:** install Duskbox, add the backup drive, set up backups again on the TV or with `bash backup.sh setup`, choose that drive and type your key. Then get your files back.
- **If the TV says to run the installer again:** your Duskbox is from before this was added. Run `bash ~/duskbox/install.sh` once.

It keeps one backup a day for a week, one a week for five weeks and one a month for a year. A drive in the same PC doesn't help against fire or theft, but a computer somewhere else does. Server apps pause for a few seconds while their databases are copied, and with AdGuard Home the internet can stall for that moment.

### Add apps

On the TV, open **More apps > Get apps**. Pick a category or search. Apps come from [Flathub](https://flathub.org) and get their own tile under More apps. The ones under **For the server** run in the background for all your devices.

In a terminal, `bash apps.sh list` shows the server apps, and `bash apps.sh add homeassistant` installs one. For most apps Duskbox makes the first account, and the TV shows its name and password. Open Home Assistant, Audiobookshelf and Uptime Kuma soon after adding them, because whoever opens those first chooses the password.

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
| `navidrome` | Your own music, on the TV and your phone |
| `newfoundland` | Suggests songs you don't have yet, from what you play |
| `audiobookshelf` | Audiobooks and podcasts |
| `syncthing` | Keeps folders the same on your devices |
| `uptimekuma` | Tells you when a website or device is down |
| `plex` | Plays your films and shows with the Plex app. Jellyfin already does this without an account, so you only need it if you like Plex better |
| `seerr` | Everyone at home can ask for films and shows, and you approve them |
| `radarr`, `sonarr` | Look for the films and shows you approved, and sort them into Media > Movies and Media > Shows |
| `ombi` | Everyone at home can ask for music, and you approve it |
| `lidarr` | Looks for the music you approved, and sorts it into Media > Music |
| `prowlarr` | Keeps the download sources for Radarr, Sonarr and Lidarr in one place |
| `qbittorrent` | Downloads what you approved, for Radarr, Sonarr and Lidarr |
| `cockpit` | Manages this PC from a browser: drives, logs, programs and a terminal |

Control panel > Server on the TV shows whether they're running.

Look at your photos in Media > Phone photos, but don't move, rename or delete them there: Immich loses track of them. Delete them in Immich instead. Paperless removes files from its inbox once it has taken them in. Kavita wants a folder for each book or series. Removing an app keeps its data and password.

### Play your own music

1. Install **Navidrome** under **More apps > Get apps > For the server**. The TV then shows its address, name and password.
2. Put your songs in Media > Music, with a folder for each album. You can do that from any computer, through the shared folders. They show up by themselves.
3. **On the TV**, open Navidrome under More apps and sign in once. Typing is easiest with the phone remote.
4. **On your phone**, get a free app such as Amperfy for iPhone or Ultrasonic for Android, and give it the same address, name and password. With Tailscale it also works away from home.

**Playlists that make themselves:** every night at 4, Navidrome fills these from what you play, with an add-on called [NaviBeat Mixes](https://github.com/nenadjokic/navibeat-mixes). They show up on the TV and in every phone app, and nothing about you leaves the PC. New Music is there from the start, and the rest fill up as you listen: Daily Mix 1 to 3, On Repeat, Weekly Discovery (songs you have but hardly played), Rediscover, Your Loved Songs and a yearly Wrapped. More kinds can be turned on in Navidrome, under **Settings > Plugins**.

To give everyone their own playlists, add more people in Navidrome's own settings. It only plays music files you have: songs from Spotify or Apple Music subscriptions can't be copied into it. If you added Navidrome before January 2027, it keeps the account you made.

### Find new music

Install **Newfoundland** under **More apps > Get apps > For the server**. It brings Navidrome along if you don't have it, and gets its own tile on the TV. On a phone or computer, open port 8097 of this PC's address. Everyone signs in with their own Navidrome name and password, and gets their own list.

- **Every morning** there are 30 new songs by artists like the ones you play. Press a cover to listen for 30 seconds, or the big play button to hear them all.
- **Get the album** asks Ombi for it, if you have Ombi and Lidarr. People who aren't an admin in Navidrome ask you first, and you see that in Newfoundland.
- **More like this** and **Not for me** change the next lists.
- **Coming from Spotify?** Press **Your taste** there, and bring your history or your playlists, so it knows you from the first day. You can name your favourite artists there too.

It uses about 20 MB of memory. It looks up artists and genres at Deezer, without an account and without saying who you are. It is a project of its own, for anyone with Navidrome: [Newfoundland on GitHub](https://github.com/SkyblockDestiny/newfoundland).

### Let others ask for films

1. Install **Seerr** and open port 5055 of this PC's address on a computer or phone. Choose Jellyfin, type `jellyfin` as the address and `8096` as the port, and sign in with your Jellyfin name and password. Do this soon, because whoever does it first is in charge.
2. Everyone with a Jellyfin account can now sign in there and ask. You approve or decline under **Requests**. For a message on your phone, turn on ntfy in Seerr under **Settings > Notifications**.
3. That is enough if you add films yourself: put them in Media > Movies or Media > Shows, and Seerr notices once Jellyfin has them.

**Radarr, Sonarr, Prowlarr and qBittorrent** can do that part: look for it, download it and sort it. Duskbox makes their accounts and connects them to each other. One thing is left to you: in Seerr, under **Settings > Services**, add Radarr with the address `radarr` and port `7878`, and Sonarr with `sonarr` and `8989`. Each asks for a key, which is in that app under **Settings > General**.

**Where it comes from:** Prowlarr starts with one source, the [Internet Archive](https://archive.org), which has old films that belong to everyone, and live concerts shared with the artists' permission. Not everything on it is free to use, so look before you download. Newer films and most well-known music aren't there. You can add other sources in Prowlarr, but only use ones you're allowed to download from: Netflix, Spotify and film shops don't allow it.

**Good to know:** qBittorrent also uploads what it downloads to others, until it has given back as much as it took. They can see your internet address while it does. It opens nothing on your router.

### Let others ask for music

1. Install **Navidrome** to play music, **Ombi** to ask for it, and **Lidarr** to look for it and sort it. Duskbox makes their accounts and connects Ombi to Lidarr.
2. Open Ombi, at port 3579 of this PC's address, and sign in with the name and password on the TV. Under **Users**, make an account for everyone who may ask. To let them sign in with Jellyfin instead, set it up under **Settings > Media Server**.
3. They search for an artist or album and ask for it. You approve or decline under **Requests**. Approved music goes to Media > Music, and Navidrome plays it.

Prowlarr and qBittorrent do the finding and downloading, as [for films](#let-others-ask-for-films). Without them you still see what people want, and can add it to Media > Music yourself.

### Use Claude

The Claude app is under **More apps**, and Claude Code is the command `claude` in a terminal. Both come from Anthropic and are updated with your security updates. Sign in with your own account: chatting works with a free one, and Claude Code needs a paid plan. Nothing is sent to Anthropic until you use them.

Signing in and chatting are easiest with a keyboard, or with the phone remote. The first time, the PC may ask to make a "wallet" that keeps you signed in. Leave its password empty if you don't want to type one after every restart.

If you had Duskbox before January 2027, run `bash ~/duskbox/install.sh` once to get them. To remove them: `sudo apt remove claude-desktop claude-code`.

### Run your own programs

For a bot, a scanner or anything else that should run day and night. Each gets its own container, so if one crashes or uses too much memory, the others carry on:

```bash
bash own.sh add mybot ~/mybot
```

- **Python:** a folder with your `.py` files, and a `requirements.txt` if it needs packages. Is there more than one file? Say which one starts it: `--run "python scan.py"`.
- **Node, a Dockerfile or a compose.yaml** work too.
- **Keys and passwords** go in a file called `.env` in that folder, as `NAME=value`. Others on this PC can't read it once it's added.
- **A web page:** add `--port 8000`, with the port your program uses. It then shows on the TV's Server page. Anyone at home can open it, so give it a password if that matters.
- **Memory:** 1 GB each, or what you choose with `--memory 2g`.
- **On the TV:** **Settings > Your programs** shows whether each one runs and what it printed last, and can stop and start it. If one keeps crashing, the TV tells you, and your phone too if phone alerts are on.
- **See what it prints:** `bash own.sh logs mybot`. **New version:** `bash own.sh update mybot ~/mybot`. What the program saved next to its own files stays.

Everything it saves is in the nightly backup, and databases are copied in one piece. To get a message when one stops, add Uptime Kuma and let your program open an Uptime Kuma "push" address now and then.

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

For a child, open their profile and turn on **Kids profile**. Choose a PIN, the allowed apps and, if you like, a time for each day. Five minutes before the end there is a message, and at the end apps close. You can also set a bedtime, and another limit for Saturday and Sunday. The PIN gives 15, 30 or 60 more minutes. **Lock for the kids**, under Who's watching?, locks the TV at once.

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

- **Anywhere:** on the TV, choose **Settings > Away from home > Turn on**, scan the code with your phone and sign in. Then install [Tailscale](https://tailscale.com/download) on your other devices and sign in with the same account. Don't open ports on your router. Tailscale asks you to sign in again after about 6 months, unless you turn off key expiry for this PC at login.tailscale.com. In a terminal, `sudo tailscale up` does the same.
- **Manage the PC from a browser:** install Cockpit under **Get apps > For the server**, then open `https://<pc address>:9090`.
- **Terminal:** `ssh you@<pc address>`
- **Full desktop and games:** open `https://localhost:47990` in the PC's browser, create a Sunshine login, then pair the [Moonlight](https://moonlight-stream.org) app on the other device.

### All your games on one page

Open **More apps > All games**, or the last card above the Steam tile. **A** starts a game and **Y** shows its details, where you can also make it a favourite. Favourites stay on top. RetroArch games show up once you have scanned your own files there. If one doesn't start, open it once in RetroArch and choose a core.

### Rocket League and other Epic games

1. Open **More apps > Epic Games** and sign in. A keyboard and mouse make this part easier.
2. Install Rocket League. The first Windows game also downloads Proton, which takes a while once.
3. From then on, **More apps > Rocket League** starts it directly. In the launcher the controller moves the mouse; in a game it works as a normal controller. Hold View + Menu to come back.

This is Epic's own Linux launcher, which is still a preview, so expect the odd bug. If you own Rocket League on Steam, playing it there works too.

Fortnite won't run on this setup: its anti-cheat needs Secure Boot and an NVIDIA driver signed by a company it knows, and this one is built on your own PC.

### Windows games outside Steam

Windows games from Steam need nothing: Steam fetches its own Proton the first time. For others, such as games from GOG or itch.io:

1. From any computer, open the shared folders and copy the game's folder, or its installer, into **Shared > Windows games**.
2. On the TV, open **More apps > Windows games**. It's there by itself. An installer shows up as "Install ...", and what it installed appears next to it afterwards.
3. Press A. If there are several programs in a folder, Duskbox picks the one that looks most like the game.

Installers need a mouse: the left stick moves it, and A clicks. Inside a game, the controller works as a normal one. Hold View + Menu to come back.

Not every game runs. Look yours up on [ProtonDB](https://www.protondb.com) first. Games with a strict anti-cheat, such as Fortnite and Valorant, refuse to. Saves in the usual Windows places are in the nightly backup, the games themselves aren't.

**Only run programs you trust.** A Windows program can read and change your files, just as on Windows. In Work mode, a double-click on an `.exe` opens it too, and asks first. Plain Wine is there as well, as `wine` in a terminal. To use this Proton for a game in Steam, choose GE-Proton under the game's **Properties > Compatibility**.

### Play on a Steam Deck

1. On the PC, set up Sunshine as above.
2. On the Deck, switch to desktop mode, install **Moonlight** from Discover, and add it to Steam so it also shows in gaming mode.
3. Open Moonlight, pick the PC and enter the code it shows on Sunshine's PIN page.
4. In Moonlight, start with 1280x800, 60 FPS and 30 Mbps, with HEVC. Raise them once it's smooth.

For the least delay, connect the PC to the router with a cable. If it has to use Wi-Fi, use the 5 or 6 GHz band for both devices and keep them close to the router. Both being on Wi-Fi makes every frame travel through the air twice.

Leave the TV on while streaming. Sunshine shows what the PC sends to its screen, so with the TV off there may be nothing to show. A cheap HDMI dummy plug gets round that.

## Updating

When there is a new version, the TV says so. Open the control panel, then **Settings > Updates** to read what's new and install it, whenever it suits you. Nothing is installed or restarted without you. Only versions that passed every test are offered, and if the new one doesn't start, the old one comes back.

To let it update by itself, choose **Turn on automatic updates** there. It then waits until the screensaver is on and no app is open.

By hand, in the duskbox folder:

```bash
cd ~/duskbox && git pull && bash install.sh --ui-only
```

Restart afterwards. Or open the control panel, then Settings > Updates. For everything else: `sudo apt update && sudo apt full-upgrade && sudo flatpak update`.

## If something goes wrong

Start with this. It checks everything and says what to do:

```bash
duskbox doctor
```

**Where to type it:** open the **Desktop** tile and then Konsole. If the TV shows nothing useful, press **Ctrl + Alt + F3** on a keyboard and sign in with your user name and password. **Ctrl + Alt + F1** or **F2** goes back. Or from another computer at home: open Terminal (Mac) or PowerShell (Windows) and type `ssh name@address`, with your user name and the address you wrote down.

If it says "command not found", the setup didn't get that far. Then type `bash ~/duskbox/duskbox doctor`.

| Problem | Try |
|---|---|
| The installer stopped | Do what it says on the screen, then run `bash ~/duskbox/install.sh` again. Repeating it is safe |
| It stops at the same step again | `tail -n 30 ~/duskbox-install.log` shows the reason at the end |
| No internet | Use a cable, or run `sudo nmtui connect` and choose your Wi-Fi. If the list stays empty, screw on the Wi-Fi antennas. Some very new Wi-Fi chips don't work with Debian 13 yet: use a cable |
| The USB stick isn't in the boot menu | Try a USB port on the back. If it still isn't there, make the stick again |
| Black screen after restarting | See [below](#black-screen-or-a-wrong-picture) |
| No sound | See [Picture and sound](#picture-and-sound) |
| Forgot a password | See [below](#forgot-a-password) |
| The home screen doesn't appear | `duskbox restart`, then `duskbox logs` |
| An app doesn't open | `tail ~/.local/share/duskbox-data/apps.log` |
| The D-pad does nothing in a streaming app | Close and reopen the app. Chrome adds the controller extension on its first start |

### Black screen or a wrong picture

1. Wait two minutes. Check that the TV is on the right HDMI input, and that the cable is in the **graphics card**.
2. Turn the TV off and on. If you still see nothing, restart the PC with the TV already on.
3. Press **Ctrl + Alt + F3**. If text appears, sign in and type `duskbox doctor`. If not, use another computer with `ssh`, as above.
4. "Secure Boot is on": turn it off in the BIOS, step 2 of this guide. Nothing has to be installed again.
5. "The driver isn't loaded" or "isn't installed": run `bash ~/duskbox/install.sh` again.
6. "Your NVIDIA graphics card is too old": it needs a GTX 16, an RTX 20 or newer. Put a newer card in, then run `bash ~/duskbox/install.sh` again.
7. Black only since you changed the resolution or HDR: try another HDMI cable. On the TV, turn the enhanced HDMI mode for that port on.

### Picture and sound

- **4K at 60 Hz or HDR is missing:** turn on the TV's enhanced mode for that HDMI port. It has a different name on each TV, such as Input Signal Plus, HDMI Deep Colour or Enhanced format. Some TVs have it on only some ports. Use a cable marked High Speed or better.
- **4K at 120 Hz:** needs HDMI 2.1, which NVIDIA cards have from the RTX 30 on. An RTX 20, such as the 2080 Ti, stops at 4K and 60 Hz over HDMI. Many TVs also take 2560x1440 at 120 Hz, which works and is smoother in games. Adapters from DisplayPort to HDMI 2.1 exist, but not all of them work well, and we haven't tested any.
- **HDR looks pale or too dark:** turn it off again on the display page. HDR on Linux is still new.
- **No sound from the TV:** open the control panel. If it shows **Sound from**, press it until it names your TV or graphics card. Check that the sound isn't muted there, on the TV or on a soundbar. If the TV isn't in the list, restart the PC with the TV on.

### Forgot a password

- **For the shared folders:** `bash ~/duskbox/nas.sh password`
- **The kids PIN:** `duskbox forget-pin`
- **The one you sign in to the PC with:** you need a keyboard at the PC. This keeps all your files.
  1. Restart. When a menu with "Debian GNU/Linux" shows for a few seconds, press **e**.
  2. Find the line that starts with `linux`. Go to its end with the **End** key, type a space and then `init=/bin/bash`. The keyboard may act like an American one here.
  3. Press **Ctrl + X**. Text appears that ends in `#`.
  4. Type these one at a time, with your own user name:
     ```bash
     mount -o remount,rw /
     passwd name
     exec /sbin/init
     ```
     `passwd` asks for the new password twice. Nothing shows while you type. The last line starts the PC as usual.
  - If you forgot the user name too, type `ls /home` first.

This also shows that anyone with a keyboard at the PC can get in. That's normal for a PC whose drive isn't encrypted.

### Where the logs are

| What | How to see it |
|---|---|
| Duskbox | `duskbox logs` |
| The setup | `tail -n 30 ~/duskbox-install.log` |
| Apps opened on the TV | `tail ~/.local/share/duskbox-data/apps.log` |

### Ask for help

```bash
duskbox report
```

This makes one file, `duskbox-report.txt`, with what the checks say and the latest messages. It is only saved on your PC, nothing is sent. Your name, email addresses, network addresses and long codes are taken out. **Still read it first**, because names of films, files or places can be in it. Then open an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new/choose), say what you did and what happened, and paste what is in the file. Everyone can read issues. Never post passwords, backup keys, or photos that show a code or an address.

## Good to know

- The PC signs in by itself with no password, so anyone holding the controller is using your account. Browser logins are stored without a separate password.
- A paired phone can do anything a keyboard and mouse on the PC could, so only pair phones you trust. If the PC's address changes, phones must pair again; reserving its address in your router avoids that.
- YouTube uses [VacuumTube](https://flathub.org/apps/rocks.shy.VacuumTube), an unofficial app that shows YouTube's TV interface.
- Netflix, Disney+ and similar services often limit Linux to 720p or 1080p.
