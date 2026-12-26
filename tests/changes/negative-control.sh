#!/bin/bash
# Negative control: break ONE rule of `puzzle changes` at a time in a COPY of the code and demand that test_changes.py
# then FAILS. The real files under system_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../system_files" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
exec 3<<'MUTATIONS'
epoch ignored	s.replace('return (a[0] > b[0]) - (a[0] < b[0]) or ', 'return ')
tilde not special	s.replace('if "~" in (s, t):', 'if False:')
caret not special	s.replace('if "^" in (s, t):', 'if False:')
numbers compared as text	s.replace('s, t = int(s), int(t)', 'pass')
downgrades not marked	s.replace('"older": evr_cmp(a, b) > 0', '"older": False')
subpackage changes hidden	s.replace('elif any(old.get(n) != new.get(n) for n in members):', 'elif False:')
only one version of a package kept	s.replace('out.setdefault(f[0], set()).add(', 'out.__setitem__(f[0], {0} and set()) or out[f[0]].add(')
an empty list means no change	s.replace('    if not out:\n        raise', '    if False:\n        raise')
a failing rpm ignored	s.replace('return r.out if r.rc == 0 else None', 'return r.out')
bad lines not counted	s.replace('bad += 1', 'pass')
odd characters printed as they are	s.replace('s = "".join(c if c.isprintable() else "?" for c in str(s))', 's = str(s)')
odd names given to rpm	s.replace('and RE_PKG.fullmatch(n)', '')
all notes count as new	s.replace('int(stamp) > built[n] + 86400', 'True')
security claimed for downgrades	s.replace('and evr_cmp(newest(new[n]), newest(old[n])) > 0', '')
next in line instead of the one before	s.replace('    if older:\n', '    if False:\n')
another puzzle counts as before	s.replace('same = [d for d in rest if d["family"] == b["family"]]', 'same = rest')
the tag makes another system	s.replace('return re.sub(r":[A-Za-z0-9_.-]+$", "", ref)', 'return ref')
notice every login	s.replace('if not b or b["checksum"] in told:', 'if not b:')
the switch is ignored	s.replace(' or os.path.exists(host.path(home + OFF))', '')
told although not shown	s.replace('            if r.rc != 0:\n                return 0\n', '')
notice for small updates	s.replace('        if changed:\n', '        changed = changed or ["x"]\n        if changed:\n')
notice after going back	s.replace('and a["arrived"] < b["arrived"] and not any(', 'and not (lambda *x: False)(')
notice for another puzzle	s.replace('updated = a and a["family"] == b["family"] and', 'updated = a and')
notice for downgrades	s.replace('not c.get("older") and ', '')
notice as root	s.replace('host.is_root and not host.rootless or ', '')
our programs not compared	s.replace('        if x != y:\n            out.append', '        if False:\n            out.append')
menu programs not compared	s.replace('"true" not in (entry.get("NoDisplay"), entry.get("Hidden"))', 'False')
a waiting update unsaid with one system	s.replace('return nothing(T["one_system"], waiting(deps, b))', 'return nothing(T["one_system"])')
one version twice called an update	s.replace('or n["checksum"] == b["checksum"]:', ':')
--next compares a version with itself	s.replace('if x["checksum"] == y["checksum"]:\n            return nothing(T["same_next"]', 'if False:\n            return nothing(T["same_next"]')
two numbers of one version compared	s.replace('if x["checksum"] == y["checksum"]:\n            return nothing(T["same_version"]', 'if False:\n            return nothing(T["same_version"]')
going back called an update	s.replace('(d["staged"] or d["arrived"] > b["arrived"])', 'True')
another puzzle called an update	s.replace('return d["family"] == b["family"] and (', 'return (')
two builds of one number unsaid	s.replace('notes.append(T["same_label"])', 'pass')
no browser line	s.replace('("Firefox", ("firefox",)', '("Firefox", ("no-such",)')
Fedora number lost	s.replace('v[2] if rel == re.sub(r"\\.fc[0-9]+", "", other[2]) else rel', 'rel')
architectures not told apart	s.replace('if was == now:', 'if False:')
--all cuts the programs	s.replace('shown = names if everything else names[:4]', 'shown = names[:4]')
a renamed menu file listed	s.replace(' - set(x.values())', '').replace(' - set(y.values())', '')
terminal width ignored	s.replace('return max(24, min(shutil.get_terminal_size().columns, 96))', 'return 96')
pipes wrapped to COLUMNS	s.replace('if host.out.isatty():', 'if True:')
broken pipe not handled	s.replace('os.dup2(null, host.out.fileno())', 'pass')
sudo notice unexplained	s.replace('raise PzError(T["notice_no_root"], 2)', 'pass')
spare payload compared	s.replace('("__pycache__", "payload")', '("__pycache__",)')
spare piece not ours	s.replace('("spare piece", ("lib/flshbos",)),', '')
told before it can be remembered	s.replace('            _write(host, home + STATE, json.dumps({"told": told[-30:]}) + "\\n")    # or it would be told at every login\n', '')
MUTATIONS
if ! nice -n 19 python3 -B "$here/test_changes.py" >/dev/null 2>&1; then echo "the unbroken copy fails: fix that first"; exit 1; fi
n=0
while IFS=$'\t' read -r name code <&3; do
  n=$((n + 1))
  rm -rf "${work:?}/sf"; cp -r "$src" "$work/sf"
  python3 - "$work/sf/usr/lib/puzzle/pz/pzlib/changes.py" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_SF="$work/sf" timeout 120 nice -n 19 python3 -B "$here/test_changes.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
[ $bad -eq 0 ] && echo "ALL $n MUTATIONS CAUGHT" || echo "SOME MUTATIONS WERE NOT CAUGHT"
exit $bad
