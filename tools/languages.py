#!/usr/bin/env python3
"""Looks after the files in languages/. Needs nothing but Python.
  python3 tools/languages.py            what is missing, outdated or wrong in each language
  python3 tools/languages.py update     adds new English texts to every file, still empty, and takes out the ones Duskbox no longer uses
  python3 tools/languages.py new fr Français French     makes languages/fr.json, ready to fill in
  python3 tools/languages.py list       every English text found in the code

It reads the texts from the code itself. A text that is put together from pieces becomes one line for each way it can turn out,
with {n} for a number and {name} and the like for what is filled in, and *stars* around what is shown in bold."""
import ast, difflib, html, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER, BLANK = ROOT / "languages", "blank.json"
SCRIPTS = ("index.html", *re.findall(r'<script src="/([\w-]+\.js)">', (ROOT / "index.html").read_text(encoding="utf-8")), "demo/site.js")
SERVER = ("server.py", "extras.py", "system.py", "store.py", "storage.py", "profiles.py", "recover.py", "alerts.py", "machines.py", "steam.py", "games.py", "bluetooth.py", "nas-tool")
CODE = re.compile(r"[a-z]{2,3}(-[A-Z][a-z]{3})?(-[A-Z]{2})?")
PLURALS = ("zero", "one", "two", "few", "many", "other")
RIGHT_TO_LEFT = ("ar", "fa", "he", "ur", "yi", "ps", "ckb", "dv")

# ---------- what isn't text for people ----------
# The first arguments of these are names of things in the code: how many to skip, or all of them
SKIP = {"el": 2, "button": 1, "setting": 1, "api": 1, "profile": 1, "store": 1, "on": 9, "S": 9, "$": 9, "all": 9, "snd": 9, "volume": 9, "querySelector": 9, "querySelectorAll": 9, "closest": 9, "matches": 9,
        "toggle": 9, "remove": 9, "contains": 9, "setProperty": 9, "createElement": 9, "getContext": 9, "addEventListener": 9, "addColorStop": 9, "getElementById": 9, "includes": 9, "startsWith": 9, "endsWith": 9,
        "split": 9, "replace": 9, "removeProperty": 9, "animate": 9, "test": 9, "log": 9, "go": 9, "act": 1, "then": 0, "prefs": 9, "mode": 9, "warn": 9, "get": 9, "getEntriesByType": 9, "matchMedia": 9, "getAnimations": 9, "scrollTo": 9}
