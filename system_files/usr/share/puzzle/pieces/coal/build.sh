#!/bin/bash
# The compiler, its library, the examples and the guide. A program made with it needs nothing of this to run.
set -euo pipefail
V=0.4
SUM=949090b45c2a3b6d48f5f7d423ceb599bbc12c6e10ac0995e80a7905844312c0
t=$(mktemp -d)
curl -fsSL --retry 5 -o "$t/coal.tar.gz" "https://github.com/wasselnl77-hash/coal/releases/download/v$V/coal-$V-linux-x86_64.tar.gz"
echo "$SUM  $t/coal.tar.gz" | sha256sum -c --quiet -
mkdir -p /usr/lib/coal
tar xzf "$t/coal.tar.gz" -C /usr/lib/coal --strip-components=1 --no-same-owner
rm -rf "${t:?}"
chmod -R u=rwX,go=rX /usr/lib/coal
ln -sf ../lib/coal/bin/coal /usr/bin/coal
/usr/bin/coal check /usr/lib/coal/examples/hello.coal
