#!/bin/bash
# Small things of the desktop: KDE's Help Center leaves the menu and keeps working; grub-boot-success stays off.
set -u
R=$(cd "$(dirname "$0")/../.." && pwd); H=${KDE_HELP:-$R/build_files/kde-help.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
f=0; t() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got '$2', expected '$3'"; f=1; fi; }
A=$T/usr/share/applications; mkdir -p "$A"; K=$A/org.kde.khelpcenter.desktop
# the entry of khelpcenter 26.12, translations left out
printf '%s\n' '[Desktop Entry]' 'Exec=khelpcenter %u' 'Icon=help-browser' 'Type=Application' 'Name=Help Center' 'Name[de]=Hilfezentrum' \
	'OnlyShowIn=KDE;' 'DBusActivatable=true' 'MimeType=x-scheme-handler/help;x-scheme-handler/man;x-scheme-handler/info;' > "$K"
cp "$K" "$T/before"
bash "$H" "$T" > /dev/null 2>&1; t "runs" "$?" 0
t "KDE's entry is not shown in the menu" "$(sed -n '/^\[Desktop Entry\]/,/^\[Desktop Action/p' "$K" | grep -c '^NoDisplay=true$')" 1
t "and nothing else in it changed: help: links and D-Bus still start it" "$(grep -v '^NoDisplay=' "$K" | diff - "$T/before")" ""
bash "$H" "$T" > /dev/null 2>&1; t "a second run changes nothing" "$(grep -c '^NoDisplay=' "$K")" 1
rm "$K"; bash "$H" "$T" > /dev/null 2>&1; t "an image where the file has another name fails loudly" "$([ $? != 0 ] && echo y)" y
t "the build runs it" "$(grep -cx 'bash /ctx/kde-help.sh' "$R/build_files/build.sh")" 1
t "our Help Center stays in the menu" "$(grep -c '^NoDisplay=true' "$R/system_files/usr/share/applications/puzzle-help.desktop")" 0
# grub-boot-success wrote to /boot, which is read-only on an atomic system, and failed at every login
D=${GRUB_DROPIN:-$R/system_files/usr/lib/systemd/user/grub-boot-success.timer.d/50-puzzleos.conf}
c=$(grep '^Condition' "$D" 2>/dev/null)
starts() { [ -n "$c" ] || { echo yes; return; }; systemd-analyze condition "${c//\/run\/ostree-booted/$T\/booted}" > /dev/null 2>&1 && echo yes || echo no; }
touch "$T/booted"; t "atomic system: the timer does not start" "$(starts)" no
rm "$T/booted"; t "any other system: it starts as before" "$(starts)" yes
t "Unstick does not use the flag it would have set" "$(grep -rlE 'boot_success|set-bootflag' "$R/system_files/usr/lib/unstick" "$R/system_files/usr/lib/flshbos" "$R/system_files/usr/lib/puzzle" "$R/system_files/usr/libexec" 2>/dev/null)" ""
[ $f = 0 ] && echo "desktop tests: PASS" || echo "desktop tests: FAILED"; exit $f
