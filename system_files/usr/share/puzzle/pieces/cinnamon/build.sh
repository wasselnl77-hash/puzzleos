#!/bin/bash
set -eu
glib-compile-schemas /usr/share/glib-2.0/schemas
# cinnamon does not start without this one, and the Fedora package does not ask for it
[ -e /usr/lib64/girepository-1.0/Gcr-3.typelib ] || { echo "cinnamon: Gcr-3.typelib is missing (package gcr3)" >&2; exit 1; }
