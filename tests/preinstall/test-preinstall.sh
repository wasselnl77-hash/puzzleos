#!/bin/bash
# puzzleos-flatpak-preinstall with a fake flatpak: once on a new system, again after a failure, never on a system in use.
set -u
S=$(cd "$(dirname "$0")/../.." && pwd)/system_files/usr/libexec/puzzleos-flatpak-preinstall; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
printf '#!/bin/sh\necho "$1" >> "%s/calls"; [ "$1" != preinstall ] || [ ! -e "%s/offline" ]\n' "$T" "$T" > "$T/flatpak"; chmod +x "$T/flatpak"
run() { : > "$T/calls"; PATH=$T:$PATH PUZZLEOS_STATE=$T/state bash "$S" > /dev/null 2>&1; rc=$?; n=$(grep -c preinstall "$T/calls"); }
f=0; t() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got '$2', expected '$3'"; f=1; fi; }
touch "$T/offline"; run; t "offline: fails, so systemd tries again" "$rc $n" "1 1"
rm "$T/offline"; run; t "first start with a network: installs" "$rc $n" "0 1"
run; t "second start: nothing" "$rc $n" "0 0"
echo 0123abcd > "$T/state/flatpak-preinstall.sha"; run; t "a system from 0.1: nothing" "$rc $n" "0 0"
[ $f = 0 ] && echo "preinstall tests: PASS" || echo "preinstall tests: FAILED"; exit $f
