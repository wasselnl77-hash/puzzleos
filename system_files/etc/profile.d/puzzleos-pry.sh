# PuzzleOS: one line in a new interactive terminal while /usr is writable (pry). Silent otherwise.
# The truth is the mount table: an overlay mounted on /usr exists only while the system is pried open
# (bootc usr-overlay / ostree admin unlock). Builtins only, no forks: reads /proc/self/mountinfo once.
# Detail (level, since) comes from /var/lib/pry/tainted when pry wrote it.
# SPDX-License-Identifier: Apache-2.0
case $- in *i*) ;; *) return 0 2> /dev/null || exit 0 ;; esac
[ -n "${PRY_NOTICE_SHOWN-}" ] && return 0 2> /dev/null
__pry_notice() {
	local a b c d mp rest line level=open
	while read -r a b c d mp rest; do
		case $mp in
			/usr) case $rest in *" - overlay "*) level=1; break ;; esac ;;
		esac
	done < /proc/self/mountinfo 2> /dev/null
	[ "$level" = 1 ] || return 0
	level=open
	if [ -r /var/lib/pry/tainted ]; then
		while read -r line; do
			case $line in level=*) level=${line#level=} ;; esac
		done < /var/lib/pry/tainted 2> /dev/null
	fi
	printf 'pry: /usr is writable (%s). This system is not what the image says it is.\n' "$level" >&2
	PRY_NOTICE_SHOWN=1
}
__pry_notice
unset -f __pry_notice