SKIP_PY = {"log", "quiet", "print", "SystemExit", "run", "compile", "fullmatch", "match", "search", "sub", "findall", "Path", "get", "partition", "split", "startswith", "removeprefix", "call", "fetch", "exit", "replace", "strftime", "tell"}
IGNORE = set("""Connected 12 new stories|Connected\n12 new stories|Traceback (most recent call last): File "scan.py", line 8 KeyError: "TOKEN"|Traceback (most recent call last):\n  File "scan.py", line 8\nKeyError: "TOKEN"|Jellyfin|Steam|Epic Games|RetroArch|Duskbox|NFD|{n}vw {n2}vh 0 {n3}rem #fff|60% 0px|{sizes} text|Unnamed|Lanterns of Marrow Bay|The Clockmaker's Heist|Moss & Thunder|Night Bus to Nowhere|Rust & Rosemary|A Quiet Avalanche|Rally of the Dunes|Gravel & Glory|Install Harbor Lights|The Last Lighthouse|Snake in the Garden|There are too many games to look at, so the saves of some are left out.|YouTube|Spotify|Android|Windows|Mac|iPhone, iPad, Mac|CPU|GPU|LB RB|OK|This is the online demo.
Beach.jpg|Holiday 2026|Wedding.mp4|Home videos|Films|Shared|Night of the Living Dead|His Girl Friday|Steam games on the home screen|Pair controllers from the couch|Plays any video or music file|Voice and text chat
for the shared folders|for {name}|One of the drives|HEAD^{commit}|bad request|too big|not found|English|Clair de Lune|Xbox Wireless Controller|Living room headphones|DualSense Wireless Controller|System has 41 GB left of 1000 GB.|29 Dec 2026|2 Jan 2027|WD Red Plus|Total devices 2|Anything the household wants to share|Movies, shows and music for Jellyfin|Only for {p}|Run this as your normal user, with sudo.
Open Phone remote in Duskbox settings on the TV first.|Too many wrong codes. Scan the QR code instead, or wait 10 minutes.|That code doesn't match. Check the TV.|Something went wrong on the TV.|Nothing is playing.|Unknown command.|Use the address shown on the TV.|Reload this page.
Unknown action.|Noticed on %d %b at %H:%M
Almost time to stop|It happened again.|, and it seems to be over now.|Finish what you're watching, or save your game.|Gleich ist Schluss|Schau zu Ende oder speichere dein Spiel.|Ya casi es hora de parar|Termina lo que estás viendo o guarda tu partida.
Something needs a look on Duskbox|Copy anything important off it soon. The TV shows which drive it is.|A drive is missing or broken|The TV shows which drive it is and what to do.|The backup needs a look
It failed, is damaged or is too old. The TV shows what to do.|The TV shows which drive it is.|The PC is running very hot|Duskbox can reach your phone|This is a test. You get a message here when something needs a look.
Still not solved.|{month}, and it seems to be over now.|{name}, and it seems to be over now.""".replace("\n", "|").split("|"))  # brands, the demo's examples, and what is only sent to a phone or shown by KDE
# Texts that the code puts together in a way that can't be read from it
EXTRA = ("Restart?", "Shut down?", "{name} and {name2}", "The remote couldn't start: {error}", "Wait until the update is finished.",
         "a minute", "{n} minutes", "{n} seconds", "Played today", "Played yesterday", "Large text", "Extra large text")
FILL = {"{what}": ("for the shared folders", "for {name}"), "{word}": ("processor", "graphics card")}  # words that need another sentence in many languages
# ---------- what gets filled in ----------
NUMBER = re.compile(r"\.length|Math\.|toFixed|percent|battery|\.port\b|\bfree\b|cores|memory|mem_used|minutes|total\b|MOST|phones|snapshots|hidden|^(n|m|d|hr|port|days|left|hours)$|\bsleep\b|\bleft\b|round\(|\blen\(|days")
CALLS = (("ago(", "ago"), ("when(", "when"), ("room(", "size"), ("size(", "size"), ("words(", "time"), ("drives.map", "names"), ("driveFull", "drive"), ("latest", "date"), ("current", "date"), ("late", "names"), ("models", "names"), ("strftime", "month"))
ALIAS = {"open": "apps", "weather": "town", "jellyfin": "name", "overlay": "choice", "k": "part", "app": "name", "job": "name", "args": "name", "who": "name", "title": "name", "b": "place", "to": "place", "where": "place", "by": "maker", "strerror": "error", "user": "login", "next": "n", "gamefrom": "app"}


def placeholder(code):
    code = re.sub(r"\[['\"](\w+)['\"]\]", r".\1", code)
    for part, name in CALLS:
        if part in code:
            return name
    if NUMBER.search(code):
        return "n"
    words = [w for w in re.findall(r"[A-Za-z_]\w*", re.sub(r"\([^()]*\)|\[[^\[\]]*\]|'[^']*'", "", code)) if w not in ("esc", "str", "this", "join", "map", "name") or w == code]
    if re.search(r"\bname\b", code):
        return "name"
    word = re.sub(r"[^a-z]", "", (words or ["name"])[-1].lower()) or "name"
    return ALIAS.get(word, word)


