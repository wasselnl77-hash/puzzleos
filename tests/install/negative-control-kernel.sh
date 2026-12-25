#!/bin/bash
# Negative control for the kernel checks of pzck and pzup: break ONE rule at a time in a COPY of puzzlelib or of the
# pz tools and demand that test_kernel.py then FAILS. The real files are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
lib=$(cd "$here/../../console_files/usr/lib/puzzle" && pwd)
pz=$(cd "$here/../../system_files/usr/lib/puzzle/pz" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
python3 - "$here" "$lib" "$pz" "$work" <<'PY'
import os, shutil, subprocess, sys
here, lib, pz, work = sys.argv[1:]
K, H, P = "pz/pzlib/kernel.py", "lib/puzzlelib/hell.py", "pz/pzlib/hand.py"
A = "lib/puzzlelib/kernelck.py"
MUTATIONS = [
    ("checks not called", H, "    out += kernelck.checks(env, t, dep)\n", ""),
    ("pzup does not judge", P, "    codes = K.judge(host, iid, say)\n", "    codes = []\n"),
    ("pzup goes on anyway", P, "    if codes:\n        bad.append", "    if False:\n        bad.append"),
    ("Fedora's kernel is judged too", K, "        if not foreign(root):\n            return []\n", ""),
    ("an own kernel passes unseen", K, "return len(found) > 1 or any(not FEDORA.search(k) for k in found)", "return len(found) > 1"),
    ("image stays mounted", K, 'host.run([C.PODMAN, "image", "unmount", iid])', "pass"),
    ("unmountable image passes", K, '        return ["not looked at"]\n', "        return []\n"),
    ("findings not reported to pzup", K, "return sorted({code for code, _, _ in findings})", "return []"),
    ("no word about MokNew", K, "    if waiting:\n        say", "    if False:\n        say"),
    ("running disk not asked", K, "return f[0], encrypted, name", 'return f[0], False, "x"'),
    ("encryption not seen", K, 'encrypted = encrypted or (', 'encrypted = False and ('),
    ("two kernels are fine", K, "    if len(found) > 1:\n        out.append", "    if False:\n        out.append"),
    ("only directories with a vmlinuz count", K, "    if len(found) > 1:\n        out.append", "    if len(kernels) > 1:\n        out.append"),
    ("modules not looked at", K, "        if missing:\n", "        if False:\n"),
    ("listed modules may be gone", K, "    if gone:\n", "    if False:\n"),
    ("empty list is always fine", K, 'if conf is None or "m" in conf.values() else None', "if False else None"),
    ("options not checked", K, "            if off:\n", "            if False:\n"),
    ("no config is fine", K, "        if conf is None:\n            out.append", "        if False:\n            out.append"),
    ("module options refused", K, 'not in ("y", "m")]', 'not in ("y",)]'),
    ("no options for encryption", K, "    if encrypted:\n        out +=", "    if False:\n        out +="),
    ("disk driver not asked for", K, "            out.append(symbol)\n", "            pass\n"),
    ("console passes no disk", A, 'bool(t.luks), os.path.basename((t.luks or {}).get("dev") or t.dev or ""))', 'bool(t.luks), "")'),
    ("Fedora's kernel judged as own", K, "own = not FEDORA.search(k)", "own = True"),
    ("Secure Boot never on", K, "d[4] == 1", "False"),
    ("Secure Boot always on", K, "return bool(d) and len(d) >= 5 and d[4] == 1", "return True"),
    ("unsigned kernel is fine", K, "if secure and not sig:", "if False:"),
    ("enrolled keys not compared", K, "not any(c in sig for c in enrolled):", "False:"),
    ("pending enrollment ignored", K, 'WAITING = "MokNew-605dab50-e046-4300-abb6-3dd810dd8b23"', 'WAITING = "MokNew-x"'),
    ("unsigned modules are fine", K, "        if unsigned:\n", "        if False:\n"),
    ("compressed modules not opened", K, "            return lzma.decompress(data)\n", "            return None\n"),
    ("keys beside the Containerfile are fine", K, "        if beside:\n            bad.append", "        if beside and False:\n            bad.append"),
    ("signing key elsewhere is fine", K, "elif modulus and any(modulus in s for s in signatures):", "elif False:"),
    ("every private key is reported", K, "elif modulus and any(modulus in s for s in signatures):", "elif True:"),
    ("a certificate counts as a key", K, "[A-Z ]*PRIVATE KEY-----", "[A-Z ]*"),
    ("only one key form", K, "        if tag == 0x30:", "        if False:"),
    ("other lists read as certificates", K, "        if data[i:i + 16] == X509:\n", "        if True:\n"),
]
env = dict(os.environ, TEST_LIB=os.path.join(work, "lib"), TEST_PZ=os.path.join(work, "pz"),
           PUZZLE_LIB_FOR_DOCS=os.path.join(work, "lib"))


def fresh():
    for name, src in (("lib", lib), ("pz", pz)):
        shutil.rmtree(os.path.join(work, name), ignore_errors=True)
        shutil.copytree(src, os.path.join(work, name), ignore=shutil.ignore_patterns("__pycache__"))


def tests():
    return subprocess.run([sys.executable, "-B", "-W", "ignore", os.path.join(here, "test_kernel.py")], env=env,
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
