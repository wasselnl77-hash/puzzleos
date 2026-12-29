#!/bin/bash
# tools/build-nvidia.sh BASE_IMAGE TARGET_IMAGE [podman options]: the NVIDIA version of a finished PuzzleOS image.
# Finds the kernel in BASE_IMAGE and stops if there is no driver for it (yet). SPDX-License-Identifier: Apache-2.0
set -euo pipefail
base=$1 target=$2; shift 2
cd "$(dirname "$0")/.."
read -ra PODMAN <<< "${PODMAN:-podman}"
"${PODMAN[@]}" image exists "$base" || "${PODMAN[@]}" pull -q "$base"
kernel=$("${PODMAN[@]}" run --rm "$base" rpm -q kernel-core --qf '%{VERSION}-%{RELEASE}.%{ARCH}')
driver=docker://ghcr.io/ublue-os/akmods-nvidia-open:main-45-$kernel
skopeo inspect --no-tags "$driver" > /dev/null || { echo "no NVIDIA driver for kernel $kernel yet" >&2; exit 3; }
echo "base $base, kernel $kernel"
"${PODMAN[@]}" build --build-arg BASE="$base" --build-arg KERNEL="$kernel" -t "$target" -f Containerfile.nvidia "$@" .
