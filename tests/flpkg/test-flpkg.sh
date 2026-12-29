#!/bin/bash
# Tests for system_files/usr/bin/flpkg with fake flatpak and distrobox programs that log their calls.
# Host-side, no root, no network, no containers. Every check can fail.
# SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")/../.." && pwd)
export LC_ALL=C # the checks read English; the German ones at the end set their own language
unset LANGUAGE
S=${FLPKG_UNDER_TEST:-$here/system_files/usr/bin/flpkg}
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
mkdir -p "$d/bin" "$d/state" "$d/home"
LOG=$d/log
cat > "$d/bin/flatpak" <<'F'
#!/bin/sh
echo "flatpak $*" >> "$LOG"
case $1 in
remotes) echo flathub ;;
search) case "$*" in *htop*) printf 'org.dupot.beatmatchtopass\tBeat And Match To Pass\t1.16.1\tBeat the enemies\n'; exit 0 ;;
	*vlc*) printf 'org.videolan.VLC.Plugin.bdj\t3\tBDJ plugin for VLC\norg.x.Tube\t1\tTube\norg.y.VlcRemote\t1\tVLC Remote\norg.videolan.VLC\t3.0\tVLC\n'; exit 0 ;;
	*spotify*) printf 'com.spotify.Client\tSpotify\t1\tMusic\nx.y.Other\tOther for spotify\t1\tx\n'; exit 0 ;; esac
	printf 'org.mozilla.firefox\tFirefox\t140.0\tWeb browser\n' ;;
