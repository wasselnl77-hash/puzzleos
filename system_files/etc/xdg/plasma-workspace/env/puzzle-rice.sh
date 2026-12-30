# A rice that was only tried goes away at the next login, before the desktop reads its settings. See: puzzle rice
if [ -e "${XDG_STATE_HOME:-$HOME/.local/state}/puzzle-rice/trying" ]; then /usr/bin/puzzle-rice --login > /dev/null 2>&1 || :; fi
