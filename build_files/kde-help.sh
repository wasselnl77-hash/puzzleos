#!/bin/bash
# One "Help Center" in the menu, ours. KDE's stays installed and only leaves the menu: F1 and help: links still open it.
# Usage: kde-help.sh [ROOT]
set -eu
F=${1:-}/usr/share/applications/org.kde.khelpcenter.desktop
grep -qx '\[Desktop Entry\]' "$F"
sed -i -e '/^NoDisplay=/d' -e '/^\[Desktop Entry\]$/a NoDisplay=true' "$F"
grep -qx 'NoDisplay=true' "$F"
