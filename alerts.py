"""Phone alerts: passes the important notices on to the owner's phone through ntfy (ntfy.sh, or a server of their own). Off until turned on."""
import http.client, ipaddress, json, re, secrets, threading, time, urllib.error, urllib.parse, urllib.request

from system import log, quiet

PUBLIC = "https://ntfy.sh"
WEEK = 7 * 86400
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # none that look alike, because people type it over
# Start of a notice's id -> what the phone gets. Never the notice's own text: a drive can be named after a person, and strangers run the server.
# The last one: whether it may come at night
KINDS = (
    (("drive-", "care-"), "A drive is reporting errors", "Copy anything important off it soon. The TV shows which drive it is.", True),
    (("closed-", "mirror-"), "A drive is missing or broken", "The TV shows which drive it is and what to do.", True),
    (("backup",), "The backup needs a look", "It failed, is damaged or is too old. The TV shows what to do.", False),
    (("disk-",), "Storage is almost full", "The TV shows which drive it is.", False),
    (("heat-",), "The PC is running very hot", "Check that the fans turn and nothing blocks the air vents.", False),
    (("jellyfin",), "Jellyfin isn't answering", "Your library may not play. If it doesn't come back soon, restart the PC.", False),
    (("update-failed",), "Duskbox couldn't update itself", "The old version is still in use. It tries again later.", False))


def kind(notice):
    return next((k for k in KINDS if notice.startswith(k[0])), None)


def new_topic():
    """Whoever knows the name can read the messages, so nobody may be able to guess it: 20 characters are about 99 bits"""
    return "-".join("".join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(4))


def night(at):
    return not 8 <= time.localtime(at).tm_hour < 22


def clean_server(typed):
    """The server's address in full, or ValueError with what is wrong with it"""
    typed = typed.strip().lower().rstrip("/") if isinstance(typed, str) else ""
    wrong = ValueError("That isn't an address Duskbox can use. Type it like ntfy.example.com or 192.168.1.20:8080.")
    scheme, _, rest = typed.rpartition("://")
    m = re.fullmatch(r"([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)(?::(\d{1,5}))?", rest)
    if scheme not in ("", "http", "https") or not m or ".." in m[1] or m[2] and not 0 < int(m[2]) < 65536:
        raise wrong
    host = m[1]
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if re.fullmatch(r"[\d.]+|.*\.(\d+|0x[0-9a-f]*)|0x[0-9a-f]+", host):  # half an IP address, or one in disguise
            raise wrong from None
        ip = None
    if host == "localhost" or host.endswith(".localhost") or ip and (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved):
        raise ValueError("Your phone can't reach that address. Use the one your phone would use.")
    if ip:
        near = ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")  # the last one is Tailscale
    else:
        near = "." not in host or host.endswith((".local", ".lan", ".home.arpa", ".internal"))
    if scheme == "http" and not near:
        raise ValueError("Outside your home, the address has to start with https, or others could read along.")
    return f"{scheme or ('http' if near else 'https')}://{rest}"


class Stay(urllib.request.HTTPRedirectHandler):
    """A message only goes to the server that was chosen, never to where that one points"""
    def redirect_request(self, *a):
        return None


def send(server, topic, title, text, urgent=False, timeout=15):
    """Returns '' once the server has the message, or what went wrong in plain words"""
    host = server.partition("://")[2]
    # As JSON to the server's front page, so that the secret name isn't part of an address, which servers like to write down
    body = json.dumps({"topic": topic, "title": title, "message": text, "priority": 4 if urgent else 3, "tags": ["warning"]}).encode()
    try:
        req = urllib.request.Request(server + "/", body, {"Content-Type": "application/json", "User-Agent": "Duskbox"})
        with urllib.request.build_opener(Stay).open(req, timeout=timeout) as r:
            got = json.loads(r.read(65536))
        if got["event"] == "message" and got["topic"] == topic:
            return ""
    except urllib.error.HTTPError as err:
        err.close()
        if 300 <= err.code < 400:
            return f"{host} points to another address. Use that one instead."
        if err.code in (401, 403):
            return f"{host} only takes messages from people who sign in, which Duskbox can't do."
        if err.code == 429:
            return f"{host} has had too many messages for now. Try again later."
        return f"{host} didn't take the message (error {err.code})."
    except (ValueError, KeyError, TypeError):
        pass  # such as the sign-in page of a hotel's Wi-Fi
    except (OSError, http.client.HTTPException) as err:
        log(f"phone alerts: {err!r}")
        return f"Couldn't reach {host}. Check the internet connection."
    return f"{host} didn't answer like an ntfy server."


