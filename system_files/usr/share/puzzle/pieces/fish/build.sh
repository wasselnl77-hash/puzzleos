#!/bin/bash
# New users get fish. Existing users keep their shell (change it with: chsh -s /usr/bin/fish).
set -eu
sed -i 's|^SHELL=.*|SHELL=/usr/bin/fish|' /etc/default/useradd
grep -qx 'SHELL=/usr/bin/fish' /etc/default/useradd
