import contextlib, importlib.util, io, json, tempfile, threading, unittest, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("jellyfin_setup", Path(__file__).parent / "jellyfin-setup.py")
js = importlib.util.module_from_spec(spec)
spec.loader.exec_module(js)
PW = 'pass "word" ü, 1'


class Fake(BaseHTTPRequestHandler):
    """Answers like Jellyfin 12: the same paths, status codes and refusals."""
    def log_message(self, *a):
        pass

    def reply(self, code, body=None):
        out = body.encode() if isinstance(body, str) else json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "text/plain" if isinstance(body, str) else "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):
        s, path = self.server, self.path.split("?")[0]
        if path == "/health":
            s.starting -= 1
            return self.reply(200, "Degraded" if s.starting >= 0 else "Healthy")
        if path == "/System/Info/Public":
            return self.reply(200, {"StartupWizardCompleted": s.done and s.starting < 0})
        s.calls.append(("GET", path))
        if not self.allowed(path):
            return self.reply(401)
        if path == "/Startup/User":
            s.user = s.user or {"Name": "root", "Password": None}
            return self.reply(200, {"Name": s.user["Name"]})
        self.reply(200, {"/Startup/Configuration": s.config, "/Library/VirtualFolders": s.folders, "/System/Configuration/encoding": s.encoding}[path])

    def allowed(self, path):
        signed_in = f'Token="{self.server.token}"' in self.headers.get("Authorization", "") and self.server.token
        return signed_in or not self.server.done and path.startswith(("/Startup/", "/Library/"))

    def do_POST(self):
        s, (path, _, query) = self.server, self.path.partition("?")
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        body = json.loads(raw) if raw else None
        s.calls.append(("POST", path))
        if path == "/Users/AuthenticateByName":
            if not s.user or (body["Username"], body["Pw"]) != (s.user["Name"], s.user["Password"]):
                return self.reply(401, "Error processing request.")
            s.token = "t0ken"
            return self.reply(200, {"AccessToken": s.token})
        if not self.allowed(path):
            return self.reply(401)
        if path == "/Startup/User":
            if not s.user:
                return self.reply(404)
            if s.user["Password"]:
                return self.reply(403)
            s.user = body
        elif path == "/Startup/Configuration":
            s.config = body
        elif path == "/Startup/RemoteAccess":
            s.remote = body
        elif path == "/Startup/Complete":
            s.done = True
        elif path == "/Library/VirtualFolders":
            if s.broken:
                return self.reply(500, "Error processing request.")
            q = dict(urllib.parse.parse_qsl(query))
            s.folders.append({"Name": q["name"], "CollectionType": q["collectionType"], "Locations": [q["paths"]], **body})
        elif path == "/System/Configuration/encoding":
            s.encoding = body
        elif path == "/Sessions/Logout":
            s.token = None
        self.reply(204)


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.s = s = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        s.calls, s.user, s.token, s.remote, s.folders, s.done, s.broken, s.starting = [], None, None, None, [], False, False, 0
        s.config = {"ServerName": "", "UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"}
        s.encoding = {"HardwareAccelerationType": "none", "VaapiDevice": "/dev/dri/renderD128", "H264Crf": 23, "HardwareDecodingCodecs": ["h264", "vc1"]}
        threading.Thread(target=s.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.device, self.out = None, io.StringIO()
        for p in (mock.patch.object(js, "amd_device", lambda: self.device), mock.patch.object(js.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def run_setup(self, password=PW):
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            return js.setup("tv", password, f"http://127.0.0.1:{self.s.server_port}", wait=5)

    def test_everything(self):
        self.device = "/dev/dri/renderD129"
        self.assertTrue(self.run_setup())
        s = self.s
        self.assertTrue(s.done)
        self.assertEqual(s.user, {"Name": "tv", "Password": PW})
        self.assertEqual(s.config, {"ServerName": "Duskbox", "UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
        self.assertEqual(s.remote, {"EnableRemoteAccess": True})
        self.assertEqual([(f["Name"], f["CollectionType"], f["Locations"]) for f in s.folders],
                         [("Movies", "movies", ["/media/Movies"]), ("Shows", "tvshows", ["/media/Shows"]), ("Music", "music", ["/media/Music"])])
        self.assertFalse(s.folders[0]["LibraryOptions"]["SaveSubtitlesWithMedia"])
        self.assertEqual(s.encoding, {"HardwareAccelerationType": "vaapi", "VaapiDevice": self.device, "H264Crf": 23,
                                      "EnableHardwareEncoding": True, "HardwareDecodingCodecs": js.CODECS})
        self.assertIsNone(s.token)  # signed out again
        self.assertNotIn(PW, self.out.getvalue())

    def test_second_run_changes_nothing(self):
        self.run_setup()
        self.s.calls.clear()
        self.s.starting = 2  # just restarted: the stand-in claims it was never set up
        self.assertFalse(self.run_setup("something else"))
        self.assertEqual(self.s.calls, [])
        self.assertEqual(self.s.user["Password"], PW)

    def test_no_amd_leaves_encoding_alone(self):
        self.run_setup()
        self.assertNotIn(("POST", "/System/Configuration/encoding"), self.s.calls)

    def test_picks_up_after_an_interrupted_run(self):
        self.s.user, self.s.folders = {"Name": "tv", "Password": PW}, [{"Name": "Movies"}]
        self.assertTrue(self.run_setup())
        self.assertEqual([f["Name"] for f in self.s.folders], ["Movies", "Shows", "Music"])

    def test_someone_else_was_first(self):
        self.s.user = {"Name": "guest", "Password": "theirs"}
        with self.assertRaisesRegex(js.Stop, "already started"):
            self.run_setup()
        self.assertFalse(self.s.done)

    def test_failing_library_is_reported_and_signed_out(self):
        self.s.broken = True
        with self.assertRaisesRegex(js.Stop, "account works.*500"):
            self.run_setup()
        self.assertTrue(self.s.done)
        self.assertIsNone(self.s.token)

    def test_never_answering(self):
        with self.assertRaisesRegex(js.Stop, "isn't answering"):
            js.setup("tv", PW, "http://127.0.0.1:1", wait=0)


class PartsTest(unittest.TestCase):
    def test_finds_the_amd_chip(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(js, "DRM", Path(tmp)):
            for node, vendor in (("renderD128", "0x10de"), ("renderD129", "0x1002")):
                (Path(tmp) / node / "device").mkdir(parents=True)
                (Path(tmp) / node / "device/vendor").write_text(vendor + "\n")
            with mock.patch.object(js.Path, "exists", lambda p: True):
                self.assertEqual(js.amd_device(), "/dev/dri/renderD129")
            with mock.patch.object(js.Path, "exists", lambda p: False):
                self.assertIsNone(js.amd_device())

    def main(self, raw):
        stdin = io.TextIOWrapper(io.BytesIO(raw))
        with mock.patch.object(js.sys, "argv", ["jellyfin-setup.py", "tv"]), mock.patch.object(js.sys, "stdin", stdin), mock.patch.object(js, "setup") as setup:
            js.main()
        return setup.call_args.args

    def test_password_comes_from_stdin(self):
        self.assertEqual(self.main(" a b ü \n".encode()), ("tv", " a b ü "))
        with self.assertRaisesRegex(SystemExit, "No password"):
            self.main(b"\n")
        with self.assertRaisesRegex(SystemExit, "^The password isn't valid text.$"):
            self.main(b"secret\xff\n")


if __name__ == "__main__":
    unittest.main()
