#!/bin/sh
# Compiles the wallpaper shaders to .qsb (Qt 6 shader packs). Needs `qsb` (qt6-shadertools) or `pyside6-qsb`.
# Usage: tools/compile-shaders.sh [path-to-qsb]. The .qsb files are committed; rerun after editing a .frag.
set -e
QSB="${1:-$(command -v qsb || command -v qsb6 || command -v pyside6-qsb)}"
[ -n "$QSB" ] || { echo "no qsb found (install qt6-shadertools or pip PySide6 in a venv)"; exit 1; }
D="$(cd "$(dirname "$0")/.." && pwd)/system_files/usr/share/plasma/wallpapers/org.puzzleos.facets.animated/contents/ui/shaders"
for f in "$D"/*.frag; do
    "$QSB" --glsl "100 es,120,150" --hlsl 50 --msl 12 -o "$f.qsb" "$f"
    echo "built $f.qsb"
done
