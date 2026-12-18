#!/bin/bash
# PuzzleOS Base: runs once inside the image build (see Containerfile).
# The base image is Universal Blue's kinoite-main: Fedora atomic with KDE Plasma, codecs and drivers.

set -ouex pipefail

# Files of the git repo's system_files/ go to / (look, defaults, branding).
cp -avf "/ctx/system_files"/. /

### Name the system PuzzleOS.
# ID stays "fedora" on purpose: dnf, Flatpak and the Fedora repos look at it.
FEDORA_VERSION=$(rpm -E %fedora)
sed -i \
    -e "s|^NAME=.*|NAME=\"PuzzleOS\"|" \
    -e "s|^PRETTY_NAME=.*|PRETTY_NAME=\"PuzzleOS Base ${FEDORA_VERSION}\"|" \
    -e "s|^HOME_URL=.*|HOME_URL=\"https://github.com/wasselnl77-hash/puzzleos\"|" \
    -e "s|^BUG_REPORT_URL=.*|BUG_REPORT_URL=\"https://github.com/wasselnl77-hash/puzzleos/issues\"|" \
    /usr/lib/os-release
if grep -q '^VARIANT=' /usr/lib/os-release; then sed -i 's|^VARIANT=.*|VARIANT="Base"|' /usr/lib/os-release; else echo 'VARIANT="Base"' >> /usr/lib/os-release; fi
if grep -q '^VARIANT_ID=' /usr/lib/os-release; then sed -i 's|^VARIANT_ID=.*|VARIANT_ID=puzzleos-base|' /usr/lib/os-release; else echo 'VARIANT_ID=puzzleos-base' >> /usr/lib/os-release; fi

### Packages
# Packages from the Fedora repos and RPM Fusion (enabled in Universal Blue images) go here, e.g.:
# dnf5 install -y PACKAGE

### Services
systemctl enable podman.socket
