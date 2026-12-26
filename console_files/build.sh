#!/usr/bin/bash
# Turns fedora-bootc into the PuzzleOS console live image (runs inside `podman build`, see console_files/Containerfile).
# Same method as live_files/build.sh (Aurora's ISO repo + Titanoboa), minus everything graphical.
set -exo pipefail
SRC=/src/console_files

mkdir -p "$(realpath /root)"
mount -o remount,rw /proc/sys || true

### Packages. fedora-bootc already has NetworkManager, podman-less minimal base; everything the installer needs:
dnf install -y \
    dracut-live livesys-scripts \
    NetworkManager NetworkManager-wifi NetworkManager-tui wpa_supplicant iw wireless-regdb \
    btrfs-progs cryptsetup dosfstools e2fsprogs gdisk util-linux parted \
    skopeo podman bootc efibootmgr openssl jq \
    policycoreutils kbd nano vim-minimal ostree dnf5 \
    python3 ncurses man-db \
    iproute iputils dhcpcd chrony less \
    xorriso isomd5sum grub2-efi-x64-cdboot \
    gnupg2 procps-ng
# Wi-Fi firmware for the common cards, not the whole of linux-firmware (GPU blobs are several hundred MB).
# Names differ a little between Fedora releases, so missing ones are skipped (the list is printed in the build log).
dnf install -y --skip-unavailable \
    iwlwifi-dvm-firmware iwlwifi-mvm-firmware iwlwifi-mld-firmware iwlegacy-firmware atheros-firmware brcmfmac-firmware \
    mt7xxx-firmware realtek-firmware libertas-firmware mwifiex-firmware ath10k-firmware ath11k-firmware ath12k-firmware \
    amd-ucode-firmware intel-ucode-firmware
rpm -qa | grep -i firmware | sort

