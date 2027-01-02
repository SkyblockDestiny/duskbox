"""All games on one page: what is read from Steam, Epic's launcher and RetroArch, and how a game starts. Run with: python3 -m unittest"""
import json, os, struct, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

import extras, games, server, steam

EGL, RETRO = ".local/share/com.epicgames.eglv2/", ".var/app/org.libretro.RetroArch/config/retroarch/"


def png(wide=600, high=900):
    return b"\x89PNG\r\n\x1a\n\0\0\0\x0dIHDR" + struct.pack(">II", wide, high) + b"\x08\x02\0\0\0"


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name).resolve()

    def put(self, name, data=b""):
        f = self.dir / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data if isinstance(data, bytes) else data.encode() if isinstance(data, str) else json.dumps(data).encode())
        return f


class FilesTest(Base):
    def test_only_plain_files_of_a_sensible_size(self):
        self.put("a/b/c", "yes")
        self.put("secret", png())
        (self.dir / "a/link").symlink_to(self.dir / "secret")
        (self.dir / "a/folder").symlink_to(self.dir)
        os.mkfifo(self.dir / "a/pipe")  # reading this would wait forever
        self.assertEqual(steam.slurp(["a", "b", "c"], folder=self.dir), b"yes")
        for bad in (["a", "link"], ["a", "folder", "secret"], ["a", "pipe"], ["a", "b"], ["a", "..", "secret"], ["a/b/c"], ["", "a"], [], ["a\0"], ["nope"]):
            self.assertIsNone(steam.slurp(bad, folder=self.dir), bad)
        self.assertIsNone(steam.slurp(self.dir / "a/pipe"))
        self.assertIsNone(steam.slurp(self.dir / "a/b/c", 2))
        self.assertIsNone(steam.slurp(self.dir / "no\0such"))

    def test_pictures(self):
        for name, data, good in (("a", png(), True), ("huge", png(60000, 60000), False), ("text", b"<svg onload=x>", False), ("cut", png()[:12], False), ("empty", b"", False),
                                 ("jpg", b"\xff\xd8\xff\xe0\0\x04ab\xff\xff\xc2\0\x11\x08\x03\x84\x02\x58\x03", True), ("jpgcut", b"\xff\xd8\xff\xe0\xff\xff", False), ("jpgloop", b"\xff\xd8\xff\xe0\0\0" * 9, False)):
            self.put(name, data)
            self.assertEqual(bool(steam.picture([name], self.dir)), good, name)

    def test_a_file_that_was_cut_off(self):
        self.assertEqual(steam.vdf('"a" { "name" "x" "b" "half'), {"a": {"name": "x"}})
        started = time.monotonic()
        steam.vdf('"' + '\\"' * 500_000)
        steam.vdf('"a" {' * 100_000)
        self.assertLess(time.monotonic() - started, 5)

    def test_names(self):
        self.assertEqual(steam.tidy(" A\nB\0\x1b[31m\u202e  C "), "A B [31m C")
        self.assertEqual(len(steam.tidy("x" * 999)), 120)


