#!/bin/sh
# Runs at the end of the Debian installer. /target is the new system.
set -e
mkdir -p /target/opt
cp -r /cdrom/duskbox/files /target/opt/duskbox
chmod -R u=rwX,go=rX /target/opt/duskbox
cp /cdrom/duskbox/firstrun.sh /target/etc/profile.d/zz-duskbox.sh
chmod 644 /target/etc/profile.d/zz-duskbox.sh
printf '\n  Duskbox\n  Sign in with the name and password you just chose, and the setup starts.\n\n' > /target/etc/issue
