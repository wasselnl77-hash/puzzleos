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
# The name of a computer that was never given one (no /etc/hostname).
sed -i '/^DEFAULT_HOSTNAME=/d' /usr/lib/os-release
echo 'DEFAULT_HOSTNAME="puzzleos"' >> /usr/lib/os-release

### Packages
# Packages from the Fedora repos and RPM Fusion (enabled in Universal Blue images) go here, e.g.:
# dnf5 install -y PACKAGE
# kitty: the terminal pinned in the taskbar (Konsole stays installed as a fallback).
# python3-pyqt6: runtime of the Help Center (/usr/share/puzzle-help, Qt Quick/QML; no compiler needed).
# distrobox: the containers behind flpkg (Ubuntu, Arch, Fedora boxes; podman is already in the image).
# btrfs-progs: Put (snapshots of your files) calls `btrfs subvolume snapshot`; already in the base image, listed so it stays.
# jetbrains-mono-fonts: kitty's font (/etc/xdg/kitty/kitty.conf).
# dolphin: the base (Fedora Remix Atomic Desktops) ships no file manager; Put's service menus need it too.
# Lean: same job, less memory (idle measurement on the HP, 2026-12-19: 594 MB of programs).
# tuned + tuned-ppd (two Python daemons, ~80 MB) -> power-profiles-daemon (C, same D-Bus API: Quick Settings and the
# battery page keep working). xwaylandvideobridge (~39 MB, also keeps Xwayland running): only lets X11 apps see Wayland
# windows in screen sharing; current browsers and Discord use the portal.
dnf5 remove -y --no-autoremove tuned-ppd tuned xwaylandvideobridge

# Up to 3 tries with fresh metadata: a mirror sometimes serves a damaged file ("Checksum error", 2026-12-19).
for try in 1 2 3; do
    dnf5 install -y kitty python3-pyqt6 distrobox btrfs-progs dolphin jetbrains-mono-fonts power-profiles-daemon fastfetch gettext-runtime && break
    [ "$try" = 3 ] && exit 1
    dnf5 clean all
    sleep $((try * 20))
done

# Files copied above can lose the executable bit; make sure the scripts have it.
chmod +x /usr/bin/pz{init,ls,cat,add,rm,dump,mk,sw,up,back,keep,menu,drop,sync,new,ui} /usr/lib/puzzle/menu-login /usr/bin/puzzle /usr/bin/puzzle-help /usr/bin/puzzle-welcome /usr/bin/puzzle-look /usr/bin/puzzle-updates /usr/bin/puzzle-nvidia /usr/bin/puzzle-rice /usr/bin/flpkg /usr/bin/pry /usr/bin/keep-awake /usr/libexec/puzzleos-flatpak-preinstall /usr/bin/unstick /usr/libexec/unstick/unstick-helper /usr/bin/puzzle-winopen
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

### Login and lock screen: our wallpaper instead of Fedora's
LOGIN=/usr/lib/plasmalogin/defaults.conf
sed -i 's|file:///usr/share/wallpapers/[^ ]*|file:///usr/share/wallpapers/PuzzleOS-Facets/|' "$LOGIN"
[ "$(grep -c '=file:///usr/share/wallpapers/PuzzleOS-Facets/$' "$LOGIN")" = 2 ]
for k in Image PreviewImage; do
    kwriteconfig6 --file /etc/xdg/kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General \
        --key "$k" file:///usr/share/wallpapers/PuzzleOS-Facets/
done

bash /ctx/kde-help.sh

### Lean defaults
# Not started at login; both still work when opened (KDE Connect is D-Bus activated). Our own app Updates tells
# about updates (puzzle-updates.timer), so Discover's notifier is not needed.
for f in org.kde.kdeconnect.daemon org.kde.discover.notifier; do
    desktop-file-edit --set-key=Hidden --set-value=true "/etc/xdg/autostart/$f.desktop"
done
# File search: names only, no file contents (the content index took 215 MB with a big home folder).
kwriteconfig6 --file /etc/xdg/baloofilerc --group General --key "only basic indexing" true
# On-screen keyboard off (~86 MB); touch devices turn it on in System Settings > Keyboard > Virtual Keyboard.
KWINRC=/usr/share/kde-settings/kde-profile/default/xdg/kwinrc
sed -i '/^InputMethod/d' "$KWINRC"
kwriteconfig6 --file "$KWINRC" --group Wayland --key VirtualKeyboardEnabled false