class SteamTest(Base):
    def test_details_and_covers(self):
        now, root = int(time.time()), ".steam/debian-installation/"
        app = lambda i, **k: '"AppState" {' + "".join(f'"{a}" "{b}" ' for a, b in {"appid": i, "name": f"Game {i}", "StateFlags": 4, "installdir": str(i), **k}.items()) + "}"
        self.put(root + "steamapps/appmanifest_1.acf", app(1, SizeOnDisk=5_000_000_000, LastPlayed=now - 9))
        self.put(root + "steamapps/appmanifest_2.acf", app(2, LastPlayed=999999999999))  # far in the future
        self.put(root + "steamapps/appmanifest_3.acf", app(3)[:40])
        self.put(root + "steamapps/appmanifest_4.acf", b"\xff\0\xfe" * 999)
        os.mkfifo(self.dir / root / "steamapps/appmanifest_5.acf")
        for who, minutes in ((7, 60), (8, 30)):
            self.put(root + f"userdata/{who}/config/localconfig.vdf", f'"UserLocalConfigStore" {{ "Software" {{ "Valve" {{ "Steam" {{ "apps" {{ "1" {{ "Playtime" "{minutes}" }} }} }} }} }} }}')
        self.put(root + "appcache/librarycache/1/library_600x900.jpg", png())
        self.put("private.png", png())
        (self.dir / root / "appcache/librarycache/2").mkdir()
        (self.dir / root / "appcache/librarycache/2/library_600x900.jpg").symlink_to(self.dir / "private.png")
        g = steam.Games(self.dir)
        got = {x["id"]: x for x in g.all()}
        self.assertEqual(sorted(got), ["1", "2"])
        self.assertEqual((got["1"]["size"], got["1"]["minutes"], got["1"]["cover"]), (5_000_000_000, 90, True))
        self.assertLessEqual(got["2"]["at"], time.time())
        self.assertEqual(g.list()[0]["sub"], "Played today")
        self.assertEqual(g.image("1", steam.COVER), (png(), "image/png"))
        self.assertIsNone(g.image("2", steam.COVER))  # a link to somewhere else


    def test_a_drive_that_is_gone_or_failing(self):
        root, bad = ".steam/debian-installation/", str(self.dir / "Drives/Bad")
        self.put(root + "steamapps/appmanifest_1.acf", '"AppState" { "appid" "1" "name" "Still here" "StateFlags" "4" }')
        self.put(root + "steamapps/libraryfolders.vdf", f'"libraryfolders" {{ "0" {{ "path" "{self.dir / root}" "apps" {{ "1" "5" }} }} "1" {{ "path" "{self.dir}/Drives/Gone" "apps" {{ "1" "5" "2" "5" "3" "5" "228980" "5" }} }} "2" {{ "path" "{bad}" }} }}')
        real = os.stat

        def stat(path, *a, **k):  # what a failing drive or a lost network folder answers
            if str(path).startswith(bad):
                raise OSError(5, "Input/output error")
            return real(path, *a, **k)
        g = steam.Games(self.dir)
        with mock.patch("os.stat", stat):
            self.assertEqual([x["title"] for x in g.all()], ["Still here"])
        self.assertEqual(g.away, 2)  # not the one that is here as well, or what games share


def installed(i, folder, **more):
    """A line as the launcher writes it, after a report by one of its users"""
    return {"installationId": i, "complete": True, "dir": str(folder), "platform": "Windows", "namespace": "ns" + i, "itemId": "item" + i, "artifactId": "Art" + i, "version": "1.0", "tags": [""],
            "launchCommand": "", "launchExecutable": "x.exe", "writtenAt": "2026-10-14T16:28:31Z", **more}


