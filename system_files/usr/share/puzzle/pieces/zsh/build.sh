#!/bin/bash
# New users get zsh. Existing users keep their shell (change it with: chsh -s /usr/bin/zsh).
set -eu
sed -i 's|^SHELL=.*|SHELL=/usr/bin/zsh|' /etc/default/useradd
grep -qx 'SHELL=/usr/bin/zsh' /etc/default/useradd
# zshenv, because zsh starts its first-run wizard before it reads zshrc
echo 'zsh-newuser-install() { :; }' >> /etc/zshenv
cat >> /etc/zshrc <<'END'

# PuzzleOS: a small start for people without their own ~/.zshrc
if [[ ! -e ${ZDOTDIR:-$HOME}/.zshrc ]] || cmp -s ${ZDOTDIR:-$HOME}/.zshrc /etc/skel/.zshrc; then
    HISTFILE=${ZDOTDIR:-$HOME}/.zsh_history HISTSIZE=10000 SAVEHIST=10000
    setopt hist_ignore_dups share_history
    autoload -Uz compinit && compinit
    PROMPT='%n@%m %~ %# '
fi
END
