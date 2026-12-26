#!/bin/bash
# Break ONE rule at a time in a COPY and demand that test_winopen.py then FAILS. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../system_files" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
prog=usr/bin/puzzle-winopen
piece=usr/share/puzzle/pieces/windows
# name | file | python expression on s (the file text) giving the broken text | needs (qt, gtk or -)
mutations=(
"an unknown answer runs|$prog|s.replace('answer = \"cancel\"\n    cmd =', 'answer = \"run\"\n    cmd =')|-"
"Run is offered without Wine|$prog|s.replace('    if wine:\n', '    if True:\n')|-"
"quotes are passed on|$prog|s.replace('any(c in \\'\"\`$\\\\\\\\\\' or', 'any(c in \\'\\' or')|-"
"direction characters are shown|$prog|s.replace('return unicodedata.category(ch)[0] == \"C\" or', 'return')|-"
"long names are not cut|$prog|s.replace('if len(s) > limit:', 'if False:')|-"
"the whole address is shown|$prog|s.replace('name = parts.hostname', 'name = url')|-"
"a leading dash is eaten|$prog|s.replace('os.path.join(os.getcwd(), args[0])', 'args[0].lstrip(\"-\")')|-"
"a pipe is opened|$prog|s.replace('if not stat.S_ISREG(st.st_mode):', 'if False:')|-"
"no Bottles check|$prog|s.replace('os.path.isdir(', 'bool(')|-"
"another default handler|etc/xdg/mimeapps.list|s.replace('x-msi=org.puzzleos.winopen', 'x-msi=com.usebottles.bottles')|-"
"the wine meta package|$piece/piece.toml|s.replace('\"wine-core\",', '\"wine-core\", \"wine\",')|-"
"binfmt not masked|etc/binfmt.d/wine.conf|s + ':DOSWin:M::MZ::/usr/bin/wine:\n'|-"
"no rule for 32-bit programs|$piece/build.sh|s.replace('allow kernel_t lib_t', 'allow kernel_t etc_t')|-"
"a missing rule is not noticed|$piece/build.sh|s.replace('grep -qx puzzleos-wine', 'cat')|-"
"build.sh silent on a changed wine.inf|$piece/build.sh|'exit 0\n'|-"
"anything named .exe runs|$prog|s.replace('return head.startswith(', 'return True or head.startswith(')|-"
"installers are not checked|$prog|s.replace('STARTS.get(os.path.splitext(path)[1].lower(), STARTS[None])', 'STARTS.get(os.path.splitext(path)[1].lower(), b\"\")')|-"
"root may run|$prog|s.replace('if os.geteuid() == 0:', 'if False:')|-"
"a failed start is silent|$prog|s.replace('exec \"\$2\"', 'exit 0; : \"\$2\"')|-"
"the path is split by the shell|$prog|s.replace('/unix \"\$5\"', '/unix \$5')|-"
"the first start is not announced|$prog|s.replace('tell(tr(FIRST_TIME))', 'pass')|-"
"a shortcut is not warned about|$prog|s.replace('if kind == \"Windows shortcut\":', 'if False:')|-"
"Qt: the application is dropped on return|$prog|s.replace('APP = app = ', 'app = ')|qt"
"Qt: no focus on Cancel|$prog|s.replace('d.buttons[\"cancel\"].setFocus()', 'pass')|qt"
"Qt: rich text allowed|$prog|s.replace('label.setTextFormat(Qt.TextFormat.PlainText)', 'pass')|qt"
"Qt: closing means run|$prog|s.replace('d.answer = \"cancel\"\n    text', 'd.answer = \"run\"\n    text')|qt"
"Gtk: no default on Cancel|$prog|s.replace('cancel.grab_default()', 'pass')|gtk"
"Gtk: closing means run|$prog|s.replace('lambda *_: done(\"cancel\"))\n        cancel.set_can', 'lambda *_: done(\"run\"))\n        cancel.set_can')|gtk"
)
out=$(python3 "$here/test_winopen.py" 2>&1) || { echo "$out" | grep FAIL; echo "the unbroken code already fails"; exit 1; }
have_qt=1; grep -q 'SKIP: no PyQt6' <<< "$out" && have_qt=
have_gtk=1; grep -q 'SKIP: no Gtk' <<< "$out" && have_gtk=
bad=0 skipped=0
for m in "${mutations[@]}"; do
    IFS='|' read -r -d '' name file expr needs < <(printf '%s' "$m")
    needs=${needs%$'\n'}
    if { [ "$needs" = qt ] && [ -z "$have_qt" ]; } || { [ "$needs" = gtk ] && [ -z "$have_gtk" ]; }; then
        echo "  SKIP  $name"; skipped=$((skipped + 1)); continue
    fi
    rm -rf "${work:?}/root"; mkdir -p "$work/root"
    for p in $prog etc/binfmt.d/wine.conf etc/xdg/mimeapps.list usr/share/applications/org.puzzleos.winopen.desktop $piece; do
        mkdir -p "$work/root/$(dirname $p)"; cp -a "$root/$p" "$work/root/$p"
    done
    python3 -c 'import sys
p, e = sys.argv[1], sys.argv[2]
s = open(p).read(); t = eval(e)
if t == s: sys.exit("mutation changes nothing")
open(p, "w").write(t)' "$work/root/$file" "$expr" || { echo "  BROKEN MUTATION  $name"; bad=$((bad + 1)); continue; }
    if WINDOWS_ROOT=$work/root timeout 120 python3 "$here/test_winopen.py" > /dev/null 2>&1; then
        echo "  NOT CAUGHT  $name"; bad=$((bad + 1))
    else
        echo "  caught  $name"
    fi
done
echo; [ "$bad" = 0 ] && echo "windows negative control: PASS (${#mutations[@]} mutations, $skipped skipped)" || { echo "windows negative control: $bad FAILED"; exit 1; }