class EpicTest(Base):
    def look(self, *lines, catalog=None):
        self.put(EGL + "installations.jsonl", "\n".join(x if isinstance(x, str) else json.dumps(x) for x in ({"version": 1, "entries": 0}, *lines)))
        if catalog is not None:
            self.put(EGL + "cache/prod/catalog-cache.json", catalog)
        return games.Epic(self.dir).look()

    def test_the_last_line_counts(self):
        d = self.dir / "Games"
        for n in "ABCDEF":
            (d / n).mkdir(parents=True)
        got = self.look({**installed("1", d / "A"), "complete": False}, installed("1", d / "A"), {**installed("1", d / "A"), "complete": False, "pendingVersion": "2"},  # updating
                        installed("2", d / "B"), {"installationId": "2", "deleted": True}, {**installed("2", d / "B"), "complete": False},  # removed, and coming back
                        {**installed("3", d / "C"), "complete": False}, installed("4", d / "D", parentInstallationId="1"), installed("5", d / "E"), installed("6", self.dir / "gone"), installed("7", d / "F"),
                        catalog={"items": {"item1": {"item": {"title": "One\nGame"}}, "item5": {"item": {"title": "An engine", "categories": [{"path": "engines"}]}}, "item7": {"item": None}}})
        self.assertEqual([(g["id"], g["title"]) for g in got], [("Art1", "One Game"), ("Art7", "F")])
        self.assertEqual(got[0]["start"], "com.epicgames.launcher://apps/ns1%3Aitem1%3AArt1?action=launch&silent=true")

    def test_the_link_looks_like_the_one_for_rocket_league(self):
        known = server.load_apps()["rocketleague"]["link"]
        ns, item, name = known.split("apps/")[1].split("?")[0].split("%3A")
        self.assertEqual(self.look(installed("1", self.dir, namespace=ns, itemId=item, artifactId=name))[0]["start"], known)

    def test_broken_and_hostile_lines(self):
        good = installed("1", self.dir)
        bad = [{**good, "installationId": str(n), k: v} for n, (k, v) in enumerate([("artifactId", "a&b=c"), ("artifactId", "x/../y"), ("artifactId", None), ("artifactId", ["x"]), ("namespace", ""), ("itemId", "a b"),
                                                                                  ("dir", None), ("dir", "relative"), ("dir", "/a\0b"), ("dir", 5), ("complete", "yes")], 10)]
        got = self.look("{", "[]", "null", '"x"', "[" * 100_000, *bad, good, '{"installationId": "1", "del', catalog="[" * 100_000)
        self.assertEqual([g["id"] for g in got], ["Art1"])
        for odd in ([], {"items": []}, {"items": {"item1": 5}}, {"items": {"item1": {"item": {"title": 5, "categories": "x"}}}}, {"items": {"item1": {"item": {"title": None, "categories": [5]}}}}):
            self.assertEqual(len(self.look(good, catalog=odd)), 1, odd)

    def test_nothing_there(self):
        self.assertEqual(games.Epic(self.dir).look(), [])

    def test_a_drive_that_is_not_connected(self):
        (self.dir / "Games/Here").mkdir(parents=True)
        (self.dir / "Drives/Empty").mkdir(parents=True)  # where a drive goes
        self.put(EGL + "installations.jsonl", "\n".join(json.dumps(installed(i, d)) for i, d in (("1", self.dir / "Games/Here"), ("2", self.dir / "Games/Thrown away"), ("3", self.dir / "Drives/Empty/A"), ("4", self.dir / "Drives/Gone/B"))))
        e = games.Epic(self.dir)
        self.assertEqual(([g["id"] for g in e.look()], e.away), (["Art1"], 2))


