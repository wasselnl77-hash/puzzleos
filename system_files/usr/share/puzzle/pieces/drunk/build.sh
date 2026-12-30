#!/bin/bash
# Drunk starts Sober at a lower resolution and lets gamescope stretch it over the screen.
set -euo pipefail
V=0.2
SUM=b3bdf148798636543c7221cf7fa1853b63b6f0f98bf06d94ccea1b1dc5a6a913
t=$(mktemp -d)
curl -fsSL --retry 5 -o "$t/drunk.tar.gz" "https://github.com/wasselnl77-hash/drunk/releases/download/v$V/drunk-$V-linux-x86_64.tar.gz"
echo "$SUM  $t/drunk.tar.gz" | sha256sum -c --quiet -
tar xzf "$t/drunk.tar.gz" -C "$t" --strip-components=1 --no-same-owner
install -Dm 0755 "$t/drunk" /usr/bin/drunk
install -Dm 0755 "$t/drunk-terminal" /usr/bin/drunk-terminal
install -Dm 0644 "$t/drunk.svg" /usr/share/icons/hicolor/scalable/apps/drunk.svg
install -Dm 0644 "$t/LICENSE" /usr/share/licenses/drunk/LICENSE
install -Dm 0644 "$t/docs/FONT-LICENSE.txt" /usr/share/licenses/drunk/FONT-LICENSE.txt
rm -rf "${t:?}"
mkdir -p /usr/share/applications
cat > /usr/share/applications/drunk.desktop <<'END'
[Desktop Entry]
Type=Application
Name=Drunk
GenericName=Roblox launcher
Comment=Roblox at a lower resolution, stretched over the screen
Exec=/usr/bin/drunk
Icon=drunk
Terminal=false
Categories=Game;
Keywords=roblox;sober;fps;stretched;
END
