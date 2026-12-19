#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of the pieces code and demand that test_pieces.py then FAILS.
# The real files under system_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../system_files/usr/lib/puzzle/pz" && pwd)
work=$(mktemp -d); trap 'rm -rf "${work:?}"' EXIT
bad=0
# name | file | python expression on s (the file text) giving the broken text
mutations=(
"recipe accepts tabs|pzlib/recipe.py|s.replace('if ch == \"\\\\t\":','if False:')"
"recipe accepts non-ASCII|pzlib/recipe.py|s.replace('if o > 0x7E:','if False:')"
"recipe accepts carriage returns|pzlib/recipe.py|s.replace('if ch == \"\\\\r\":','if False:')"
"recipe size limit gone|pzlib/recipe.py|s.replace('> C.MAX_RECIPE_BYTES:','> 10**12:',1)"
"recipe line limit gone|pzlib/recipe.py|s.replace('if len(lines) > C.MAX_RECIPE_LINES:','if False:')"
"recipe accepts unknown keys|pzlib/recipe.py|s.replace('if key not in KEYS:','if False:')"
"recipe names not matched|pzlib/recipe.py|s.replace('if not C.RE_NAME.fullmatch(name):','if False:')"
"recipe accepts duplicate pieces|pzlib/recipe.py|s.replace('if name in pieces:','if False:')"
"recipe accepts two desktops|pzlib/recipe.py|s.replace('if getattr(r, key) is not None:','if False:')"
"recipe accepts extra spaces|pzlib/recipe.py|s.replace('if line != line.strip() or \"  \" in line:','if False:')"
"recipe option values not matched|pzlib/recipe.py|s.replace('C.RE_OPT_VALUE.fullmatch(v)','True')"
"package pattern too loose|pzlib/consts.py|s.replace('[A-Za-z0-9][A-Za-z0-9._+-]{0,99}','[ -~]{1,99}')"
"service pattern too loose|pzlib/consts.py|s.replace('RE_SERVICE = re.compile(r\"[A-Za-z0-9][A-Za-z0-9:_.@-]{0,80}','RE_SERVICE = re.compile(r\"[ -~]{0,80}')"
"summary may hold unicode|pzlib/consts.py|s.replace('[ -~]{1,120}','.{1,120}')"
"file names not checked|pzlib/pieces.py|s.replace('if not C.RE_FILENAME.fullmatch(name) or name in (\".\", \"..\") or name.startswith(\"-\"):','if False:')"
"symbolic links followed|pzlib/pieces.py|s.replace('            st = os.lstat(p)\\n            check_owner','            st = os.stat(p)\\n            check_owner')"
"setuid files allowed|pzlib/pieces.py|s.replace('if st.st_mode & 0o6000:','if False:')"
"special files allowed|pzlib/pieces.py|s.replace('            else:\\n                raise PzError(\"%s: not a plain file or directory','            elif False:\\n                raise PzError(\"%s: not a plain file or directory')"
"depth limit gone|pzlib/pieces.py|s.replace('if depth > C.MAX_PATH_DEPTH:','if False:')"
"file count limit gone|pzlib/pieces.py|s.replace('if len(out) > C.MAX_FILES or total > C.MAX_FILE_TREE_BYTES:','if False:')"
"unknown piece fields allowed|pzlib/pieces.py|s.replace('        if k not in FIELDS:','        if False:')"
"name may differ from directory|pzlib/pieces.py|s.replace('if d[\"name\"] != dirname:','if False:')"
"stray files in a piece allowed|pzlib/pieces.py|s.replace('if extra not in (\"piece.toml\", \"files\", \"build.sh\"):','if False:')"
"file ownership not checked|pzlib/pieces.py|s.replace('if trusted_uid is not None and (st.st_uid != trusted_uid or st.st_mode & 0o022):','if False:')"
"your piece may replace one from the image|pzlib/pieces.py|s.replace('            if name in found:','            if False:')"
"install and remove at once allowed|pzlib/pieces.py|s.replace('if set(d.get(\"packages\", [])) & set(d.get(\"remove\", [])):','if False:')"
"conflicts ignored|pzlib/resolve.py|s.replace('            if c in sel:','            if False:')"
"needs not followed|pzlib/resolve.py|s.replace('        for n in p.needs:\\n            add(','        for n in []:\\n            add(')"
"desktop count not checked|pzlib/resolve.py|s.replace('if len(have) != 1:','if False:')"
"desktop named as a piece|pzlib/resolve.py|s.replace('if p.kind != \"extra\":','if False:')"
"plasma does not use the PuzzleOS base|pzlib/resolve.py|s.replace('C.BASE_PUZZLEOS if recipe.desktop == \"plasma\" else C.BASE_UBLUE','C.BASE_UBLUE')"
"option values not checked|pzlib/resolve.py|s.replace('if val not in o[\"packages\"]:','if False:')"
"option defaults not applied|pzlib/resolve.py|s.replace('opts.setdefault((p.name, key), o[\"default\"])','pass')"
"Containerfile in shell form|pzlib/gen.py|s.replace('def j(*args):\\n    return json.dumps(list(args))','def j(*args):\\n    return \" \".join(args)')"
"base not pinned by digest|pzlib/gen.py|s.replace('FROM %s@%s\" % (repo_of(base[\"ref\"]), base[\"digest\"])','FROM %s\" % base[\"ref\"]')"
"digest not validated|pzlib/gen.py|s.replace('    if not C.RE_DIGEST.fullmatch(d or \"\"):','    if False:')"
"tools not copied|pzlib/gen.py|s.replace('            L.append(\"COPY --from=puzzleos-tools %s\" % j(p, p))','            pass')"
"build.sh never runs|pzlib/gen.py|s.replace('        if p.has_build:\\n            L.append(\"RUN --mount','        if False:\\n            L.append(\"RUN --mount')"
"bootc lint dropped|pzlib/gen.py|s.replace('\"RUN %s\" % j(\"/usr/bin/bootc\", \"container\", \"lint\")','\"# no lint\"')"
"build pulls by itself|pzlib/build.py|s.replace('\"--pull=never\", ','')"
"space is not checked|pzlib/build.py|s.replace('    if free < need:','    if False:')"
"space is checked after the pull|pzlib/cmds.py|s.replace('    B.check_space(host, plan, refs)\\n    if not o.yes:','    if not o.yes:')"
"pulled images counted again|pzlib/build.py|s.replace('        if not image_exists(host, ref):\\n            need','        if True:\\n            need')"
"failed build still replaces the image|pzlib/build.py|s.replace('            host.run([C.PODMAN, \"rmi\", \"--ignore\", tag(C.TAG_NEXT)])\\n            raise PzError(\"the build failed','            host.run([C.PODMAN, \"tag\", tag(C.TAG_NEXT), tag(C.TAG_CURRENT)])\\n            raise PzError(\"the build failed')"
"failed checks are ignored|pzlib/build.py|s.replace('    if bad:\\n','    if False:\\n')"
"checks skipped|pzlib/build.py|s.replace('    for name, script in checks:','    for name, script in []:')"
"lock without digests|pzlib/build.py|s.replace('\"base\": lock[\"base\"], \"tools\": lock[\"tools\"],','\"base\": {}, \"tools\": None,')"
"image digest not read|pzlib/build.py|s.replace('lock[what] = {\"ref\": ref, \"digest\": digest}','lock[what] = {\"ref\": ref, \"digest\": \"sha256:\" + \"0\" * 64}')"
"checks run with network|pzlib/build.py|s.replace('\"--network=none\", ','')"
"pzmk builds without asking|pzlib/cmds.py|s.replace('    if not o.yes:\\n        if not host.interactive():','    if False:\\n        if not host.interactive():')"
"pzmk accepts anything as yes|pzlib/cmds.py|s.replace('not in (\"y\", \"yes\")','not in (\"y\", \"yes\", \"\", \"n\", \"no\")')"
"pzmk --json asks|pzlib/cmds.py|s.replace('        if not o.yes and not o.plan:\\n            raise PzError(\"pzmk --json cannot ask','        if False:\\n            raise PzError(\"pzmk --json cannot ask')"
"pzmk shows no changes|pzlib/cmds.py|s.replace('        for c in changes:\\n            host.say(\"  - \" + c)','        pass')"
"pzmk does not name your own pieces|pzlib/cmds.py|s.replace('        if plan.yours:','        if False:')"
"pzmk does not name build.sh pieces|pzlib/cmds.py|s.replace('        if plan.build_scripts:\\n            host.say(\"  build.sh','        if False:\\n            host.say(\"  build.sh')"
"pzsw switch without the signature policy|pzlib/cmds.py|s.replace('\"switch\", \"--enforce-container-sigpolicy\", \"--transport\"','\"switch\", \"--transport\"')"
"pzsw switch with the wrong transport|pzlib/cmds.py|s.replace('\"--transport\", \"containers-storage\"','\"--transport\", \"registry\"')"
"pzsw switch reboots|pzlib/cmds.py|s.replace('\"switch\", \"--enforce-container-sigpolicy\", \"--transport\"','\"switch\", \"--apply\", \"--enforce-container-sigpolicy\", \"--transport\"')"
"pzsw without a passed build|pzlib/cmds.py|s.replace('    if not built or not state.get(\"checked\"):','    if False:')"
"pzsw ignores a changed recipe|pzlib/cmds.py|s.replace('state[\"built\"][\"recipe_sha256\"] != R.digest(rec)','False')"
"pzsw does not turn the timer on|pzlib/cmds.py|s.replace('t = host.run([C.SYSTEMCTL, \"enable\", \"--now\", C.TIMER])','t = type(\"R\", (), {\"rc\": 0, \"err\": \"\"})()')"
"pzsw does not check the system disk|pzlib/cmds.py|s.replace('    if free < size + B.SYSROOT_EXTRA:','    if False:')"
"pzsw second build never queued|pzlib/cmds.py|s.replace('argv = [C.BOOTC, \"upgrade\"]','argv = [C.BOOTC, \"switch\", built[\"image\"]]')"
"pzsw does not check what was queued|pzlib/cmds.py|s.replace('if not want or got != want:','if False:')"
"pzsw ignores a failed switch|pzlib/cmds.py|s.replace('    if r.rc != 0:\\n        raise PzError(\"bootc switch failed (exit %d); nothing','    if False:\\n        raise PzError(\"bootc switch failed (exit %d); nothing')"
"pzup always rebuilds|pzlib/cmds.py|s.replace('    if same:','    if False:')"
"pzup ignores a new base digest|pzlib/cmds.py|s.replace('fresh[\"base\"][\"digest\"] == lock[\"base\"][\"digest\"] and','True and')"
"pzback skips the signature check|pzlib/cmds.py|s.replace('[C.BOOTC, \"switch\", \"--enforce-container-sigpolicy\", target]','[C.BOOTC, \"switch\", target]')"
"pzback leaves the timer on|pzlib/cmds.py|s.replace('    host.run([C.SYSTEMCTL, \"disable\", \"--now\", C.TIMER])','    pass')"
"pzback keeps the disk space|pzlib/cmds.py|s.replace('    if not o.keep_images:','    if False:')"
"pzadd writes before resolving|pzlib/cmds.py|s.replace('    plan = resolve.resolve(new, pieces, errors)    # refuses before anything is written\\n    store.save_recipe(host, new)','    store.save_recipe(host, new)\\n    plan = resolve.resolve(new, pieces, errors)')"
"pzrm removes the desktop|pzlib/cmds.py|s.replace('        if o.name in (rec.desktop, rec.shell):','        if False:')"
"pzinit overwrites a recipe|pzlib/cmds.py|s.replace('if store.read_recipe_bytes(host) is not None and not o.force:','if False:')"
"pzinit writes an unchecked recipe|pzlib/cmds.py|s.replace('    resolve.resolve(rec, pieces, errors)           # refuse a recipe that cannot work before writing it\\n','')"
"pzcat prints raw control characters|pzlib/cmds.py|s.replace('for line in printable(build).splitlines():','for line in build.splitlines():')"
"pzls --json lacks the needed flag|pzlib/cmds.py|s.replace('needed=n in needed','needed=False')"
"errors not JSON with --json|pzlib/cli.py|s.replace('        if want_json:','        if False:')"
"environment kept for root|pzlib/cli.py|s.replace('        os.environ.clear()\\n','')"
"test hooks honoured for root|pzlib/host.py|s.replace('        if os.geteuid() != 0:\\n            root = os.environ','        if True:\\n            root = os.environ')"
"runner runs any program|pzlib/host.py|s.replace('        if argv[0] not in ALLOWED:','        if False:')"
"runner passes the whole environment|pzlib/host.py|s.replace('env = {\"PATH\": C.SAFE_PATH, \"LC_ALL\": \"C\"}','env = dict(os.environ)')"
"recipe written with a loose mode|pzlib/store.py|s.replace('os.chmod(tmp, mode)','os.chmod(tmp, 0o666)')"
"recipe symlink followed|pzlib/store.py|s.replace('    if not stat.S_ISREG(st.st_mode):\\n        raise PzError(\"%s is not a plain file','    if False:\\n        raise PzError(\"%s is not a plain file')"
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
  if TEST_LIB="$work/lib" python3 -B -W ignore "$here/test_pieces.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
[ $bad -eq 0 ] && echo "ALL ${#mutations[@]} MUTATIONS CAUGHT" || echo "SOME MUTATIONS WERE NOT CAUGHT"
exit $bad
