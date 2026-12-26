#!/bin/bash
# Wine must not add its own file types to every account. Start menu entries of installed programs stay.
set -euo pipefail
inf=${1:-/usr/share/wine/wine.inf}
grep -q '^\[Misc\]' "$inf"
sed -i '/^\[Misc\]/a HKCU,Software\\Wine\\FileOpenAssociations,"Enable",,"N"' "$inf"
grep -qF 'HKCU,Software\Wine\FileOpenAssociations,"Enable",,"N"' "$inf"
