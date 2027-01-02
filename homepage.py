#!/usr/bin/python3 -I
"""The home page: one page on the home network that lists what this PC serves. Off until turned on in Duskbox settings.
  on | off     opens or closes it (as root, which is how the TV does it)
  status       prints "off", "on 80", or "stuck 80" when it should be on but isn't
  serve        what systemd starts when someone visits
  demo [PORT]  the page with pretend apps, only for this computer. Works anywhere, without changing anything
install.sh puts it in /usr/local/sbin/duskbox-homepage. Everyone at home can reach it without a password, so it is kept away from everything:
systemd opens port 80 and hands it over, so nothing here needs to be root for it, and other programs still can't have port 80. The page runs
as a user that exists only while it runs, owns nothing and can't enter home folders. There is nothing to send to it: it answers one address,
and what it shows comes from the list below and from whether something answers on this PC."""
import base64, hashlib, html, http.server, io, ipaddress, json, os, re, socket, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NAME, TOOL = "duskbox-homepage", "/usr/local/sbin/duskbox-homepage"
UNITS, SERVED = Path("/etc/systemd/system"), Path("/srv/duskbox")
PORTS = 80, 8486  # the second one is for when another program already has port 80
JELLYFIN, FILES, REMOTE = 8096, 445, 8485
# Home networks and Tailscale. Everyone else gets no answer at all
HOME = "127.0.0.0/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 100.64.0.0/10"
NETS = [ipaddress.ip_network(n) for n in HOME.split()]
MOST, EACH, LONGEST, HEADERS, IDLE = 32, 8, 12, 32000, 600  # connections, for one device, seconds for each, bytes, seconds until it stops itself
# The names and ports are those in apps.sh. Anything else in /srv/duskbox isn't shown
APPS = {"immich": ("Immich", "Photos from your phones"), "homeassistant": ("Home Assistant", "Lights, plugs and sensors"), "navidrome": ("Navidrome", "Your music"),
        "audiobookshelf": ("Audiobookshelf", "Audiobooks and podcasts"), "kavita": ("Kavita", "Books and comics"), "mealie": ("Mealie", "Recipes and shopping lists"),
        "paperless": ("Paperless-ngx", "Letters and scans"), "stirlingpdf": ("Stirling PDF", "Merge, split and sign PDFs"), "freshrss": ("FreshRSS", "News from sites you choose"),
        "linkding": ("linkding", "Bookmarks"), "adguard": ("AdGuard Home", "Blocks ads on every device"), "syncthing": ("Syncthing", "Keeps folders the same everywhere"),
        "uptimekuma": ("Uptime Kuma", "Watches websites and devices"), "plex": ("Plex", "Films and shows"), "seerr": ("Seerr", "Ask for a film or show"),
        "radarr": ("Radarr", "Finds and sorts films"), "sonarr": ("Sonarr", "Finds and sorts shows"), "ombi": ("Ombi", "Ask for music"),
        "lidarr": ("Lidarr", "Finds and sorts music"), "prowlarr": ("Prowlarr", "Download sources"), "qbittorrent": ("qBittorrent", "Downloads"), "newfoundland": ("Newfoundland", "New music for you"),
        "cockpit": ("Cockpit", "Manages this PC")}
SOCKET = f"""[Unit]
Description=Duskbox home page, for devices at home

[Socket]
ListenStream=0.0.0.0:%d
Backlog=32
IPAddressDeny=any
IPAddressAllow={HOME}

[Install]
WantedBy=sockets.target
"""
SERVICE = f"""[Unit]
Description=Duskbox home page, for devices at home

[Service]
ExecStart={TOOL} serve
DynamicUser=yes
IPAddressDeny=any
IPAddressAllow={HOME}
RestrictAddressFamilies=AF_INET AF_UNIX
CapabilityBoundingSet=
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
ProtectProc=invisible
PrivateTmp=yes
PrivateDevices=yes
ProtectClock=yes
ProtectControlGroups=yes
ProtectKernelLogs=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
UMask=0077
MemoryMax=128M
TasksMax=80
CPUQuota=50%
"""


# ---------- on and off, as root ----------
def systemctl(*args):
    return subprocess.run(["systemctl", *args], env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)


