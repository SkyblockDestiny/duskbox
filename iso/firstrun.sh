# Offers to set up Duskbox at the first sign-in on the PC itself. Does nothing once Duskbox is installed.
if [ "$(tty 2>/dev/null)" = /dev/tty1 ] && [ "$(id -u)" -ge 1000 ] && [ ! -f "$HOME/.local/share/duskbox/server.py" ]; then
  printf '\n  Welcome to Duskbox.\n  This downloads and sets up everything. It needs the internet, and takes a while.\n\n  Start now? [Y/n] '
  read -r answer
  case "$answer" in
    [Nn]*) echo "  Whenever you're ready, sign in again or run: bash ~/duskbox/install.sh" ;;
    *)
      if [ ! -d "$HOME/duskbox" ]; then
        # The newest version if possible, which can also update itself. Otherwise the one from the USB stick
        git clone --quiet https://github.com/SkyblockDestiny/duskbox.git "$HOME/duskbox" || cp -r /opt/duskbox "$HOME/duskbox"
      fi
      if bash "$HOME/duskbox/install.sh"; then
        printf '\n  Press Enter to restart into Duskbox. '
        read -r answer
        sudo systemctl reboot
      fi ;;
  esac
fi