### Signed updates
# :latest is accepted only with our signature (key made by tools/release.sh keygen; the private key is not on GitHub).
if [ -f /etc/pki/containers/puzzleos.pub ]; then
    jq --arg s ghcr.io/wasselnl77-hash/puzzleos --arg k /etc/pki/containers/puzzleos.pub \
        -f /ctx/signing-policy.jq /etc/containers/policy.json > /tmp/policy.json
    jq -e '.default[0].type == "reject"' /tmp/policy.json > /dev/null
    cat /tmp/policy.json > /etc/containers/policy.json
    install -m 644 /ctx/puzzleos-registry.yaml /etc/containers/registries.d/puzzleos.yaml
else
    echo "WARNING: no signing key in the repo yet, updates are not verified" >&2
fi

### Services
# Installs Mission Center (Flatpak) once the machine is online; see system_files/usr/libexec/puzzleos-flatpak-preinstall.
systemctl enable puzzleos-flatpak-preinstall.service
systemctl enable podman.socket
# Put: an hourly snapshot of the home folders, and one before each staged system update.
systemctl enable put-auto.timer put-update.path
systemctl enable power-profiles-daemon.service
# Nothing updates by itself: the app Updates tells, and installs when asked. Its switch turns these timers on again.
systemctl disable rpm-ostreed-automatic.timer flatpak-system-update.timer
systemctl --global disable flatpak-user-update.timer

### Our logo where Fedora's is (after the packages, which bring it); also sets LOGO= in os-release
python3 /usr/lib/puzzle/pz/brand/brand-logos.py
grep -qx 'LOGO=puzzleos-logo' /usr/lib/os-release

### Translations (usr/share/puzzleos/po): compiled, and added to menu entries, permission questions and widget names
python3 /usr/lib/puzzle/pzl10n.py build /
command -v gettext
install -Dm644 /usr/share/puzzle-updates/org.puzzleos.updates.desktop /usr/share/applications/org.puzzleos.updates.desktop
test -s /usr/share/puzzleos/locale/de/LC_MESSAGES/puzzleos.mo

### Check the lean set, so a base image change cannot bring the heavy programs back unnoticed
for u in rpm-ostreed-automatic flatpak-system-update flatpak-user-update; do
    if [ -e "/etc/systemd/system/timers.target.wants/$u.timer" ] || [ -e "/etc/systemd/user/timers.target.wants/$u.timer" ]; then
        echo "ERROR: $u.timer is on" >&2; exit 1
    fi
done
for p in tuned tuned-ppd xwaylandvideobridge; do
    if rpm -q "$p"; then echo "ERROR: $p is back" >&2; exit 1; fi
done
grep -qx 'Hidden=true' /etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop
grep -qx 'Hidden=true' /etc/xdg/autostart/org.kde.discover.notifier.desktop
grep -qx 'only basic indexing=true' /etc/xdg/baloofilerc
grep -qx 'VirtualKeyboardEnabled=false' "$KWINRC"

### DAV, the music bars: off until somebody switches them on. The widget needs these two from pulseaudio-utils.
install -m 0755 /ctx/coal-bin/puzzle-dav /usr/libexec/puzzle-dav
# Quick Settings of tiny, sway and niri. It lies here so that systems made of pieces get it with the other tools.
install -Dm 0755 /ctx/coal-bin/puzzle-quick /usr/lib/puzzle/quick/puzzle-quick
test -x /usr/bin/pactl && test -x /usr/bin/parec

### The spare piece (flshbos): this image's kernel and a small initramfs, shipped in /usr. It is copied to /boot only
### after this version has started properly (docs/FLSHBOS-SPEC.md). Keep this after every package step.
python3 -B /ctx/flshbos/mkspare.py --flsh /ctx/flshbos-bin/flsh --wrapper /ctx/flshbos-bin/spare-root \
    --out /usr/lib/flshbos/payload --stage /tmp/flshbos-stage