install) for a; do last=$a; done; printf '%s\t1\tuser\n' "$last" >> "$LOGDIR/fp-installed" ;;
uninstall) case "$*" in *--unused*) ;; *) : > "$LOGDIR/fp-installed" ;; esac ;;
list) cat "$LOGDIR/fp-installed" 2>/dev/null ;;
esac
exit 0
F
cat > "$d/bin/distrobox" <<'F'
#!/bin/sh
echo "distrobox $*" >> "$LOG"
case $1 in
list) [ -f "$LOGDIR/boxes" ] && cat "$LOGDIR/boxes" ;;
create) for a; do [ "$prev" = -n ] && n=$a; prev=$a; done; printf ' 1 | %s | now | Up | img\n' "$n" >> "$LOGDIR/boxes" ;;
esac
exit 0
F
cat > "$d/bin/podman" <<'F'
#!/bin/sh
echo "podman $*" >> "$LOG"
for a; do n=$a; done
case $1 in
container) cat "$LOGDIR/run-$n" 2> /dev/null || exit 125 ;;
top) cat "$LOGDIR/ps-$2" ;;
esac
exit 0
F
chmod +x "$d"/bin/*
printf 'NAME=Fedora\nVERSION_ID=44\n' > "$d/os-release"
export LOG LOGDIR=$d FLPKG_FLATPAK=$d/bin/flatpak FLPKG_DISTROBOX=$d/bin/distrobox FLPKG_STATE=$d/state \
	FLPKG_PODMAN=$d/bin/podman FLPKG_IDLE_WAIT=0 \
	FLPKG_OS_RELEASE=$d/os-release FLPKG_ASSUME_TTY=1 HOME=$d/home FLPKG_CMDLINE=$d/cmdline
printf 'BOOT_IMAGE=/vmlinuz root=UUID=x rw\n' > "$d/cmdline"
fails=0
ok() { printf '  %-66s ok\n' "$1"; }
bad() { printf '  %-66s FAIL\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }
reset() { : > "$LOG"; rm -f "$d/fp-installed" "$d/boxes" "$d/state/"*; }
run() { local in=$1; shift; printf '%s' "$in" | bash "$S" "$@" > "$d/out" 2>&1; echo $? > "$d/rc"; }

echo "help and errors"
reset; run '' help
check "help lists the commands" 'grep -q "flpkg install" "$d/out" && grep -q "flpkg list" "$d/out"'
reset; run '' install --from=nix foo
check "--from=nix: not available yet, nothing run" 'grep -q "Nix is not available on PuzzleOS yet" "$d/out" && [ "$(cat "$d/rc")" != 0 ] && [ ! -s "$LOG" ]'
reset; run '' install --from=bogus foo
check "unknown source is an error" '[ "$(cat "$d/rc")" != 0 ] && grep -q "unknown source" "$d/out"'

echo "a name that only sounds like ours"
for n in flstudio "fl studio" "fl-studio" "FL Studio" FL_Studio; do
	reset; run '' install "$n"
	check "'$n': two lines, nothing run or installed, exit 1" '[ "$(cat "$d/rc")" = 1 ] && [ ! -s "$LOG" ] && [ "$(wc -l < "$d/out")" = 2 ] && grep -q "not one of ours" "$d/out" && grep -q "by Image-Line" "$d/out" && grep -q "Bottles" "$d/out"'
done
reset; run '' install fl studio
check "without quotes: one answer, not 'fl' and 'studio'" '[ "$(cat "$d/rc")" = 1 ] && [ ! -s "$LOG" ] && [ "$(wc -l < "$d/out")" = 2 ]'
reset; run '' install --from=apt --yes flstudio
check "--from does not change the answer, no container is made" '[ "$(cat "$d/rc")" = 1 ] && [ ! -s "$LOG" ] && grep -q "not one of ours" "$d/out"'
reset; run '' install --from=nix flstudio
check "--from=nix is still refused first" 'grep -q "Nix is not available" "$d/out" && ! grep -q "not one of ours" "$d/out"'
reset; run '' install flstudio firefox
check "another name in the same line is still installed, exit stays 1" '[ "$(cat "$d/rc")" = 1 ] && grep -q "not one of ours" "$d/out" && grep -q "^flatpak install.*org.mozilla.firefox" "$LOG"'
reset; run '' install studio
check "'studio' alone is an ordinary name" '! grep -q "not one of ours" "$d/out"'
reset; run '' install flstudio-docs
check "only the name itself, not names that start with it" '! grep -q "not one of ours" "$d/out"'
printf 'root=live:x rd.live.image\n' > "$d/cmdline"; reset; run '' install flstudio
check "live session: answered without the warning" '! grep -q "live session" "$d/out" && grep -q "not one of ours" "$d/out"'
printf 'BOOT_IMAGE=/vmlinuz root=UUID=x rw\n' > "$d/cmdline"

echo "install: Flathub"
reset; run '' install firefox
check "search then install per user (--user, no root)" 'grep -q "^flatpak search --user" "$LOG" && grep -q "^flatpak install --user -y --noninteractive flathub org.mozilla.firefox" "$LOG"'
check "recorded as flatpak" 'grep -q "^flatpak	org.mozilla.firefox	firefox" "$d/state/sources.list"'

echo "install: an app that only contains the word"
reset; run $'\n' install htop
check "asks, and Enter installs nothing" 'grep -q "nothing is called .htop." "$d/out" && ! grep -q "^flatpak install" "$LOG"'
reset; run '' install --yes htop
check "--yes installs nothing and fails" '! grep -q "^flatpak install" "$LOG" && [ "$(cat "$d/rc")" != 0 ]'
reset; run $'y\n' install htop
check "'y' installs it" 'grep -q "^flatpak install.*beatmatchtopass" "$LOG"'
reset; run '' install org.dupot.beatmatchtopass.htop
check "a full ID that does not exist installs nothing" '! grep -q "^flatpak install" "$LOG"'
reset; run '' install spotify
check "the app's name counts, not only its ID; the others are dropped" 'grep -q "^flatpak install.*com.spotify.Client" "$LOG" && ! grep -q "Which one" "$d/out"'
cp "$d/bin/distrobox" "$d/dbx.keep"
cat > "$d/bin/distrobox" <<'F'
#!/bin/sh
echo "distrobox $*" >> "$LOG"
case $1 in list) cat "$LOGDIR/boxes" ;; enter) case "$*" in *search*|*dumpavail*|*policy*|*madison*) printf 'htop\t3.4\tprocess viewer\n' ;; esac ;; esac
exit 0
F
reset; printf ' 1 | puzzleos-apt | now | Up | img\n' > "$d/boxes"; run $'\n' install htop
check "the real package in a container beats a similar name on Flathub" '! grep -q "^flatpak install" "$LOG" && grep -q "installing htop from Ubuntu" "$d/out"'
mv "$d/dbx.keep" "$d/bin/distrobox"

echo "search order and --from"
reset; printf ' 1 | puzzleos-apt | now | Up | img\n' > "$d/boxes"
cat > "$d/bin/distrobox" <<'F'
#!/bin/sh
echo "distrobox $*" >> "$LOG"
case $1 in
list) [ -f "$LOGDIR/boxes" ] && cat "$LOGDIR/boxes" ;;
create) for a; do [ "$prev" = -n ] && n=$a; prev=$a; done; printf ' 1 | %s | now | Up | img\n' "$n" >> "$LOGDIR/boxes" ;;
enter) case "$*" in *apt-cache*) printf 'firefox - Safe and easy web browser\n' ;; esac ;;
esac
exit 0
F
run $'\n' search firefox
check "search shows Flathub before apt" '[ "$(grep -n "^flathub/" "$d/out" | head -1 | cut -d: -f1)" -lt "$(grep -n "^apt/" "$d/out" | head -1 | cut -d: -f1)" ]'
reset; run '' search vlc
check "search: the app first, plugins last" '[ "$(grep "^flathub/" "$d/out" | cut -d" " -f1 | tr "\n" " ")" = "flathub/org.videolan.VLC flathub/org.y.VlcRemote flathub/org.x.Tube flathub/org.videolan.VLC.Plugin.bdj " ]'
reset; printf ' 1 | puzzleos-apt | now | Up | img\n' > "$d/boxes"; run $'\n' install firefox
check "two sources: list with Flathub preselected, Enter picks Flathub" 'grep -q "1) Flathub.*(preselected)" "$d/out" && grep -q "2) Ubuntu" "$d/out" && grep -q "^flatpak install" "$LOG" && ! grep -q "apt-get install" "$LOG"'
reset; printf ' 1 | puzzleos-apt | now | Up | img\n' > "$d/boxes"; run $'2\n' install firefox
check "choice 2 installs with apt in the box" 'grep -q "enter -n puzzleos-apt -- sudo apt-get install -y firefox" "$LOG" && ! grep -q "^flatpak install" "$LOG"'
reset; run '' install --from=flatpak firefox
check "--from=flatpak skips the question" '! grep -q preselected "$d/out" && grep -q "^flatpak install .* org.mozilla.firefox" "$LOG"'

echo "boxes"
reset; run $'n\n' install --from=apt hello
check "answer no: download notice shown, cancelled, nothing created" 'grep -q "30 MB download" "$d/out" && grep -q cancelled "$d/out" && ! grep -q "^distrobox create" "$LOG" && [ "$(cat "$d/rc")" != 0 ]'
reset; run $'y\n' install --from=apt hello
check "yes: notice with size, create puzzleos-apt (Ubuntu 24.04), install, export" 'grep -q "30 MB download" "$d/out" && grep -q "^distrobox create --yes -n puzzleos-apt -i docker.io/library/ubuntu:24.04" "$LOG" && grep -q "apt-get install -y hello" "$LOG" && grep -q "distrobox-export --app hello" "$LOG"'
check "recorded as apt" 'grep -q "^apt	hello" "$d/state/sources.list"'
reset; run $'y\n' install --from=dnf hello
check "dnf box uses the host Fedora version (44)" 'grep -q "^distrobox create --yes -n puzzleos-dnf -i registry.fedoraproject.org/fedora:44" "$LOG" && grep -q "dnf install -y hello" "$LOG"'
printf 'NAME=X\n' > "$d/os-release"; reset; run $'y\n' install --from=dnf hello
check "no VERSION_ID: pinned fallback Fedora 43" 'grep -q "fedora:43" "$LOG"'
printf 'NAME=Fedora\nVERSION_ID=44\n' > "$d/os-release"
reset; run $'y\n' install --from=pacman hello
check "pacman box (Arch)" 'grep -q "create --yes -n puzzleos-pacman -i docker.io/library/archlinux:latest" "$LOG" && grep -q "pacman -Sy --noconfirm hello" "$LOG"'
reset; run '' install --yes --from=apt hello
check "--yes skips the question" 'grep -q "^distrobox create" "$LOG"'

echo "remove uses the recording source"
reset; run $'y\n' install --from=apt hello; run '' install --from=flatpak firefox
: > "$LOG"; run '' remove hello
check "remove hello: apt in its box, no flatpak call" 'grep -q "sudo apt-get remove -y hello" "$LOG" && ! grep -q "^flatpak uninstall" "$LOG"'
check "record of hello is gone" '! grep -q "hello" "$d/state/sources.list"'
: > "$LOG"; run '' remove firefox
check "remove firefox: flatpak uninstall --user" 'grep -q "^flatpak uninstall --user -y --noninteractive org.mozilla.firefox" "$LOG" && ! grep -q "apt-get remove" "$LOG"'
check "and the runtimes only it needed" 'grep -q "^flatpak uninstall --unused -y --noninteractive" "$LOG"'
reset; run '' remove nothing
check "removing something unknown fails" '[ "$(cat "$d/rc")" != 0 ] && grep -q "not installed" "$d/out"'

echo "system-wide Flatpaks"
reset; printf 'org.kde.MissionCenter\t1.0\tsystem\norg.mozilla.firefox\t140\tuser\n' > "$d/fp-installed"
run '' list
check "list shows system and user Flatpaks" 'grep -q "flatpak/org.kde.MissionCenter 1.0 (system)" "$d/out" && grep -q "flatpak/org.mozilla.firefox 140 (user)" "$d/out"'
: > "$LOG"; run '' remove MissionCenter
check "remove of a system Flatpak (not recorded) uses --system" 'grep -q "^flatpak uninstall --system -y --noninteractive org.kde.MissionCenter" "$LOG"'
reset; printf 'org.kde.MissionCenter\t1.0\tsystem\n' > "$d/fp-installed"; run '' upgrade
check "upgrade updates both installations (no --user)" 'grep -qx "flatpak update -y --noninteractive" "$LOG"'
check "upgrade then removes runtimes nobody needs" 'grep -qx "flatpak uninstall --unused -y --noninteractive" "$LOG"'

echo "downloads and idle containers"
for b in apt pacman dnf; do
	reset; run 'y
' install --from=$b --yes hello
	case $b in apt) w="apt-get clean" ;; pacman) w="rm -rf /var/cache/pacman/pkg/" ;; dnf) w="dnf -q clean packages" ;; esac
	check "$b: the downloaded packages go after the install" 'grep -q "enter -n puzzleos-$b -- sudo .*$w" "$LOG"'
done
H='PID PPID COMMAND'
quiet="$H\n1 0 entrypoint\n9 1 sleep"
idle() { reset; rm -f "$d"/run-* "$d"/ps-*; echo "$2" > "$d/run-puzzleos-apt"; printf "$1\n" > "$d/ps-puzzleos-apt"; run '' stop-idle; }
idle "$quiet" running
check "nothing runs in it: stopped, and only this one" '[ "$(grep -c "^podman stop" "$LOG")" = 1 ] && grep -q "^podman stop -t 2 puzzleos-apt$" "$LOG" && [ "$(cat "$d/rc")" = 0 ]'
idle "$quiet\n40 0 gimp" running
check "an app runs in it: left alone" '! grep -q "^podman stop" "$LOG"'
idle "$quiet\n40 0 sleep" running
check "a sleep somebody typed counts as in use" '! grep -q "^podman stop" "$LOG"'
idle "$quiet\n40 1 dbus-daemon" running
check "something left in the background counts as in use" '! grep -q "^podman stop" "$LOG"'
idle "$H" running
check "no process list: left alone" '! grep -q "^podman stop" "$LOG"'
idle "$quiet" exited
check "already stopped: nothing to do" '! grep -qE "^podman (stop|top)" "$LOG" && [ ! -s "$d/out" ]'
reset; rm -f "$d"/run-* "$d"/ps-*; run '' stop-idle
check "no containers: silent, exit 0" '[ ! -s "$d/out" ] && [ "$(cat "$d/rc")" = 0 ]'
check "only ever asks for flpkg's own boxes" '! grep "^podman" "$LOG" | grep -vqE " puzzleos-(apt|pacman|dnf)$"'

echo "list from all sources"
reset; printf ' 1 | puzzleos-apt | now | Up | img\n' > "$d/boxes"; run $'\n' install --from=apt hello; run '' install --from=flatpak firefox; run '' list
check "list has apt and flatpak entries" 'grep -q "^apt/hello" "$d/out" && grep -q "^flatpak/org.mozilla.firefox" "$d/out"'

echo "live session (rd.live.image)"
printf 'BOOT_IMAGE=/images/pxeboot/vmlinuz root=live:CDLABEL=x rd.live.image quiet\n' > "$d/cmdline"
reset; run $'n\n' install firefox
check "live session: warns with free space, 'no' installs nothing" '[ "$(cat "$d/rc")" != 0 ] && grep -q "live session" "$d/out" && grep -q "MB free" "$d/out" && [ ! -s "$LOG" ]'
reset; run '' install firefox
check "live session: Enter = default no" '[ "$(cat "$d/rc")" != 0 ] && [ ! -s "$LOG" ]'
reset; run $'y\n' install firefox
check "live session: 'yes' installs" 'grep -q "^flatpak install --user" "$LOG"'
reset; printf 'org.kde.MissionCenter\t1.0\tsystem\n' > "$d/fp-installed"; run '' upgrade --yes
check "live session: --yes skips the question" 'grep -q "^flatpak update" "$LOG"'
reset; run '' search firefox
check "search still works in the live session" '[ "$(cat "$d/rc")" = 0 ] && grep -q "^flatpak search" "$LOG"'
printf 'BOOT_IMAGE=/vmlinuz root=UUID=x rw\n' > "$d/cmdline"

echo "German"
mkdir -p "$d/l10n/usr/share/puzzleos"
cp -r "$here/system_files/usr/share/puzzleos/po" "$d/l10n/usr/share/puzzleos/"
python3 -B "$here/system_files/usr/lib/puzzle/pzl10n.py" build "$d/l10n" > /dev/null
export PUZZLEOS_LOCALE_DIR=$d/l10n/usr/share/puzzleos/locale
if [ "$(LC_ALL=de_DE.UTF-8 TEXTDOMAINDIR=$PUZZLEOS_LOCALE_DIR gettext -d puzzleos cancelled 2> /dev/null)" = abgebrochen ]; then
	export LC_ALL=de_DE.UTF-8
	reset; run '' help
	check "help in German, command and option names as they are" 'grep -q "ein Befehl" "$d/out" && grep -q "flpkg install \[--from=SOURCE\]" "$d/out"'
	reset; run $'n\n' install --from=dnf htop
	check "German question, n creates nothing" '[ "$(cat "$d/rc")" != 0 ] && grep -q "Container für Fedora" "$d/out" && grep -q "abgebrochen" "$d/out" && ! grep -q "^distrobox create" "$LOG"'
	reset; run $'j\n' install --from=dnf htop
	check "German question, j creates the box" 'grep -q "^distrobox create" "$LOG"'
	reset; run '' install --from=nix x
	check "German error message" 'grep -q "gibt es auf PuzzleOS noch nicht" "$d/out"'
	export LC_ALL=C
else
	echo "  skipped: no gettext with de_DE.UTF-8 here (run it on the host)"
fi
rm -f "$PUZZLEOS_LOCALE_DIR"/de/LC_MESSAGES/puzzleos.mo
LC_ALL=de_DE.UTF-8 bash "$S" help > "$d/out" 2>&1
check "English when the catalog is missing" 'grep -q "one command for all software" "$d/out"'
unset PUZZLEOS_LOCALE_DIR

echo
if [ "$fails" = 0 ]; then echo "flpkg tests: PASS"; else echo "flpkg tests: $fails FAILED"; exit 1; fi
