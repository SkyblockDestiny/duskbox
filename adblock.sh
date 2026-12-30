#!/bin/sh
# The ad blocker in Duskbox's browser: uBlock Origin Lite, straight from the Chrome Web Store.
#   duskbox-adblock on | off | status
# The TV uses it as /usr/local/sbin/duskbox-adblock, as root and without a password, so it only ever writes this one fixed file.
set -eu
policy=/etc/opt/chrome/policies/managed/duskbox-ads.json
case "${1:-status}" in
  on)
    mkdir -p "${policy%/*}"
    # Streaming services are left alone: several refuse to play with a blocker on
    cat > "$policy.new" <<'S'
{
  "ExtensionInstallForcelist": ["ddkjiahejlhfcafbddmgiahcphecmpfh;https://clients2.google.com/service/update2/crx"],
  "3rdparty": {"extensions": {"ddkjiahejlhfcafbddmgiahcphecmpfh": {
    "defaultFiltering": "optimal",
    "disableFirstRunPage": true,
    "noFiltering": ["127.0.0.1", "localhost", "netflix.com", "primevideo.com", "amazon.com", "disneyplus.com", "hbomax.com", "max.com", "hulu.com", "tv.apple.com",
      "peacocktv.com", "paramountplus.com", "espn.com", "crunchyroll.com", "twitch.tv", "tubitv.com", "pluto.tv", "plex.tv", "open.spotify.com"]
  }}}
}
S
    chmod 644 "$policy.new"
    mv "$policy.new" "$policy" ;;
  off) rm -f "$policy" ;;
  status) if [ -f "$policy" ]; then echo on; else echo off; fi ;;
  *) sed -n '2,3p' "$0"; exit 1 ;;
esac
