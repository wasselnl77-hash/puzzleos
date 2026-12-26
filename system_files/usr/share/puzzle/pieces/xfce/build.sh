#!/bin/bash
set -eu
# themes, Welcome and the Help Center (a PuzzleOS image older than this piece has none of them)
[ ! -f /usr/lib/puzzle/look/setup-piece ] || sh /usr/lib/puzzle/look/setup-piece
