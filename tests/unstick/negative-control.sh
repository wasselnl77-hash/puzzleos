#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of unstick and demand that test_unstick.py then FAILS.
# The real files under system_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../system_files" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
# name | file below usr/ | python expression on s (the file text) giving the broken text
mutations=(
"paths with .. accepted|lib/unstick/fsafe.py|s.replace('any(x in (\"\", \".\", \"..\") for x in p)','False')"
"linked folders followed|lib/unstick/fsafe.py|s.replace('_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |','_DIR = os.O_RDONLY | os.O_DIRECTORY |')"
"links read as their target|lib/unstick/fsafe.py|s.replace('st = os.stat(name, dir_fd=d, follow_symlinks=False)','st = os.stat(name, dir_fd=d)')"
"writing goes through a link|lib/unstick/fsafe.py|s.replace('os.rename(tmp, name, src_dir_fd=d, dst_dir_fd=d)','os.rename(tmp, os.path.realpath(\"/proc/self/fd/%d/%s\" % (d, name)), src_dir_fd=d)')"
"mode not restored|lib/unstick/fsafe.py|s.replace('os.fchmod(fd, s[\"mode\"])','pass')"
"group not restored|lib/unstick/fsafe.py|s.replace('os.fchown(fd, s[\"uid\"], s[\"gid\"])','pass')"
"folders others can write are trusted|lib/unstick/fsafe.py|s.replace('if st.st_uid != trusted or st.st_mode & 0o022:','if False:')"
"secret names listed|lib/unstick/kinds.py|s.replace('return any(SECRET.search(p) for p in rel.split(\"/\"))','return False').replace('not (SECRET.search(name) or JUNK.search(name))','not JUNK.search(name)')"
"odd names printed raw|lib/unstick/kinds.py|s.replace('s = \"\".join(c if c.isprintable() else \"?\" for c in str(s))','s = str(s)')"
"window sizes count as changes|lib/unstick/kinds.py|s.replace('    if NOISE_GROUP.search(group) or NOISE_KEY.search(key):\\n        return None\\n    if base == \"default-nodes\":','    if base == \"default-nodes\":')"
"put back takes the whole file back|lib/unstick/core.py|s.replace('elif it.get(\"ini\") and not it[\"whole\"]:','elif False:')"
"undo writes the old bytes over later changes|lib/unstick/core.py|s.replace('if F.digest(cur) == e.get(\"after\"):','if True:')"
"the undo record is printed as it is|lib/unstick/core.py|s.replace('(K.clean(e[\"name\"]), K.clean(e[\"what\"], 80), extra)', '(e[\"name\"], e[\"what\"], extra)')"
"nothing logged before writing|lib/unstick/core.py|s.replace('_log_home(who, entry)  # written first','pass  #')"
"short sessions count|lib/unstick/core.py|s.replace('>= WORKED_SECONDS','>= 0')"
"a cut-off session counts|lib/unstick/core.py|s.replace('if cur.get(\"boot\") == s.boot_id() and','if')"
"account files changed|lib/unstick/core.py|s.replace('return not K.ETC_NEVER.match(rel)','return True')"
"shipped copy wins over an equal previous one|lib/unstick/core.py|s.replace('if had or rel in','if rel in')"
"no administrator needed|lib/unstick/cli.py|s.replace('if not who.admin:','if False:')"
"asks nothing|lib/unstick/cli.py|s.replace('if not a.isdigit() or','if False and').replace('elif not a.isdigit() or not 1 <= int(a) <= len(shown):','elif False:').replace('        if not a:\\n            if not screen:','        a = a or \"1\"\\n        if not a:\\n            if not screen:')"
"a notice counts as told although it was not shown|lib/unstick/cli.py|s.replace('notice(s, who, mark=False)','notice(s, who)')"
"an empty list from outside claims changes|lib/unstick/cli.py|s.replace('replace(\"changed \", \"nothing changed \", 1)', 'replace(\"changed since\", \"nothing changed since\")')"
"falls back after one start|lib/unstick/boot.py|s.replace('(\"0\", \"1\", [])','(\"0\", \"2\", [])')"
"older versions counted too|lib/unstick/boot.py|s.replace('and d[\"time\"] > b[\"time\"]','')"
"versions that started once counted|lib/unstick/boot.py|s.replace('and d[\"checksum\"] not in st[\"ok\"]','')"
"counter reset at every shutdown|lib/unstick/boot.py|s.replace('if not a or a[\"target\"] != d[\"checksum\"]:','if True:')"
"a hand-picked entry acts|lib/unstick/boot.py|s.replace('and counter(s) in (\"fell\", \"fell2\") ','')"
"the failed version is not held|lib/unstick/boot.py|s.replace('        C.hold(s, a[\"digest\"], True)\\n','')"
"pinned staged version removed|lib/unstick/boot.py|s.replace(' or staged[\"pinned\"]','')"
"auto off ignored|lib/unstick/boot.py|s.replace('return os.path.exists(s.p(C.STATE + \"/auto-off\"))','return False')"
"ten minutes is enough with a dead login screen|lib/unstick/boot.py|s.replace('return s.run([C.SYSTEMCTL, \"is-active\", \"--quiet\", \"display-manager.service\"])[0] == 0','return True')"
"any session is enough|lib/unstick/boot.py|s.replace('>= SESSION_ENOUGH:','>= 0:')"
"boot screen lets system accounts in|lib/puzzle/menu-login|s.replace('pw_uid >= 1000','pw_uid >= 0')"
"files an update brought are listed|lib/unstick/core.py|s.replace('if shipped is None or shipped[\"t\"] != \"none\" and F.same(shipped, cur):','if shipped is None:')"
"unreadable files called changed|lib/unstick/kinds.py|s.replace('cups/(printers|classes|subscriptions)','cups/(nothing)')"
"a version without unstick is counted|lib/unstick/boot.py|s.replace('trial = not auto_off(s) and has_unstick(s, d)','trial = not auto_off(s)')"
"test folder honoured under pkexec|lib/unstick/core.py|s.replace(' and \"PKEXEC_UID\" not in os.environ','')"
"desktop-made GTK files listed|lib/unstick/kinds.py|s.replace('if made and rel != \".gtkrc-2.0\":','if False:')"
"the first panel a desktop makes is a change|lib/unstick/kinds.py|s.replace('(made or rel == APPLETS)','made')"
"tiling layouts count|lib/unstick/kinds.py|s.replace('if base == \"kwinrc\" and first == \"Tiling\":','if False:')"
"shortcut bookkeeping counts|lib/unstick/kinds.py|s.replace('NOISE_GROUP = re.compile(r\"\\\\[\\\\$|','NOISE_GROUP = re.compile(r\"')"
"program notes above settings|lib/unstick/core.py|s.replace('(K.rank(i), -i[\"time\"])','-i[\"time\"]')"
"printer hashes listed|lib/unstick/kinds.py|s.replace('foomatic/hashes','foomatic/nothing')"
"two notices in one second are one|lib/unstick/boot.py|s.replace('\"id\": time.time_ns()','\"id\": int(time.time())')"
"registered shortcuts count as changes|lib/unstick/kinds.py|s.replace('if not _same_shortcut(a.get(k), b.get(k))]',']')"
"a renumbered single screen counts|lib/unstick/kinds.py|s.replace('fields = ARRANGE if len(rows) > 1 else (\"enabled\",)','fields = ARRANGE')"
"changes from before the good session listed|lib/unstick/core.py|s.replace('if t <= cut:','if False:')"
"an undone /etc file keeps its old time|lib/unstick/core.py|s.replace('old[\"mtime\"] = time.time_ns()','pass')"
"a quoted version name shown as a date|lib/unstick/core.py|s.replace('conf.replace(','(lambda *a: conf)(')"
"files of the old image listed as removed|lib/unstick/core.py|s.replace('if not went_with_the_image(s, sources, pre + n):','if True:')"
"a changed file that is gone kept quiet|lib/unstick/core.py|s.replace('return a is None or b is None or F.same(a, b)','return True')"
)
if ! TEST_SF="$src" nice -n 19 python3 -B "$here/test_unstick.py" >/dev/null 2>&1; then echo "the unbroken copy fails: fix that first"; exit 1; fi
for m in "${mutations[@]}"; do
    name=${m%%|*}; rest=${m#*|}; file=${rest%%|*}; expr=${rest#*|}
    rm -rf "${work:?}/sf"; cp -a "$src" "$work/sf"
    if ! python3 - "$work/sf/usr/$file" "$expr" <<'PY'
import sys
p, expr = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(expr)
if new == s:
    sys.exit(1)
open(p, "w").write(new)
PY
    then echo "STALE  $name (the text to break is not there)"; bad=1; continue; fi
    if TEST_SF="$work/sf" nice -n 19 timeout 300 python3 -B "$here/test_unstick.py" >/dev/null 2>&1
    then echo "MISSED $name"; bad=1
    else echo "caught $name"; fi
done
echo "${#mutations[@]} mutations"
exit $bad
