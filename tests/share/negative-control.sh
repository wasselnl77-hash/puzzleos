#!/bin/bash
# Negative control: break ONE rule of `puzzle share`/`get` at a time in a COPY of the code and demand that test_share.py
# then FAILS. The real files under system_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
# as root of a user namespace of its own if that can be had (no real rights): else the "root:" rules cannot be tested
ns="unshare --user --map-root-user --map-auto"
[ "$(id -u)" != 0 ] && $ns true 2>/dev/null && exec $ns bash "$here/negative-control.sh"
src=$(cd "$here/../../system_files/usr/lib/puzzle/pz" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
exec 3<<'MUTATIONS'
format version not checked	s.replace('if not lines or lines[0] != MAGIC:', 'if not lines:')
comments and empty lines allowed	s.replace('if not line or line.startswith("#"):', 'if False:')
unknown fields ignored	s.replace('        if key not in FIELDS:\n', '        if key not in FIELDS:\n            i += 1\n            continue\n')
a field may appear twice	s.replace('if key in head:', 'if False:')
field values not checked	s.replace('if not ok:', 'if False:')
name not required	s.replace('if "name" not in head:', 'if False:')
description may hold anything printable	s.replace('[A-Za-z0-9][A-Za-z0-9 .,!?\'()+-]{0,119}', '[ -~]{1,120}')
description may hold long words and keys	s.replace('    if any(len(w) > 30', '    if False and any(len(w) > 30')
description may hold addresses and ids	s.replace('    return not re.search(r"[0-9]+', '    return True or not re.search(r"[0-9]+')
rpm files accepted as packages	s.replace('if n.lower().endswith(".rpm"):', 'if False:')
repository packages accepted	s.replace('if RE_REPO_PACKAGE.match(n.lower()):', 'if False:')
a repository package by its other name accepted	s.replace('(.*-repositor(y|ies)$)', '(^fedora-workstation-repositories$)')
flatpak files accepted	s.replace('elif n.lower().endswith((', 'elif False and n.lower().endswith((')
get does not apply the name rules	s.replace('            if why:\n                _refuse', '            if False:\n                _refuse')
this computer's own pieces can be pulled in	s.replace('if n and n not in ours and n not in errors:', 'if n and n not in every and n not in errors:').replace('return resolve.resolve(r, ours, errors)', 'return resolve.resolve(r, every, errors)')
other protocols than https	s.replace('if u.scheme != "https":', 'if False:')
user names in links	s.replace('"@" in u.netloc or ', '')
spaces and control characters in links	s.replace('len(url) > 2000 or not re.fullmatch(r"[!-~]+", url)', 'False')
certificate not checked	s.replace('TLS_CONTEXT or ssl.create_default_context()', 'TLS_CONTEXT or ssl._create_unverified_context()')
redirects without end	s.replace('range(C.SHARE_REDIRECTS + 1)', 'range(100000)')
no size limit on the download	s.replace('if got[:1] == b"+" and size > C.MAX_SHARE_BYTES:', 'if False:')
a cut download accepted	s.replace('if len(data) <= C.MAX_SHARE_BYTES and r.length:', 'if False:')
an answer of unknown length accepted	s.replace('if r.length is None and not r.chunked:', 'if False:')
packed answers accepted	s.replace('!= "identity":', '== "never":')
any status accepted	s.replace('if r.status != 200:', 'if False:')
no time limit over the whole download	s.replace('if left <= 0 or not select.select([r], [], [], left)[0]:', 'if not select.select([r], [], [], None)[0]:')
a late child is not killed	s.replace('os.kill(pid, signal.SIGKILL)', 'pass')
the child is not reaped	s.replace('os.waitpid(pid, 0)', 'pass')
the child's error text reaches the terminal as it is	s.replace('" ".join(cmds.printable(got[1:301].decode("utf-8", "replace")).split())[:200]', 'got[1:].decode("utf-8", "replace")')
the child can write to the terminal	s.replace('os.dup2(null, fd)', 'pass')
the child keeps the parent's files	s.replace('os.closerange(pipe + 1, 1 << 20)', 'pass')
no no_new_privs	s.replace('ctypes.CDLL(None).prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0', 'False')
no limits set	s.replace('resource.setrlimit(what, (n, n))', 'pass')
no CPU limit	s.replace('(resource.RLIMIT_CPU, 10), ', '')
no memory limit	s.replace('(resource.RLIMIT_AS, 1 << 30), ', '')
no file size limit	s.replace('(resource.RLIMIT_FSIZE, 0), ', '')
no core limit	s.replace('(resource.RLIMIT_CORE, 0),', '')
no file descriptor limit	s.replace('(resource.RLIMIT_NOFILE, 64), ', '')
no process limit	s.replace(', (resource.RLIMIT_NPROC, 0))', ')')
root: the child stays root	s.replace('os.setresuid(uid, uid, uid)', 'pass').replace('if 0 in os.getresuid() or ', 'if ')
root: the child stays in group 0	s.replace('os.setresgid(gid, gid, gid)', 'pass')
root: the child keeps the extra groups	s.replace('os.setgroups([])', 'pass').replace('if os.getgroups():', 'if False:')
Windows line ends refused	s.replace('data = data.replace(b"\\r\\n", b"\\n")', 'data = data')
a lone carriage return accepted	s.replace('data = data.replace(b"\\r\\n", b"\\n")', 'data = data.replace(b"\\r", b"")')
a missing final newline refused	s.replace('data += b"\\n"', 'pass')
local links followed	s.replace(' | os.O_NOFOLLOW | os.O_NONBLOCK', ' | os.O_NONBLOCK')
devices and directories read	s.replace('if not stat.S_ISREG(os.fstat(fd).st_mode):', 'if False:')
get saves without asking	s.replace('if not _yes(host, "\\nSave it', 'if False and _yes(host, "\\nSave it')
anything is a yes	s.replace('.lower() in ("y", "yes")', '.lower() not in ("n",)')
get saves without a terminal	s.replace('        if not host.interactive():\n            raise PzError("puzzle get asks', '        if False:\n            raise PzError("puzzle get asks')
get saves without root	s.replace('        host.need_root("puzzle get")\n', '')
dry run saves	s.replace('    if o.dry_run:\n        host.say', '    if False:\n        host.say')
an existing puzzle is written over	s.replace('if n not in taken and not os.path.lexists(host.path(Z.pdir(n))):', 'if True:')
the file is not shown behind a bar	s.replace('return ["  | " + line[i:i + 64]', 'return [line[i:i + 64]')
no warning for risky names	s.replace('if x in shared.recipe.packages and', 'if False and')
no honest sentence	s.replace('return L + [""] + _wrap(TRUST, "")', 'return L')
user name may be in the name	s.replace('    no_private(host, "name", name)\n', '')
user name may be in the description	s.replace('        no_private(host, "description", description)\n', '')
computer name not looked at	s.replace('words.add(f.read(256).strip())', 'pass')
user accounts not looked at	s.replace('words.add(p[0])', 'pass')
real name not looked at	s.replace('words.update(p[4].split(",")[0].split())', 'pass')
own piece names carried without asking	s.replace('            if ask([', '            if True or ask([')
own piece names travel	s.replace('extras = {n for n in rec.pieces if n in ours}', 'extras = set(rec.pieces)')
own desktop not explained	s.replace('if p.kind != "extra":\n            raise', 'if False:\n            raise')
comments travel with the file	s.replace('extras, options, (), packages', 'extras, options, rec.header, packages')
share keeps repository packages	s.replace('                names.discard(x)\n', '')
share writes over a file	s.replace('os.O_CREAT | os.O_EXCL |', 'os.O_CREAT |')
share writes without asking	s.replace('if not _yes(host, "\\nWrite', 'if False and _yes(host, "\\nWrite')
share writes without a terminal	s.replace('    if not host.interactive():\n        raise PzError("puzzle share', '    if False:\n        raise PzError("puzzle share')
MUTATIONS
n=0
while IFS=$'\t' read -r name code <&3; do
  if [[ $name == root:* && $(id -u) != 0 ]]; then echo "NOT RUN (needs root or a user namespace): $name"; continue; fi
  n=$((n + 1))
  rm -rf "${work:?}/lib"; cp -r "$src" "$work/lib"
  python3 - "$work/lib/pzlib/share.py" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_LIB="$work/lib" timeout 300 python3 -B -W ignore "$here/test_share.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
[ $bad -eq 0 ] && echo "ALL $n MUTATIONS CAUGHT" || echo "SOME MUTATIONS WERE NOT CAUGHT"
exit $bad
