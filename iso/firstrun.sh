# Offers to set up Duskbox at the first sign-in on the PC itself. Does nothing once Duskbox is installed.
# On every text screen (Ctrl + Alt + F3), because one that was cut off may already start with a graphical sign-in.
# Never inside that one: it reads this file too, and would wait forever for an answer that nobody can see to give
case "${XDG_SESSION_TYPE:-tty} $(tty 2>/dev/null)" in "tty /dev/tty"[1-6]) duskbox_here=1 ;; *) duskbox_here="" ;; esac
if [ -n "$duskbox_here" ] && [ "$(id -u)" -ge 1000 ] &&
  { [ ! -f "$HOME/.local/share/duskbox/server.py" ] || [ -f "$HOME/.config/duskbox-unfinished" ]; }; then
  printf '\n  Welcome to Duskbox.\n\n  The next part turns this PC into your TV box. It asks a few short questions,\n  then downloads and sets up everything by itself. That takes a while.\n'
  printf '\n  To start, press Enter. To do it another time, type n and press Enter: '
  read -r answer
  case "$answer" in
    [Nn]*) printf '\n  Fine. The next time you sign in here, it asks again.\n\n' ;;
    *)
      echo "  One moment..."
      # In its own bash, so the installer's strict settings don't end up in this sign-in
      if [ -f "$HOME/duskbox/install.sh" ] || bash -c '. /opt/duskbox/install.sh && wait_for_internet'; then
        if [ ! -f "$HOME/duskbox/install.sh" ]; then
          # The newest version if possible, which can also update itself. Otherwise the one from the USB stick
          # Made beside its place, so one that was cut off halfway is never used
          rm -rf "$HOME/.duskbox-new"
          git clone --quiet https://github.com/SkyblockDestiny/duskbox.git "$HOME/.duskbox-new" ||
            { rm -rf "$HOME/.duskbox-new"; cp -r /opt/duskbox "$HOME/.duskbox-new"; }
          if [ -e "$HOME/duskbox" ]; then mv "$HOME/duskbox" "$HOME/duskbox-old-$(date +%s)"; fi
          mv "$HOME/.duskbox-new" "$HOME/duskbox"
        fi
        bash "$HOME/duskbox/install.sh"   # says itself what went wrong, and restarts the PC at the end
      else
        printf '\n  To try again, type exit, press Enter and sign in again.\n\n'
      fi ;;
  esac
fi
