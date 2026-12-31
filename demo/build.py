#!/usr/bin/env python3
"""Packs the demo into a web page that needs no server:  build.py OUTPUT_FOLDER
Records what server.py --demo answers, and a copy of the app library, because Flathub can't be asked from another site. site.js plays it back."""
import json, os, shutil, subprocess, sys, tempfile, time, types, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server, store

PORT = "8497"
PAGE = "https://skyblockdestiny.github.io/duskbox/"


def ask(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/{path}", timeout=30) as r:
        return json.load(r)


def library():
    s = store.Store(types.SimpleNamespace(demo=False, apps={}, lock=None), {})
    groups = {}
    for g in (*store.GROUPS, "tv"):
        got = s.look(group=g)
        if isinstance(got, dict):
            sys.exit(f"The app library couldn't be recorded: {got}")
        groups[g] = [a["id"] for a in got]
    first = list(dict.fromkeys(i for ids in groups.values() for i in ids[:15]))
    with ThreadPoolExecutor(8) as pool:
        more = dict(zip(first, pool.map(s.details, first)))
    apps = {i: {**{k: a[k] for k in ("id", "name", "sub", "official")}, "pic": bool(a["icon"]), "icon": a["icon"]} for i, a in s.known.items()}
    for i, d in more.items():
        apps[i]["more"], apps[i]["shot"] = d, s.shots.get(i, "")
    return {"groups": groups, "apps": apps}


def main(out):
    with tempfile.TemporaryDirectory() as home:
        env = {**os.environ, "DUSKBOX_PORT": PORT, "HOME": home, "XDG_CONFIG_HOME": home, "XDG_DATA_HOME": home}
        demo = subprocess.Popen([sys.executable, "-B", str(ROOT / "server.py"), "--demo"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(40):
                try:
                    ask("state")
                    break
                except OSError:
                    time.sleep(.25)
            data = {p: ask(p) for p in ("state", "apps", "stats", "options", "shelf", "games", "all-games", "glance", "glance?full=1", "forecast", "bluetooth", "update", "sharing", "machines", "adblock", "store-server", "profiles", "storage", "backup-choices", "backup-days")}
        finally:
            demo.terminate()
            demo.wait()
    data["library"] = library()
    data["options"]["welcomed"] = True  # visitors go straight to the home screen
    # Everything in the page may end up inside a script tag
    recorded = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")

    out.mkdir(parents=True, exist_ok=True)
    page = (ROOT / "index.html").read_text()
    head = f"""<meta name="description" content="Try Duskbox in your browser: a big-screen home for your PC, with streaming, games and a home server.">
<meta property="og:title" content="Duskbox: try it in your browser"><meta property="og:description" content="One quiet box under the TV: streaming, games, a desktop and a home server.">
<meta property="og:url" content="{PAGE}"><meta property="og:image" content="{PAGE}social-preview.png"><meta name="twitter:card" content="summary_large_image">
<script src="recorded.js"></script><script src="site.js"></script>
</head>"""
    for old, new in (("</head>", head), ('"/features.js"', '"features.js"'), ('"/alerts.js"', '"alerts.js"'), ('"/profiles.js"', '"profiles.js"'), ('"/storage.js"', '"storage.js"'), ('"/homepage.js"', '"homepage.js"'), ('"/ambient.js"', '"ambient.js"'), ('"/games.js"', '"games.js"'), ('"/languages.js"', '"languages.js"'), ('"/comfort.js"', '"comfort.js"'), ('"/logo.svg"', '"logo.svg"')):
        assert page.count(old) == 1, old
        page = page.replace(old, new)
    (out / "index.html").write_text(page)
    features = (ROOT / "features.js").read_text()
    for old, new in (("/api/store-icon/${esc(a.id)}", "${esc(demoIcon(a.id))}"), ("'/api/store-shot/'+a.id", "demoShot(a.id)")):
        assert features.count(old) == 1, old
        features = features.replace(old, new)
    (out / "features.js").write_text(features)
    (out / "recorded.js").write_text(f"const RECORDED={recorded};\n")
    for f in ("storage.js", "homepage.js", "games.js", "ambient.js", "alerts.js", "profiles.js", "languages.js", "comfort.js", "logo.svg", "demo/site.js", "docs/social-preview.png"):
        shutil.copy(ROOT / f, out)
    shutil.copytree(ROOT / "languages", out / "languages", dirs_exist_ok=True)
    (out / "languages/index.json").write_text(json.dumps(server.languages()))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
