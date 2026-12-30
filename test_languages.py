"""Checks on the translations, and on how they get to the TV. Run with: python3 -m unittest"""
import json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import server

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "tools"))
import languages

TEXTS = languages.collect()
FIX = "Run: python3 tools/languages.py update"


class FilesTest(unittest.TestCase):
    def test_every_file_is_right(self):
        self.assertIn(languages.FOLDER / "blank.json", languages.files())
        for f in languages.files():
            with self.subTest(f.name):
                got = languages.read(f)
                self.assertNotIsInstance(got, str, got)
                self.assertEqual(languages.mistakes(got, f.name), [])
                self.assertTrue(f.name == languages.BLANK or languages.CODE.fullmatch(f.stem), "the name should be the code of the language, such as fr or pt-BR")

    def test_nothing_is_forgotten(self):
        """Every text in the code has a line in every file. It may still be empty: then it shows in English"""
        for f in languages.files():
            with self.subTest(f.name):
                gone, _, old = languages.compare(languages.read(f), TEXTS)
                self.assertEqual((gone, old), ([], []), FIX)

    def test_mistakes_are_found(self):
        top = '"_name": "X", "_english": "X", "_direction": "ltr"'
        for line, what in (('"Remove {name}?": "Weg?"', "curly"), ('"Remove {name}?": "{nom} weg?"', "curly"), ('"Home": "<b>Start</b>"', "HTML"), ('"Home": "Start "', "space"), ('"Open *AirPlay* here": "AirPlay"', "stars"),
                           ('"{n} cores": {"one": "{n}"}', "other"), ('"{n} cores": {"some": "{n}", "other": "{n}"}', "Forms"), ('"Home": {"other": "Start"}', "Forms"), ('"Home": 3', "quotation"), ('"Home": "", "Home": "Start"', "twice"), ('"Home": "Start" "Back": ""', "comma")):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / "xx.json"
                f.write_text("{" + top + ", " + line + "}")
                got = languages.read(f)
                self.assertRegex(got if isinstance(got, str) else " ".join(languages.mistakes(got)), what, line)
                f.write_text("{" + top + ', "{n} cores": {"one": "ein Kern", "other": "{n} Kerne"}, "Home": ""}')
                self.assertEqual(languages.mistakes(languages.read(f)), [])

    def test_texts_are_found_in_the_code(self):
        for t in ("Remove {name}?", "{n} snapshots, newest {ago}", "Sign in as *{login}* with the password you chose during setup.", "Control panel, {n} notices", "Control panel, {n} notice", "Not connected.",
                  "Choose a password for the shared folders. It shows while you type, so you can check it. Remember it: it can’t be looked up later, only changed.", "A drive is reporting errors", "Backs up the photos on your phones", "The full web"):
            self.assertIn(t, TEXTS)
        self.assertEqual([t for t in TEXTS if re.search(r"[\0-\x1f<>]", t.replace(" > ", " "))], [])

    def test_making_and_updating(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(languages, "FOLDER", Path(d)), mock.patch("builtins.print"):
            languages.main(["new", "he", "עברית", "Hebrew"])
            f = Path(d) / "he.json"
            got = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual((got["_name"], got["_direction"], got["Home"]), ("עברית", "rtl", ""))
            got.update({"Search": "חיפוש", "Something that is gone": "x"})
            del got["Home"]
            f.write_text(json.dumps(got))
            with self.assertRaises(SystemExit):
                languages.main([])
            languages.main(["update"])
            got = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual((got["Home"], got["Search"], "Something that is gone" in got), ("", "חיפוש", False))
            with self.assertRaises(SystemExit):
                languages.main(["new", "he", "עברית", "Hebrew"])


class ServerTest(unittest.TestCase):
    def test_list(self):
        got = server.languages()
        self.assertEqual((got["en"], got["de"], got["es"], "blank" in got), ("English", "Deutsch", "Español", False))
        self.assertIn("/languages/de.json", server.FILES)

    def test_a_broken_file_is_left_out(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(server, "HERE", Path(d)), mock.patch.object(server, "log") as log:
            (Path(d) / "languages").mkdir()
            for name, text in (("fr", '{"_name": "Français"}'), ("it", '{"_name": "Italiano",}'), ("nl", "[]")):
                (Path(d) / "languages" / f"{name}.json").write_text(text)
            self.assertEqual(server.languages(), {"en": "English", "fr": "Français"})
            self.assertEqual(log.call_count, 2)

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_the_installer_copies_them(self):
        """Also what the in-app updater runs, once more over an older version"""
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            app = home / ".local/share/duskbox"
            (app / "languages").mkdir(parents=True)
            (app / "languages/xx.json").write_text("{}")
            script = f'source "{HERE}/install.sh"; systemctl() {{ :; }}; kwriteconfig6() {{ :; }}; no_root=1; install_ui'
            r = subprocess.run(["bash", "-c", script], env={"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(home), "USER": "sam"}, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual({f.name for f in (app / "languages").iterdir()}, {f.name for f in languages.files()})
            self.assertTrue((app / "languages.js").exists())


class PageTest(unittest.TestCase):
    def test_code_does_not_read_translated_texts(self):
        """What is on the page can be in another language, so the code may not compare it with English"""
        for f in ("index.html", "features.js", "profiles.js", "alerts.js", "storage.js"):
            self.assertEqual(re.findall(r"(?:textContent|innerText)\s*[!=]==?\s*['\"`][A-Z].*", (HERE / f).read_text()), [], f)


if __name__ == "__main__":
    unittest.main()