class RetroArchTest(Base):
    def setUp(self):
        super().setUp()
        self.put(RETRO + "cores/chess_libretro.so")
        self.chess, self.other = self.put("roms/Chess (World).zip", "123"), self.put("roms/Checkers.bin", "12345")

    def lists(self, *items, name="Homebrew", **top):
        self.put(RETRO + f"playlists/{name}.lpl", {"version": "1.5", "items": list(items), **top})
        return {g["title"]: g for g in games.RetroArch(self.dir).look()}

    def item(self, path, label, core="DETECT", **more):
        return {"path": str(path), "label": label, "core_path": core, "core_name": "DETECT", "crc32": "DETECT", "db_name": "Homebrew.lpl", **more}

    def test_the_right_core_and_file(self):
        core = str(self.dir / RETRO / "cores/chess_libretro.so")
        got = self.lists(self.item(self.chess, "Chess", "/some/other/place/chess_libretro.so"), self.item(self.other, "Checkers"))
        self.assertEqual(got["Chess"]["start"], ["-L", core, str(self.chess)])
        self.assertIsNone(got["Checkers"]["start"])
        self.assertEqual((got["Chess"]["size"], got["Chess"]["system"]), (3, "Homebrew"))
        self.assertEqual(self.lists(self.item(self.other, "Checkers"), default_core_path=core)["Checkers"]["start"], ["-L", core, str(self.other)])
        self.put(RETRO + "playlists/builtin/content_history.lpl", {"items": [self.item(self.other, "x", core)]})  # chosen when it was played before
        self.assertEqual(self.lists(self.item(self.other, "Checkers"))["Checkers"]["start"], ["-L", core, str(self.other)])

    def test_a_playlist_can_not_load_just_any_program(self):
        evil = self.put("evil_libretro.so")
        (self.dir / RETRO / "cores/evil.so").write_bytes(b"")
        got = self.lists(self.item(self.chess, "Chess", str(evil)), self.item(self.other, "Checkers", str(self.dir / RETRO / "cores/evil.so")), default_core_path="../../evil_libretro.so")
        self.assertEqual([g["start"] for g in got.values()], [None, None])

    def test_inside_an_archive_and_a_hash_in_the_name(self):
        odd = self.put("roms/Game #1.bin")
        got = self.lists(self.item(f"{self.chess}#chess.bin", "Inside"), self.item(odd, "Odd"), self.item(f"{odd}#x", "No archive"))
        self.assertEqual(sorted(got), ["Inside", "Odd"])

    def test_times_and_pictures(self):
        self.put(RETRO + "playlists/logs/Chess Core/Chess (World).lrtl", {"version": "1.0", "runtime": "2:05:59", "last_played": "2026-03-01 20:00:00"})
        self.put(RETRO + "playlists/logs/Checkers.lrtl", {"runtime": "lots", "last_played": "0000-00-00 00:00:00"})
        self.put(RETRO + "thumbnails/Homebrew/Named_Boxarts/Chess_ The Game.png", png())
        self.put("private.png", png())
        (self.dir / RETRO / "thumbnails/Homebrew/Named_Boxarts/Checkers.png").symlink_to(self.dir / "private.png")
        got = self.lists(self.item(self.chess, "Chess: The Game (World)"), self.item(self.other, "Checkers"))
        chess = got["Chess: The Game (World)"]
        self.assertEqual((chess["minutes"], time.localtime(chess["at"])[:4], got["Checkers"]["at"]), (125, (2026, 3, 1, 20), 0))
        folder = self.dir / RETRO / "thumbnails"
        self.assertEqual(steam.picture(chess["picture"], folder), (png(), "image/png"))
        self.assertIsNone(steam.picture(got["Checkers"]["picture"], folder))
        for name in ("../..", "/etc", ".", "a/b", "x\0"):  # a playlist can't point its pictures elsewhere
            self.assertIsNone(self.lists(self.item(self.other, "Checkers2", db_name=name + ".lpl"), name="Other").get("Checkers2", {}).get("picture"), name)

    def test_broken_lists(self):
        for n, text in enumerate(("", "{", "[]", "null", '{"items": 5}', '{"items": [5, null, {}, {"path": 7}, {"path": ""}, {"path": "relative"}, {"path": "/a\\u0000b"}, {"path": "/\\ud800"}]}', "[" * 100_000, b"\xff\xfe\0", "/old/format\nName\nDETECT\nDETECT\nDETECT\nx.lpl\n")):
            self.put(RETRO + f"playlists/broken{n}.lpl", text)
        os.mkfifo(self.dir / RETRO / "playlists/pipe.lpl")
        os.mkfifo(self.dir / "roms/pipe")
        got = self.lists(self.item(self.chess, "Chess"), self.item(self.chess, "Again"), self.item("/not/there", "Gone"), self.item(self.dir / "roms/pipe", "Pipe"), self.item(self.other, None))
        self.assertEqual(sorted(got), ["Checkers", "Chess"])


class WindowsTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.w = games.Windows(self.home)

    def file(self, path, size=10):
        f = self.home / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * size)
        return str(f)

    def found(self):
        return {g["title"]: g["start"][0].removeprefix(str(self.home) + "/") for g in self.w.look()}

    def link(self, name, target, flags=2):
        """A shortcut as Windows writes it: a header, perhaps a list of ids, then where the file is"""
        ids = b"\x04\x00ab\0\0" if flags & 1 else b""
        path = target.encode("cp1252") + b"\0"
        info = (28 + len(path)).to_bytes(4, "little") + (28).to_bytes(4, "little") + (1).to_bytes(4, "little") + (0).to_bytes(4, "little") + (28).to_bytes(4, "little") + bytes(8) + path
        f = self.home / ".local/share/duskbox-windows/drive_c" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"L\0\0\0" + bytes(16) + flags.to_bytes(4, "little") + bytes(52) + ids + info)

    def test_nothing_there(self):
        self.assertEqual(self.w.look(), [])

    def test_folders(self):
        s = "Shared/Windows games/"
        self.file(s + "Moon Rally/MoonRally.exe"); self.file(s + "Moon Rally/unins000.exe", 900); self.file(s + "Moon Rally/redist/vcredist_x64.exe", 9000); self.file(s + "Moon Rally/Other.exe", 5000)
        self.file(s + "Tall Ship/bin/win64/ship-shipping.exe", 50); self.file(s + "Tall Ship/bin/CrashReporter.exe", 500)
        self.file(s + "Old One/setup.exe"); self.file(s + "setup_kite_quest_1.2.exe"); self.file(s + "Loose.exe"); self.file(s + "Tool.msi"); self.file(s + "Empty/readme.txt"); self.file(s + "notes.exe.txt")
        self.file(s + "a/b/c/d/e/deep.exe")
        self.assertEqual(self.found(), {"Moon Rally": s + "Moon Rally/MoonRally.exe", "Tall Ship": s + "Tall Ship/bin/win64/ship-shipping.exe", "Install Old One": s + "Old One/setup.exe",
                                        "Install kite quest 1 2": s + "setup_kite_quest_1.2.exe", "Loose": s + "Loose.exe", "Install Tool": s + "Tool.msi"})

    def test_links_are_not_followed(self):
        outside = self.file("elsewhere/secret.exe")
        (self.home / "Shared/Windows games/Trap").mkdir(parents=True)
        os.symlink(Path(outside).parent, self.home / "Shared/Windows games/Trap/in")
        os.symlink(outside, self.home / "Shared/Windows games/Trap/x.exe")
        self.assertEqual(self.w.look(), [])

    def test_installed_programs(self):
        c, menu = ".local/share/duskbox-windows/drive_c/", "ProgramData/Microsoft/Windows/Start Menu/Programs/"
        self.file(c + "Program Files/Kite Quest/Kite.exe"); self.file(c + "Program Files/Kite Quest/unins000.exe")
        self.link(menu + "Kite Quest/Kite Quest.lnk", r"C:\program files\KITE QUEST\kite.exe"); self.link(menu + "Kite Quest/Uninstall Kite Quest.lnk", r"C:\Program Files\Kite Quest\unins000.exe")
        self.link("users/steamuser/AppData/Roaming/Microsoft/Windows/Start Menu/Programs/With ids.lnk", r"C:\Program Files\Kite Quest\Kite.exe", 3)
        self.link(menu + "Gone.lnk", r"C:\Gone\gone.exe"); self.link(menu + "Out.lnk", r"C:\..\..\..\..\..\etc\passwd"); self.link(menu + "Share.lnk", r"\\pc\x\y.exe"); self.link(menu + "No info.lnk", "", 0)
        self.file(c + menu + "Broken.lnk", 30)
        self.assertEqual(self.found(), {"Kite Quest": c + "Program Files/Kite Quest/Kite.exe"})


