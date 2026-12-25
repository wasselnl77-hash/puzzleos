#!/bin/bash
# Negative control for `puzzle install manual`: break ONE rule at a time in a COPY of puzzlelib or of the pz tools and
# demand that test_hell.py then FAILS. The real files are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
lib=$(cd "$here/../../console_files/usr/lib/puzzle" && pwd)
pz=$(cd "$here/../../system_files/usr/lib/puzzle/pz" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
python3 - "$here" "$lib" "$pz" "$work" <<'PY'
import os, shutil, subprocess, sys
here, lib, pz, work = sys.argv[1:]
M, H, I, C = "lib/puzzlelib/mode.py", "lib/puzzlelib/hell.py", "lib/puzzlelib/inst.py", "lib/puzzlelib/cli.py"
P, Q, K = "pz/pzlib/hand.py", "pz/pzlib/cmds.py", "pz/pzlib/cli.py"
MUTATIONS = [
    ("nothing is rejected", M, "write_atomic(env.p(POLICY), REJECT)", "pass"),
    ("the good policy is not kept", M, "write_atomic(env.p(KEPT), good)", "pass"),
    ("kept policy overwritten", M, "if not os.path.exists(env.p(KEPT)):", "if True:"),
    ("entering twice saves the written policy", M, "    if not on(env):\n        if not", "    if True:\n        if not"),
    ("user policy stays on enter", M, "        aside(env, USER_POLICY)\n        write_atomic(env.p(MODE_FILE)", "        write_atomic(env.p(MODE_FILE)"),
    ("user policy stays on leave", M, "    aside(env, USER_POLICY)\n    if was:", "    if was:"),
    ("NetworkManager stays", M, '"mask", "--runtime", "--now"', '"status"'),
    ("supplicant stays", M, '("wpa_supplicant.service", "chronyd.service")', '("chronyd.service",)'),
    ("cable stays up", M, 'env.run(["ip", "link", "set", "dev", dev, "down"])', "pass"),
    ("addresses stay", M, 'env.run(["ip", "addr", "flush", "dev", dev])', "pass"),
    ("mode on an installed system", M, "if not live(env):", "if False:"),
    ("policy not restored", M, "write_atomic(env.p(POLICY), read(env.p(good)))", "pass"),
    ("written policy preferred to pristine", M, "for p in (PRISTINE, KEPT)", "for p in (KEPT,)"),
    ("NetworkManager not brought back", M, 'env.run(["systemctl", "start", "NetworkManager.service"])', "(0, '')"),
    ("hand supplicant keeps running", M, 'for name in ("wpa_supplicant", "dhcpcd"):', "for name in ():"),
    ("base does not restore", C, "    if not dry and mode.live(env):\n", "    if False:\n"),
    ("puzzle install does not restore", C, "                mode.restore(env)\n            print(MANUAL)", "                pass\n            print(MANUAL)"),
    ("writers do not refuse", I, "if name in REFUSED and os.path.exists(env.p(MODE_FILE)):", "if False:"),
    ("pz tools do not refuse", K, "if name in REFUSED and L.is_live(host)", "if False and L.is_live(host)"),
    ("manual checks skipped", I, "    if hell.manual(env, dep):\n        diags +=", "    if False:\n        diags +="),
    ("only the mode makes it manual", H, "return manual_mode(env) or os.path.lexists(", "return manual_mode(env) and os.path.lexists("),
    ("any console rule is fine", H, "        if not signed(r):\n            out.append(Diag(\"I0511\"", "        if False:\n            out.append(Diag(\"I0511\""),
    ("console keys not read", H, "elif bad_keys(env.root, r):", "elif False:"),
    ("pulled images not looked at", H, "set(images) | set(pulled(env))", "set(images)"),
    ("user policy ignored", H, "host_path = user if os.path.exists(user) else", "host_path = user if False else"),
    ("most general rule wins", H, "    for i in range(len(parts), 0, -1):", "    for i in range(1, len(parts) + 1):"),
    ("default may accept", H, 'if default != ["reject"]:', "if False:"),
    ("new system rules not checked", H, "        if not signed(r):\n            out.append(Diag(\"I0512\"", "        if False:\n            out.append(Diag(\"I0512\""),
    ("new system keys not checked", H, "if bad_keys(d, r):", "if False:"),
    ("lookup not checked", H, "if not attachments(d, ref):", "if False:"),
    ("lookup value ignored", H, 'on[key] = v.strip() == "true"', "on[key] = True"),
    ("store may be rejected", H, 'if not isinstance(local, list) or any(', "if False and any("),
    ("no Containerfile is fine", H, 'if not os.path.isfile(f) or os.path.islink(f):\n        return [Diag("I0501"', 'if False:\n        return [Diag("I0501"'),
    ("writable Containerfile is fine", H, "    if bad:\n        out.append(Diag(\"I0502\"", "    if False:\n        out.append(Diag(\"I0502\""),
    ("missing sources are fine", H, "    if gone:\n        out.append(Diag(\"I0503\"", "    if False:\n        out.append(Diag(\"I0503\""),
    ("origin not checked", H, "if not m or m.group(1).strip() != ORIGIN:", "if False:"),
    ("kernel not needed", H, 'if not glob.glob(d + "/usr/lib/modules/*/vmlinuz"):', "if False:"),
    ("pzup not needed", H, 'if not program(d, "pzup"):', "if False:"),
    ("old tools accepted", H, 'if not os.path.isfile(within(d, "/usr/lib/puzzle/pz/pzlib/hand.py")):', "if False:"),
    ("timer not needed", H, 'if not os.path.islink(d + "/etc/systemd/system/timers.target.wants/puzzle-up.timer"):', "if False:"),
    ("unit not needed", H, "if HAND + \"/Containerfile\" not in unit:", "if False:"),
    ("execute bit not needed", H, "if os.path.isfile(p) and os.stat(p).st_mode & 0o111:", "if os.path.isfile(p):"),
    ("login screen not checked", H, "if gone or not conf:", "if False:"),
    ("root is enough", H, "if not 1000 <= v[\"uid\"] <= 59999 or", "if"),
    ("no home needed", H, "elif not os.path.isdir(real):", "elif False:"),
    ("no shell needed", H, 'or not program(dep["dir"], shell):', ":"),
    ("store line not needed", H, "        if not ok:\n            out.append(Diag(\"I0352\"", "        if False:\n            out.append(Diag(\"I0352\""),
    ("subvolume of the store ignored", H, "and (not store[\"subvol\"] or any(", "and (True or any("),
    ("subvolumes not looked up", H, 'and o[7:].strip("/") not in names:', "and False:"),
    ("crypttab not needed", H, "    if not named:\n", "    if False:\n"),
    ("crypttab ghost accepted", H, 'elif src.startswith("UUID=") and not inst.blkid_uuid_exists(env, src[5:]):', "elif False:"),
    ("put needs no subvolume", H, "out.append(Diag(\"I0360\"", "(Diag(\"I0360\""),
    ("labels not checked", H, "return out + check_labels(env, dep)", "return out"),
    ("pzck writes labels", H, 'sf = ["setfiles", "-n", "-v"]', 'sf = ["setfiles", "-v"]'),
    ("seal ignores hand files", I, "        for p in hell.state_files(env, dep):", "        for p in []:"),
    ("unpacking directory stays mounted", I, '([["umount", "/var/tmp"]] if tmp', "([] if tmp"),
    ("comments read as images", P, '        if s.startswith("#"):\n            continue\n', ""),
    ("heredocs read as instructions", P, "        if ends:\n", "        if False:\n"),
    ("stage names pulled", P, "ref.lower() not in stages and ", ""),
    ("anyone may write the file", P, "(not link and st.st_mode & 0o022)", "(False)"),
    ("any owner", P, "st.st_uid != uid or ", ""),
    ("linked Containerfile accepted", P, "(link and (p in (", "(False and (p in ("),
    ("pzup ignores permissions", P, "    if bad:\n        raise PzError", "    if False:\n        raise PzError"),
    ("files not hashed", P, "                    h.update(chunk)\n", "                    pass\n"),
    ("base images not compared", P, 'lock["images"][ref] = d\n', 'lock["images"][ref] = ref\n'),
    ("never anything to do", P, "if same or check_only:", "if True:"),
    ("check builds", P, "if same or check_only:", "if same:"),
    ("failed build goes on", P, "    if r.rc != 0:\n        host.run([C.PODMAN, \"rmi\", \"--ignore\", nxt])", "    if False:\n        host.run([C.PODMAN, \"rmi\", \"--ignore\", nxt])"),
    ("failed checks go on", P, "    if bad:\n        host.run", "    if False:\n        host.run"),
    ("pull failure ignored", P, "        if r.rc != 0:\n            raise PzError(\"could not pull", "        if False:\n            raise PzError(\"could not pull"),
    ("by hand even after pzback", P, "return ref in (None, REF)", "return True"),
    ("pzsw takes over", Q, "if not o.puzzle and H.active(host):", "if False:"),
    ("pzup forgets the Containerfile", Q, "    if H.active(host):\n        rc = H.update", "    if False:\n        rc = H.update"),
    ("pzls says nothing", Q, 'host.say("this system: by hand (%s)\\n" % H.FILE)', "pass"),
    ("menu says nothing", Q, 'else "by hand" if r["by_hand"] else "(no name)"', 'else "(no name)"'),
    ("here-strings read as heredocs", P, "<<-?([\"']?)", "<<-?<?([\"']?)"),
    ("quoted text read as a heredoc", P, "map(RE_HEREDOC.match, RE_WORD.findall(rest))", "map(RE_HEREDOC.search, rest.split())"),
    ("ARG defaults ignored", P, "args[k] = expand(v, args)\n", "pass\n"),
    ("unnamed base passes as built", P, "    if unnamed:\n        raise", "    if False:\n        raise"),
    ("pzck accepts an unnamed base", H, "    if unnamed:\n        out.append", "    if False:\n        out.append"),
    ("two runs at once", Q, "fcntl.LOCK_EX | fcntl.LOCK_NB", "fcntl.LOCK_SH | fcntl.LOCK_NB"),
    ("pzup not locked", Q, "@one_at_a_time\ndef pzup(", "def pzup("),
    ("pzmk not locked", Q, "@one_at_a_time\ndef pzmk(", "def pzmk("),
    ("pzsw not locked", Q, "@one_at_a_time\ndef pzsw(", "def pzsw("),
    ("pzback not locked", Q, "@one_at_a_time\ndef pzback(", "def pzback("),
    ("pzdrop not locked", Q, "@one_at_a_time\ndef pzdrop(", "def pzdrop("),
    ("image checked by its tag", P, "\"--network=none\", iid,", "\"--network=none\", nxt,"),
    ("image named by its tag", P, "[C.PODMAN, \"tag\", iid, cur]", "[C.PODMAN, \"tag\", nxt, cur]"),
    ("pzcat without a base image", Q, 'host.say("base image: " + base)', "pass"),
]
env = dict(os.environ, TEST_LIB=os.path.join(work, "lib"), TEST_PZ=os.path.join(work, "pz"),
           PUZZLE_LIB_FOR_DOCS=os.path.join(work, "lib"))


def fresh():
    for name, src in (("lib", lib), ("pz", pz)):
        shutil.rmtree(os.path.join(work, name), ignore_errors=True)
        shutil.copytree(src, os.path.join(work, name), ignore=shutil.ignore_patterns("__pycache__"))


def tests():
    return subprocess.run([sys.executable, "-B", "-W", "ignore", os.path.join(here, "test_hell.py")], env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300).returncode


bad = 0
for name, f, old, new in MUTATIONS:
    fresh()
    p = os.path.join(work, f)
    s = open(p).read()
    if s.count(old) != 1:
        print("BROKEN MUTATION (%d matches): %s" % (s.count(old), name)); bad = 1; continue
    open(p, "w").write(s.replace(old, new))
    if tests() == 0:
        print("NOT CAUGHT (tests still pass): " + name); bad = 1
    else:
        print("caught: " + name)
fresh()
if tests() != 0:
    print("UNMUTATED COPY FAILS"); bad = 1
print("negative control OK: all %d mutations caught" % len(MUTATIONS) if not bad else "negative control FAILED")
sys.exit(bad)
PY