# ---------- reading JavaScript ----------
def tokens(code, i=0, nested=False):
    """[(kind, value)] and where it stopped. A template is a list of texts and token lists"""
    out, depth = [], 0
    while i < len(code):
        c = code[i]
        if c.isspace():
            i += 1
        elif code.startswith("//", i):
            i = (code.find("\n", i) + 1) or len(code)
        elif code.startswith("/*", i):
            i = code.index("*/", i) + 2
        elif c in "'\"":
            m = re.compile(r"(?:\\.|[^\\%s])*" % c, re.S).match(code, i + 1)
            out.append(("str", unescape(m[0])))
            i = m.end() + 1
        elif c == "`":
            parts, i, start = [], i + 1, i + 1
            while code[i] != "`":
                if code[i] == "\\":
                    i += 2
                elif code.startswith("${", i):
                    parts.append(unescape(code[start:i]))
                    inner, i = tokens(code, i + 2, True)
                    parts.append(inner)
                    start = i
                else:
                    i += 1
            parts.append(unescape(code[start:i]))
            out.append(("tpl", parts))
            i += 1
        elif c == "/" and (not out or out[-1][0] == "p" and out[-1][1] not in (")", "]", "}") or out[-1][1] == "return"):
            m = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\[])+/\w*").match(code, i)
            out.append(("re", m[0]))
            i = m.end()
        else:
            m = re.compile(r"[\w$]+(?:\.\d+)?|=>|\?\?=?|\?\.(?!\d)|\|\|=?|&&=?|[!=]==?|\+\+|--|[-+*/]=|\.\.\.|.", re.S).match(code, i)
            t, i = m[0], m.end()
            if nested and t == "}" and not depth:
                return out, i
            depth += (t == "{") - (t == "}")
            out.append(("w" if re.match(r"[\w$]", t) else "p", t))
    return out, i


def unescape(s):
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m[1][1:], 16)) if m[1][0] == "u" and len(m[1]) == 5 else {"n": "\n", "t": "\t"}.get(m[1], m[1]), s, flags=re.S)


def source(toks):
    return "".join(v if k != "tpl" else "`" + "".join(p if isinstance(p, str) else "${" + source(p) + "}" for p in v) + "`" for k, v in toks)


OPEN, CLOSE = "([{", ")]}"


def split(toks, *marks):
    """Pieces between these marks, outside of any brackets, and the marks themselves"""
    out, found, depth = [[]], [], 0
    for k, v in toks:
        if k == "p" and v in OPEN:
            depth += 1
        elif k == "p" and v in CLOSE:
            depth -= 1
        if not depth and k == "p" and v in marks:
            out.append([])
            found.append(v)
        else:
            out[-1].append((k, v))
    return out, found


def join(a, b):
    """Every way to put these together, except where the same question would have two answers"""
    return [(x + y, {**p, **q}) for x, p in a for y, q in b if all(p.get(k, v) == v for k, v in q.items())]


def variants(toks, rest):
    """[(text, the answers that lead to it)] for an expression. What isn't a fixed text becomes \\0its name\\0, and goes on the list rest"""
    if not toks:
        return [("", {})]
    parts, marks = split(toks, "?", ":")
    if marks and marks[0] == "?":
        depth = 0
        for n, m in enumerate(marks):  # the ":" that belongs to the first "?"
            depth += 1 if m == "?" else -1
            if not depth:
                break
        glue = lambda a, b: [t for i in range(a, b) for t in parts[i] + ([("p", marks[i])] if i < b - 1 else [])]
        question = source(parts[0])
        rest.append(parts[0])
        return [(t, {**w, question: a}) for a, side in ((True, glue(1, n + 1)), (False, glue(n + 1, len(parts)))) for t, w in variants(side, rest) if w.get(question, a) == a]
    parts, marks = split(toks, "||", "??")
    if marks:
        return [v for p in parts for v in variants(p, rest)]
    parts, marks = split(toks, "&&")
    if marks:
        rest += parts[:-1]
        return variants(parts[-1], rest)
    parts, marks = split(toks, "+")
    if marks and all(parts):
        out = [("", {})]
        for p in parts:
            out = join(out, variants(p, rest))
        return out
    if len(toks) == 1 and toks[0][0] == "str":
        return [(toks[0][1], {})]
    if len(toks) == 1 and toks[0][0] == "tpl":
        out = [("", {})]
        for p in toks[0][1]:
            out = join(out, [(p, {})] if isinstance(p, str) else variants(p, rest))
        return out
    if toks[0] == ("w", "esc") and len(toks) > 1 or toks[0] == ("p", "("):
        start = 1 if toks[0][1] == "esc" else 0
        depth = 0
        for n, (k, v) in enumerate(toks[start:], start):
            depth += (k == "p" and v == "(") - (k == "p" and v == ")")
            if not depth:
                break
        if n == len(toks) - 1:
            return variants(toks[start + 1:-1], rest)
    rest.append(toks)
    return [(f"\0{placeholder(source(toks))}\0", {})]