class PageTest(Base):
    def setUp(self):
        super().setUp()
        self.hub = server.Hub(server.load_apps())
        for name in ("kwin", "pause_media"):
            p = mock.patch.object(server, name)
            p.start()
            self.addCleanup(p.stop)
        self.table = {10: (1, 10)}
        for target, new in (("process_table", lambda: self.table), ("os.kill", mock.Mock()), ("threading.Timer", mock.Mock())):
            p = mock.patch.object(server, target, new) if "." not in target else mock.patch("server." + target, new)
            p.start()
            self.addCleanup(p.stop)
        self.proc = mock.Mock(pid=50, returncode=None)
        self.proc.poll.return_value = None
        self.hub.spawn = mock.Mock(side_effect=self.spawn)
        self.x = extras.Extras(self.hub, self.dir / "config", lambda keep: None)
        self.x.steam.home = self.dir
        self.x.library = self.lib = games.AllGames(self.hub, self.x.profiles, self.x.steam)
        self.put(".steam/debian-installation/steamapps/appmanifest_220.acf", '"AppState" { "appid" "220" "name" "Steam game" "StateFlags" "4" }')
        self.put(EGL + "installations.jsonl", json.dumps(installed("1", self.dir / "roms")))
        self.put(RETRO + "cores/chess_libretro.so")
        self.rom = self.put("roms/Chess.bin", "1" * 5000)
        self.put(RETRO + "playlists/Homebrew.lpl", {"items": [{"path": str(self.rom), "label": "Chess", "core_path": "chess_libretro.so"}]})

    def spawn(self, *a):
        self.table[50] = (10, 50)
        return self.proc

    def ids(self):
        return {g["from"]: g["id"] for g in self.x.get("all-games", {})["games"]}

    def started(self):
        return [c.args[0] for c in self.hub.spawn.call_args_list]

    def test_each_starts_in_its_own_app(self):
        ids = self.ids()
        self.assertEqual(sorted(ids), ["epic", "retroarch", "steam"])
        self.assertNotIn(str(self.dir), json.dumps(self.x.get("all-games", {})))  # the page has no use for folders
        for app in ids:
            self.table = {10: (1, 10)}
            self.assertEqual(self.x.post("game", {"from": app, "id": ids[app]}), {"ok": True})
        core = str(self.dir / RETRO / "cores/chess_libretro.so")
        self.assertEqual(self.started(), [["steam", "-gamepadui", "steam://rungameid/220"], ["EpicGamesLauncher", "com.epicgames.launcher://apps/ns1%3Aitem1%3AArt1?action=launch&silent=true"],
                                          ["flatpak", "run", "org.libretro.RetroArch", "--fullscreen", "-L", core, str(self.rom)]])
        self.x.post("game", {"from": "steam", "id": "220", "action": "manage"})
        self.assertEqual(self.started()[-1][-1], "steam://nav/games/details/220")

    def test_only_games_that_were_listed(self):
        self.ids()
        for app, game in (("epic", "Nope"), ("epic", None), ("retroarch", str(self.rom)), ("retroarch", ""), ("steam", "1;2"), ("netflix", "1"), ("../x", "1"), ("steam", ["1"]), (["steam"], "1"), ({"a": 1}, "1")):
            self.assertIn("error", self.x.post("game", {"from": app, "id": game}), (app, game))
        self.hub.spawn.assert_not_called()

    def test_a_second_retroarch_game_waits_for_the_first(self):
        play = lambda **k: self.x.post("game", {"from": "retroarch", "id": self.ids()["retroarch"], **k})
        play()
        self.assertIn("still open", play()["error"])
        self.assertEqual((len(self.started()), self.hub.closing), (1, {}))
        self.assertEqual(play(sure=True), {"ok": True})
        self.assertEqual((len(self.started()), self.hub.closing), (1, {"retroarch": True}))
        self.proc.poll.return_value, self.table = 0, {10: (1, 10)}
        self.hub.check()
        self.assertEqual((len(self.started()), self.started()[1], self.hub.front), (2, self.started()[0], "retroarch"))

    def test_a_steam_game_chosen_while_steam_closes(self):
        self.hub.running["steam"], self.table[50] = self.proc, (10, 50)
        self.hub.closing["steam"] = False
        self.hub.open("steam", "steam://rungameid/220")
        self.proc.poll.return_value, self.table = 0, {10: (1, 10)}
        self.hub.check()
        self.assertEqual(self.started()[-1][-1], "steam://rungameid/220")

    def test_kids(self):
        ids, p = self.ids(), self.x.profiles
        p.act("pin", {"pin": "2580"})
        kid = p.act("add", {"name": "Kim"})["id"]
        p.act("edit", {"id": kid, "kid": True})
        for app in ("retroarch", "allgames"):
            self.assertEqual(p.act("edit", {"id": kid, "app": app, "on": True}), {"ok": True})
        p.act("switch", {"id": kid})
        self.assertEqual(self.ids(), {"retroarch": ids["retroarch"]})
        self.assertEqual(self.x.get("games", {}), [])
        for app in ("steam", "epic"):
            self.assertIn("error", self.x.post("game", {"from": app, "id": ids[app]}))
            self.assertIn("error", self.x.post("game", {"from": app, "id": ids[app], "action": "manage"}))
            self.assertIn("error", self.x.post("game", {"from": app, "id": ids[app], "action": "favourite"}))
            self.assertEqual(self.x.get("game-room", {"from": [app], "q": [ids[app]]}), {"size": 0})
        self.x.steam.image = mock.Mock(return_value=(b"x", "image/png"))
        self.assertEqual(self.x.get("game-image/steam/220", {}), (b"", "image/png"))
        self.assertEqual(self.x.post("game", {"from": "retroarch", "id": ids["retroarch"], "action": "favourite"}), {"ok": True})
        self.assertIsNone(self.x.settings.get("favourites"))  # those of the grown-up
        self.assertEqual(self.x.post("game", {"from": "retroarch", "id": ids["retroarch"]}), {"ok": True})
        with p.change() as d:
            d["locked"] = True
        self.assertEqual(self.ids(), {})

    def test_favourites_belong_to_one_profile(self):
        ids, p = self.ids(), self.x.profiles
        like = lambda app, game, act="favourite": self.x.post("game", {"from": app, "id": game, "action": act})
        liked = lambda: sorted(g["from"] for g in self.x.get("all-games", {})["games"] if g.get("fav"))
        self.assertEqual([like(a, ids[a]) for a in ("epic", "steam", "steam")], [{"ok": True}] * 3)
        self.assertEqual((liked(), len(self.x.settings.get("favourites"))), (["epic", "steam"], 2))
        for app, game in (("steam", "999"), ("epic", None), ("epic", ["x"]), ("netflix", "1")):
            self.assertIn("error", like(app, game))
        self.hub.spawn.assert_not_called()
        self.lib.found, self.lib.at = {}, {}  # after a restart
        self.assertEqual(liked(), ["epic", "steam"])
        other = p.act("add", {"name": "Sam"})["id"]
        p.act("switch", {"id": other})
        self.assertEqual(liked(), [])
        like("retroarch", ids["retroarch"])
        self.assertEqual(liked(), ["retroarch"])
        p.act("switch", {"id": "first"})
        self.assertEqual((liked(), like("epic", ids["epic"], "unfavourite"), liked()), (["epic", "steam"], {"ok": True}, ["steam"]))
        for odd in ("x", 5, [5, None, "steam/220"], {"a": 1}):
            self.x.settings.set("favourites", odd)
            self.assertEqual(liked(), ["steam"] if isinstance(odd, list) else [])

    def test_roms_on_a_drive_that_is_not_connected(self):
        self.put(RETRO + "playlists/Homebrew.lpl", {"items": [{"path": str(p), "label": "x"} for p in (self.rom, self.dir / "Drives/Gone/a.bin", self.dir / "roms/deleted.bin")]})
        got = self.x.get("all-games", {})
        self.assertEqual((got["away"], len(got["games"])), (1, 3))

    def test_one_that_hangs_or_fails_does_not_stop_the_others(self):
        stop = games.threading.Event()
        self.addCleanup(stop.set)
        self.lib.epic.look = lambda: stop.wait(20) and []
        self.lib.retroarch.look = mock.Mock(side_effect=RuntimeError)
        got = self.lib.look(wait=.5)
        self.assertEqual(([g["from"] for g in got["games"]], got["busy"]), (["steam"], True))
        stop.set()

    def test_size_of_an_epic_game(self):
        game = self.ids()["epic"]
        self.assertGreaterEqual(self.x.get("game-room", {"from": ["epic"], "q": [game]})["size"], 4096)
        self.assertEqual(self.x.get("game-room", {"from": ["x"], "q": ["y"]}), {"size": 0})

    def test_demo(self):
        x = extras.Extras(server.Hub(server.load_apps(), True), self.dir, lambda keep: None)
        got = x.get("all-games", {})["games"]
        self.assertEqual((len(got), {g["from"] for g in got}, x.post("game", {"id": "1"})), (33, set(games.APPS), {"demo": True}))
        self.assertEqual([g["title"] for g in x.get("games", {})], [g["title"] for g in got[:5]])
        self.assertEqual(x.post("game", {"from": "epic", "id": "2", "action": "favourite"}), {"ok": True})
        self.assertEqual([g["title"] for g in x.get("all-games", {})["games"] if g.get("fav")], ["Copper Sky"])
        self.assertIn("error", server.Hub(server.load_apps()).open("allgames"))


