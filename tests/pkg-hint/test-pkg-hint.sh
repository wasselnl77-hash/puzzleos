#!/bin/bash
# Test for system_files/etc/profile.d/puzzleos-pkg-hint.sh. `command` is replaced by a fake, so no real
# dnf or sudo ever runs. Usage: bash tests/pkg-hint/test-pkg-hint.sh [FILE-UNDER-TEST]
set -u
F=${1:-$(dirname "$0")/../../system_files/etc/profile.d/puzzleos-pkg-hint.sh}
set -o emacs 2> /dev/null; PS1=x  # pretend interactive enough: the file checks $-, so force it
# shellcheck disable=SC1090
. <(sed '/^case \$- in/d' "$F")
command() { echo "REAL $*"; }
fail=0
chk() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }
out=$(sudo dnf install -y htop vim 2>&1); rc=$?
chk "sudo dnf install is blocked" '[ $rc -ne 0 ] && ! echo "$out" | grep -q REAL'
chk "hint names the packages" 'echo "$out" | grep -q "flpkg install htop vim"'
out=$(dnf --refresh install htop 2>&1)
chk "dnf with an option first is blocked" 'echo "$out" | grep -q "flpkg install htop"'
out=$(dnf remove htop 2>&1)
chk "dnf remove is blocked" 'echo "$out" | grep -q "read-only image"'
out=$(apt install neovim 2>&1)
chk "apt is explained" 'echo "$out" | grep -q "flpkg install neovim"'
out=$(sudo pacman -S git 2>&1)
chk "sudo pacman is explained" 'echo "$out" | grep -q "flpkg install git"'
out=$(dnf search htop 2>&1)
chk "dnf search runs the real dnf" '[ "$out" = "REAL dnf search htop" ]'
out=$(dnf info htop 2>&1)
chk "dnf info runs the real dnf" '[ "$out" = "REAL dnf info htop" ]'
out=$(sudo systemctl restart foo 2>&1)
chk "other sudo commands run the real sudo" '[ "$out" = "REAL sudo systemctl restart foo" ]'
m=$(mktemp); echo '61 41 0:45 / /usr rw,relatime shared:1 - overlay overlay rw,lowerdir=usr' > "$m"
# shellcheck disable=SC1090
. <(sed -e '/^case \$- in/d' -e "s#/proc/self/mountinfo#$m#g" "$F")
chk "pried open: dnf install runs the real dnf" '[ "$(dnf install htop 2>&1)" = "REAL dnf install htop" ]'
chk "pried open: also with sudo" '[ "$(sudo dnf install htop 2>&1)" = "REAL sudo dnf install htop" ]'
rm -f "$m"
[ $fail -eq 0 ] && echo "pkg-hint tests: PASS" || echo "pkg-hint tests: FAIL"
exit $fail
