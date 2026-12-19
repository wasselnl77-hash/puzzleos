#!/bin/bash
# PuzzleOS Base: runs once inside the image build (see Containerfile).
# The base image is Universal Blue's kinoite-main: Fedora atomic with KDE Plasma, codecs and drivers.

set -ouex pipefail

# Files of the git repo's system_files/ go to / (look, defaults, branding).
cp -avf "/ctx/system_files"/. /

### Name the system PuzzleOS.
# ID becomes "fedora": the Universal Blue base (Fedora Remix Atomic Desktops) says ID=fedora-remix, and
# bootc-image-builder only knows Fedora's package repos under "fedora-<version>", so ISO builds failed with
# 'requested repository not found: for distribution "fedora-remix-45"'. ID_LIKE keeps "fedora" too.
FEDORA_VERSION=$(rpm -E %fedora)
sed -i \
    -e "s|^ID=.*|ID=fedora|" \
    -e "s|^NAME=.*|NAME=\"PuzzleOS\"|" \
    -e "s|^PRETTY_NAME=.*|PRETTY_NAME=\"PuzzleOS Base ${FEDORA_VERSION}\"|" \
    -e "s|^HOME_URL=.*|HOME_URL=\"https://github.com/wasselnl77-hash/puzzleos\"|" \
    -e "s|^BUG_REPORT_URL=.*|BUG_REPORT_URL=\"https://github.com/wasselnl77-hash/puzzleos/issues\"|" \
    /usr/lib/os-release
grep -q '^ID_LIKE=' /usr/lib/os-release || echo 'ID_LIKE="fedora"' >> /usr/lib/os-release
grep '^ID=\|^ID_LIKE=\|^VERSION_ID=' /usr/lib/os-release
if grep -q '^VARIANT=' /usr/lib/os-release; then sed -i 's|^VARIANT=.*|VARIANT="Base"|' /usr/lib/os-release; else echo 'VARIANT="Base"' >> /usr/lib/os-release; fi
if grep -q '^VARIANT_ID=' /usr/lib/os-release; then sed -i 's|^VARIANT_ID=.*|VARIANT_ID=puzzleos-base|' /usr/lib/os-release; else echo 'VARIANT_ID=puzzleos-base' >> /usr/lib/os-release; fi

### Packages
# Packages from the Fedora repos and RPM Fusion (enabled in Universal Blue images) go here, e.g.:
# dnf5 install -y PACKAGE
# kitty: the terminal pinned in the taskbar (Konsole stays installed as a fallback).
# python3-pyqt6: runtime of the Help Center (/usr/share/puzzle-help, Qt Quick/QML; no compiler needed).
# distrobox: the containers behind flpkg (Ubuntu, Arch, Fedora boxes; podman is already in the image).
# btrfs-progs: Put (snapshots of your files) calls `btrfs subvolume snapshot`; already in the base image, listed so it stays.
# jetbrains-mono-fonts: kitty's font (/etc/xdg/kitty/kitty.conf).
# dolphin: the base (Fedora Remix Atomic Desktops) ships no file manager; Put's service menus need it too.
# Up to 3 tries with fresh metadata: a mirror sometimes serves a damaged file ("Checksum error", 2026-12-19).
for try in 1 2 3; do
    dnf5 install -y kitty python3-pyqt6 distrobox btrfs-progs dolphin jetbrains-mono-fonts && break
    [ "$try" = 3 ] && exit 1
    dnf5 clean all
    sleep $((try * 20))
done

# Files copied above can lose the executable bit; make sure the scripts have it.
chmod +x /usr/bin/puzzle-help /usr/bin/flpkg /usr/libexec/puzzleos-flatpak-preinstall
# Put: the commands, the root helper, and the Dolphin service menus (Plasma 6 only shows service menus that are executable).
chmod +x /usr/bin/put /usr/bin/put-gui /usr/libexec/put/put-helper /usr/share/kio/servicemenus/put.desktop /usr/share/kio/servicemenus/put-folder.desktop

### Default desktop for new users
# Use kwriteconfig6 (not a shipped file) so existing keys in /etc/xdg/kdeglobals stay.
# LookAndFeelPackage: Plasma builds a new user's panel from org.puzzleos.base (system_files/usr/share/plasma/look-and-feel).
kwriteconfig6 --file /etc/xdg/kdeglobals --group KDE --key LookAndFeelPackage org.puzzleos.base
# PuzzleOS purple-magenta accent (R,G,B). Change here to re-colour.
kwriteconfig6 --file /etc/xdg/kdeglobals --group General --key AccentColor 154,79,207
# Plasma theme "puzzleos" (solid side panel, no outline); the icon cache lets "puzzleos-logo" and "puzzleos" be found.
kwriteconfig6 --file /etc/xdg/plasmarc --group Theme --key name puzzleos
gtk-update-icon-cache -f /usr/share/icons/hicolor 2>/dev/null || true

### Services
# Installs Mission Center (Flatpak) once the machine is online; see system_files/usr/libexec/puzzleos-flatpak-preinstall.
systemctl enable puzzleos-flatpak-preinstall.service
systemctl enable podman.socket
# Put: an hourly snapshot of the home folders, and one before each staged system update.
systemctl enable put-auto.timer put-update.path
