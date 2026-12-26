#!/bin/bash
# Negative control for the manual installation: break ONE rule at a time in a COPY of puzzlelib and demand that
# test_manual.py then FAILS. The real files are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../console_files/usr/lib/puzzle" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
# name | file | python expression on s (the file text) giving the broken text
mutations=(
"any fingerprint accepted|puzzlelib/inst.py|s.replace('typed != fp:','False:')"
"whole hash compared only at the start|puzzlelib/inst.py|s.replace('typed == fingerprint(ktext, True)','typed[:40] == fp')"
"fingerprint is shorter|puzzlelib/inst.py|s.replace('hexdigest()[:40]','hexdigest()[:30]')"
"fingerprint of the wrong data|puzzlelib/inst.py|s.replace('hashlib.sha256(der).hexdigest()','hashlib.sha1(der).hexdigest()')"
"console key not compared|puzzlelib/inst.py|s.replace('if fingerprint(ours) != fp:','if False:')"
"key record not tied to the file|puzzlelib/inst.py|s.replace('or hashlib.sha256(ktext.encode()).hexdigest() != k.get(\"sha256\"):',':')"
"wrong root uuid accepted|puzzlelib/inst.py|s.replace('if r[10:].lower() != (t.uuid or \"\").lower():','if False:')"
"two roots accepted|puzzlelib/inst.py|s.replace('if len(roots) != 1:','if len(roots) < 1:')"
"read-only root accepted|puzzlelib/inst.py|s.replace('if \"rw\" not in tokens:','if False:')"
"subvolume not required|puzzlelib/inst.py|s.replace('if t.subvol not in subs:','if False:')"
"luks device not required|puzzlelib/inst.py|s.replace('if not any(v.lower() in want for v in vals):','if False:')"
"luks required on a plain disk|puzzlelib/inst.py|s.replace('    if t.luks:\\n        vals','    if True:\\n        vals')"
"pzarg writes before it checks|puzzlelib/inst.py|s.replace('    if d:\\n        raise d\\n    text','    text')"
"typed argument does not replace the old one|puzzlelib/inst.py|s.replace('if key_of(x) not in keys or x.startswith(\"ostree=\")','if True')"
"ostree argument can be typed|puzzlelib/inst.py|s.replace('or x.startswith(\"ostree=\") or x.startswith(\"-\")','')"
"entry of another deployment accepted|puzzlelib/inst.py|s.replace('if m and os.path.realpath(path + m.group(1)) == os.path.realpath(dep[\"dir\"]):','if m:')"
"kernel file not checked|puzzlelib/inst.py|s.replace('if not v or not os.path.exists(os.path.join(path, \"boot\") + v[0]):','if False:')"
"firmware entry on any partition|puzzlelib/inst.py|s.replace('if hit and (not partuuid or partuuid in text.lower()):','if hit:')"
"firmware entry file not checked|puzzlelib/inst.py|s.replace('if hit and (not partuuid','if True and (not partuuid')"
"locked password counts|puzzlelib/inst.py|s.replace('return bool(h) and not h.startswith((\"!\", \"*\"))','return bool(h)')"
"wheel without rule counts|puzzlelib/inst.py|s.replace('((u in wheel and wheel_rule) or u in named)','((u in wheel) or u in named)')"
"fstab not checked|puzzlelib/inst.py|s.replace('and not blkid_uuid_exists(env, f[0][5:]):','and False:')"
"put needs no subvolume|puzzlelib/inst.py|s.replace('if re.search(r\"^piece put\$\", recipe or \"\", re.M):','if False:')"
"seal window never ends|puzzlelib/inst.py|s.replace('if age > SEAL_WINDOW:','if False:')"
"seal window is an hour|puzzlelib/inst.py|s.replace('SEAL_WINDOW = 300','SEAL_WINDOW = 3600')"
"seal without a passing check|puzzlelib/inst.py|s.replace('    if not ck:\\n        raise Diag(\"I0491\"','    if False:\\n        raise Diag(\"I0491\"')"
"seal ignores a changed state|puzzlelib/inst.py|s.replace('if state_hash(env, path, dep) != ck[\"hash\"]:','if False:')"
"state hash ignores services|puzzlelib/inst.py|s.replace('for root, dirs, fs in os.walk(os.path.join(dep[\"dir\"], \"etc/systemd/system\")):','for root, dirs, fs in []:')"
"state hash ignores the boot entry|puzzlelib/inst.py|s.replace('h.update((read(e[0]) or \"\").encode() if e else b\"-\")','pass')"
"state hash ignores accounts|puzzlelib/inst.py|s.replace('\"etc/passwd\", \"etc/group\", \"etc/shadow\", ','')"
"disk not released|puzzlelib/inst.py|s.replace('for argv2 in release:','for argv2 in ():')"
"gg printed although release failed|puzzlelib/inst.py|s.replace('    if problems:\\n        raise Diag(\"I0495\"','    if False:\\n        raise Diag(\"I0495\"')"
"gg missing|puzzlelib/inst.py|s.replace('env.say(\"gg. (the AI did it)\" if env.by_ai else \"gg.\")','env.say(\"done\")')"
"luks mapping stays open|puzzlelib/inst.py|s.replace('    if t.luks:\\n        rc, out = env.run([\"cryptsetup\", \"close\"','    if False:\\n        rc, out = env.run([\"cryptsetup\", \"close\"')"
"pzck passes with failures|puzzlelib/inst.py|s.replace('    if diags:\\n        codes','    if False:\\n        codes')"
"failed pzck keeps an old pass|puzzlelib/inst.py|s.replace('            os.unlink(env.p(RUN_DIR + \"/ck.json\"))\\n        except OSError:\\n            pass\\n        return 1','            pass\\n        except OSError:\\n            pass\\n        return 1')"
"target need not be mounted|puzzlelib/inst.py|s.replace('    if not fs:\\n        raise Diag(\"I0111\"','    if False:\\n        raise Diag(\"I0111\"')"
"root need not be btrfs|puzzlelib/inst.py|s.replace('if t.fstype != \"btrfs\":','if False:')"
"boot need not be ext4|puzzlelib/inst.py|s.replace('if not b or b.get(\"fstype\") != \"ext4\":','if False:')"
"esp need not be fat|puzzlelib/inst.py|s.replace('if not e or e.get(\"fstype\") != \"vfat\":','if False:')"
"build in memory allowed|puzzlelib/inst.py|s.replace('if not st or st.get(\"fstype\") not in (\"btrfs\", \"ext4\", \"xfs\"):','if False:')"
"build storage on another disk|puzzlelib/inst.py|s.replace('if s.get(\"uuid\") != t.uuid:','if False:')"
"non-empty target accepted|puzzlelib/inst.py|s.replace('    if extra:\\n        raise Diag(\"I0124\"','    if False:\\n        raise Diag(\"I0124\"')"
"unbuilt image accepted|puzzlelib/inst.py|s.replace('if not built or not state.get(\"checked\") or rc != 0:','if False:')"
"changed recipe accepted|puzzlelib/inst.py|s.replace('if recipe is None or recipe_digest(recipe) != built.get(\"recipe_sha256\"):','if False:')"
"signature not enforced|puzzlelib/inst.py|s.replace('\"--enforce-container-sigpolicy\", ','')"
"updates not from the image|puzzlelib/inst.py|s.replace('\"--target-transport\", \"containers-storage\",','\"--target-transport\", \"registry\",')"
"bootc finalizes|puzzlelib/inst.py|s.replace('\"--skip-finalize\",','')"
"install temporary files in memory|puzzlelib/inst.py|s.replace('rc, out = env.run([\"mount\", \"--bind\", TMP, \"/var/tmp\"])','rc = 0')"
"temporary directory kept after a failure|puzzlelib/inst.py|s.replace('    finally:\\n        env.run([\"umount\", \"/var/tmp\"])','    finally:\\n        pass')"
"labels checked against the running kernel|puzzlelib/inst.py|s.replace('([\"-c\", bins[-1]] if bins else [])','[]')"
"binds made in the shared namespace|puzzlelib/inst.py|s.replace('    if not env.private_namespace():','    if False:')"
"root karg decided by pzdd|puzzlelib/inst.py|s.replace('\"--karg\", \"systemd.gpt_auto=0\", \"/target\"]','\"--karg\", \"systemd.gpt_auto=0\", \"--karg\", \"rootflags=subvol=root\", \"/target\"]')"
"install failure ignored|puzzlelib/inst.py|s.replace('    if rc != 0:\\n        raise Diag(\"I0130\"','    if False:\\n        raise Diag(\"I0130\"')"
"recipe not written to the new system|puzzlelib/inst.py|s.replace('    write_atomic(rec_dst, recipe or \"\")\\n','')"
"state not written|puzzlelib/inst.py|s.replace('\"lib/puzzle/state.json\"), json.dumps(sw','\"lib/puzzle/state2.json\"), json.dumps(sw')"
"fstab line for the build storage missing|puzzlelib/inst.py|s.replace('    write_atomic(fstab, old +','    (lambda *a: None)(fstab, old +')"
"crypttab not written|puzzlelib/inst.py|s.replace('        write_atomic(ct, (read(ct) or \"\")','        (lambda *a: None)(ct, (read(ct) or \"\")')"
"services stay on|puzzlelib/inst.py|s.replace('        env.run([\"systemctl\", root, \"disable\", n])','        pass')"
"no login on the other consoles|puzzlelib/inst.py|s.replace(' \"kmsconvt@\",', '')"
"login services switched off|puzzlelib/inst.py|s.replace('KEEP_PREFIX = (\"systemd-\", \"dbus\", \"getty\", ','KEEP_PREFIX = (\"systemd-\", ')"
"boot services switched off|puzzlelib/inst.py|s.replace('\"ostree-\", ','')"
"boot loader updates switched off|puzzlelib/inst.py|s.replace('\"bootloader-update.\")','\"x-none\")')"
"binds released in the wrong order|puzzlelib/inst.py|s.replace('for where in reversed(done):','for where in done:')"
"binds not released|puzzlelib/inst.py|s.replace('            env.run([\"umount\", \"-R\", where])','            pass')"
"labels not set after pzroot|puzzlelib/inst.py|s.replace('    ok = relabel(env, pol, d, \"etc\") and relabel(env, pol, dep[\"var\"], \"home\", \"/var\")','    ok = False')"
"more than one deployment accepted|puzzlelib/inst.py|s.replace('if len(found) != 1:','if len(found) < 1:')"
"lsdk offers the stick|puzzlelib/disks.py|s.replace('if n.get(\"fstype\") in (\"iso9660\", \"squashfs\") or n.get(\"label\") == ISO_LABEL:','if False:')"
"catalog entry without a page|puzzlelib/icodes.py|s.replace('Code(\"I0495\", \"target could not be released\", \"pzseal\"','Code(\"I0496\", \"target could not be released\", \"pzseal\"')"
"hint in a diagnostic|puzzlelib/icodes.py|s.replace('    for n in d.notes:\\n        out.append(\"   = note: \" + n)','    for n in d.notes:\\n        out.append(\"   = help: \" + n)')"
)
mutations+=(
"pzdd lets bootc remove the Fedora entries|puzzlelib/inst.py|s.replace('\"--bootloader\", \"none\",','')"
"pzdd leaves another Linux swap and home to systemd|puzzlelib/inst.py|s.replace('\"--karg\", \"systemd.gpt_auto=0\", \"/target\"]','\"/target\"]')"
"pzdd installs no boot loader|puzzlelib/inst.py|s.replace('            rc, out = env.run(inside + [\"bootupctl\"','            (lambda *a, **k: None)(inside + [\"bootupctl\"')"
"pzdd overwrites another Fedora's boot files|puzzlelib/inst.py|s.replace('or any(f for _, _, f in os.walk(os.path.join(base, top, x))))',')')"
"pzdd overwrites another system|puzzlelib/inst.py|s.replace('    if foreign:\\n','    if False:\\n')"
"pzdd guesses the partition|puzzlelib/inst.py|s.replace('if not disk or not number.isdigit() or rc != 0 or not partuuid.strip():','if False:')"
"pzdd runs without UEFI|puzzlelib/inst.py|s.replace('if not os.path.isdir(env.p(\"/sys/firmware/efi\")):','if False:')"
"update may take another EFI partition|puzzlelib/inst.py|s.replace('        keep_own_esp(dep[\"dir\"], partuuid)\\n','')"
"update runs with our partition missing|puzzlelib/inst.py|s.replace('ConditionPathIsMountPoint=/boot/efi','')"
"the stick counts as another system|puzzlelib/inst.py|s.replace('if not any(n.get(\"fstype\") in (\"iso9660\", \"squashfs\")','if not any(n.get(\"fstype\") in ()')"
"pzdd adds no start entry|puzzlelib/inst.py|s.replace('rc, out = env.run(add)','rc = 0')"
"refused start entry reported as added|puzzlelib/inst.py|s.replace('    if rc != 0:\\n        env.say(\"pzdd: the firmware','    if False:\\n        env.say(\"pzdd: the firmware')"
)
for m in "${mutations[@]}"; do
  IFS='|' read -r name file code <<<"$m"
  rm -rf "${work:?}/lib"; cp -r "$src" "$work/lib"
  python3 - "$work/lib/$file" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_LIB="$work/lib" PUZZLE_LIB_FOR_DOCS="$work/lib" python3 -B -W ignore "$here/test_manual.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
rm -rf "${work:?}/lib"; cp -r "$src" "$work/lib"
TEST_LIB="$work/lib" PUZZLE_LIB_FOR_DOCS="$work/lib" python3 -B -W ignore "$here/test_manual.py" >/dev/null 2>&1 || { echo "UNMUTATED COPY FAILS"; bad=1; }
[ $bad -eq 0 ] && echo "negative control OK: all ${#mutations[@]} mutations caught" || echo "negative control FAILED"
exit $bad
