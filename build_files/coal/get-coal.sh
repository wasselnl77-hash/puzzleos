#!/bin/sh
# get-coal.sh DIR   puts the Coal compiler into DIR. Version and checksum are fixed here and in the piece `coal`.
# SPDX-License-Identifier: Apache-2.0
set -eu
V=0.5
SUM=cfd4a3efaaee7ca0c53c202dc9601cdcfafb6dbe492d1e038cdddb7df0533a35
mkdir -p "$1"
curl -fsSL --retry 5 -o "$1/coal.tar.gz" "https://github.com/wasselnl77-hash/coal/releases/download/v$V/coal-$V-linux-x86_64.tar.gz"
echo "$SUM  $1/coal.tar.gz" | sha256sum -c --quiet -
tar xzf "$1/coal.tar.gz" -C "$1" --strip-components=1
rm -f "$1/coal.tar.gz"