class SavesTest(Base):
    """What backup.sh takes along of games. checks/backup.sh makes a real backup of it"""
    USER = "steamapps/compatdata/1/pfx/drive_c/users/steamuser/"

    def found(self, drives="", uuid="", tail='printf "%s\\0" "${found[@]}"'):
        script = f"""source "$1"; set +e; home=$2; uuid="{uuid}"; drives=({drives})
            extra_drives() {{ echo Films; echo Backup; }}; uuid_of() {{ case "$1" in */Backup*) echo B ;; *) echo F ;; esac; }}
            saves; {tail}"""
        r = subprocess.run(["bash", "-c", script, "-", str(server.HERE / "backup.sh"), str(self.dir)], capture_output=True, text=True)
        self.assertEqual(r.stderr, "")
        return [f.removeprefix(str(self.dir) + "/") for f in r.stdout.split("\0") if f]

    def test_saves_and_nothing_else(self):
        root, epic = ".steam/debian-installation/", EGL + "compat/compatdata/abc/pfx/drive_c/users/steamuser/"
        want = [root + "userdata", RETRO + "saves", RETRO + "states", root + self.USER + "Documents", root + self.USER + "Saved Games", root + self.USER + "AppData/LocalLow",
                root + self.USER.replace("steamuser", "Public") + "Documents", epic + "AppData/Local", f"Drives/Films/SteamLibrary/{self.USER}Documents", f"Drives/Backup/SteamLibrary/{self.USER}Documents"]
        for d in want:
            self.put(d + "/save", "x")
        for d in ("steamapps/common/Big game", "steamapps/compatdata/1/pfx/drive_c/Program Files/Big", self.USER + "Downloads", "appcache"):
            self.put(root + d + "/big", "x")
        for d in ("roms", RETRO + "cores", RETRO + "thumbnails", EGL + "compat/runtime"):
            self.put(d + "/big", "x")
        self.assertEqual(sorted(self.found()), sorted(want))
        self.assertEqual(sorted(self.found("Films:F", "B")), sorted(w for w in want if not w.startswith("Drives")))  # one is in it already, the other holds the backup

    def test_links_and_odd_names(self):
        root = ".steam/debian-installation/"
        self.put("private/Documents/secret")
        odd = root + "steamapps/compatdata/a b*\n$(x)/pfx/drive_c/users/steamuser/Documents"
        self.put(odd + "/save")
        for link, to in ((".steam/debian-installation/userdata", "private"), (root + self.USER.rstrip("/"), "private"), (root + "steamapps/compatdata/2", "private"), (".local/share/Steam", root), (RETRO + "saves", "private")):
            f = self.dir / link
            f.parent.mkdir(parents=True, exist_ok=True)
            f.symlink_to(self.dir / to)
        self.assertEqual(self.found(), [odd])
        self.assertEqual(self.dir.joinpath("private/Documents/secret").read_bytes(), b"")

    @unittest.skipUnless(sys.platform == "linux", "needs the du of Linux")
    def test_size(self):
        root = ".steam/debian-installation/"
        self.put(root + "userdata/1/save", b"x" * 3_000_000)
        self.put(root + self.USER + "AppData/Local/Temp/junk", b"x" * 9_000_000)
        self.assertLess(abs(int(self.found(tail="saves_size")[0]) - 3_000_000), 500_000)
        for n in ("0", "5000000000", "5000000001"):
            self.assertEqual(self.found(tail=f"if large {n}; then echo yes; fi")[:1], ["yes\n"] if n.endswith("1") else [])


if __name__ == "__main__":
    unittest.main()