def expressions(toks):
    """Every expression in the code that may hold a text, as the ways it can turn out"""
    pieces, _ = split(toks, ",", ";", "=>", "=", "...", "??=", "||=", "+=")
    for piece in pieces:
        while piece and piece[0][0] == "w" and piece[0][1] in ("return", "await", "const", "let", "else", "case", "void", "new"):
            piece = piece[1:]
        if len(piece) > 2 and piece[0][0] in ("w", "str") and piece[1] == ("p", ":"):  # name: value, in an object
            piece = piece[2:]
        if any(k in ("str", "tpl") or (k, v) == ("p", "(") for k, v in piece) and not (split(piece, "==", "!=", "===", "!==")[1] and not split(piece, "?", "||", "&&", "??")[1]):
            rest = []
            yield [t for t, _ in variants(piece, rest)]
            for r in rest:
                yield from inside(r)
        else:
            yield from inside(piece)


def inside(piece):
    """What is between brackets, and inside the templates"""
    i = 0
    while i < len(piece):
        k, v = piece[i]
        if k == "tpl":
            for p in v:
                if not isinstance(p, str):
                    yield from inside(p)
        elif k == "p" and v in OPEN:
            depth, j = 1, i + 1
            while depth and j < len(piece):
                depth += (piece[j][0] == "p" and piece[j][1] in OPEN) - (piece[j][0] == "p" and piece[j][1] in CLOSE)
                j += 1
            inner = piece[i + 1:j - 1]
            called = piece[i - 1][1] if v == "(" and i and piece[i - 1][0] == "w" else ""
            args = split(inner, ",")[0]
            for a in args[SKIP.get(called, 0):]:
                yield from expressions(a)
            for a in args[:SKIP.get(called, 0)]:  # a text inside a function inside of these still counts
                if any(t == ("p", "=>") for t in a):
                    yield from expressions(a)
            i = j - 1
        i += 1


# ---------- from code to lines ----------
def lines(text):
    """The separate texts in a piece of the page"""
    if re.search(r"<svg|<path|<circle|<rect", text):
        text = re.sub(r"<svg.*?</svg>", "\1", text, flags=re.S)
    labels = re.findall(r'(?:aria-label|placeholder|title)="([^"]+)"', text)
    text = re.sub(r"<b\b[^>]*>", "\2", text)
    text = re.sub(r"</b>", "\3", text)
    for part in labels + re.split(r"<[^>]*>|\x01", text):
        part = html.unescape(part)
        for p in re.split(r"\s·\s", re.sub(r"\s+", " ", part.replace("\xa0", " "))):
            p = p.strip()
            whole = re.fullmatch(r"\x02([^\x02\x03]*)\x03", p)
            yield (whole[1] if whole else p).strip()


SENTENCE = re.compile(r"(?<=[.!?…]) +(?=\S)")


