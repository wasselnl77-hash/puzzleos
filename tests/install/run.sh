#!/bin/bash
# Unit tests + negative control + syntax checks of the console installer. Safe: no disk is touched.
set -u
here=$(cd "$(dirname "$0")" && pwd); root=$here/../..
fail=0
python3 -B -W ignore "$here/test_install.py" || fail=1
bash "$here/negative-control.sh" || fail=1
python3 -B -W ignore "$here/test_manual.py" || fail=1
bash "$here/negative-control-manual.sh" || fail=1
python3 -B -W ignore "$here/test_beside.py" || fail=1
bash "$here/negative-control-beside.sh" || fail=1
python3 -B -W ignore "$here/test_hell.py" || fail=1
bash "$here/negative-control-hell.sh" || fail=1
python3 -B -W ignore "$here/test_kernel.py" && bash "$here/negative-control-kernel.sh" || fail=1
python3 -B -W ignore "$here/test_ai.py" && bash "$here/negative-control-ai.sh" || fail=1
python3 "$root/tools/gen-install-docs.py" --check || fail=1
for f in "$root"/console_files/build.sh "$root"/tests/install/*.sh; do bash -n "$f" || fail=1; done
sh -n "$root/console_files/usr/lib/puzzle/post-install.sh" || fail=1
for c in pzdd pzroot pzkey pzarg pzck pzseal lsdk wlctl pzget pzai pzdo; do python3 -m py_compile "$root/console_files/usr/bin/$c" || fail=1; done
python3 -m py_compile "$root/console_files/usr/lib/puzzle/beside" || fail=1
sh -n "$root/console_files/system_files/etc/profile.d/puzzleos-console.sh" || fail=1
for f in browser bin/xdg-open; do sh -n "$root/console_files/usr/lib/puzzle/ai/$f" || fail=1; done
python3 -m py_compile "$root"/console_files/usr/lib/puzzle/puzzlelib/*.py "$root"/console_files/usr/bin/puzzle || fail=1
find "$root/console_files" -name __pycache__ -prune -exec rm -rf {} +
[ $fail -eq 0 ] && echo "ALL OK" || echo "SOMETHING FAILED"
exit $fail
