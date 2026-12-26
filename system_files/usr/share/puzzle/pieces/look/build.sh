#!/bin/bash
set -eu
[ -f /usr/lib/puzzle/look/setup-piece ] || { echo "look: the PuzzleOS image is too old for this piece" >&2; exit 1; }
sh /usr/lib/puzzle/look/setup-piece