def together(ways):
    """Whole texts, or their sentences where that is less to translate. The page puts sentences together by itself"""
    whole = list(dict.fromkeys(finish(p) for w in ways for p in lines(w)))
    parts = list(dict.fromkeys(s for w in whole for s in SENTENCE.split(w)))
    return parts if len(parts) < len(whole) else whole


def finish(text):
    """Names for what gets filled in"""
    seen, text = {}, text.replace("\2", "*").replace("\3", "*")

    def name(m):
        base = m[1]
        seen[base] = seen.get(base, 0) + 1
        return "{" + base + (str(seen[base]) if seen[base] > 1 else "") + "}"
    text = re.sub(r"\x00(.*?)\x00", name, text, flags=re.S)
    return re.sub(r"(?<=[.?!])( ?\{\w+\})+$", "", text)  # a sentence that comes after it is translated by itself


def wanted(t):
    bare = re.sub(r"\{\w+\}", "", t)
    if " " not in t and (t != bare or t == t.upper() and len(t) > 3 or re.match(r"Arrow[A-Z]", t)):  # an address, a name in the code
        return False
    if not re.search(r"[^\W\d_]{2}", bare) and not re.search(r"\} [dh]$", t) or t in IGNORE or re.search(r"[{};=<>]|\w\(|\\|--|https?:|^[./#]|/api/|\bpx\b|rgba?\b", bare.replace("> ", "")):
        return False
    return bool(re.match(r"[A-ZÀ-Þ]", bare.strip(" *:.,…")) or " " in bare.strip() or t != bare) and not re.fullmatch(r"[\w-]+/[\w.+-]+", bare)


def same(t):
    return t.replace("’", "'")


def from_script(name):
    code = (ROOT / name).read_text()
    if name.endswith(".html"):
        page = re.sub(r"<style>.*?</style>", "", code, flags=re.S)
        yield from map(finish, lines(re.sub(r"<script.*?</script>", "", page[page.index("<body>"):], flags=re.S)))
        code = "\n".join(re.findall(r"<script>\n(.*?)</script>", code, re.S))
    for ways in expressions(tokens(code)[0]):
        yield from together(ways)


def from_server(name):
    tree = ast.parse((ROOT / name).read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr)}

    def ways(n, rest):
        if isinstance(n, ast.Constant):
            return [(n.value, {})] if isinstance(n.value, str) else [("", {})] if n.value is None else [(f"\0{placeholder(str(n.value))}\0", {})]
        if isinstance(n, ast.JoinedStr):
            out = [("", {})]
            for v in n.values:
                out = join(out, ways(v.value if isinstance(v, ast.FormattedValue) else v, rest))
            return out
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return join(ways(n.left, rest), ways(n.right, rest))
        if isinstance(n, ast.IfExp):
            q = ast.unparse(n.test)
            rest.append(n.test)
            return [(t, {**w, q: a}) for a, side in ((True, n.body), (False, n.orelse)) for t, w in ways(side, rest) if w.get(q, a) == a]
        if isinstance(n, ast.BoolOp):
            return [w for v in n.values for w in ways(v, rest)]
        rest.append(n)
        return [(f"\0{placeholder(ast.unparse(n))}\0", {})]

    def walk(n, shown=False):
        """shown: this is an answer's title, text or error, so one word is enough to be a text"""
        if id(n) in docs or isinstance(n, ast.Call) and (getattr(n.func, "attr", None) or getattr(n.func, "id", "")) in SKIP_PY or isinstance(n, ast.Compare):
            return
        if isinstance(n, (ast.Constant, ast.JoinedStr, ast.IfExp, ast.BoolOp)) or isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            rest = []
            for t in together([w for w, _ in ways(n, rest)]):
                if shown or re.search(r"[.?!…]$", t) and " " in t or t.count(" ") > 1:
                    yield t
            for r in rest:
                yield from (x for c in ast.iter_child_nodes(r) for x in walk(c))
        elif isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                yield from walk(v, getattr(k, "value", "") in ("title", "text", "error", "message", "tip"))
        else:
            for child in ast.iter_child_nodes(n):
                yield from walk(child)
    yield from walk(tree)


