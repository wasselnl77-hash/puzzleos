#!/bin/bash
set -eu
glib-compile-schemas /usr/share/glib-2.0/schemas
test -x /usr/sbin/gdm || test -x /usr/bin/gdm
# themes, Welcome and the Help Center (a PuzzleOS image older than this piece has none of them)
[ ! -f /usr/lib/puzzle/look/setup-piece ] || sh /usr/lib/puzzle/look/setup-piece
