#!/usr/bin/env bash
# Installs Wine and Proton with install.sh's own code, then finds and starts a small Windows program like the TV does.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
fail() { trap - ERR; echo "FAIL $*"; exit 1; }
source ./install.sh
warn() { fail "the setup says: $*"; }
trap 'fail "stopped at line $LINENO"' ERR
sudo dpkg --add-architecture i386
echo 'deb http://deb.debian.org/debian trixie contrib' | sudo tee /etc/apt/sources.list.d/contrib.list >/dev/null
apt_get update
install_windows
echo "ok   Wine and Proton install"
wine --version
[ -x /opt/duskbox/proton/proton ] && [ "$(stat -c %U /opt/duskbox/proton/proton)" = root ] || fail "Proton isn't there, or anyone could change it"
[ -e "$(echo /usr/share/steam/compatibilitytools.d/GE-Proton*/compatibilitytool.vdf)" ] || fail "Steam wouldn't find it"

game="$HOME/Shared/Windows games/Moon Rally"
mkdir -p "$game/data"
echo moonlight > "$game/data/level.txt"
# It reads a file next to it and writes one, as a game does with its levels and saves
cat > /tmp/game.c <<'S'
#include <stdio.h>
#include <windows.h>
int main(void) {
  char word[32] = ""; FILE *in = fopen("data\\level.txt", "r"), *out;
  if (!in) return 2;
  fscanf(in, "%31s", word); fclose(in);
  out = fopen("save.txt", "w"); fprintf(out, "%s %s", word, GetEnvironmentVariableA("SystemRoot", word, 0) ? "windows" : "no"); fclose(out);
  return 0;
}
S
x86_64-w64-mingw32-gcc -o "$game/MoonRally.exe" /tmp/game.c
mapfile -t start < <(python3 -B -c 'import games, pathlib; [print(*g["start"], sep="\n") for g in games.Windows(pathlib.Path.home()).look() if g["title"] == "Moon Rally"]')
[ "${start[0]}" = "$game/MoonRally.exe" ] || fail "the TV doesn't find it: ${start[*]}"
echo "ok   the TV finds it"
timeout 400 xvfb-run -a duskbox-windows "${start[@]}" > /tmp/game.log 2>&1 || { tail -40 /tmp/game.log; fail "it ended with an error"; }
[ "$(cat "$game/save.txt" 2>/dev/null)" = "moonlight windows" ] || { tail -40 /tmp/game.log; fail "it didn't run"; }
echo "ok   it runs with Proton, and reads and writes its own files"
if duskbox-windows "$game/data/level.txt" 2>/dev/null; then fail "it starts anything"; fi
rm "$game/save.txt"
(cd "$game" && timeout 200 xvfb-run -a wine ./MoonRally.exe >/tmp/wine.log 2>&1) || { tail -20 /tmp/wine.log; fail "Wine ended with an error"; }
[ -s "$game/save.txt" ] || fail "Wine didn't run it"
echo "ok   it runs with Wine too"
