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

Answer `y`, and accept Steam's licence if it asks. When it finishes:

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
7. **Media:** goes in `~/Media`. For another drive, add a line to `~/server/jellyfin/compose.yaml` and run `sudo docker compose up -d` in that folder.

## 6. Reach it from elsewhere

- **Anywhere:** run `sudo tailscale up`, sign in, and install [Tailscale](https://tailscale.com/download) on your other devices. Don't open ports on your router.
- **Terminal:** `ssh you@<pc address>`
- **Full desktop and games:** open `https://localhost:47990` in the PC's browser, create a Sunshine login, then pair the [Moonlight](https://moonlight-stream.org) app on the other device.

## Updating

```bash
cd ~/duskbox && git pull && bash install.sh --ui-only
```

Restart afterwards. For everything else: `sudo apt update && sudo apt full-upgrade && sudo flatpak update`.

## If something goes wrong

| Problem | Try |
|---|---|
| The installer stopped | Read the last lines, then run `bash install.sh` again. Repeating it is safe |
| Black screen after restarting | Press Ctrl + Alt + F3, sign in, run `nvidia-smi`. If that fails, check that Secure Boot is off |
| The home screen doesn't appear | `journalctl --user -u duskbox` |
| An app doesn't open | `tail ~/.local/share/duskbox-data/apps.log` |
| The D-pad does nothing in a streaming app | Close and reopen the app. Chrome adds the controller extension on its first start |

## Good to know

- The PC signs in by itself with no password, so anyone holding the controller is using your account. Browser logins are stored without a separate password.
- The phone remote uses your home network without encryption. Only paired phones can use it, but don't type important passwords with it.
- YouTube uses [VacuumTube](https://flathub.org/apps/rocks.shy.VacuumTube), an unofficial app that shows YouTube's TV interface.
- Netflix, Disney+ and similar services often limit Linux to 720p or 1080p.
