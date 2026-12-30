#!/usr/bin/env bash
# Sets up file sharing for real in a throwaway container, then connects to it like another device would.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
sudo apt-get install -y --no-install-recommends smbclient >/dev/null
# Containers have no systemd, so note what would be asked of it and start Samba by hand
printf '#!/bin/sh\necho "systemctl $*"\n' | sudo tee /usr/local/bin/systemctl >/dev/null
sudo chmod +x /usr/local/bin/systemctl
word="test-$RANDOM-$RANDOM"
printf '%s\n' "$word" | bash nas.sh setup --password-stdin
testparm -s /etc/samba/smb.conf
sudo mkdir -p /run/samba /var/log/samba
sudo smbd -D
sleep 2
as() { smbclient -m SMB3 -U "$1" "//127.0.0.1/$2" -c "$3"; }
echo "hello from another device" > /tmp/note.txt
as "family%$word" Shared "put /tmp/note.txt note.txt; mkdir Photos; ls"
as "family%$word" Media "ls"
cmp /tmp/note.txt "$HOME/Shared/note.txt"
[ "$(stat -c %U "$HOME/Shared/note.txt")" = "$USER" ]
echo "ok   files belong to the owner"
as "family%$word" Shared "get note.txt /tmp/back.txt"
cmp /tmp/note.txt /tmp/back.txt
echo "ok   files arrive unharmed"
for who in "family%wrong-password" "%" "$USER%$word"; do
  if as "$who" Shared ls >/dev/null 2>&1; then echo "FAIL a stranger got in"; exit 1; fi
done
echo "ok   strangers stay out"
ln -s /etc "$HOME/Shared/escape"
as "family%$word" Shared "cd escape; get passwd /tmp/leak" >/dev/null 2>&1 || true
if [ -s /tmp/leak ]; then echo "FAIL a link leads out of the shared folder"; exit 1; fi
echo "ok   nothing outside the shared folders can be read"
