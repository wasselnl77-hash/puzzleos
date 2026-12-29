#!/bin/bash
# PuzzleOS NVIDIA: runs once inside the build of Containerfile.nvidia, on top of a finished PuzzleOS image.
set -ouex pipefail

K=$(rpm -q kernel-core --qf '%{VERSION}-%{RELEASE}.%{ARCH}')
ls /driver/kmods/kmod-nvidia-"$K"-*.rpm    # the driver must be for this kernel, or it never loads

# Universal Blue's own steps: driver, module, SELinux rule, driver in the initramfs. No 32-bit libraries: Steam is a Flatpak.
IMAGE_NAME=puzzleos AKMODNV_PATH=/driver MULTILIB=0 bash /driver/ublue-os/nvidia-install.sh

# For servers and containers only, and they fail on every start when the driver does not run. The files stay.
systemctl disable nvidia-persistenced.service nvidia-cdi-refresh.service nvidia-cdi-refresh.path

# Vulkan must not pick the open driver, whose kernel part is off here.
rm -f /usr/share/vulkan/icd.d/nouveau_icd.*.json
ln -sf libnvidia-ml.so.1 /usr/lib64/libnvidia-ml.so

# Not blocked on purpose: simpledrm. If the driver does not load (Secure Boot without our key, a card that is too old),
# the desktop still starts, slowly, and 'puzzle nvidia' says why.
# Without nouveau and its firmware: it is off here, and the file has to fit into /boot more than once.
dracut --omit-drivers "nouveau nova_core nova_drm" --no-hostonly --kver "$K" --reproducible --add ostree -f "/usr/lib/modules/$K/initramfs.img"
chmod 0600 "/usr/lib/modules/$K/initramfs.img"
lsinitrd "/usr/lib/modules/$K/initramfs.img" > /tmp/initrd.txt
grep -q 'nvidia-drm.ko' /tmp/initrd.txt
if grep -q 'nouveau.ko' /tmp/initrd.txt; then exit 1; fi

install -m 755 /ctx/puzzle-nvidia /usr/bin/puzzle-nvidia
sed -i 's|^VARIANT=.*|VARIANT="Base NVIDIA"|' /usr/lib/os-release

# The tag :nvidia is accepted only with our signature, like :latest.
jq --arg s ghcr.io/wasselnl77-hash/puzzleos --arg k /etc/pki/containers/puzzleos.pub \
    -f /ctx/signing-policy.jq /etc/containers/policy.json > /tmp/policy.json
jq -e '.transports.docker["ghcr.io/wasselnl77-hash/puzzleos:nvidia"][0].type == "sigstoreSigned"' /tmp/policy.json
cat /tmp/policy.json > /etc/containers/policy.json

modinfo -k "$K" -F signer nvidia
modinfo -k "$K" -F license nvidia
[ "$(modinfo -k "$K" -F version nvidia)" = "$(rpm -q --qf '%{VERSION}' nvidia-driver)" ]
