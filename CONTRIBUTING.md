# Helping with Duskbox

Thank you for having a look. The most useful help right now is **trying it on real hardware** and telling us what happened, good or bad.

## Report a problem

Open an [issue](https://github.com/SkyblockDestiny/duskbox/issues/new/choose). Say what you did, what you expected and what happened. On the PC, `duskbox doctor` checks the setup and `duskbox logs` shows the latest messages. Remove anything private before you post it.

## Change something

1. Try the interface on any computer with Python 3: `python3 server.py --demo`, then open http://127.0.0.1:8484.
2. Keep it small: one change per pull request, and a word on why.
3. Run the tests: `python3 -m unittest`. With Node 22 and Chrome, also `node checks/ui.mjs` for the home screen and `node checks/navigate.mjs` for streaming sites.
4. GitHub runs everything else, including drives, server apps and window switching on real Linux.

## What to keep in mind

- **It's used from a couch.** Everything has to work with a controller, and be readable from three metres away.
- **Plain words.** No jargon on the screen. An error says what to do next.
- **Never risk someone's files.** Nothing is erased or overwritten without a clear yes.
- **Few parts.** Python's standard library, plain JavaScript and Bash. A new dependency needs a good reason.
- **Tools that run as root** must not trust anything a normal program can change.

By contributing, you agree that your work is shared under the [MIT licence](LICENSE).
