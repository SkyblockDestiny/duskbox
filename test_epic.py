import json, unittest
from unittest import mock
import server


class EpicTest(unittest.TestCase):
    def setUp(self):
        self.hub = server.Hub(server.load_apps())
        self.hub.home_pid = 10
        for name in ("kwin", "pause_media"):
            p = mock.patch.object(server, name)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(server, "process_table", lambda: {10: (1, 10), 50: (10, 50)})
        p.start()
        self.addCleanup(p.stop)
        self.hub.spawn = mock.Mock(return_value=mock.Mock(pid=50, poll=lambda: None))

    def news(self, active, *windows):
        self.hub.news(json.dumps({"active": active, "windows": windows}))

    def test_rocket_league_opens_through_the_launcher(self):
        self.assertEqual(self.hub.open("rocketleague"), {"ok": True})
        self.assertEqual(self.hub.front, "epic")
        cmd = self.hub.spawn.call_args.args[0]
        self.assertEqual(cmd[0], "EpicGamesLauncher")
        self.assertIn("Sugar?action=launch", cmd[1])

    def test_controller_is_a_mouse_in_the_launcher_and_itself_in_a_game(self):
        self.hub.changed = mock.Mock()
        self.hub.open("epic")
        self.news(50, [50, "EpicGamesLauncher"])
        self.assertEqual(self.hub.pad_mode(), "mouse")
        self.hub.changed.reset_mock()
        self.news(60, [50, "EpicGamesLauncher"], [60, "rocketleague.exe"])
        self.assertEqual(self.hub.pad_mode(), "native")
        self.hub.changed.assert_called_once()
        self.news(50, [50, "EpicGamesLauncher"])
        self.assertEqual(self.hub.pad_mode(), "mouse")

    def test_other_apps_keep_their_mode(self):
        self.hub.open("netflix")
        self.news(60, [60, "steam_app_1"])
        self.assertEqual(self.hub.pad_mode(), "web")


class SharingTest(unittest.TestCase):
    def test_folders(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "Shared").mkdir()
            (Path(d) / "Drives" / "NotMounted").mkdir(parents=True)
            self.assertEqual([n for n, _ in server.Extras.folders(Path(d))], ["Shared"])


class MachinesTest(unittest.TestCase):
    TEXT = "Domain: 'Windows 11'\n  state.state=5\n  vcpu.maximum=6\n  balloon.maximum=8388608\n\nDomain: '-x'\n  state.state=1\n  vcpu.maximum=2\n  balloon.maximum=2097152\n"

    def setUp(self):
        import machines
        self.m, self.run = machines.Machines(), mock.Mock(return_value=mock.Mock(returncode=0))
        for name, new in (("quiet", lambda *a, **k: self.TEXT), ("subprocess.run", self.run)):
            p = mock.patch("machines." + name, new)
            p.start()
            self.addCleanup(p.stop)

    def test_list(self):
        self.assertEqual([(m["name"], m["state"], m["memory"], m["cores"]) for m in self.m.list()], [("-x", "on", 2.0, 2), ("Windows 11", "off", 8.0, 6)])

    def test_only_known_names_and_actions(self):
        self.assertEqual(self.m.act("start", "Windows 11"), {"ok": True})
        self.assertEqual(self.run.call_args.args[0][-3:], ["start", "--domain", "Windows 11"])
        self.run.reset_mock()
        for action, name in (("undefine", "Windows 11"), ("start", "-x"), ("start", "nope"), ("start", None)):
            self.assertIn("error", self.m.act(action, name))
        self.run.assert_not_called()

    def test_its_window_is_not_an_app_tile(self):
        hub = server.Hub(server.load_apps(), True)
        x = server.Extras(hub, __import__("pathlib").Path("/nonexistent"), lambda keep: None)
        self.assertNotIn("machine", [a["id"] for a in x.apps()])


class CastTest(EpicTest):
    def test_airplay_shows_the_code_it_was_started_with(self):
        got = self.hub.open("airplay")
        cmd = self.hub.spawn.call_args.args[0]
        self.assertRegex(got["pin"], "^[0-9]{4}$")
        self.assertEqual(cmd[-2:], ["-pin", got["pin"]])
        self.assertIn("Screen Mirroring", got["tip"])
        self.assertEqual(self.hub.open("airplay")["pin"], got["pin"])  # still running, still the same
        self.assertNotIn(got["pin"], str(self.hub.apps["airplay"]["cmd"]))

    def test_airplay_waits_for_a_phone_and_stops_when_you_leave(self):
        self.hub.open("airplay")
        self.news(10)
        self.hub.started["airplay"] -= 600
        self.assertFalse(self.hub.strayed(server.time.monotonic()))
        with mock.patch.object(self.hub, "close") as close:
            self.hub.home()
        close.assert_called_once_with("airplay")

    def test_other_apps_stay_open(self):
        self.hub.open("netflix")
        with mock.patch.object(self.hub, "close") as close:
            self.hub.home()
        close.assert_not_called()

    def test_server_apps(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("good", '{"name": "Good", "port": 1}'), ("bad", "{")):
                (Path(d) / name).mkdir()
                (Path(d) / name / "duskbox.json").write_text(text)
            self.assertEqual(server.Stats.apps(Path(d)), [{"name": "Good", "port": 1, "up": False}])


if __name__ == "__main__":
    unittest.main()
