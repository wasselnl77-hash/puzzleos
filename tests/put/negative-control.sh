#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of the code and demand that test-put.py then FAILS.
# The real files under system_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../system_files/usr" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
bad=0
# name | file | python snippet that must change exactly one thing
mutations=(
"hourly quota 24 -> 23|lib/put/putlib.py|s.replace('KEEP_HOURLY, KEEP_DAILY, KEEP_WEEKLY = 24, 7, 4','KEEP_HOURLY, KEEP_DAILY, KEEP_WEEKLY = 23, 7, 4')"
"pinned snapshots can be pruned|lib/put/putlib.py|s.replace('return bool(s[\"pinned\"]) or s[\"number\"] == newest','return s[\"number\"] == newest')"
"the newest snapshot can be pruned|lib/put/putlib.py|s.replace(' or s[\"number\"] == newest or',' or')"
"put back may overwrite|lib/put/putlib.py|s.replace('os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW','os.O_WRONLY | os.O_CREAT | os.O_TRUNC')"
"numbers are reused|lib/put/putlib.py|s.replace('    n = last + 1\n','    n = len(load_snaps()) + 1\n')"
"snapshot numbers not validated|lib/put/putlib.py|s.replace('if not isinstance(s, str) or not re.fullmatch(r\"[0-9]{1,9}\", s):','if not isinstance(s, str):')"
"newlines allowed in text|lib/put/putlib.py|s.replace('    if not s.isprintable():\n        raise PutError(tr(\"%s must be one printable line.\") % what)\n','')"
"update snapshots kept 1 day not 14|lib/put/putlib.py|s.replace('UPDATE_KEEP_DAYS = 14','UPDATE_KEEP_DAYS = 1')"
"low-space rule off|lib/put/putlib.py|s.replace('while free_percent() < LOW_FREE_PERCENT:','while False:')"
"PUT_MOCK honoured under pkexec|lib/put/putlib.py|s.replace(' and \"PKEXEC_UID\" not in os.environ:\n        return d',':\n        return d')"
"undo deletes instead of trashing|lib/put/putlib.py|s.replace('return [\"gio\", \"trash\", \"--\", path]','return [\"rm\", \"-f\", \"--\", path]')"
"'yesterday' means 24h ago|lib/put/putlib.py|s.replace('t = today.timestamp() - 1  # the end of yesterday','t = now_t - 86400')"
)
for m in "${mutations[@]}"; do
  IFS='|' read -r name file code <<<"$m"
  rm -rf "$work/usr"; cp -r "$src" "$work/usr"
  python3 - "$work/usr/$file" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_LIB="$work/usr/lib/put" TEST_LIBEXEC="$work/usr/libexec/put" TEST_BIN="$work/usr/bin/put" python3 -B "$here/test-put.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
# the unbroken copy must pass, or the control means nothing
rm -rf "$work/usr"; cp -r "$src" "$work/usr"
if TEST_LIB="$work/usr/lib/put" TEST_LIBEXEC="$work/usr/libexec/put" TEST_BIN="$work/usr/bin/put" python3 -B "$here/test-put.py" >/dev/null 2>&1; then
  echo "unbroken copy: PASS"
else
  echo "unbroken copy: FAIL (control is meaningless)"; bad=1
fi
exit $bad
