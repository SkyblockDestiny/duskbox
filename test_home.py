"""Checks on the home screen's own files. Run with: python3 -m unittest"""
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE, FEATURES = (HERE / "index.html").read_text(), "".join((HERE / f).read_text() for f in ("features.js", "alerts.js", "storage.js", "homepage.js", "games.js"))
PROFILES = (HERE / "profiles.js").read_text()
BOTH = PAGE + FEATURES + PROFILES


class HomeTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_scripts_parse(self):
        for code in [*re.findall(r"<script>\n(.*?)</script>", PAGE, re.S), FEATURES, PROFILES]:
            with tempfile.NamedTemporaryFile("w", suffix=".js") as f:
                f.write(code)
                f.flush()
                r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_nothing_comes_from_the_internet(self):
        links = set(re.findall(r"https?://[^\s'\"`<>)]+", BOTH))
        self.assertEqual(links - {"http://www.w3.org/2000/svg"}, set())

    def test_every_icon_is_drawn(self):
        drawn = set(re.findall(r"[\s,{](\w+):(?:S\(|'<svg)", BOTH))
        used = set(re.findall(r"ICONS\.(\w+)", BOTH)) | set(re.findall(r"setting\('(\w+)'", BOTH)) | \
            set(re.findall(r"(?<!\.)add\([\w.']+,'(\w+)'", BOTH)) | set(re.findall(r"\w+:'(\w+)'", re.search(r"const KIND=\{(.*?)\}", FEATURES)[1]))
        self.assertGreater(len(used), 15)
        self.assertEqual(used - drawn, set())

    def test_every_id_exists(self):
        ids = set(re.findall(r'id="(\w+)"', BOTH))
        self.assertEqual(set(re.findall(r"\$\('#(\w+)", BOTH)) - ids, set())


class NamesTest(unittest.TestCase):
    def test_no_page_replaces_a_function_of_another(self):
        """All these files share one space, so the same name twice quietly breaks the first one"""
        seen = {}
        for f in ("features.js", "alerts.js", "profiles.js", "storage.js", "homepage.js", "ambient.js", "games.js"):
            for name in re.findall(r"^(?:async )?function\*? (\w+)", (HERE / f).read_text(), re.M):
                self.assertNotIn(name, seen, f"{f} and {seen.get(name)} both have {name}()")
                seen[name] = f


if __name__ == "__main__":
    unittest.main()
