#!/bin/sh
# pry mock tests (no root, no ostree). Exit status 0 only if every check passes.
exec python3 -B "$(dirname "$0")/test-pry.py" "$@"
