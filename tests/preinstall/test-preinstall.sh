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
[ $f = 0 ] && echo "preinstall tests: PASS" || echo "preinstall tests: FAILED"; exit $f
