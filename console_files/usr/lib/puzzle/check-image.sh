#!/bin/sh
# check-image.sh IMAGE signed|any: can this image be installed? The FIRST step of every install, before the disk is touched:
# without network, without the image or without its signature nothing may be erased. (The signature itself is verified
# by podman when it downloads; this only makes sure there is one.)
# SPDX-License-Identifier: Apache-2.0
set -eu
d=$(skopeo inspect --no-tags --retry-times 3 --format '{{.Digest}}' "docker://$1" 2> /dev/null) || {
	echo "PuzzleOS could not be reached. Is the internet connection working? Nothing was changed on your disk."; exit 1; }
case $d in sha256:*) ;; *) echo "unexpected answer from the server: $d. Nothing was changed on your disk."; exit 1 ;; esac
# For the progress bar: "download-size BYTES"
skopeo inspect --no-tags --format '{{range .LayersData}}{{.Size}} {{end}}' "docker://$1" 2> /dev/null |
	awk '{ for (i = 1; i <= NF; i++) s += $i } END { printf "download-size %.0f\n", s }' || true
[ "$2" = any ] && exit 0
repo=${1%:*}
skopeo inspect --raw --retry-times 3 "docker://$repo:sha256-${d#sha256:}.sig" > /dev/null 2>&1 || {
	echo "The current PuzzleOS release is not signed, so it will not be installed. Nothing was changed on your disk."; exit 1; }
