#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of the code and demand that test-put.py or test-skip.py then FAILS.
# PUT_BTRFS_DIR=DIR (on btrfs) runs test-skip.py for real too, and two mutations that only real btrfs can catch.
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
# put skip and put unskip
K=lib/put/skiplib.py
mutations+=(
"copy not compared|$K|s.replace('        compare(path, other)\n','')"
"contents not compared|$K|s.replace('if f[0] == stat.S_IFREG and not same_content(','if False and same_content(')"
"a change during the copy not noticed|$K|s.replace('if marks(path) != before:','if False:')"
"a write into the old folder during the switch not noticed|$K|s.replace('if marks(other, moved=True) != marks_moved(before):','if False:')"
"old folder removed although a program has it open|$K|s.replace('            check_unused(other, walk(other))\n','            pass\n')"
"open folders not looked for|$K|s.replace('if (st.st_dev, st.st_ino) in inodes:','if False:')"
"no write lease on the files|$K|s.replace('fcntl.fcntl(fd, F_SETLEASE, fcntl.F_WRLCK)','pass')"
"a failure after the switch removes the old folder|$K|s.replace('switched = switched or (made and is_mark(path))','pass').replace('if is_mark(other):   # only ever our copy','if True:   # only ever our copy')"
"any folder in the way counts as our half copy|$K|s.replace(' and not os.path.islink(other) and is_mark(other)):',' and not os.path.islink(other)):')"
"the original keeps an old mark|$K|s.replace('        unmark(path)   # an original never','        pass   # an original never')"
"the half copy stays after a failure|$K|s.replace('                    remove_tree(other)\n                else:','                    pass\n                else:')"
"a link is followed|$K|s.replace('if os.path.islink(given):','if False:')"
"hard link out of the folder allowed|$K|s.replace('if n < total:','if False:')"
"mount points allowed|$K|s.replace('if any(m == path or m.startswith(path + \"/\") for m in mount_points()):','if False:')"
"files of another user allowed|$K|s.replace('if st.st_uid != os.getuid():','if False:')"
"subvolume inside allowed|$K|s.replace('if rel and stat.S_ISDIR(st.st_mode) and (st.st_dev','if False and (st.st_dev')"
"full disk ignored|$K|s.replace('if st.f_bavail * st.f_frsize < need:','if False:')"
"times not kept|$K|s.replace('    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)\n','')"
"no question asked|bin/put|s.replace('    if a.yes:\n        return','    return')"
"left-out folder shown as deleted files|lib/put/putlib.py|s.replace('if not under(os.path.join(rel_folder, k) if rel_folder else k, skipped))','if True)')"
"put back does not say the folder is left out|bin/put|s.replace('if r[\"left_out\"] is not None:','if False:')"
"deleted says nothing about left-out folders|bin/put|s.replace('show(r, a.json, \"\\\\n\".join(lines + left_out_lines(r[\"left_out\"])))\n\n\ndef cmd_snap','show(r, a.json, \"\\\\n\".join(lines))\n\n\ndef cmd_snap')"
)
# only real btrfs has these
[ -n "${PUT_BTRFS_DIR:-}" ] && mutations+=(
"the empty folder in a snapshot not recognised|lib/put/putlib.py|s.replace('return st.st_ino in (256, 2)','return st.st_ino == 256')"
"no-COW flag lost|$K|s.replace('                set_flags(b, get_flags(a))\n','')"
)
suites() { TEST_LIB="$work/usr/lib/put" TEST_LIBEXEC="$work/usr/libexec/put" TEST_BIN="$work/usr/bin/put" python3 -B "$here/test-put.py" && TEST_LIB="$work/usr/lib/put" TEST_LIBEXEC="$work/usr/libexec/put" TEST_BIN="$work/usr/bin/put" python3 -B "$here/test-skip.py"; }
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
  if PUT_STOP=1 suites >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
# the unbroken copy must pass, or the control means nothing
rm -rf "$work/usr"; cp -r "$src" "$work/usr"
if suites >/dev/null 2>&1; then
  echo "unbroken copy: PASS"
else
  echo "unbroken copy: FAIL (control is meaningless)"; bad=1
fi
exit $bad