def from_backup():
    """What backup.sh leaves behind for the TV when the nightly backup fails, and what it answers the TV itself"""
    code = (ROOT / "backup.sh").read_text()
    tv = code[code.index("\n# ---------- the same from the TV"):code.index("\n# ---------- everyday use")]
    nightly = code[:code.index("\nrun() {")] + tv + "".join(re.findall(r'.*> "\$state/message"', code))
    for t in re.findall(r'(?:die|echo|gone=|progress failed) ?"((?:[^"\\]|\\.)+)"', nightly):
        if "$*" not in t and "bash backup.sh setup" not in t and t.endswith((".", "backup")):
            yield re.sub(r"\$\{?(\w+)\}?", lambda m: "{" + {"to": "place", "src": "name", "d": "name", "missing": "names"}.get(m[1], m[1]) + "}", t)


def from_pool():
    """What pool.sh leaves behind for the TV"""
    for t in re.findall(r'stop "((?:[^"\\]|\\.)+\.)"', (ROOT / "pool.sh").read_text()):
        yield re.sub(r"\$(\w+)", lambda m: "{" + {"d": "name", "gone": "n"}.get(m[1], m[1]) + "}", t)


def collect():
    """Every English text, in the order of the code"""
    out = {}
    for name in SCRIPTS + SERVER:
        if (ROOT / name).exists():
            for t in (from_script if name in SCRIPTS else from_server)(name):
                for word in next((FILL[f] for f in FILL if f in t), [""]):
                    t2 = re.sub(r"\{(what|word)\}", word, t)
                    if wanted(t2):
                        out.setdefault(same(t2), t2)
    for t in [*from_backup(), *from_pool()]:
        out.setdefault(same(t), t)
    for a in json.loads((ROOT / "apps.json").read_text()):
        for t in [a["name"]] * (a.get("action") == "store") + [a.get("sub")]:  # the names of apps stay as they are, but this one is a page of Duskbox
            if t:
                out.setdefault(same(t), t)
    for t in EXTRA:
        out.setdefault(same(t), t)
    return [t for k, t in out.items() if re.sub(r"\d+", "{n}", k, count=1) not in out or "{n}" in k or not re.search(r"\d", k)]  # the demo's "38 min left"


# ---------- the files ----------
def holes(t):
    return sorted(set(re.findall(r"\{\w+\}", t)))


def read(path):
    """The file, or a sentence on what is wrong with it"""
    try:
        got = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=lambda pairs: Pairs(pairs))
    except json.JSONDecodeError as err:
        return f"Line {err.lineno}: this isn't written as it should be. Often a comma or a quotation mark is missing at the end of the line above, or there is one too many. ({err.msg})"
    except ValueError as err:
        return f"This isn't a text file in UTF-8: {err}"
    return got if isinstance(got, dict) else "The file should start with { and end with }"


class Pairs(dict):
    """A dict that remembers what was there twice"""
    def __init__(self, pairs):
        super().__init__(pairs)
        keys = [k for k, _ in pairs]
        self.twice = [k for k in self if keys.count(k) > 1]