class Alerts:
    """Runs in its own thread, so a slow or missing internet connection never holds up anything else.
    What has been noticed is kept in the settings, so it survives a restart and waits there until it could be sent."""

    def __init__(self, settings, health, demo=False):
        self.settings, self.health, self.demo = settings, health, demo
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.absent = {}  # notice id -> since when it is gone
        self.fails, self.next, self.problem = 0, 0, ""

    # ---------- what the page asks for ----------
    def status(self):
        a = self.settings.get("alerts") or {}
        server, on = a.get("server", PUBLIC), bool(a.get("on"))
        host, topic = server.partition("://")[2], a.get("topic", "")
        out = {"on": on, "host": host if server == PUBLIC else server, "own": server != PUBLIC, "topic": topic if on else "", "qr": "", "problem": "", "waiting": 0}
        if on:  # ntfy's Android app opens these links. The one for iPhone can't yet
            link = f"ntfy://{host}/{topic}?display=Duskbox" + ("&secure=false" if server.startswith("http:") else "")
            out["qr"] = quiet("qrencode", "-t", "SVG", "-m", "1", "-o", "-", link)
            out["waiting"] = sum(not p["sent"] for p in (self.settings.get("alerts-told") or {}).values())
            out["problem"] = self.problem
        return out

    def act(self, action, server=""):
        a = dict(self.settings.get("alerts") or {})
        if action == "test":
            if not a.get("on"):
                return {"error": "Turn on phone alerts first."}
            if self.demo:
                return {"demo": True}
            problem = send(a.get("server", PUBLIC), a["topic"], "Duskbox can reach your phone", "This is a test. You get a message here when something needs a look.", timeout=10)
            if not problem:
                self.retry()
            return {"error": problem} if problem else {"ok": True}
        if action == "server":  # nothing typed: back to the public one
            try:
                server = clean_server(server) if server else PUBLIC
            except ValueError as err:
                return {"error": str(err)}
            if server != a.get("server", PUBLIC):
                a.update(server=server, topic=new_topic())
        elif action == "new":
            a["topic"] = new_topic()
        elif action not in ("on", "off"):
            return {"error": "Unknown action."}
        a.setdefault("topic", new_topic())
        a["on"] = action != "off"
        with self.lock:
            self.save("alerts", a)
            if not a["on"]:
                self.save("alerts-told", None)
                self.absent.clear()
        self.retry()
        return self.status()

    def retry(self):
        self.fails, self.next, self.problem = 0, 0, ""
        self.wake.set()

    def save(self, key, value):
        try:
            self.settings.set(key, value)
        except OSError as err:  # the drive may be full, which is just what has to be told. It is still remembered until a restart
            log(f"phone alerts: {err}")

    # ---------- sending ----------
    def run(self):
        while True:
            self.wake.wait(60)
            self.wake.clear()
            try:
                self.step(time.time(), time.monotonic())
            except Exception as err:
                log(f"phone alerts failed: {err!r}")

    def step(self, now, up):
        """now: the time of day. up: the time since the PC started, which nobody can change"""
        a = self.settings.get("alerts") or {}
        if not a.get("on"):
            return
        here = {n["id"] for n in self.health.notices if kind(n["id"])}
        with self.lock:
            was = self.settings.get("alerts-told") or {}
            told = {i: dict(p) for i, p in was.items() if kind(i)}
            for i in here:
                self.absent.pop(i, None)
                told.setdefault(i, {"at": now, "sent": 0})
            for i in set(told) - here:
                # Not solved at once: after a restart it takes a while until everything has been checked, and drives are only asked every 6 hours
                if up - self.absent.setdefault(i, up) >= (13 if i.startswith("drive-") else 1) * 3600 and told[i]["sent"]:
                    del told[i], self.absent[i]
            if told != was:
                self.save("alerts-told", told)
        if up < self.next:
            return
        for k in KINDS:  # the drives come first
            due = {i: p for i, p in told.items() if kind(i) is k and (not p["sent"] or i in here and abs(now - p["sent"]) >= WEEK)}
            if not due or night(now) and not k[3]:
                continue
            first, text = min(p["at"] for p in due.values()), k[2]
            if any(p["sent"] for p in due.values()):
                text = "Still not solved. " + text
            elif now - first > 900:
                text += time.strftime(" Noticed on %d %b at %H:%M", time.localtime(first)) + (", and it seems to be over now." if not here & set(due) else ".")
            problem = send(a.get("server", PUBLIC), a["topic"], k[1], text, k[3])
            with self.lock:
                if self.settings.get("alerts") != a:  # turned off or changed in the meantime, so what this was about no longer counts
                    return
                if problem:
                    self.fails += 1
                    self.next, self.problem = up + min(60 * 2 ** min(self.fails - 1, 5), 1800), problem
                    return
                self.fails, self.problem = 0, ""
                told = {i: {**p, "sent": now} if i in due else p for i, p in told.items()}
                self.save("alerts-told", told)
