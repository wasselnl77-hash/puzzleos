# First screen of the PuzzleOS console image (docs/INSTALL-SPEC.md, "The first screen").
[ -n "${BASH_VERSION:-}" ] || return 0
[ "$(id -u)" = 0 ] || return 0
PS1='root@puzzleos \w # '
case "$(tty 2>/dev/null)" in /dev/tty1|/dev/ttyS0) ;; *) return 0 ;; esac
[ -z "${PUZZLE_SHOWN:-}" ] || return 0
export PUZZLE_SHOWN=1
if [ -e /run/puzzle/mode ]; then
    printf '%s\n' 'puzzle install manual is on. handbook: less /usr/share/doc/puzzle/install-manual.md   leave: puzzle install'
    return 0
fi
LOGO=/usr/share/puzzleos/fastfetch-logo.txt
# left out on a screen with fewer than 40 lines, where it would push the commands away (a serial line says 0)
ROWS=$(stty size 2>/dev/null | cut -d" " -f1)
if [ -r "$LOGO" ] && { [ "${ROWS:-0}" -eq 0 ] || [ "$ROWS" -ge 40 ]; }; then
    # $1 and $2 in the logo file are colour markers (fastfetch): the piece purple, its eye in the terminal's own colour
    printf '\033[95m'
    sed -e "s/\\\$1/$(printf '\033[95m')/g" -e "s/\\\$2/$(printf '\033[39m')/g" "$LOGO"
    printf '\033[0m'
fi
cat <<'TXT'

PuzzleOS

  puzzle install base     the ready-made desktop: a few questions, done in 15 to 40 minutes
  puzzle install          build your own system by hand, piece by piece
  puzzle install manual   the same with nothing done for you
  pzai --help             let an AI program do it (new, tried once)
  puzzle wifi             connect to Wi-Fi (the installer asks too)
  puzzle help             all commands

TXT
