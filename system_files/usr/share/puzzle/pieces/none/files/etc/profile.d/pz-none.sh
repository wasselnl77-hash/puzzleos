# PuzzleOS without a desktop: show the system once per login on the text console, and say how to get online.
case $- in *i*) ;; *) return 0 2>/dev/null || exit 0 ;; esac
[ -z "${PZ_SHOWN-}" ] || return 0
export PZ_SHOWN=1
command -v fastfetch >/dev/null && fastfetch
echo "No desktop is installed. 'nmtui' sets up the network, 'pzls' lists the pieces you can add."
