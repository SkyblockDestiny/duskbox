#!/usr/bin/env bash
# Makes duskbox.iso: Debian's own installer plus Duskbox. Needs Linux with xorriso, curl and gpgv.
#   bash iso/build.sh OUTPUT.iso [EXTRA_PRESEED]
set -Eeuo pipefail
cd "$(dirname "$0")/.."
out=$(realpath -m "${1:?Where should the image go?}")
extra=${2:-}
work=$(mktemp -d)
base=https://cdimage.debian.org/debian-cd/current/amd64/iso-cd

echo "== Debian's installer"
curl -fsSL --retry 4 --retry-all-errors -o "$work/SHA512SUMS" "$base/SHA512SUMS"
curl -fsSL --retry 4 --retry-all-errors -o "$work/SHA512SUMS.sign" "$base/SHA512SUMS.sign"
gpgv --keyring /usr/share/keyrings/debian-role-keys.gpg "$work/SHA512SUMS.sign" "$work/SHA512SUMS"
name=$(awk '{print $2}' "$work/SHA512SUMS" | grep -E '^debian-13[0-9.]*-amd64-netinst\.iso$')
curl -fL --retry 4 --retry-all-errors -o "$work/$name" "$base/$name"
(cd "$work" && grep " $name\$" SHA512SUMS | sha512sum -c)

echo "== adding Duskbox"
mkdir -p "$work/add/files" "$work/boot"
git archive HEAD | tar -x -C "$work/add/files"
cp iso/late.sh iso/firstrun.sh "$work/add/"
cat iso/preseed.cfg ${extra:+"$extra"} > "$work/add/preseed.cfg"
xorriso -osirrox on -indev "$work/$name" \
  -extract /boot/grub/grub.cfg "$work/boot/grub.cfg" -extract /isolinux/txt.cfg "$work/boot/txt.cfg" \
  -extract /isolinux/gtk.cfg "$work/boot/gtk.cfg" -extract /isolinux/menu.cfg "$work/boot/menu.cfg" 2>/dev/null
chmod -R u+w "$work/boot"
answers="file=/cdrom/duskbox/preseed.cfg"
# Newer PCs start through GRUB. Ours comes first in its menu, Debian's own entries stay below it
awk -v a="$answers" '
  /^menuentry/ && !done { done = 1
    print "menuentry \"Install Duskbox (press Enter; it asks before erasing a drive)\" {\n    set background_color=black\n    linux /install.amd/vmlinuz vga=788 " a " --- quiet\n    initrd /install.amd/gtk/initrd.gz\n}" }
  { print }' "$work/boot/grub.cfg" > "$work/boot/grub.new"
grep -q 'Install Duskbox' "$work/boot/grub.new"
mv "$work/boot/grub.new" "$work/boot/grub.cfg"
# Older PCs start through ISOLINUX
sed -i -E "s#(menu label ).*#\1^Install Duskbox#; s#(append .*) --- quiet#\1 $answers --- quiet#" "$work/boot/gtk.cfg"
grep -q "$answers" "$work/boot/gtk.cfg"
sed -i 's/Debian GNU\/Linux installer menu.*/Duskbox: press Enter to install, it asks before erasing a drive/' "$work/boot/menu.cfg"
rm -f "$out"
xorriso -indev "$work/$name" -outdev "$out" -boot_image any replay -volid DUSKBOX \
  -map "$work/add" /duskbox -map "$work/boot/grub.cfg" /boot/grub/grub.cfg -map "$work/boot/gtk.cfg" /isolinux/gtk.cfg \
  -map "$work/boot/menu.cfg" /isolinux/menu.cfg -map iso/splash.png /isolinux/splash.png 2>&1 | tail -n 5
(cd "$(dirname "$out")" && sha256sum "$(basename "$out")" | tee "$(basename "$out").sha256")
ls -lh "$out"
