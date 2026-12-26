#!/bin/bash
# puzzleos-flatpak-preinstall with a fake flatpak: once on a new system, again after a failure, never on a system in use.
set -u
S=$(cd "$(dirname "$0")/../.." && pwd)/system_files/usr/libexec/puzzleos-flatpak-preinstall; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
printf '#!/bin/sh\necho "$1" >> "%s/calls"; case $1 in preinstall) [ ! -e "%s/offline" ] ;; info) [ "$3" != b.lost ] ;; install) echo "got $5" >> "%s/calls" ;; esac\n' "$T" "$T" "$T" > "$T/flatpak"; chmod +x "$T/flatpak"
printf "[Flatpak Preinstall a.ok]\n\n[Flatpak Preinstall b.lost]\n" > "$T/list"
run() { : > "$T/calls"; PATH=$T:$PATH PUZZLEOS_STATE=$T/state PUZZLEOS_LIST=$T/list bash "$S" > /dev/null 2>&1; rc=$?; n=$(grep -c preinstall "$T/calls"); }
f=0; t() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got '$2', expected '$3'"; f=1; fi; }
touch "$T/offline"; run; t "offline: fails, so systemd tries again" "$rc $n" "1 1"
rm "$T/offline"; run; t "first start with a network: installs" "$rc $n" "0 1"
t "an app lost in an interrupted download is installed again, the others not" "$(grep got "$T/calls")" "got b.lost"
run; t "second start: nothing" "$rc $n" "0 0"
echo 0123abcd > "$T/state/flatpak-preinstall.sha"; run; t "a system from 0.1: nothing" "$rc $n" "0 0"
# Plasma reads the icon folders that exist when it starts, so they have to be there before the apps are (tmpfiles.d).
C=${PUZZLEOS_TMPFILES:-$(dirname "$S")/../lib/tmpfiles.d/puzzleos-flatpak-exports.conf}; R=$T/root; E=$R/var/lib/flatpak/exports/share; mkdir -p "$R"
systemd-tmpfiles --root="$R" --create "$C" > /dev/null 2>&1
t "boot: the folder for menu entries exists before the first app" "$([ -d "$E/applications" ] && echo y)" y
m=; for s in 16x16 22x22 24x24 32x32 48x48 64x64 128x128 256x256 512x512 scalable symbolic; do [ -d "$E/icons/hicolor/$s/apps" ] || m="$m $s"; done
t "boot: every icon folder an app can use exists" "$m" ""
[ $f = 0 ] && echo "preinstall tests: PASS" || echo "preinstall tests: FAILED"; exit $f
