#!/bin/bash
set -eu
glib-compile-schemas /usr/share/glib-2.0/schemas
test -x /usr/sbin/gdm || test -x /usr/bin/gdm
