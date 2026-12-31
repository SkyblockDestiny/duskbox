#!/usr/bin/env python3
r"""Finishes Jellyfin's first-time setup, so nobody else at home can claim it first. Does nothing once Jellyfin is set up.
    printf '%s\n' "$password" | python3 jellyfin-setup.py <user name>
The password only comes in on stdin. It is sent to Jellyfin on this PC, and never printed or saved."""
import getpass, http.client, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

URL = "http://127.0.0.1:8096"
DRM = Path(os.environ.get("DUSKBOX_DRM") or "/sys/class/drm")  # the check on GitHub pretends to have an AMD chip
LIBRARIES = (("Movies", "movies"), ("Shows", "tvshows"), ("Music", "music"))  # each is also the folder's name in /media
# Unlike Jellyfin's defaults: notice new files, and keep subtitles with its own data, because /media is read-only
OPTIONS = {"EnableRealtimeMonitor": True, "SaveSubtitlesWithMedia": False}
CODECS = ["h264", "hevc", "vp9"]  # Ryzen graphics decode all of these. Newer ones dropped VC-1, which is on by default
AUTH = 'MediaBrowser Client="Duskbox setup", Device="Duskbox", DeviceId="duskbox-setup", Version="1.0"'
# No proxy, so the password can't leave this PC through one
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Stop(Exception):
    """A reason to give up, in words for the user."""


class Jellyfin:
    def __init__(self, url):
        self.url, self.token = url, None

    def call(self, path, body=None, post=False, timeout=60, **query):
        url = f"{self.url}/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        data = json.dumps(body).encode() if body is not None else b"" if post else None
        headers = {"Authorization": AUTH + (f', Token="{self.token}"' if self.token else ""), "Content-Type": "application/json"}
        with OPENER.open(urllib.request.Request(url, data, headers), timeout=timeout) as r:
            text = r.read()
            return json.loads(text) if text and "json" in r.headers.get("Content-Type", "") else text.decode()

    def wait(self, seconds):
        """Waits for the real server. While Jellyfin starts, a stand-in answers that always says it was never set up,
        so only trust the answer once /health says Healthy; the stand-in says Degraded."""
        end = time.monotonic() + seconds
        while True:
            try:
                if self.call("health", timeout=5).strip() == "Healthy":
                    return self.call("System/Info/Public", timeout=5)["StartupWizardCompleted"]
            except (OSError, http.client.HTTPException, ValueError, KeyError):
                pass  # not up yet
            if time.monotonic() > end:
                raise Stop("Jellyfin isn't answering.")
            time.sleep(1)

    def sign_in(self, name, password):
        self.token = self.call("Users/AuthenticateByName", {"Username": name, "Pw": password})["AccessToken"]

    def wizard(self, name, password):
        config = self.call("Startup/Configuration")
        self.call("Startup/Configuration", {**config, "ServerName": config.get("ServerName") or "Duskbox"})
        self.call("Startup/User")  # looks like a read, but this is what creates the first user
        try:
            self.call("Startup/User", {"Name": name, "Password": password})
        except urllib.error.HTTPError as err:
            if err.code != 403:
                raise
            # There is a password already. Fine if an earlier run of this got that far, so see if ours opens it
            try:
                self.sign_in(name, password)
            except urllib.error.HTTPError:
                raise Stop("Someone already started Jellyfin's setup with another password. If that wasn't you, start over with an empty config folder.") from None
        self.call("Startup/RemoteAccess", {"EnableRemoteAccess": True})  # Tailscale counts as remote
        self.call("Startup/Complete", post=True)

    def libraries(self):
        have = {f["Name"] for f in self.call("Library/VirtualFolders")}
        for name, kind in LIBRARIES:
            if name not in have:  # adding a name twice would make "Movies2"
                self.call("Library/VirtualFolders", {"LibraryOptions": OPTIONS}, name=name, collectionType=kind,
                          paths=f"/media/{name}", refreshLibrary="true")

    def transcoding(self):
        """Converts video on the AMD graphics chip, which leaves the graphics card free for games."""
        device = amd_device()
        if device:
            now = self.call("System/Configuration/encoding")
            self.call("System/Configuration/encoding", {**now, "HardwareAccelerationType": "vaapi", "VaapiDevice": device,
                                                        "EnableHardwareEncoding": True, "HardwareDecodingCodecs": CODECS})
        return device


def amd_device():
    for node in sorted(DRM.glob("renderD*")):
        try:
            if (node / "device/vendor").read_text().strip() == "0x1002" and Path("/dev/dri", node.name).exists():
                return f"/dev/dri/{node.name}"
        except OSError:
            pass


def setup(name, password, url=URL, wait=180):
    """Returns False if there was nothing to do."""
    j = Jellyfin(url)
    if j.wait(wait):
        print("Jellyfin was already set up, so nothing changed.")
        return False
    j.wizard(name, password)
    print(f'Jellyfin is set up. Sign in as "{name}".')
    try:
        j.sign_in(name, password)
        j.libraries()
        print("Added the libraries " + ", ".join(n for n, _ in LIBRARIES) + ".")
        device = j.transcoding()
        print(f"Video conversion uses {device}." if device else "No AMD graphics found, so video conversion stays as it was.")
    except (OSError, http.client.HTTPException, ValueError, KeyError) as err:
        raise Stop(f"The account works, but the rest didn't finish ({err}). Add what's missing in Jellyfin's Dashboard.") from None
    finally:
        if j.token:
            try:
                j.call("Sessions/Logout", post=True)
            except (OSError, http.client.HTTPException):
                print("Couldn't sign out of Jellyfin. You can remove \"Duskbox setup\" under Dashboard > Devices.", file=sys.stderr)
    return True


def main():
    if len(sys.argv) != 2 or not sys.argv[1].strip() or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    try:
        password = getpass.getpass("Password for Jellyfin: ") if sys.stdin.isatty() else sys.stdin.buffer.readline().decode().rstrip("\r\n")
        if not password.strip():
            raise Stop("No password came in, so Jellyfin wasn't set up.")
        setup(sys.argv[1], password)
    except (Stop, OSError, http.client.HTTPException, ValueError, KeyError) as err:
        # A UnicodeDecodeError would show the password's bytes
        sys.exit("The password isn't valid text." if isinstance(err, UnicodeError) else str(err) if isinstance(err, Stop) else
                 f"Jellyfin stopped answering halfway ({err}). Run this again.")


if __name__ == "__main__":
    main()
