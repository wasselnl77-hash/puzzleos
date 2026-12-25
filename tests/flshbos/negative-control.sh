#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of the spare piece and demand that test_flshbos.py then FAILS.
# The real files are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
# name | file below the repository | python expression on s (the file text) giving the broken text
F=system_files/usr/lib/flshbos
U=system_files/usr/lib/unstick
mutations=(
"any password lets in|$F/auth.py|s.replace('if not got or not hmac.compare_digest(got, stored.encode()):','if not got:')"
"root may log in|$F/auth.py|s.replace('if not 1000 <= uid < 65534 or gid == 0 or','if')"
"a locked account may log in|$F/auth.py|s.replace('or not stored.startswith(\"\$\"):',':').replace('got = crypt(','stored = stored.lstrip(\"!\")\\n    got = crypt(')"
"expired accounts may log in|$F/auth.py|s.replace('expires.isdigit() and','False and')"
"everyone is an administrator|$F/auth.py|s.replace('return True\\n    return False','return True\\n    return True')"
"unlimited password tries|$F/init.py|s.replace('if count() >= TRIES:','if False:')"
"the shell starts without an account|$F/init.py|s.replace('    if who:\\n        for sig','    if True:\\n        for sig')"
"a crash is not caught|$F/init.py|s.replace('        time.sleep(20)\\n        power(\"reboot\")','        raise')"
"boot words can be anything|$F/disk.py|s.replace('flshbos\\\\.(root|boot|rootflags|keymap)=','(?:flshbos\\\\.)?(\\\\w+)=')"
"mounted writable|$F/disk.py|s.replace('base = \",\".join(x for x in (\"ro\", SAFE, extra) if x)','base = \",\".join(x for x in (\"rw\", SAFE, extra) if x)')"
"set-user-ID programs of the disk run|$F/disk.py|s.replace('SAFE = \"nosuid,nodev,noexec\"','SAFE = \"nodev\"')"
"left writable|$F/disk.py|s.replace('\"remount,bind,ro\" if p in lay.bound else \"remount,ro\"','\"remount,bind,rw\" if p in lay.bound else \"remount,rw\"')"
"the journal of a sleeping disk is replayed|$F/disk.py|s.replace('quiet if frozen and quiet else','quiet if False else')"
"a hibernated system is changed|$F/disk.py|s.replace('if lay.frozen:','if False:')"
"a damaged disk is changed|$F/disk.py|s.replace('if lay.damaged:\\n            raise','if False:\\n            raise')"
"a home link may leave the system|$F/disk.py|s.replace('            if t.startswith(\"/\"):\\n                done = []','            if t.startswith(\"/\"):\\n                root, done = \"/\", []')"
"back without an administrator|$F/spare.py|s.replace('if not who.admin:\\n        raise C.Error(\"going back','if False:\\n        raise C.Error(\"going back')"
"root shell without the password|$F/spare.py|s.replace('if not auth.check(','if False and auth.check(')"
"back without asking|$F/spare.py|s.replace('if not ask(\"make the previous','if False and ask(\"make the previous')"
"back goes forward too|$F/spare.py|s.replace('if other[\"time\"] > d[\"time\"]:','if False:')"
"the choice does not count|$F/spare.py|s.replace('return B.rearm(s)','return None')"
"no labels for new files|$F/outside.py|s.replace('todo = [p for p in tree(path) if label(p) is None]','todo = []')"
"commands of the installed system run|$F/outside.py|s.replace('if name not in (\"ostree\", \"grub2-editenv\"):','if False:')"
"space is not checked|$F/sparehost.py|s.replace('if free(top) - need < RESERVE:','if False:')"
"no room for the next update|$F/sparehost.py|s.replace('RESERVE = 300 << 20','RESERVE = 0')"
"the copy is not checked|$F/sparehost.py|s.replace('if not intact(tmp, fresh=True):','if False:')"
"the old copy goes first|$F/sparehost.py|s.replace('        prune(s, {cur})\\n        need','        prune(s, set())\\n        need')"
"written in place|$F/sparehost.py|s.replace('tmp = os.path.join(top, \".new\")','tmp = os.path.join(top, cur or \".new\")')"
"an older spare piece replaces a newer one|$F/sparehost.py|s.replace('have[\"built\"] >= new[\"built\"]','False')"
"a planted home is used|$F/init.py|s.replace('    os.mkdir(path, 0o700)','    os.makedirs(path, exist_ok=True)')"
"the shared folder keeps things over a logout|$F/init.py|s.replace('        clear()\\n        lay = layout()','        lay = layout()')"
"root shell words in the entry|$F/sparehost.py|s.replace('\"loglevel=3\"]','\"loglevel=3\", \"rd.break\"]')"
"the menu entry is broken|$F/sparehost.py|s.replace('\"}\", MARK_B','MARK_B')"
"file names with umlauts unreadable|$F/init.py|s.replace('\"LC_ALL\": \"C.UTF-8\",\n', '')"
"the root shell without UTF-8|$F/spare.py|s.replace('who.home, \"LC_ALL\": \"C.UTF-8\"}', 'who.home}')"
"status needs the boot menu that only root reads|$F/sparehost.py|s.replace('except PermissionError:', 'except KeyError:')"
"no third step|$U/boot.py|s.replace('(\"fell2\", \"spare-try\", [\"  set default=spare-piece\"])','(\"fell2\", \"fell2\", previous)')"
"a spare piece nobody can use holds the computer|$U/boot.py|s.replace('(\"spare-try\", \"1\", [])','(\"spare-try\", \"spare-try\", [\"  set default=spare-piece\"])')"
"a spare piece without a key press is given up|$U/boot.py|s.replace('(\"spare-try\", \"1\", [])','(\"spare-try\", \"dead\", [])')"
"confirmed without a key|$F/init.py|s.replace('        any_key(console)\\n','')"
"a key typed before the message counts|$F/init.py|s.replace('termios.tcsetattr(fd, termios.TCSAFLUSH, raw)','termios.tcsetattr(fd, termios.TCSANOW, raw)')"
"a start picked by hand keeps the spare piece|$U/boot.py|s.replace('if not by_grub or ','if a and a[\"target\"] == b[\"checksum\"] or ')"
"a fall back that failed stops counting|$U/boot.py|s.replace('by_grub = FELL.search','by_grub = None and FELL.search')"
"a stale entry stays after back|$F/outside.py|s.replace('            boot.forget_entries(self)','            pass')"
"a serial console hides the screen|$F/init.py|s.replace('or os.path.exists(screen):',':').replace('or \"tty0\" in names ','')"
"the spare piece after one try of the previous one|$U/boot.py|s.replace('(\"2\", \"fell\", previous)','(\"2\", \"fell2\", previous)')"
"after a choice only one try|$U/boot.py|s.replace('(\"retry\", \"fell\", [])','(\"retry\", \"fell2\", [])')"
"going round: the spare piece is left by itself|$U/boot.py|s.replace('\"  set default=spare-piece\"]\\n    return','\"  set unstick_try=0\", \"  save_env unstick_try\"]\\n    return')"
"the previous one is not counted|$U/boot.py|s.replace('st[\"armed\"][\"stage\"] = 2','st[\"armed\"] = None')"
"turned off early clears the count|$U/boot.py|s.replace('elif a and (auto_off(s) or not in_trial(a, d)):','elif a and (auto_off(s) or d[\"checksum\"] != a[\"target\"]):')"
"copied before the start worked|$U/boot.py|s.replace('    if not worked(s):\\n        return False','    mine = spare()\\n    mine.install(s)\\n    if not worked(s):\\n        return False')"
"two rescue entries|$U/boot.py|s.replace('if screen and not installed else []','if screen else []')"
"the wrapper takes any verb|build_files/flshbos/spare-root.c|s.replace('\"reboot\", \"poweroff\"};','\"reboot\", \"poweroff\", \"sh\"};')"
"more set-user-ID files|build_files/flshbos/mkspare.py|s.replace('mode = 0o100000 | stat.S_IMODE(st.st_mode)','mode = 0o104000 | stat.S_IMODE(st.st_mode)')"
"a shell is packed|build_files/flshbos/mkspare.py|s.replace('less dmesg lsblk','less bash dmesg lsblk')"
"another disk is taken for the named one|$F/disk.py|s.replace('by_uuid(devs, uuid) if uuid else','by_uuid(devs, uuid) +')"
"changes go to an older version|$F/disk.py|s.replace('    lay.deploy = deploys[0]\n','    lay.deploy = deploys[0] if deploys[0] in good else good[0]\n')"
"written beside a /var that did not mount|$F/disk.py|s.replace('lay.damaged = lay.damaged or \"/var could not be mounted\"','pass')"
"an own login forgets the wrong guesses|$F/init.py|s.replace('count(-1)','count(-count())')"
"an account without a shell may log in|$F/auth.py|s.replace('in (\"nologin\", \"false\"):','in ():')"
"a disk error ends the login|$F/init.py|s.replace('except (disk.Error, OSError) as ex:','except disk.Error as ex:')"
"signals cut a change in half|$F/disk.py|s.replace('signal.SIG_BLOCK, HELD)','signal.SIG_BLOCK, [])')"
"left writable without a word|$F/disk.py|s.replace('            if rc != 0:\n                sys.stderr','            if False:\n                sys.stderr')"
"a choice is lost when only /boot can be written|$F/spare.py|s.replace('\"unstick_try=retry\")','\"unstick_try=spare\")')"
"the log picks what root labels|$F/outside.py|s.replace('if rel and beneath(who.home, rel):','if rel:')"
"Ctrl+C lets the home reader run on|$U/core.py|s.replace('except BaseException as ex:','except Exception as ex:')"
"a folder name in the prompt runs|$F/flshrc|s.replace('\${PWD/#\$HOME/\\\\~}','\\\\w')"
"Tab runs a folder name|build_files/flshbos/flsh/complete.c|s.replace(' && !strpbrk(dirpart, \"\$\`\")','')"
"typing runs a folder name|build_files/flshbos/flsh/highlight.c|s.replace(' && !strpbrk(name, \"\$\`\")','')"
)
fresh() { rm -rf "${work:?}/r"; mkdir -p "$work/r"; cp -a "$root/system_files" "$root/build_files" "$work/r/"; }
run() { TEST_SF="$work/r/system_files" TEST_BF="$work/r/build_files" nice -n 19 timeout 300 python3 -B "$here/test_flshbos.py"; }
fresh
if ! run >/dev/null 2>&1; then echo "the unbroken copy fails: fix that first"; exit 1; fi
for m in "${mutations[@]}"; do
    name=${m%%|*}; rest=${m#*|}; file=${rest%%|*}; expr=${rest#*|}
    fresh
    if ! python3 - "$work/r/$file" "$expr" <<'PY'
import sys
p, expr = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(expr)
if new == s:
    sys.exit(1)
open(p, "w").write(new)
PY
    then echo "STALE  $name (the text to break is not there)"; bad=1; continue; fi
    if run >/dev/null 2>&1
    then echo "MISSED $name"; bad=1
    else echo "caught $name"; fi
done
echo "${#mutations[@]} mutations"
exit $bad
