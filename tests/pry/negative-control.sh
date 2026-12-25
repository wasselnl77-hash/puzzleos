#!/bin/bash
# Breaks the program one rule at a time; every mutation must make tests/pry/test-pry.py fail.
# Run: bash tests/pry/negative-control.sh        (exit 0 only if every mutation was caught AND the unbroken copy passes)
here=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$(dirname "$here")")
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
fresh() { rm -rf "$work/r"; mkdir -p "$work/r"; cp -r "$root/system_files" "$work/r/system_files"; cp -r "$root/tools" "$work/r/tools"; find "$work/r" -name __pycache__ -prune -exec rm -rf {} +; }
runtests() {
  TEST_SF="$work/r/system_files" TEST_LIB="$work/r/system_files/usr/lib/pry" TEST_BIN="$work/r/system_files/usr/bin/pry" \
  TEST_GEN="$work/r/tools/gen-pry-docs.py" TEST_SNIPPET="$work/r/system_files/etc/profile.d/puzzleos-pry.sh" python3 -B "$here/test-pry.py" >/dev/null 2>&1
}
bad=0
L=system_files/usr/lib/pry/prylib.py
# name | file | python expression over s (the file text) that must change exactly one thing
mutations=(
"gate order: 3 before 2|$L|s.replace('\"loose\": [1, 2, 3, 4, 5, 6, 7, 8]','\"loose\": [1, 3, 2, 4, 5, 6, 7, 8]')"
"not-evaluated count off by one|$L|s.replace('d.not_evaluated = len(order) - n - 1','d.not_evaluated = len(order) - n')"
"cooldown 60 -> 30 s|$L|s.replace('COOLDOWN_S = 60','COOLDOWN_S = 30')"
"cooldown measured with the wall clock|$L|s.replace('el = ctx.h.boottime() - float(a[\"boottime\"])','el = ctx.h.wall() - float(a[\"boottime\"])')"
"arm not bound to the boot|$L|s.replace('a.get(\"boot_id\") != h.boot_id() or ','')"
"nonce lifetime 600 -> 6000 s|$L|s.replace('NONCE_TTL_S = 600','NONCE_TTL_S = 6000')"
"nonce can be used twice|$L|s.replace('store = [n for n in store if n is not mine[0]]','store = list(store)')"
"nonce not bound to the user|$L|s.replace(' and n.get(\"uid\") == (ctx.ident[1] if ctx.ident else -1)','')"
"nonce stored in clear|$L|s.replace('\"h\": hashlib.sha256(nonce.encode()).hexdigest(), \"uid\"','\"h\": nonce, \"uid\"')"
"test hook honoured for root|$L|s.replace('if d and os.geteuid() != 0:','if d:')"
"environment kept for root|$L|s.replace('os.environ.clear()\n        os.environ.update(keep)','os.environ.update(keep)')"
"SUDO_UID not checked against passwd|$L|s.replace('if pw[0] != int(suid):','if False:')"
"uid 0 accepted as the invoking user|$L|s.replace('    if pw[0] == 0:\n        return None, \"root\"\n','')"
"gate 2 never fails|$L|s.replace('if not d.list[i].get(\"pinned\"):','if False:')"
"Put snapshot window 24 h -> 240 h|$L|s.replace('PUT_MAX_AGE_S = 86400','PUT_MAX_AGE_S = 864000')"
"unpinned snapshot accepted|$L|s.replace('if isinstance(s, dict) and s.get(\"pinned\") is True\n             and isinstance(s.get(\"epoch\"), (int, float)) and 0 <= now','if isinstance(s, dict)\n             and isinstance(s.get(\"epoch\"), (int, float)) and 0 <= now')"
"Put runs as root|$L|s.replace('h.run(STATE_CMD[\"put\"], user=(ident[1], ident[2], ident[3]))','h.run(STATE_CMD[\"put\"])')"
"staged update ignored|$L|s.replace('if x.get(\"staged\"):','if False:')"
"battery limit 30 -> 20|$L|s.replace('MIN_BATTERY = 30','MIN_BATTERY = 20')"
"AC power ignored|$L|s.replace('if ac or not has or cap >= MIN_BATTERY:','if not has or cap >= MIN_BATTERY:')"
"attestation not bound to the boot|$L|s.replace('h.machine_id(), h.today(), attest_text_hash(), h.boot_id(), str(uid)','h.machine_id(), h.today(), attest_text_hash(), str(uid)')"
"attestation not bound to the user|$L|s.replace('attest_text_hash(), h.boot_id(), str(uid)]','attest_text_hash(), h.boot_id()]')"
"attestation not bound to the date|$L|s.replace('h.machine_id(), h.today(), attest','h.machine_id(), attest')"
"sentence without host name|$L|s.replace('return \"I accept that %s may break on %s\" % (h.hostname(), h.today())','return \"I accept that x may break on %s\" % h.today()')"
"loose age gate 10 min -> 1 min|$L|s.replace('LOOSE_AGE_S = 600','LOOSE_AGE_S = 60')"
"joke also after failures of explain|$L|s.replace('closing = cmd == \"reset\" and data.get(\"action\") == \"rollback queued\"','closing = True')"
"HP computers get the usual line|$L|s.replace('(\"hp\", \"hewlett-packard\")','()')"
"every computer gets the HP line|$L|s.replace('hp = cmd','hp = True or cmd')"
"joke removed|$L|s.replace('JOKE = \"return while you can.\"','JOKE = \"\"')"
"token logged in clear|$L|s.replace('out.append(\"--attest=<token>\")','out.append(a)')"
"nonce logged in clear|$L|s.replace('out.append(\"<nonce>\")','out.append(a)')"
"warning after 300 days not 30|$L|s.replace('OPEN_WARN_DAYS = 30','OPEN_WARN_DAYS = 300')"
"symlinked state dir accepted|$L|s.replace('if not stat.S_ISDIR(st.st_mode) or (not h.mock and st.st_uid != 0):','if False:')"
"whiteouts not reported as deleted|$L|s.replace('res.append((\"D\", vpath, \"whiteout\", None))','pass')"
"opaque directories not handled|$L|s.replace('elif opaque:','elif False:')"
"real whiteout test uses the wrong device|$L|s.replace('return stat.S_ISCHR(st.st_mode) and st.st_rdev == 0','return stat.S_ISCHR(st.st_mode) and st.st_rdev == 1')"
"hotfix does not replay the loose changes|$L|s.replace('replay_upper(h, entries, upper, \"/usr\")','pass')"
"hotfix: failed unlock leaves /usr unmounted|$L|s.replace('h.run([MOUNT, \"-t\", \"overlay\", \"overlay\", \"-o\", opts, \"/usr\"])','pass')"
"loose allowed while already open|$L|s.replace('(level == \"loose\" and state) or ','')"
"reset of a hotfix needs no confirmation|$L|s.replace('if h.is_tty():\n        sys.stderr.write(\"pry: this queues','if False:\n        sys.stderr.write(\"pry: this queues')"
"--machine accepted with a terminal|$L|s.replace('if nonce is not None:\n            raise Diag(\"P0001\"','if False:\n            raise Diag(\"P0001\"')"
"caret line drawn differently|$L|s.replace('\"^\" * len(mark)','\"~\" * len(mark)')"
"final line of a gate failure lost|$L|s.replace('error: aborting; %d gate(s) not evaluated (%s is fatal)','error: stopped; %d gate(s) left (%s)')"
"a catalog code without a page|$L|s.replace('    Code(\"P0001\",','    Code(\"P0999\", \"made up\", \"none\", state=\"nothing\"),\n    Code(\"P0001\",')"
"a catalog state command changed (docs drift)|$L|s.replace('state=\"statvfs(2) of /sysroot\"','state=\"statvfs(3) of /\"')"
"profile.d counts bind mounts|system_files/etc/profile.d/puzzleos-pry.sh|s.replace('*\" - overlay \"*','*\" - \"*')"
"profile.d prints in non-interactive shells|system_files/etc/profile.d/puzzleos-pry.sh|s.replace('case \$- in *i*) ;; *) return 0 2> /dev/null || exit 0 ;; esac','')"
"bin: PRY_LIB honoured for root|system_files/usr/bin/pry|s.replace('os.geteuid() != 0 and os.environ.get(\"PRY_LIB\")','os.environ.get(\"PRY_LIB\")')"
"bin: shebang without -I|system_files/usr/bin/pry|s.replace('#!/usr/bin/python3 -I','#!/usr/bin/python3')"
"doc: P0207 resolution wrong|tools/gen-pry-docs.py|s.replace('sudo ostree admin pin 0','sudo ostree admin pin 1')"
)
shellmut=(
"a code page deleted (man)|rm \"\$W/system_files/usr/share/man/man7/pry-P0207.7\""
"a code page deleted (md)|rm \"\$W/system_files/usr/share/doc/pry/pry-P0302.md\""
"a page without a code|cp \"\$W/system_files/usr/share/doc/pry/pry-P0302.md\" \"\$W/system_files/usr/share/doc/pry/pry-P0555.md\""
"a section missing from a page|sed -i '/^## RATIONALE\$/d' \"\$W/system_files/usr/share/doc/pry/pry-P0405.md\""
"man page edited by hand (differs from md)|sed -i 's/60 seconds/61 seconds/' \"\$W/system_files/usr/share/man/man7/pry-P0405.7\""
)
for m in "${mutations[@]}"; do
  IFS='|' read -r name file code <<<"$m"
  fresh
  python3 - "$work/r/$file" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if runtests; then echo "NOT CAUGHT (tests still pass): $name"; bad=1; else echo "caught: $name"; fi
done
for m in "${shellmut[@]}"; do
  IFS='|' read -r name cmd <<<"$m"
  fresh; W="$work/r"; eval "$cmd"
  if runtests; then echo "NOT CAUGHT (tests still pass): $name"; bad=1; else echo "caught: $name"; fi
done
fresh
if runtests; then echo "unbroken copy: PASS"; else echo "unbroken copy: FAIL (control is meaningless)"; bad=1; fi
exit $bad
