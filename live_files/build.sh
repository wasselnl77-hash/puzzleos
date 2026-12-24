#!/usr/bin/bash
# Turns the PuzzleOS image into a live environment (runs inside `podman build`, see live_files/Containerfile).
# Modelled on Aurora's ISO repo: https://github.com/get-aurora-dev/iso (iso_files/build.sh and friends).
# Everything here ends up ONLY in the live ISO. The image that gets installed is ghcr.io/.../puzzleos itself,
# pulled into the live image's container storage below.

set -exo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${BASE_IMAGE:?BASE_IMAGE (the PuzzleOS image to install, e.g. ghcr.io/OWNER/puzzleos:latest) must be set}"
IMAGE_REF="${BASE_IMAGE%:*}"
IMAGE_TAG="${BASE_IMAGE##*:}"

# Create the directory that /root is symlinked to
mkdir -p "$(realpath /root)"

# bwrap (flatpak/podman inside the build) writes /proc/sys/user/max_user_namespaces, which is mounted read-only
mount -o remount,rw /proc/sys || true

# The image the installer will put on the disk: copied into the live system's container storage.
podman pull "${BASE_IMAGE}"

### Packages: live boot + installer (Anaconda WebUI, the same set as Aurora)
# Firefox is only pulled in by anaconda-live on Fedora 45 and wants mozilla-openh264 from negativo17;
# the WebUI runs in "slitherer" (QtWebView), so Firefox goes away again afterwards (Aurora does the same).
dnf install -y --enablerepo=fedora-multimedia mozilla-openh264
dnf install -y \
    dracut-live \
    livesys-scripts \
    rsync \
    jq \
    desktop-file-utils \
    libblockdev-btrfs \
    libblockdev-lvm \
    libblockdev-dm \
    anaconda-live \
    anaconda-webui \
    pykickstart
rpm -e --nodeps firefox firefox-langpacks mozilla-openh264 || true

# The installer packages may bring Fedora's logo back.
python3 /usr/lib/puzzle/pz/brand/brand-logos.py

# Live-only files (after the packages, so nothing overwrites them)
cp -av "$SCRIPT_DIR"/system_files/. /

### initramfs that can boot from the ISO (dmsquash-live)
kernel=$(find /usr/lib/modules -maxdepth 1 -type d -printf '%P\n' | grep . | head -1)
DRACUT_NO_XATTR=1 dracut -v --force --zstd --reproducible --no-hostonly \
    --add "dmsquash-live dmsquash-live-autooverlay" \
    "/usr/lib/modules/${kernel}/initramfs.img" "${kernel}"

### Live session: user "liveuser", autologin into Plasma (livesys-scripts creates both at boot)
sed -i "s/^livesys_session=.*/livesys_session=kde/" /etc/sysconfig/livesys
systemctl enable livesys.service livesys-late.service

### Things of the installed system that make no sense in the live session
for u in puzzleos-flatpak-preinstall.service put-auto.timer put-update.path; do
    systemctl disable "$u" || true
done

### The installer
sed -i 's/ANACONDA_PRODUCTVERSION=.*/ANACONDA_PRODUCTVERSION=""/' /usr/{,s}bin/liveinst || true
# "Install PuzzleOS" with an installer icon (not the PuzzleOS logo: the Help Center already uses it, two equal icons
# confused the first live test); StartupWMClass lets the running installer window inherit the icon
desktop-file-edit \
    --set-name="Install PuzzleOS" \
    --set-key=Icon --set-value=system-software-install \
    --set-key=StartupWMClass --set-value=slitherer \
    /usr/share/applications/liveinst.desktop

# Interactive kickstart: install the PuzzleOS image from the ISO (no download), remember the registry as the
# update source. `bootc` kickstart command: see Aurora's configure_iso_anaconda.sh.
tee -a /usr/share/anaconda/interactive-defaults.ks <<KS
bootc --source-imgref=containers-storage:${IMAGE_REF}:${IMAGE_TAG} --target-imgref=${IMAGE_REF}:latest
# Fedora atomic ignores root mount options from fstab (https://bugzilla.redhat.com/show_bug.cgi?id=2332319)
bootloader --append "rootflags=compress=zstd:1"
KS
ksflatten -c /usr/share/anaconda/interactive-defaults.ks
ksvalidator /usr/share/anaconda/interactive-defaults.ks

# The installer is an icon on the live desktop only, not pinned: the panel was too crowded (first live test).
# Mission Center is a Flatpak installed on the first online boot of an INSTALLED system; in the live session it never
# exists, so its pin showed as a blank page. Drop the pin from the live image's copy of the layout.
LAYOUT=/usr/share/plasma/look-and-feel/org.puzzleos.base/contents/layouts/org.kde.plasma.desktop-layout.js
sed -i '/"applications:io.missioncenter.MissionCenter.desktop," +/d; /"applications:org.mozilla.firefox.desktop," +/d' "$LAYOUT"
mkdir -p /etc/skel/Desktop
cp /usr/share/applications/liveinst.desktop /etc/skel/Desktop/liveinst.desktop
chmod +x /etc/skel/Desktop/liveinst.desktop
# No wallet prompt in a throw-away session
mkdir -p /etc/xdg
kwriteconfig6 --file /etc/xdg/kwalletrc --group Wallet --key Enabled false

# Live system is an overlay in RAM: ostree/bootc need a big /var/tmp while installing
mkdir -p /var/tmp
systemctl enable var-tmp.mount

# / in the ISO is writable only in RAM; /mnt must exist and be empty (installer mounts the target there)
rm -rf /mnt
mkdir -p -m 0755 /mnt

# Release name in the installer
. /etc/os-release
echo "PuzzleOS release ${VERSION_ID}" >/etc/system-release

### Bootloader files that Titanoboa/image-builder expects
dnf install -y grub2-efi-x64-cdboot
mkdir -p /boot/efi
cp -av /usr/lib/efi/*/*/EFI /boot/efi/
# Fallback EFI binary
cp -v /boot/efi/EFI/fedora/grubx64.efi /boot/efi/EFI/BOOT/fbx64.efi
# Titanoboa needs xorriso/isomd5sum inside the image's build root
dnf install -y xorriso isomd5sum
# Titanoboa reads this to generate grub.cfg
mkdir -p /usr/lib/bootc-image-builder
cp "$SCRIPT_DIR/iso.yaml" /usr/lib/bootc-image-builder/iso.yaml

rm -rf /root/.cache
rm -f /etc/localtime
systemd-firstboot --timezone UTC

### Smoke tests: fail the build here, not on a USB stick
stat /etc/anaconda/profile.d/puzzleos.conf /usr/share/anaconda/interactive-defaults.ks \
     /usr/lib/bootc-image-builder/iso.yaml /usr/share/applications/liveinst.desktop \
     /usr/libexec/livesys/sessions.d/livesys-kde
command -v slitherer
test -x /etc/skel/Desktop/liveinst.desktop
! grep -qE 'MissionCenter|firefox' "$LAYOUT"
grep -q "^bootc --source-imgref=containers-storage:${IMAGE_REF}:${IMAGE_TAG}" /usr/share/anaconda/interactive-defaults.ks
podman image exists "${BASE_IMAGE}"
test -s "/usr/lib/modules/${kernel}/vmlinuz" -a -s "/usr/lib/modules/${kernel}/initramfs.img"
