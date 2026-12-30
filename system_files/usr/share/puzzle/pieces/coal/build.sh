#!/bin/bash
# The compiler, its library, the examples and the guide. A program made with it needs nothing of this to run.
set -euo pipefail
V=0.5
SUM=cfd4a3efaaee7ca0c53c202dc9601cdcfafb6dbe492d1e038cdddb7df0533a35
t=$(mktemp -d)
curl -fsSL --retry 5 -o "$t/coal.tar.gz" "https://github.com/wasselnl77-hash/coal/releases/download/v$V/coal-$V-linux-x86_64.tar.gz"
echo "$SUM  $t/coal.tar.gz" | sha256sum -c --quiet -
mkdir -p /usr/lib/coal
tar xzf "$t/coal.tar.gz" -C /usr/lib/coal --strip-components=1 --no-same-owner
rm -rf "${t:?}"
chmod -R u=rwX,go=rX /usr/lib/coal
ln -sf ../lib/coal/bin/coal /usr/bin/coal
/usr/bin/coal check /usr/lib/coal/examples/hello.coal