### The installer, the first screen, auto login, scratch space for podman
cp -av "$SRC"/usr/. /usr/
cp -av "$SRC"/system_files/. /
chmod 755 /usr/bin/puzzle /usr/lib/puzzle/beside /usr/lib/puzzle/post-install.sh /usr/lib/puzzle/check-image.sh
for c in pzdd pzroot pzkey pzarg pzck pzseal lsdk wlctl pzget pzai pzdo; do chmod 755 /usr/bin/$c; done
# the AI install: its three users (no rights); the browser and the AI programs are NOT on the stick (pzget fetches them)
chmod 755 /usr/lib/puzzle/ai/browser /usr/lib/puzzle/ai/bin/xdg-open
systemd-sysusers /usr/lib/sysusers.d/puzzle-ai.conf
# the oldest AI programs pzget takes from this stick: what the makers publish today, at least what the repository says
python3 -c 'import sys; sys.path.insert(0, "/usr/lib/puzzle"); from puzzlelib import get; get.build_floor()'
# the pieces tools of the manual installation (the same files as in the PuzzleOS image, copied once)
install -d /usr/lib/puzzle/pz /usr/share/puzzle
# the installer's translations, the same catalog as the desktop's
install -D -m 644 /src/repo/pzl10n.py /usr/lib/puzzle/pzl10n.py
install -D -m 644 -t /usr/share/puzzleos/po /src/repo/po/*.po
python3 /usr/lib/puzzle/pzl10n.py build /
cp -a /src/repo/pz/lib/. /usr/lib/puzzle/pz/
cp -a /src/repo/pz/pieces /usr/share/puzzle/pieces
install -m 755 /src/repo/pz/bin/* /usr/bin/
mandb -q || true
install -D -m 644 /src/repo/fastfetch-logo.txt /usr/share/puzzleos/fastfetch-logo.txt
install -D -m 644 /src/repo/puzzleos.pub /etc/pki/containers/puzzleos.pub
install -D -m 644 /src/repo/puzzleos-registry.yaml /etc/containers/registries.d/puzzleos.yaml
# :latest of the PuzzleOS image is accepted only with our signature (same rule as in the PuzzleOS image itself)
# fedora-bootc has no /etc/containers/policy.json of its own: start from the package's default (accepts everything
# except what the jq rule below turns into "needs our signature")
mkdir -p /etc/containers
for p in /etc/containers/policy.json /usr/share/containers/policy.json; do [ -f "$p" ] && { BASE_POLICY=$p; break; }; done
[ -n "${BASE_POLICY:-}" ] || { echo '{"default":[{"type":"insecureAcceptAnything"}]}' > /tmp/base-policy.json; BASE_POLICY=/tmp/base-policy.json; }
jq --arg s ghcr.io/wasselnl77-hash/puzzleos --arg k /etc/pki/containers/puzzleos.pub \
    -f /src/repo/signing-policy.jq "$BASE_POLICY" > /tmp/policy.json
jq -e '.default[0].type == "reject" or .default[0].type == "insecureAcceptAnything"' /tmp/policy.json > /dev/null
jq -e '.transports.docker["ghcr.io/wasselnl77-hash/puzzleos:latest"][0].type == "sigstoreSigned"' /tmp/policy.json > /dev/null
# pieces built on Universal Blue's base-main are pulled under THEIR signature too (same rule as in the PuzzleOS image)
jq '.transports.docker["ghcr.io/ublue-os"] = [{type: "sigstoreSigned", keyPaths: ["/etc/pki/containers/ublue-os.pub", "/etc/pki/containers/ublue-os-backup.pub"], signedIdentity: {type: "matchRepository"}}]' \
    /tmp/policy.json > /tmp/policy2.json && mv /tmp/policy2.json /tmp/policy.json
jq -e '.transports.docker["ghcr.io/ublue-os"][0].type == "sigstoreSigned"' /tmp/policy.json > /dev/null
cat /tmp/policy.json > /etc/containers/policy.json
# the console's own policy, as `puzzle install` and `install base` put it back (puzzlelib/mode.py)
install -D -m 644 /tmp/policy.json /usr/share/puzzle/console-policy.json
# the handbook of `puzzle install manual`: the mode starts without a network
install -D -m 644 -t /usr/share/doc/puzzle /src/repo/handbook/*.md
echo puzzleos > /etc/hostname
rm -f /etc/issue /etc/issue.d/*; : > /etc/issue   # no "Fedora Linux 45" above our first screen

### The classic text console
# Fedora 45 puts kmscon on the virtual terminals instead of getty. With it there is no automatic login (the ISO stopped at
# "login:") and loadkeys, which the installer uses for the chosen keyboard, has no effect. Plain getty does both.
rm -f /etc/systemd/system/autovt@.service /etc/systemd/system/getty.target.wants/kmsconvt@*.service
if rpm -q kmscon > /dev/null; then dnf remove -y --no-autoremove $(rpm -qa 'kmscon*'); fi
systemctl enable getty@tty1.service
ln -sf /usr/lib/systemd/system/getty@.service /etc/systemd/system/autovt@.service   # Ctrl+Alt+F2 and on: a login (root, no password)
passwd -d root
rm -rf /mnt; mkdir -p -m 0755 /mnt /var/log
systemctl set-default multi-user.target
systemctl enable NetworkManager.service
systemctl disable NetworkManager-wait-online.service bootloader-update.service bootc-fetch-apply-updates.timer || true
# no desktop, no updater, no ssh on the stick
systemctl disable dhcpcd.service || true
systemctl mask bootc-fetch-apply-updates.service || true
systemctl mask sshd.service sshd.socket sshd-unix-local.socket avahi-daemon.service avahi-daemon.socket
[ "$(systemctl is-enabled sshd.service)" = masked ] || { echo "the stick must not listen for logins" >&2; exit 1; }

### initramfs that can boot from the ISO (dmsquash-live)
kernel=$(find /usr/lib/modules -maxdepth 1 -type d -printf '%P\n' | grep . | head -1)
DRACUT_NO_XATTR=1 dracut -v --force --zstd --reproducible --no-hostonly \
    --add "dmsquash-live dmsquash-live-autooverlay" \
    "/usr/lib/modules/${kernel}/initramfs.img" "${kernel}"

### Bootloader files that Titanoboa/image-builder expects
mkdir -p /boot/efi
cp -av /usr/lib/efi/*/*/EFI /boot/efi/
cp -v /boot/efi/EFI/fedora/grubx64.efi /boot/efi/EFI/BOOT/fbx64.efi
mkdir -p /usr/lib/bootc-image-builder
cp "$SRC/iso.yaml" /usr/lib/bootc-image-builder/iso.yaml

