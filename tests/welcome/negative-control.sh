#!/bin/bash
# Negative control of test_welcome.py: each mutation breaks one thing in a copy of system_files; the tests must fail.
# Run: tests/welcome/negative-control.sh   SPDX-License-Identifier: Apache-2.0
set -u
here=$(cd "$(dirname "$0")" && pwd)
src=$here/../../system_files
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
L=usr/lib/puzzle/look/look.py
W=usr/share/puzzle-welcome/welcome.py
M=usr/share/puzzle-welcome/missing.py
T=usr/lib/puzzle/look/themes.py
mutations=(
"nothing is written down before the first change|$L|s.replace('    journal.save()\n    with Panel', '    with Panel')"
"applying twice forgets the old value|$L|s.replace('        if not entry:\n            entry =', '        if entry:\n            entry[\"old\"] = current\n        if not entry:\n            entry =')"
"undo overwrites a change made by hand|$L|s.replace('and not force:', 'and False:')"
"undo keeps unset settings as they are|$L|s.replace('backend.reset(entry[\"k\"])', 'pass')"
"a later undo forgets the own value|$L|s.replace('entry.pop(\"kept\", False) and', 'False and')"
"a renamed screen counts as a change by hand|$L|s.replace('return x == y', 'return a == b')"
"pinned programs are replaced|$L|s.replace('if s.default_only and current is not None', 'if False and current is not None')"
"the panel keeps running while its settings change|$L|s.replace('run(\"xfce4-panel\", \"--quit\")[0] == 0', 'False')"
"apply without themes|$L|s.replace('        if not look_possible(desktop):', '        if False:')"
"gtk.css loses the person's lines|$L|s.replace('colours], rest)', 'colours], \"\")')"
"the bar stays at the bottom|$L|s.replace('\":%s\\'\" % bar, current', '\":bottom\\'\", current')"
"opens on the live stick|$W|s.replace('\"rd.live.image\" in', '\"never\" in')"
"opens after an install by hand|$W|s.replace(' or os.path.exists(look.p(\"/etc/puzzle/sealed\"))', '')"
"opens at every login|$W|s.replace('return not os.path.exists(seen_file(desktop))', 'return True')"
"no --puzzle for an own recipe|$M|s.replace('\" --puzzle \" + name if name else \"\"', '\"\"')"
"Bluetooth is never missing|$M|s.replace('\"/usr/libexec/bluetooth/bluetoothd\"', '\"/\"')"
"folders stay blue|$T|s.replace('\"(?i)#3daee9\"', '\"(?i)#000001\"')"
"the Desktop folder stays a little screen|$T|s.replace('if name == \"user-desktop.svg\" else name', 'if False else name')"
"the file manager asks about its hidden menu bar|$L|s.replace('disable-menu-warning\", \"true\"', 'disable-menu-warning\", \"false\"')"
"a text without translation|usr/share/puzzle-welcome/main.qml|s.replace('text: win.tx(\"Your files and apps stay as they are.\")', 'text: \"Your files and apps stay as they are.\"')"
"the Help Center shows Plasma pages everywhere|usr/share/puzzle-help/puzzle-help.py|s.replace('return other', 'pass')"
"Welcome is not copied to other bases|usr/lib/puzzle/pz/pzlib/consts.py|s.replace('\"/usr/share/puzzle-welcome\", ', '')"
)
for m in "${mutations[@]}"; do
  IFS='|' read -r name file code <<<"$m"
  rm -rf "${work:?}/sf"; cp -a "$src" "$work/sf"
  python3 - "$work/sf/$file" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_QUICK=1 TEST_SF="$work/sf" python3 -B "$here/test_welcome.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
[ $bad -eq 0 ] && echo "ALL ${#mutations[@]} MUTATIONS CAUGHT" || echo "SOME MUTATIONS WERE NOT CAUGHT"
exit $bad
