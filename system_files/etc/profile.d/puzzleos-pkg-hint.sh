# PuzzleOS: explain the read-only system when someone tries to install packages the classic way.
# dnf/apt/pacman/... install into the system, which on PuzzleOS is a read-only image (updates swap it whole).
# Read-only dnf commands (search, info, list, repoquery, ...) still run normally.
# SPDX-License-Identifier: Apache-2.0
case $- in *i*) ;; *) return 0 2> /dev/null || exit 0 ;; esac

__puzzleos_pkg_hint() { # __puzzleos_pkg_hint TOOL NAME...
	local tool=$1; shift
	local names="$*"; [ -n "$names" ] || names=NAME
	printf '%s\n' \
		"PuzzleOS: '$tool' cannot install here: the system is a read-only image, so updates can" \
		"swap it whole and roll it back. Install software like this instead:" \
		"  flpkg install $names     (searches Flathub, then Ubuntu, Arch and Fedora boxes)" \
		"  flpkg install --from=dnf $names   (Fedora packages, in a box)" \
		"  Discover                  (apps, by clicking)" \
		"More: flpkg help, or the Help Center page \"Installing apps\"." >&2
	return 1
}
__puzzleos_dnf() { # dnf/yum: block only the subcommands that change the system
	local tool=$1; shift
	local a sub=""
	for a in "$@"; do case $a in -*) ;; *) sub=$a; break ;; esac; done
	case $sub in
		install | in | reinstall | remove | rm | erase | upgrade | up | update | downgrade | swap | autoremove | distro-sync | group | groupinstall | localinstall)
			local names=() x
			for x in "$@"; do case $x in -* | "$sub") ;; *) names+=("$x") ;; esac; done
			__puzzleos_pkg_hint "$tool $sub" "${names[@]}" ;;
		*) command "$tool" "$@" ;;
	esac
}
dnf() { __puzzleos_dnf dnf "$@"; }
dnf5() { __puzzleos_dnf dnf5 "$@"; }
yum() { __puzzleos_dnf yum "$@"; }
__puzzleos_other() { # apt/pacman/zypper do not exist here at all
	local tool=$1; shift
	local names=() x
	for x in "$@"; do case $x in -* | install | add) ;; *) names+=("$x") ;; esac; done
	__puzzleos_pkg_hint "$tool" "${names[@]}"
}
apt() { __puzzleos_other apt "$@"; }
apt-get() { __puzzleos_other apt-get "$@"; }
pacman() { __puzzleos_other pacman "$@"; }
zypper() { __puzzleos_other zypper "$@"; }
sudo() { # "sudo dnf install ..." would bypass the functions above
	case ${1-} in
		dnf | dnf5 | yum) local t=$1; shift; __puzzleos_dnf "$t" "$@" ;;
		apt | apt-get | pacman | zypper) local t=$1; shift; __puzzleos_other "$t" "$@" ;;
		*) command sudo "$@" ;;
	esac
}