# Keep it small: things of the fedora-bootc base that a text-only installer never uses (~400 MB)
dnf remove -y nvidia-gpu-firmware 'qemu-user-static*' python3-botocore || true
dnf clean all
rm -rf /root/.cache /var/cache/dnf /var/log/dnf*
rm -f /etc/localtime
systemd-firstboot --timezone UTC

### Smoke tests: fail the build here, not on a USB stick
python3 -m py_compile /usr/lib/puzzle/puzzlelib/*.py
/usr/bin/puzzle help | grep -q 'puzzle install base'
for c in rfkill ip iw wpa_passphrase wpa_supplicant dhcpcd chronyd ping openssl sha256sum unshare setfiles chroot less vi fdisk blkid jq nmcli btrfs mkfs.btrfs cryptsetup mkfs.fat sgdisk sfdisk skopeo bootc podman nano openssl efibootmgr setfiles; do command -v "$c"; done
rpm -q NetworkManager-wifi wpa_supplicant
test -s /usr/share/puzzleos/fastfetch-logo.txt
test -s /usr/share/puzzleos/locale/de/LC_MESSAGES/puzzleos.mo
test -x /usr/lib/puzzle/post-install.sh
test -x /usr/lib/puzzle/check-image.sh
test -x /usr/lib/puzzle/beside
for c in partprobe wipefs udevadm mkfs.ext4; do command -v "$c"; done
for c in pzdd pzroot pzkey pzarg pzck pzseal lsdk wlctl pzinit pzls pzcat pzadd pzrm pzdump pzmk efibootmgr findmnt blkid ostree; do command -v "$c"; done
for c in pzget pzai pzdo gpg curl setpriv systemd-run chvt fgconsole sgdisk wipefs pkill sysctl usermod passwd; do command -v "$c"; done
id -u pzai pzweb pzfetch
grep -q '"built": [0-9]' /usr/share/puzzle/ai/minimum.json
test -s /usr/share/puzzle/ai/AGENTS.md -a -s /usr/share/puzzle/ai/claude-code.asc -a -s /usr/share/doc/puzzle/install-with-ai.md
for c in claude opencode firefox cage; do if command -v "$c"; then exit 1; fi; done   # none of it on the stick
pzdo help > /dev/null
pzget --list > /dev/null
pzai --help > /dev/null
test -f /etc/puzzle/live
python3 -m py_compile /usr/lib/puzzle/pz/pzlib/*.py
test -s /usr/share/puzzle/console-policy.json -a -s /usr/share/doc/puzzle/install-manual.md -a -s /usr/share/doc/puzzle/ref-install-manual.md
pzls > /dev/null
test -s /usr/share/man/man7/pzinstall-I0217.7
test -s "/usr/lib/modules/${kernel}/vmlinuz" -a -s "/usr/lib/modules/${kernel}/initramfs.img"
stat /usr/lib/bootc-image-builder/iso.yaml /etc/systemd/system/getty@tty1.service.d/autologin.conf
# the first screen must come up by itself
test -L /etc/systemd/system/getty.target.wants/getty@tty1.service
test ! -e /usr/lib/systemd/system/kmsconvt@.service