def mistakes(got, name=""):
    """What is wrong in a language file, in plain words"""
    out = [f"This line is there twice: {k}" for k in got.twice]
    for k in ("_name", "_english", "_direction"):
        if not isinstance(got.get(k), str) or not got[k] and name != BLANK:
            out.append(f"{k} at the top is empty")
    if got.get("_direction") not in ("ltr", "rtl"):
        out.append('_direction is "ltr" for languages that are written from left to right, and "rtl" for right to left')
    for key, value in got.items():
        if key.startswith("_"):
            continue
        forms = value if isinstance(value, dict) else {"other": value}
        if "other" not in forms or set(forms) - set(PLURALS) or isinstance(value, dict) and "{n}" not in key:
            out.append(f"Forms for numbers are called {', '.join(PLURALS)}, always with an \"other\", and only where there is an {{n}}: {key}")
        for form, t in forms.items():
            if not isinstance(t, str):
                out.append(f"This has to be a text between quotation marks: {key}")
            elif t:
                here, there = holes(t), holes(key)
                if here != there and not (form in ("zero", "one", "two") and isinstance(value, dict) and here == [h for h in there if h != "{n}"]):
                    out.append(f"The words in {{curly brackets}} have to stay as they are, {' '.join(there) or 'none here'}: {t}")
                if re.search(r"<[^>]*>|&\w+;|[\x00-\x08\ue000-\ue002]", t):
                    out.append(f"HTML doesn't work here: {t}")
                if t.count("*") != key.count("*"):
                    out.append(f"As many *stars* as in the English, around the words in bold: {t}")
                if t != t.strip():
                    out.append(f"There is a space at the start or the end: {t}")
    return out


def compare(got, texts):
    """Lines that are not in the file, lines without a translation, and lines that Duskbox no longer uses"""
    return [t for t in texts if t not in got], [t for t in texts if got.get(t) == ""], [k for k in got if k not in set(texts) and not k.startswith("_")]


def save(path, got, texts):
    """All lines in the order of the code. A small change in the English keeps the translation, if only the kind of apostrophe changed"""
    old = {same(k): v for k, v in got.items()}
    out = {**{k: v for k, v in got.items() if k.startswith("_")}, **{t: old.get(same(t), "") for t in texts}}
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def top(name, english, code=""):
    return {"_name": name, "_english": english, "_direction": "rtl" if code.split("-")[0] in RIGHT_TO_LEFT else "ltr", "_note": ""}


def files():
    return sorted(FOLDER.glob("*.json"))


def main(args):
    texts, bad = collect(), False
    if args == ["list"]:
        return print("\n".join(texts))
    if args[:1] == ["new"]:
        if len(args) != 4 or not CODE.fullmatch(args[1]) or args[1] == "en" or (FOLDER / f"{args[1]}.json").exists():
            sys.exit("Like this: python3 tools/languages.py new fr Français French\nThe first is the short code of the language, such as fr or pt-BR, and it can't be there already.")
        save(FOLDER / f"{args[1]}.json", top(args[2], args[3], args[1]), texts)
        return print(f"Made languages/{args[1]}.json. Write the translations between the empty quotation marks.")
    if args not in ([], ["update"]):
        sys.exit(__doc__)
    for path in files() + ([FOLDER / BLANK] if args and not (FOLDER / BLANK).exists() else []):
        got = read(path) if path.exists() else Pairs(top("", "").items())
        if isinstance(got, str):
            print(f"{path.name}: {got}")
            bad = True
            continue
        gone, empty, old = compare(got, texts)
        for k in old if path.name != BLANK else ():
            near = difflib.get_close_matches(k, gone, 1, .75)
            if got[k] and same(k) not in map(same, texts):
                print(f"{path.name}: {'taken out' if args else 'no longer used'}: {k}\n    was: {got[k]}" + (f"\n    the English is now: {near[0]}" if near else ""))
        if args:
            save(path, got, texts)
            got, gone, old = read(path), [], []
            empty = compare(got, texts)[1]
        wrong = mistakes(got, path.name)
        for w in wrong:
            print(f"{path.name}: {w}")
        bad = bad or bool(wrong or gone or old)
        if path.name != BLANK:
            print(f"{path.name}: {got.get('_name')}, {len(texts) - len(gone) - len(empty)} of {len(texts)} texts translated" + (f", {len(gone)} not in the file yet" if gone else "") + (f", {len(old)} no longer used" if old else ""))
        elif gone or old:
            print(f"{BLANK} is out of date")
    if bad and not args:
        sys.exit("Run: python3 tools/languages.py update" if not args else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
