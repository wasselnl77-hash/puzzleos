#!/bin/bash
# New users get zsh. Existing users keep their shell (change it with: chsh -s /usr/bin/zsh).
set -eu
sed -i 's|^SHELL=.*|SHELL=/usr/bin/zsh|' /etc/default/useradd
grep -qx 'SHELL=/usr/bin/zsh' /etc/default/useradd
echo 'zsh-newuser-install() { :; }' >> /etc/zshrc
