# Security

## Report a security problem

Please don't describe it in public. Open an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new) that only says you found a security problem, without details, and we'll agree on a private way to share the rest.

Only the newest version gets fixes. Update from Settings > Updates on the TV, or with `duskbox update`.

## What Duskbox protects, and what it doesn't

- **The home screen** can only be reached from the PC itself.
- **Shared files** need a password, and only home networks and Tailscale can connect.
- **The phone remote** is off until you turn it on. Phones pair with a one-time code, and what you press and type is encrypted. The page itself comes over plain HTTP, so use it on a network you trust.
- **The home page** is off until you turn it on. Everyone on your home network and Tailscale can then open it without a password. It shows which apps this PC runs and how to open them, never passwords, file names or people, and nothing can be changed there. It runs as a separate user that can't enter home folders, and systemd opens port 80 for it, so no other program gets that right.
- **Tools that run as root** do a fixed list of things. Any program running as your user can ask for them. The one for drives never prepares a drive that isn't completely blank, but it can add and repair drives, and change the passwords of the shared folders.
- **Someone at the PC** can use your account. It signs in by itself without a password, because it is a TV box. The drive isn't encrypted, so someone who takes the PC or its drive can read what is on it.
- **Problem reports** are only made when you type `duskbox report`, and stay on the PC until you share them yourself. Names, addresses and long codes are taken out, but read a report before you post it.
- **With virtual machines set up**, programs running as your user can control the whole PC through them.

Don't open Duskbox's ports to the internet. To reach it from elsewhere, use Tailscale, as the [guide](docs/INSTALL.md) explains.