def free(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            s.listen()
            return True
        except OSError:
            return False


def put(f, text):
    with tempfile.NamedTemporaryFile("w", dir=f.parent, prefix=f".{f.name}.", delete=False) as new:
        new.write(text)
    os.chmod(new.name, 0o644)
    os.replace(new.name, f)


def turn_off():
    systemctl("disable", "--now", NAME + ".socket")
    systemctl("stop", NAME + ".service")  # also ends visits that are still going on
    for kind in ("socket", "service"):
        (UNITS / f"{NAME}.{kind}").unlink(missing_ok=True)
    systemctl("daemon-reload")


def turn_on():
    turn_off()  # so that it starts again with a new version, and tries port 80 again
    for port in PORTS:
        if free(port):
            put(UNITS / f"{NAME}.service", SERVICE)
            put(UNITS / f"{NAME}.socket", SOCKET % port)
            systemctl("daemon-reload")
            if not systemctl("enable", "--now", NAME + ".socket").returncode:
                return
            turn_off()
    sys.exit("The home page couldn't start.")


def status():
    try:
        port = re.search(r"^ListenStream=.*:(\d+)$", (UNITS / f"{NAME}.socket").read_text(), re.M)[1]
    except (OSError, TypeError):
        return "off"
    return f"{'on' if systemctl('is-active', NAME + '.socket').stdout.strip() == 'active' else 'stuck'} {port}"


# ---------- what there is ----------
def opens(port, at="127.0.0.1"):
    try:
        socket.create_connection((at, port), 1).close()
        return True
    except OSError:
        return False


def answers(port):
    """Docker takes connections for an app that is still starting, or stuck, so this waits for a real answer"""
    try:
        with socket.create_connection(("127.0.0.1", port), 1) as s:
            s.settimeout(2)
            s.sendall(b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n")
            return s.recv(4) == b"HTTP"
    except OSError:
        return False


def installed():
    out = {}
    for key in APPS:
        try:
            port = json.loads((SERVED / key / "duskbox.json").read_text())["port"]
            if type(port) is int and 0 < port < 65536:
                out[key] = port
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return out


def look(at):
    """at: the address of this PC that the visitor used. An app may answer here, but not there"""
    ports = {"jellyfin": JELLYFIN, **installed()}

    def state(port):
        return "off" if not answers(port) else "on" if opens(port, at) else "here"
    with ThreadPoolExecutor(8) as pool:
        files, remote = pool.submit(opens, FILES, at), pool.submit(state, REMOTE)
        return {"apps": list(zip(ports, ports.values(), pool.map(state, ports.values()))), "files": files.result(), "remote": remote.result() == "on"}


def pretend(at):
    return {"apps": [("jellyfin", JELLYFIN, "on"), ("immich", 2283, "on"), ("homeassistant", 8123, "on"), ("mealie", 9925, "off"), ("syncthing", 8384, "here")], "files": True, "remote": True}


# ---------- the page ----------
def render(template, seen, host):
    """host is what the visitor typed, so the page never tells anyone a name or address they didn't know yet"""
    text = {"on": "Running", "off": "Not answering now", "here": "Only opens on the TV"}
    rows = []
    for key, port, state in seen["apps"]:
        name, what = APPS.get(key, ("Jellyfin", "Films, shows and music"))
        inside = f'<svg aria-hidden="true"><use href="#{key}"/></svg><span><b>{html.escape(name)}</b><small>{html.escape(what)}</small></span><em>{text[state]}</em>'
        rows.append(f'<li class="{key}">' + (f'<a href="http://{host}:{port}/">{inside}</a>' if state == "on" else f"<div>{inside}</div>") + "</li>")
    page = template
    for part in ("files", "remote"):
        if not seen[part]:
            page = re.sub(rf"<!--{part}-->.*?<!--/{part}-->", "", page, flags=re.S)
    short = re.sub(r"\.local$", "", host, flags=re.I)  # Windows finds this PC by its short name
    page = re.sub(r"<!--.*?-->\n?", "", page.replace("<!--apps-->", "\n".join(rows)))
    return page.replace("%host%", host).replace("%pc%", short).encode()


def policy(template):
    """Only the page's own script and style count, and nothing can be fetched, framed or sent"""
    def allowed(tag):
        return "'sha256-" + base64.b64encode(hashlib.sha256(re.search(f"<{tag}>(.*?)</{tag}>", template, re.S)[1].encode()).digest()).decode() + "'"
    return f"default-src 'none'; script-src {allowed('script')}; style-src {allowed('style')}; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def template():
    here = Path(__file__).resolve()
    return (Path("/usr/local/lib/duskbox/homepage.html") if str(here) == TOOL else here.parent / "homepage.html").read_text()


# ---------- serving it ----------
class Site(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, listening, find=look):
        self.guard, self.calls, self.last = threading.Lock(), {}, time.monotonic()  # connection -> address, since when
        self.looking, self.seen, self.find, self.idle = threading.Lock(), {}, find, False
        self.template = template()
        self.policy = policy(self.template)
        super().__init__(listening.getsockname(), Visit, bind_and_activate=False)
        self.socket.close()
        self.socket, self.server_port = listening, listening.getsockname()[1]

    def ours(self, host):
        """The part of Host without the port, if it is an IP address or this PC's own name. Any other name could be a website that points itself at this PC"""
        me = re.escape(socket.gethostname().split(".")[0])
        port = "(:80)?" if self.server_port == 80 else f":{self.server_port}"
        # -2 and so on: what the PC calls itself on the network when another device has its name already
        m = re.fullmatch(rf"([0-9]{{1,3}}(\.[0-9]{{1,3}}){{3}}|localhost|{me}|{me}(-[0-9]{{1,2}})?\.local|{me}\.(lan|home|home\.arpa|internal|localdomain)){port}", host or "", re.I)
        return m and m[1]

    def page(self, host, at):
        with self.looking:  # many visitors at once cost one look
            when, seen = self.seen.get(at, (0, None))
            if not seen or time.monotonic() - when > 10:
                seen = self.find(at)
                self.seen[at] = time.monotonic(), seen
        return render(self.template, seen, host)

    def verify_request(self, request, client):
        return any(ipaddress.ip_address(client[0]) in n for n in NETS)

    def process_request(self, request, client):
        with self.guard:
            self.last = time.monotonic()
            full = sum(who == client[0] for who, _ in self.calls.values()) >= EACH
            if not full:
                if len(self.calls) >= MOST:
                    self.cut(next(iter(self.calls)))
                self.calls[request] = client[0], self.last
        if full:
            return self.shutdown_request(request)
        super().process_request(request, client)

    def shutdown_request(self, request):
        with self.guard:
            self.calls.pop(request, None)
        super().shutdown_request(request)

    def cut(self, request):
        self.calls.pop(request, None)
        try:
            request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # it left by itself

    def service_actions(self):
        """Twice a second. Nobody may stay long, however slowly they send or read"""
        with self.guard:
            now = time.monotonic()
            for request in [r for r, (_, since) in self.calls.items() if now - since > LONGEST]:
                self.cut(request)
            if self.idle and not self.calls and now - self.last > IDLE:  # systemd still listens, and starts it again for the next visitor
                self.idle = False
                threading.Thread(target=self.shutdown, daemon=True).start()

    def handle_error(self, request, client):
        if not isinstance(sys.exc_info()[1], OSError):
            print(f"home page: {sys.exc_info()[0].__name__}", file=sys.stderr)  # no more, because a request can hold sign-ins of other apps


class Reader(io.BufferedReader):
    """Counts what comes in, so that the headers together stay small"""
    left = HEADERS

    def readline(self, limit=-1):
        line = super().readline(min(limit, self.left) if limit >= 0 else self.left)
        self.left -= len(line)
        return line


class Visit(http.server.BaseHTTPRequestHandler):
    """One request, one answer, and the connection closes"""
    timeout, wbufsize = 5, -1

    def setup(self):
        super().setup()
        self.rfile = Reader(self.rfile.detach())

    def parse_request(self):
        ok = super().parse_request()
        self.close_connection = True
        if ok and self.rfile.left <= 0:
            self.send_error(431)
            return False
        return ok

    def version_string(self):
        return "Duskbox"

    def log_message(self, *a):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply({403: "Use the address that the TV shows under Settings > Home page.", 404: "There is nothing here."}.get(code, "That isn't possible here.").encode(), code)

    def reply(self, data, code=200, kind="text/plain", rules="default-src 'none'; frame-ancestors 'none'"):
        self.send_response(code)
        for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"), ("Content-Security-Policy", rules), ("Connection", "close")):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        host = self.server.ours(self.headers.get("Host"))
        if not host or self.headers.get("Origin"):  # a browser only sends Origin when some page asks, and no page needs to
            return self.send_error(403)
        if self.path.split("?")[0] != "/":
            return self.send_error(404)
        self.reply(self.server.page(host, self.connection.getsockname()[0]), kind="text/html", rules=self.server.policy)

    do_HEAD = do_GET


def main(args):
    if args in (["on"], ["off"]):
        if os.geteuid():
            sys.exit("Run this with sudo.")
        os.umask(0o022)
        turn_on() if args == ["on"] else turn_off()
    elif args == ["status"]:
        print(status())
    elif args == ["serve"] and os.environ.get("LISTEN_FDS") == "1":
        site = Site(socket.socket(fileno=3))
        site.idle = True
        site.serve_forever()
    elif args[:1] == ["demo"]:
        site = Site(socket.create_server(("127.0.0.1", int((args + [PORTS[1]])[1]))), pretend)
        print(f"Home page demo: http://127.0.0.1:{site.server_port}/")
        site.serve_forever()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        pass
