#!/bin/sh
# Runs INSIDE the PuzzleOS image (podman run, see engine.py), after `bootc install`. It sets up the new system that
# is mounted at /target. The password hash comes in on stdin ("user:hash"), never as an argument.
set -eu
U=$1 HOST=$2 LOCALE=$3 KEYMAP=$4 XL=$5 XV=$6 TZ=$7 FSUUID=$8 LUKSUUID=$9
[ "$XV" = "-" ] && XV=""
read -r CRED

set -- /target/ostree/deploy/default/deploy/*.0
[ $# -eq 1 ] && [ -d "$1" ] || { echo "post-install: expected exactly one deployment, found $#" >&2; exit 1; }
D=$1
VAR=/target/ostree/deploy/default/var

echo "$HOST" > "$D/etc/hostname"
echo "LANG=$LOCALE" > "$D/etc/locale.conf"
echo "KEYMAP=$KEYMAP" > "$D/etc/vconsole.conf"
ln -sf "../usr/share/zoneinfo/$TZ" "$D/etc/localtime"
mkdir -p "$D/etc/X11/xorg.conf.d"
{
  echo 'Section "InputClass"'
  echo '        Identifier "system-keyboard"'
  echo '        MatchIsKeyboard "on"'
  echo "        Option \"XkbLayout\" \"$XL\""
  [ -z "$XV" ] || echo "        Option \"XkbVariant\" \"$XV\""
  echo 'EndSection'
} > "$D/etc/X11/xorg.conf.d/00-keyboard.conf"
# Plasma (Wayland) reads its keyboard layout from kxkbrc
mkdir -p "$D/etc/xdg"
printf '[Layout]\nLayoutList=%s\nVariantList=%s\nUse=true\n' "$XL" "$XV" > "$D/etc/xdg/kxkbrc"

# Plasma's first-run wizard would ask for a user again: everything it asks was asked by `puzzle install base`
touch "$D/etc/plasma-setup-done"

# /var/home is its own btrfs subvolume ("home"), mounted by fstab
echo "UUID=$FSUUID /var/home btrfs subvol=home,compress=zstd:1 0 0" >> "$D/etc/fstab"
[ "$LUKSUUID" = "-" ] || echo "luks-$LUKSUUID UUID=$LUKSUUID none discard" >> "$D/etc/crypttab"

# the user: member of wheel, password hash from stdin
chroot "$D" getent group wheel > /dev/null || chroot "$D" groupadd -g 10 wheel
# -M: the home folder is made below, in the "home" subvolume (the deployment's own /var is empty)
chroot "$D" useradd -M -d "/var/home/$U" -G wheel -s /bin/bash -K MAIL_DIR=/dev/null "$U"
printf '%s\n' "$CRED" | chroot "$D" chpasswd -e
UID_N=$(chroot "$D" id -u "$U")
GID_N=$(chroot "$D" id -g "$U")
H="$VAR/home/$U"
mkdir -p "$H"
cp -a "$D/etc/skel/." "$H/"
chown -R "$UID_N:$GID_N" "$H"
chmod 700 "$H"

# SELinux labels for everything we wrote
POL="$D/etc/selinux/targeted/contexts/files/file_contexts"
if [ -f "$POL" ]; then
  setfiles -F -r "$D" "$POL" "$D/etc"
  setfiles -F -r "$VAR" "$POL" "$VAR/home"
else
  echo "post-install: no SELinux file contexts found, skipping relabel" >&2
fi
echo "post-install: done"
