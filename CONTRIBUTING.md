# Helping with Duskbox

Thank you for having a look. The most useful help right now is **trying it on real hardware** and telling us what happened, good or bad.

**Pull requests are closed for now**, so the code only changes through the person who looks after this project. Problems, ideas and translations are welcome as an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new/choose).

## Report a problem

Open an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new/choose). Say what you did, what you expected and what happened. On the PC, `duskbox doctor` checks the setup and says how to fix what it finds. `duskbox report` puts that and the latest messages in one file, without your name and addresses. Nothing is sent. Read it, and remove anything private before you post it.

## Change your own copy

1. Try the interface on any computer with Python 3: `python3 server.py --demo`, then open http://127.0.0.1:8484.
2. Keep it small: one change at a time.
3. Run the tests: `python3 -m unittest`. With Node 22 and Chrome, also `node checks/ui.mjs` for the home screen and `node checks/navigate.mjs` for streaming sites.
4. GitHub runs everything else, including drives, server apps and window switching on real Linux.

## Translate Duskbox

You don't have to be a programmer, and you can do it all on this website with a free GitHub account. The translations are in the [languages](languages) folder, one file for each language.

**Improve a language that is already there**

1. Open its file, for example [de.json](languages/de.json) for German.
2. Each line has the English on the left and the translation on the right. Only what is on the right, between the quotation marks, is yours to change. `""` means nobody has translated it yet, so the TV shows it in English.
3. Open an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new/choose) with the lines you would change and your better translation. That's all.

German and Spanish were translated by a computer. If you grew up with one of them, please read it through, and say so if it's good.

**Add a new language**

1. Open [blank.json](languages/blank.json) and copy everything in it.
2. Paste it into a new text file on your computer. Name it after the [two-letter code](https://en.wikipedia.org/wiki/List_of_ISO_639_language_codes) of the language, such as `fr.json` for French.
3. At the top, fill in `_name` with the language's own name (`Français`) and `_english` with its English name (`French`). For a language that is written from right to left, change `_direction` to `rtl`.
4. Translate as many lines as you like, and attach the file to an issue, as a `.txt` or `.zip` if GitHub refuses it. It doesn't have to be complete.

**Good to know**

- Words in curly brackets, like `{name}` or `{n}`, get replaced by a name or a number. Keep them as they are, but put them where your language needs them.
- `*Stars*` make a word bold. Keep the stars around the same word.
- Keep it about as short as the English, friendly and informal, as if you were talking to someone at home.
- If your language changes with the number, write the forms like this. The names are `zero`, `one`, `two`, `few`, `many` and `other`, and you only need the ones your language has:
  `"{n} days ago": {"one": "vor {n} Tag", "other": "vor {n} Tagen"},`
- Don't use a plain `"` inside a translation. „These“, «these» or “these” are fine.
- The phone remote and messages that show on top of a running app are only in English for now.

**If you change the code:** write texts in English as always. Then run `python3 tools/languages.py update`, which adds them to every file, and commit those too. Names, titles and other things that come from outside are left alone by themselves in the usual places. Anywhere else, put `translate="no"` on the element.

## What to keep in mind

- **It's used from a couch.** Everything has to work with a controller, and be readable from three metres away.
- **Plain words.** No jargon on the screen. An error says what to do next.
- **Never risk someone's files.** Nothing is erased or overwritten without a clear yes.
- **Few parts.** Python's standard library, plain JavaScript and Bash. A new dependency needs a good reason.
- **Tools that run as root** must not trust anything a normal program can change.

By sending something in, you agree that your work is shared under the [MIT licence](LICENSE).

## Sending out an update

For whoever looks after this project:

1. Write what is new at the top of `CHANGELOG.md`, one line with a dash for each thing. People read exactly these lines on their TV.
2. Merge everything into `main`, and wait until its checks are green.
3. On GitHub, open **Actions > Send an update > Run workflow**, and press the green button.

Every Duskbox notices within about 15 minutes and says that an update is ready. Nobody gets it before they choose to, except those who turned on automatic updates. Merging alone sends nothing.
