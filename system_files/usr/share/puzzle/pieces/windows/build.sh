#!/bin/bash
# Wine must not add its own file types to every account. Start menu entries of installed programs stay.
set -euo pipefail
inf=${1:-/usr/share/wine/wine.inf}
grep -q '^\[Misc\]' "$inf"
sed -i '/^\[Misc\]/a HKCU,Software\\Wine\\FileOpenAssociations,"Enable",,"N"' "$inf"
grep -qF 'HKCU,Software\Wine\FileOpenAssociations,"Enable",,"N"' "$inf"
# 32-bit Windows programs: on a system from an image SELinux checks this right a second time, for kernel_t instead of
# the user, and refuses. The check of the user itself stays as it is.
mod=$(mktemp -d)
echo '(allow kernel_t lib_t (file (execmod)))' > "$mod/puzzleos-wine.cil"
semodule -n -i "$mod/puzzleos-wine.cil"
rm -rf "${mod:?}"
semodule -l | grep -qx puzzleos-wine
