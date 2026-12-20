#!/bin/bash
set -eu
ln -sf /usr/lib/systemd/system/multi-user.target /etc/systemd/system/default.target
test "$(readlink /etc/systemd/system/default.target)" = /usr/lib/systemd/system/multi-user.target
