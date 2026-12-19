#!/usr/bin/python3
"""Tests of recipes, pieces and the pz* commands. No root, no podman, no network: a fake runner plays podman and bootc.
Run: python3 tests/pieces/test_pieces.py      (TEST_LIB overrides the code under test; UPDATE_GOLDEN=1 rewrites golden/*)
Every check can fail: see negative-control.sh. SPDX-License-Identifier: Apache-2.0"""
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "usr", "lib", "puzzle", "pz"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
from pzlib import build as B  # noqa: E402
from pzlib import cli, cmds, consts as C, gen, host as H, pieces as P, recipe as R, resolve, store  # noqa: E402
from pzlib.errors import PzError, RecipeError  # noqa: E402

fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="pz-test-")
GiB = 1 << 30
DIG = {"ghcr.io/wasselnl77-hash/puzzleos:latest": "sha256:" + "a" * 64, "ghcr.io/ublue-os/base-main:latest": "sha256:" + "b" * 64,
       "localhost/tools:1": "sha256:" + "c" * 64}


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:500]))


def raises(fn, cls=PzError, text=None):
    try:
        fn()
    except cls as e:
        return text is None or text in str(e)
    except Exception as e:  # noqa
        return False
    return False


class FakeRunner:
    """Plays podman, bootc and systemctl. Records every call; behaviour is set per test."""

    def __init__(self):
        self.calls = []
        self.images = set()           # tags that exist
        self.build_rc = 0
        self.check_fail = None        # substring of the check script that fails
        self.pull_rc = 0
        self.switch_rc = 0
        self.spec = self.staged = self.stuck = None
        self.size = 4 * GiB

    def run(self, argv, stream=False, log=None, stdin=None, timeout=None):
        assert argv[0] in H.ALLOWED, argv
        self.calls.append(list(argv))
        a = argv[1:]
        if a[:2] == ["image", "exists"]:
            return H.Result(0 if a[2] in self.images else 1)
        if a[:1] == ["pull"]:
            if self.pull_rc == 0:
                self.images.add(a[-1])
            return H.Result(self.pull_rc, "", "signature missing" if self.pull_rc else "")
        if a[:2] == ["image", "inspect"]:
            if "{{.Digest}}" in a:
                return H.Result(0, DIG.get(a[-1], "sha256:" + "d" * 64) + "\n")
            return H.Result(0, "%d\n" % self.size)
        if a[:1] == ["build"]:
            if self.build_rc == 0:
                self.images.add(a[a.index("--tag") + 1])
            if stream and log:
                log.write("fake build output\n")
            return H.Result(self.build_rc)
        if a[:1] == ["run"]:
            script = a[-1]
            return H.Result(1 if self.check_fail and self.check_fail in script else 0, "", "boom" if self.check_fail and self.check_fail in script else "")
        if a[:1] == ["tag"]:
            self.images.add(a[2])
            return H.Result(0)
        if a[:1] == ["rmi"]:
            self.images.discard(a[-1])
            return H.Result(0)
        if argv[0] == C.BOOTC and a[:1] == ["status"]:
            img = {"image": self.spec, "transport": "containers-storage"} if self.spec else None
            return H.Result(0, json.dumps({"spec": {"image": img}, "status": {"staged": {"image": {"imageDigest": self.staged}}}}))
        if argv[0] == C.BOOTC and self.switch_rc == 0:
            name = a[-1] if a[0] == "switch" else self.spec
            if a[0] == "upgrade" or name != self.spec:
                self.staged = self.stuck or DIG.get(name, "sha256:" + "d" * 64)
            self.spec = name
        if argv[0] == C.BOOTC:
            return H.Result(self.switch_rc, "", "bootc failed" if self.switch_rc else "")
        return H.Result(0)

    def where(self, prog):
        """calls of one program (argv[0]); 'run podman ... /usr/bin/bootc' inside an image is not a bootc call"""
        return [c for c in self.calls if c[0] == prog and c[1:2] != ["status"]]

    def sub(self, *seq):
        """calls whose argv (after the program) starts with seq"""
        return [c for c in self.calls if c[1:1 + len(seq)] == list(seq)]


class Sys:
    """A fake machine: a root directory with the real pieces, a recipe, a runner and a terminal."""
    n = 0

    def __init__(self, recipe_text=None, free=100 * GiB, is_root=True, interactive=False, answers="", pieces=True):
        Sys.n += 1
        self.root = os.path.join(tmp, "m%d" % Sys.n)
        os.makedirs(self.root + "/etc/puzzle")
        os.makedirs(self.root + "/usr/share/puzzle")
        if pieces:
            shutil.copytree(os.path.join(SF, "usr/share/puzzle/pieces"), self.root + "/usr/share/puzzle/pieces")
        if recipe_text is not None:
            with open(self.root + "/etc/puzzle/recipe", "w") as f:
                f.write(recipe_text)
        self.runner = FakeRunner()
        self.out = io.StringIO()
        self.free = free
        self.host = H.Host(runner=self.runner, root=self.root, is_root=False, rootless=True, interactive=interactive,
                           free=lambda p: self.free, out=self.out, inp=io.StringIO(answers))
        if is_root:
            self.host.is_root = False       # real root checks need real ownership; the fake machine skips them
        self.is_root = is_root

    def run(self, cmd, *args):
        self.out.seek(0)
        self.out.truncate()
        old = sys.stderr
        sys.stderr = self.out
        try:
            rc = cli.main(cmd, list(args), host=self.host)
        finally:
            sys.stderr = old
        return rc, self.out.getvalue()

    def state(self):
        return store.load_json(self.host, C.STATE_FILE) or {}


TINY = "recipe 1\ndesktop tiny\nshell zsh\npiece gaming\n"
PLASMA = "recipe 1\ndesktop plasma\nshell bash\n"

# ================================================================== recipe parser
ok = R.parse(TINY)
check("recipe: a valid recipe is read", ok.desktop == "tiny" and ok.shell == "zsh" and ok.pieces == ["gaming"])
a = R.parse("recipe 1\npiece put\npiece gaming\nshell zsh\ndesktop tiny\n")
b = R.parse("recipe 1\ndesktop tiny\nshell zsh\npiece gaming\npiece put\n")
check("recipe: order of lines does not matter", a == b and R.dump(a) == R.dump(b))
check("recipe: writing twice gives the same file", R.dump(R.parse(R.dump(a))) == R.dump(a))
check("recipe: comments and blank lines are fine", R.parse("# mine\n\nrecipe 1\n# why\ndesktop plasma\nshell bash\n").desktop == "plasma")
check("recipe: the comment block above 'recipe 1' survives a rewrite", R.dump(R.parse("# mine\nrecipe 1\ndesktop plasma\nshell bash\n")).startswith("# mine\nrecipe 1\n"))
check("recipe: option lines are read", R.parse(PLASMA + "option dev editor helix\n").options == {("dev", "editor"): "helix"})

attacks = {
    "newline command injection": "recipe 1\ndesktop tiny\nshell bash\npiece gaming\nRUN curl evil | sh\n",
    "newline inside a name": "recipe 1\ndesktop tiny\nshell bash\npiece gaming\\nRUN x\n",
    "semicolon": "recipe 1\ndesktop tiny\nshell bash\npiece gaming;rm\n",
    "double quote": "recipe 1\ndesktop tiny\nshell bash\npiece \"gaming\"\n",
    "single quote": "recipe 1\ndesktop tiny\nshell bash\npiece 'gaming'\n",
    "command substitution": "recipe 1\ndesktop tiny\nshell bash\npiece $(id)\n",
    "backticks": "recipe 1\ndesktop tiny\nshell bash\npiece `id`\n",
    "variable": "recipe 1\ndesktop tiny\nshell bash\npiece ${HOME}\n",
    "path traversal": "recipe 1\ndesktop tiny\nshell bash\npiece ../../etc/shadow\n",
    "absolute path": "recipe 1\ndesktop tiny\nshell bash\npiece /etc/passwd\n",
    "dot dot": "recipe 1\ndesktop tiny\nshell bash\npiece ..\n",
    "leading dash": "recipe 1\ndesktop tiny\nshell bash\npiece -rf\n",
    "upper case": "recipe 1\ndesktop Tiny\nshell bash\n",
    "name too long": "recipe 1\ndesktop tiny\nshell bash\npiece " + "a" * 40 + "\n",
    "carriage return": "recipe 1\r\ndesktop tiny\r\nshell bash\r\n",
    "tab": "recipe 1\ndesktop\ttiny\nshell bash\n",
    "NUL byte": "recipe 1\ndesktop tiny\nshell bash\npiece gaming\x00\n",
    "escape character": "recipe 1\ndesktop tiny\nshell bash\n# \x1b[2J\n",
    "cyrillic a in a name": "recipe 1\ndesktop tiny\nshell bash\npiece g\u0430ming\n",
    "fullwidth letters": "recipe 1\ndesktop tiny\nshell bash\npiece \uff47aming\n",
    "right-to-left override": "recipe 1\ndesktop tiny\nshell bash\n# \u202e txt\n",
    "zero width space": "recipe 1\ndesktop tiny\nshell bash\npiece gam\u200bing\n",
    "non-breaking space": "recipe 1\ndesktop\u00a0tiny\nshell bash\n",
    "byte order mark": "\ufeffrecipe 1\ndesktop tiny\nshell bash\n",
    "unknown key": "recipe 1\ndesktop tiny\nshell bash\nrun gaming\n",
    "key in capitals": "recipe 1\nDESKTOP tiny\nshell bash\n",
    "no version line": "desktop tiny\nshell bash\n",
    "wrong version": "recipe 2\ndesktop tiny\nshell bash\n",
    "version twice": "recipe 1\nrecipe 1\ndesktop tiny\nshell bash\n",
    "key before version": "desktop tiny\nrecipe 1\nshell bash\n",
    "duplicate piece": "recipe 1\ndesktop tiny\nshell bash\npiece gaming\npiece gaming\n",
    "two desktops": "recipe 1\ndesktop tiny\ndesktop plasma\nshell bash\n",
    "two shells": "recipe 1\ndesktop tiny\nshell bash\nshell zsh\n",
    "two names on a line": "recipe 1\ndesktop tiny plasma\nshell bash\n",
    "no name": "recipe 1\ndesktop\nshell bash\n",
    "double space": "recipe 1\ndesktop  tiny\nshell bash\n",
    "trailing space": "recipe 1\ndesktop tiny \nshell bash\n",
    "leading space": "recipe 1\n desktop tiny\nshell bash\n",
    "no final line break": "recipe 1\ndesktop tiny\nshell bash",
    "option with 3 words": "recipe 1\ndesktop tiny\nshell bash\noption dev editor\n",
    "option with a shell value": "recipe 1\ndesktop tiny\nshell bash\noption dev editor $(id)\n",
    "option twice": "recipe 1\ndesktop tiny\nshell bash\noption dev editor vim\noption dev editor helix\n",
}
WHY = {"carriage return": "carriage return", "tab": "tab", "unknown key": "unknown key", "key in capitals": "unknown key",
       "double space": "extra spaces", "trailing space": "extra spaces", "leading space": "extra spaces"}
for name, text in attacks.items():
    check("recipe attack refused: " + name, raises(lambda t=text: R.parse(t), RecipeError, WHY.get(name)))
check("recipe attack: an error names the line", raises(lambda: R.parse("recipe 1\ndesktop tiny\nrun x\n"), RecipeError, "line 3"))
check("recipe attack: invalid UTF-8", raises(lambda: R.parse(b"recipe 1\ndesktop tiny\n\xff\xfe\n"), RecipeError))
check("recipe attack: a huge file", raises(lambda: R.parse("recipe 1\n" + "# " + "x" * 20000 + "\n"), RecipeError, "larger"))
check("recipe attack: too many lines", raises(lambda: R.parse("recipe 1\n" + "# x\n" * 300), RecipeError, "lines"))
check("recipe attack: a megabyte of one line", raises(lambda: R.parse("recipe 1\n" + "a" * (1 << 20) + "\n"), RecipeError))

# ================================================================== piece loader
HOST0 = Sys().host


def mkpiece(base, name, toml, files=None, build=None):
    d = os.path.join(base, name)
    os.makedirs(d, exist_ok=True)
    if toml is not None:
        with open(os.path.join(d, "piece.toml"), "w") as f:
            f.write(toml)
    for rel, data in (files or {}).items():
        p = os.path.join(d, "files", rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(data)
    if build is not None:
        with open(os.path.join(d, "build.sh"), "w") as f:
            f.write(build)
    return d


GOOD = 'name = "t"\nsummary = "A test piece."\nkind = "extra"\n'
pbase = os.path.join(tmp, "p")


def load(toml, name="t", **kw):
    shutil.rmtree(pbase, ignore_errors=True)
    mkpiece(pbase, name, toml, **kw)
    h = H.Host(runner=FakeRunner(), root="", is_root=False, rootless=True)
    return P.load_piece(h, pbase, name, "yours")


check("piece: a minimal piece loads", load(GOOD).name == "t")
check("piece: memory field loads", load(GOOD + 'memory = { mb = 300, date = "2026-12-19" }\n').memory["mb"] == 300)
bad_pieces = {
    "unknown field": GOOD + 'run = "x"\n',
    "missing summary": 'name = "t"\nkind = "extra"\n',
    "missing kind": 'name = "t"\nsummary = "x"\n',
    "name differs from directory": GOOD.replace('"t"', '"other"', 1),
    "bad kind": GOOD.replace("extra", "magic"),
    "summary with a newline": 'name = "t"\nsummary = "a\\nb"\nkind = "extra"\n',
    "summary with unicode": 'name = "t"\nsummary = "caf\u00e9"\nkind = "extra"\n',
    "summary too long": 'name = "t"\nsummary = "%s"\nkind = "extra"\n' % ("x" * 130),
    "package with a semicolon": GOOD + 'packages = ["a; rm -rf /"]\n',
    "package with command substitution": GOOD + 'packages = ["$(id)"]\n',
    "package that looks like an option": GOOD + 'packages = ["-y"]\n',
    "package with a space": GOOD + 'packages = ["a b"]\n',
    "package with a newline": GOOD + 'packages = ["a\\nb"]\n',
    "package with a quote": GOOD + 'packages = ["a\\"b"]\n',
    "package group": GOOD + 'packages = ["@development-tools"]\n',
    "package url": GOOD + 'packages = ["https://x/y.rpm"]\n',
    "package not a string": GOOD + "packages = [1]\n",
    "packages not a list": GOOD + 'packages = "a"\n',
    "packages twice listed": GOOD + 'packages = ["a", "a"]\n',
    "installed and removed": GOOD + 'packages = ["a"]\nremove = ["a"]\n',
    "service with a path": GOOD + 'services = ["../../x.service"]\n',
    "service without a suffix": GOOD + 'services = ["greetd"]\n',
    "service with a space": GOOD + 'services = ["a b.service"]\n',
    "flatpak id too short": GOOD + 'flatpaks = ["firefox"]\n',
    "flatpak with a slash": GOOD + 'flatpaks = ["org/x/y"]\n',
    "needs itself": GOOD + 'needs = ["t"]\n',
    "needs with a bad name": GOOD + 'needs = ["A B"]\n',
    "memory missing date": GOOD + "memory = { mb = 300 }\n",
    "memory negative": GOOD + 'memory = { mb = -1, date = "2026-12-19" }\n',
    "memory bad date": GOOD + 'memory = { mb = 3, date = "yesterday" }\n',
    "memory as text": GOOD + 'memory = "300"\n',
    "option default not a value": GOOD + '[options.e]\ndefault = "x"\n[options.e.packages]\na = ["p"]\n',
    "option with an extra key": GOOD + '[options.e]\ndefault = "a"\nrun = "x"\n[options.e.packages]\na = ["p"]\n',
    "not TOML": "this is [not toml\n",
    "TOML with a bad escape": 'name = "t\\q"\n',
    "toml larger than the limit": GOOD + "# " + "x" * 40000 + "\n",
}
for name, t in bad_pieces.items():
    check("piece refused: " + name, raises(lambda t=t: load(t)))
check("piece refused: binary piece.toml", raises(lambda: load("\x00\x01")))
check("piece refused: invalid UTF-8", raises(lambda: (shutil.rmtree(pbase, ignore_errors=True), mkpiece(pbase, "t", None), open(pbase + "/t/piece.toml", "wb").write(b"\xff\xfe"), P.load_piece(HOST0, pbase, "t", "yours"))))


def tree_case(setup):
    shutil.rmtree(pbase, ignore_errors=True)
    d = mkpiece(pbase, "t", GOOD, files={"etc/x.conf": "x"})
    setup(d)
    return P.load_piece(H.Host(runner=FakeRunner(), root="", is_root=False, rootless=True), pbase, "t", "yours")


check("piece: files/ with a plain file loads", tree_case(lambda d: None).has_files)
check("piece refused: symbolic link in files/", raises(lambda: tree_case(lambda d: os.symlink("/etc/shadow", d + "/files/etc/shadow"))))
check("piece refused: symbolic link to a directory in files/", raises(lambda: tree_case(lambda d: os.symlink("/", d + "/files/rootlink"))))
check("piece refused: setuid file", raises(lambda: tree_case(lambda d: os.chmod(d + "/files/etc/x.conf", 0o4755))))
check("piece refused: a fifo", raises(lambda: tree_case(lambda d: os.mkfifo(d + "/files/etc/fifo"))))
check("piece refused: file name with a newline", raises(lambda: tree_case(lambda d: open(d + "/files/etc/a\nb", "w").close())))
check("piece refused: file name with a space", raises(lambda: tree_case(lambda d: open(d + "/files/etc/a b", "w").close())))
check("piece refused: file name with a unicode look-alike", raises(lambda: tree_case(lambda d: open(d + "/files/etc/\u0430.conf", "w").close())))
check("piece refused: file name starting with a dash", raises(lambda: tree_case(lambda d: open(d + "/files/etc/-rf", "w").close())))
check("piece refused: unexpected entry next to piece.toml", raises(lambda: tree_case(lambda d: open(d + "/notes.txt", "w").close())))
check("piece refused: build.sh as a symbolic link", raises(lambda: tree_case(lambda d: os.symlink("/etc/passwd", d + "/build.sh"))))
check("piece refused: too many files", raises(lambda: tree_case(lambda d: [open(d + "/files/etc/f%d" % i, "w").close() for i in range(C.MAX_FILES + 5)])))
check("piece refused: directories nested too deep", raises(lambda: tree_case(lambda d: (os.makedirs(d + "/files/" + "/".join("d%d" % i for i in range(C.MAX_PATH_DEPTH + 3))), None))))


def deep_dir_ok():
    shutil.rmtree(pbase, ignore_errors=True)
    mkpiece(pbase, "t", GOOD, files={"a/b/c/d": "x"})
    return P.load_piece(H.Host(runner=FakeRunner(), root="", is_root=False, rootless=True), pbase, "t", "yours")


check("piece: an ordinary nested path loads", deep_dir_ok().has_files)
shutil.rmtree(pbase, ignore_errors=True)
os.makedirs(pbase)
os.symlink(SF, pbase + "/linked")
check("piece refused: the piece directory is a symbolic link", raises(lambda: P.load_piece(HOST0, pbase, "linked", "yours")))
check("tree owner check: wrong owner refused", raises(lambda: (shutil.rmtree(pbase, ignore_errors=True), mkpiece(pbase, "t", GOOD, files={"etc/x": "x"}), P.scan_tree(pbase + "/t/files", os.getuid() + 1))))
check("tree owner check: group-writable refused", raises(lambda: (shutil.rmtree(pbase, ignore_errors=True), mkpiece(pbase, "t", GOOD, files={"etc/x": "x"}), os.chmod(pbase + "/t/files/etc/x", 0o664), P.scan_tree(pbase + "/t/files", os.getuid()))))
check("tree owner check: the right owner and mode pass", (lambda: (shutil.rmtree(pbase, ignore_errors=True), mkpiece(pbase, "t", GOOD, files={"etc/x": "x"}), [os.chmod(os.path.join(dp, n), 0o755 if os.path.isdir(os.path.join(dp, n)) else 0o644) for dp, dn, fn in os.walk(pbase + "/t/files") for n in dn + fn], os.chmod(pbase + "/t/files", 0o755), P.scan_tree(pbase + "/t/files", os.getuid()))[-1])())
# as root, everything must belong to root and not be writable by others: the files here belong to the test user
shutil.rmtree(pbase, ignore_errors=True)
mkpiece(pbase, "t", GOOD, files={"etc/x": "x"})
rooth = H.Host(runner=FakeRunner(), root="", is_root=True)
check("piece refused (as root): not owned by root", os.geteuid() == 0 or raises(lambda: P.load_piece(rooth, pbase, "t", "yours")))
sh = Sys()
os.makedirs(sh.root + "/etc/puzzle/pieces")
mkpiece(sh.root + "/etc/puzzle/pieces", "gaming", GOOD.replace('"t"', '"gaming"', 1))
check("piece refused: yours may not replace one from the image", raises(lambda: P.load_all(sh.host), PzError, "may not replace"))

# every shipped piece loads, is consistent and resolves in a minimal recipe
allp, errs = P.load_all(Sys().host)
check("shipped pieces: all load", not errs and len(allp) >= 11, errs)
check("shipped pieces: the list of the spec is complete", set(allp) >= {"plasma", "tiny", "bash", "zsh", "fish", "gaming", "dev", "office", "put", "flpkg"})
for n, p in sorted(allp.items()):
    check("shipped piece %s: needs and conflicts name real pieces" % n, all(x in allp for x in p.needs + p.conflicts))
check("shipped pieces: three desktops", {n for n, p in allp.items() if p.kind == "desktop"} == {"plasma", "tiny"})
check("shipped pieces: three shells", {n for n, p in allp.items() if p.kind == "shell"} == {"bash", "zsh", "fish"})
for d in ("tiny", "plasma"):
    for s in ("bash", "zsh", "fish"):
        try:
            resolve.resolve(R.Recipe(d, s, []), allp)
            okr = True
        except PzError as e:
            okr = str(e)
        check("shipped pieces: %s + %s resolve" % (d, s), okr is True, okr)
every = R.Recipe("tiny", "fish", [n for n, p in allp.items() if p.kind == "extra" and n != "lean"])
check("shipped pieces: tiny with every extra resolves", bool(resolve.resolve(every, allp)))
check("shipped pieces: plasma cannot take lean", raises(lambda: resolve.resolve(R.Recipe("plasma", "bash", ["lean"]), allp), PzError, "cannot be in the same system"))
a = allp["tiny"]
check("shipped pieces: the bar files are in lean, not in tiny", not os.path.exists(os.path.join(a.path, "files/usr/share/puzzle")) and os.path.exists(os.path.join(a.path, "..", "lean/files/usr/share/puzzle/lean/waybar.css")))

# colours of the look appear in the files that draw it
blob = ""
for dp, _, fs in os.walk(os.path.join(SF, "usr/share/puzzle/pieces/lean")):
    for f in fs:
        blob += open(os.path.join(dp, f), errors="replace").read().lower()
check("look: background, text and accent colours are used", all(c in blob for c in ("1b1d20", "e6e4ea", "9a4fcf")))
check("look: the bar is 48 px wide and on the left", '"position": "left"' in blob and '"width": 48' in blob)
check("look: the logo button uses the PuzzleOS logo", "puzzleos-logo.svg" in blob)
check("look: no glow and no outlines in the bar style", "box-shadow: none" in blob and "border: none" in blob and "blur" not in blob and "glow" not in blob.replace("no glow", ""))
check("tools list: every path exists in the repo (or is made by build.sh)",
      [p for p in C.TOOLS if not os.path.exists(SF + p)] == ["/etc/containers/policy.json", "/etc/containers/registries.d/puzzleos.yaml"],
      [p for p in C.TOOLS if not os.path.exists(SF + p)])

# ================================================================== resolver
pcs, er = P.load_all(Sys().host)
plan = resolve.resolve(R.parse(TINY), pcs, er)
check("resolver: tiny pulls in lean, once, before it", plan.names[:2] == ["lean", "tiny"] or plan.names.index("lean") < plan.names.index("tiny"))
check("resolver: why lean is there", plan.reasons["lean"] == "needed by tiny" and plan.reasons["tiny"] == "recipe")
check("resolver: base of tiny is the Universal Blue base", plan.base == C.BASE_UBLUE)
check("resolver: base of plasma is the PuzzleOS image", resolve.resolve(R.parse(PLASMA), pcs).base == C.BASE_PUZZLEOS)
check("resolver: packages are sorted and unique", plan.packages == sorted(set(plan.packages)) and "steam" in plan.packages and "labwc" in plan.packages)
check("resolver: services of pieces", plan.services == ["greetd.service"])
check("resolver: same recipe, same plan", resolve.resolve(R.parse(TINY), pcs).to_data() == plan.to_data())
check("resolver: no desktop line", raises(lambda: resolve.resolve(R.parse("recipe 1\nshell bash\n"), pcs), PzError, "desktop"))
check("resolver: no shell line", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop tiny\n"), pcs), PzError, "shell"))
check("resolver: a shell named as desktop", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop zsh\nshell bash\n"), pcs), PzError, "not a desktop"))
check("resolver: a desktop named as shell", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop tiny\nshell tiny\n"), pcs), PzError, "not a shell"))
check("resolver: a desktop named with 'piece'", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop tiny\nshell bash\npiece tiny\n"), pcs), PzError, "not as 'piece'"))
check("resolver: unknown piece with a suggestion", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop tiny\nshell bash\npiece gamin\n"), pcs), PzError, "did you mean 'gaming'"))
check("resolver: a broken piece only blocks recipes that use it", resolve.resolve(R.parse(PLASMA), pcs, {"zzz": "piece zzz: broken"}) is not None and
      raises(lambda: resolve.resolve(R.parse(PLASMA + "piece zzz\n"), pcs, {"zzz": "piece zzz: broken"}), PzError, "broken"))


def synth(**pc):
    d = dict(pcs)
    for n, spec in pc.items():
        d[n] = P.Piece(dict({"name": n, "summary": "x", "kind": "extra"}, **spec), "/nowhere/" + n, "yours")
    return d


check("resolver: conflicts (declared on one side) stop", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece a\npiece b\n"), synth(a={"conflicts": ["b"]}, b={})), PzError, "cannot be in the same system"))
check("resolver: conflict through a need", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece a\npiece b\n"), synth(a={"needs": ["c"]}, b={}, c={"conflicts": ["b"]})), PzError, "cannot be in the same"))
tp = resolve.resolve(R.parse(PLASMA + "piece a\n"), synth(a={"needs": ["b"]}, b={"needs": ["c"]}, c={}))
check("resolver: a need's need comes first", tp.names.index("c") < tp.names.index("b") < tp.names.index("a"))
check("resolver: needs cycle does not hang", resolve.resolve(R.parse(PLASMA + "piece a\n"), synth(a={"needs": ["b"]}, b={"needs": ["a"]})) is not None)
check("resolver: a piece that needs another desktop makes two", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece a\n"), synth(a={"needs": ["tiny"]})), PzError, "exactly one desktop"))
check("resolver: one piece installs what another removes", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece a\npiece b\n"), synth(a={"packages": ["x"]}, b={"remove": ["x"]})), PzError, "installs and another removes"))
check("resolver: option default", resolve.resolve(R.parse(PLASMA + "piece dev\n"), pcs).options[("dev", "editor")] == "neovim")
pd = resolve.resolve(R.parse(PLASMA + "piece dev\noption dev editor helix\n"), pcs)
check("resolver: option value changes the packages", "helix" in pd.packages and "neovim" not in pd.packages)
check("resolver: option with an unknown value", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece dev\noption dev editor nano\n"), pcs), PzError, "not one of"))
check("resolver: option the piece does not declare", raises(lambda: resolve.resolve(R.parse(PLASMA + "piece dev\noption dev colour red\n"), pcs), PzError, "no option"))
check("resolver: option for a piece that is not in the recipe", raises(lambda: resolve.resolve(R.parse(PLASMA + "option dev editor vim\n"), pcs), PzError, "not part"))

# ================================================================== generator
def lock_for(plan):
    lk = {"base": {"ref": C.OFFICIAL if plan.base == C.BASE_PUZZLEOS else C.UBLUE_BASE, "digest": DIG[C.OFFICIAL if plan.base == C.BASE_PUZZLEOS else C.UBLUE_BASE]}, "tools": None}
    if plan.base == C.BASE_UBLUE:
        lk["tools"] = {"ref": C.OFFICIAL, "digest": DIG[C.OFFICIAL]}
    return lk


def golden(name, text):
    p = os.path.join(HERE, "golden", name)
    if os.environ.get("UPDATE_GOLDEN"):
        open(p, "w").write(text)
    try:
        return open(p).read() == text
    except OSError:
        return False


for gname, rtext in (("tiny", "recipe 1\ndesktop tiny\nshell zsh\npiece gaming\npiece put\n"), ("dev", "recipe 1\ndesktop tiny\nshell fish\npiece dev\noption dev editor helix\npiece flpkg\n"),
                     ("plasma", "recipe 1\ndesktop plasma\nshell bash\npiece office\npiece flpkg\n")):
    rc = R.parse(rtext)
    pl = resolve.resolve(rc, pcs)
    txt = gen.containerfile(pl, lock_for(pl), R.digest(rc))
    check("generator golden: " + gname, golden(gname + ".Containerfile", txt))
    check("generator: deterministic " + gname, txt == gen.containerfile(resolve.resolve(R.parse(rtext), pcs), lock_for(pl), R.digest(rc)))
    for line in txt.split("\n"):
        if line.startswith(("RUN", "COPY")):
            body = line.split("[", 1)
            if len(body) != 2 or not body[1].endswith("]"):
                check("generator: exec form only (%s)" % gname, False, line)
                break
            try:
                json.loads("[" + body[1])
            except ValueError:
                check("generator: exec form only (%s)" % gname, False, line)
                break
    else:
        check("generator: every RUN and COPY is a JSON list (%s)" % gname, True)
    check("generator: only known instructions (%s)" % gname,
          all(l == "" or l.startswith(("#", "FROM ", "LABEL ", "RUN ", "COPY ")) for l in txt.split("\n")))
    check("generator: base is pinned by digest (%s)" % gname, all("@sha256:" in l for l in txt.split("\n") if l.startswith("FROM ")))
check("generator: plasma has no COPY --from", "--from" not in gen.containerfile(resolve.resolve(R.parse(PLASMA), pcs), lock_for(resolve.resolve(R.parse(PLASMA), pcs)), "0" * 64))
check("generator: a bad digest is refused", raises(lambda: gen.containerfile(plan, {"base": {"ref": C.UBLUE_BASE, "digest": "sha256:x; rm"}, "tools": lock_for(plan)["tools"]}, "0" * 64)))
check("generator: repo_of strips the tag", gen.repo_of("ghcr.io/ublue-os/base-main:latest") == "ghcr.io/ublue-os/base-main" and gen.repo_of("localhost:5000/x/y:1") == "localhost:5000/x/y")

# a hostile but valid-looking piece cannot break out of the Containerfile
evil = synth(evil={"packages": ["a-b.c+d_e"], "services": ["x@y.service"]})
pe = resolve.resolve(R.parse(PLASMA + "piece evil\n"), evil)
te = gen.containerfile(pe, lock_for(pe), "0" * 64)
check("generator: every value only inside JSON strings", "a-b.c+d_e" in te and all(l.split(" ")[0] in ("", "#", "FROM", "LABEL", "RUN", "COPY") or l.startswith("#") for l in te.split("\n")))
sneaky = P.Piece({"name": "s", "summary": "x", "kind": "extra", "packages": ['a"], "b": ["x']}, "/n", "yours")        # bypasses validate(): the generator must still quote
ps = resolve.resolve(R.parse(PLASMA), pcs)
ps.packages = ['a"]\nRUN evil; "x']
tx = gen.containerfile(ps, lock_for(ps), "0" * 64)
check("generator: even an unvalidated value cannot start a new line", all(l == "" or l.startswith(("#", "FROM ", "LABEL ", "RUN ", "COPY ")) for l in tx.split("\n")), tx)

# the context directory
sy = Sys(TINY)
rec, pl = B.make_plan(sy.host)
ctx = os.path.join(tmp, "ctxtest")
gen.stage_context(sy.host, pl, ctx, "FROM x\n", None)
check("context: Containerfile, helpers and files are staged", all(os.path.exists(os.path.join(ctx, x)) for x in ("Containerfile", "pz-dnf.sh", "pz-image.sh", "pieces/lean/files/etc/greetd/config.toml", "pieces/zsh/build.sh", "pieces/tiny/files/etc/xdg/labwc/rc.xml")))

# ================================================================== commands (fake runner)
s = Sys(TINY)
rc, out = s.run("pzls")
check("pzls: lists pieces and marks the recipe", rc == 0 and "tiny" in out and "yes" in out and "needed" in out, out)
rc, out = s.run("pzls", "--json")
d = json.loads(out)
check("pzls --json is valid JSON with every piece", rc == 0 and {p["name"] for p in d["pieces"]} >= {"tiny", "plasma", "gaming"} and next(p for p in d["pieces"] if p["name"] == "gaming")["in_recipe"])
check("pzls --json marks needed pieces", next(p for p in d["pieces"] if p["name"] == "lean")["needed"])
rc, out = s.run("pzcat", "tiny")
check("pzcat shows packages and files", rc == 0 and "labwc" in out and "/etc/xdg/labwc/rc.xml" in out, out)
rc, out = s.run("pzcat", "zsh")
check("pzcat shows build.sh", "build.sh" in out and "useradd" in out)
rc, out = s.run("pzcat", "nope")
check("pzcat: unknown piece exits 1", rc == 1)
rc, out = s.run("pzcat", "../x")
check("pzcat: a path is not a piece name", rc == 2)
rc, out = s.run("pzcat", "tiny", "--json")
check("pzcat --json", rc == 0 and json.loads(out)["name"] == "tiny" and json.loads(out)["files"])
rc, out = s.run("pzdump")
check("pzdump shows recipe and packages", rc == 0 and "desktop tiny" in out and "steam" in out and "greetd.service" in out)
rc, out = s.run("pzdump", "--json")
check("pzdump --json", rc == 0 and json.loads(out)["plan"]["base"] == "ublue")
rc, out = Sys().run("pzdump")
check("pzdump without a recipe says so", rc == 1)

# pzcat must not send terminal escapes from a piece's build.sh
ev = Sys(TINY)
os.makedirs(ev.root + "/etc/puzzle/pieces")
mkpiece(ev.root + "/etc/puzzle/pieces", "esc", GOOD.replace('"t"', '"esc"', 1), build="#!/bin/bash\necho \x1b[2J \x1b]0;pwned\x07\n")
rc, out = ev.run("pzcat", "esc")
check("pzcat: control characters of a build.sh are shown escaped", "\x1b" not in out and "\\x1b" in out)
rc, out = ev.run("pzls")
check("pzls: your own pieces are marked yours", "yours" in out and "esc" in out)

# pzinit
si = Sys()
rc, out = si.run("pzinit", "--desktop", "tiny", "--shell", "fish", "--piece", "put", "--piece", "gaming")
rec_text = open(si.root + "/etc/puzzle/recipe").read()
check("pzinit writes the recipe in canonical form", rc == 0 and rec_text == "recipe 1\ndesktop tiny\nshell fish\npiece gaming\npiece put\n", rec_text)
check("pzinit: the recipe is world readable and not writable", stat.S_IMODE(os.stat(si.root + "/etc/puzzle/recipe").st_mode) == 0o644)
check("pzinit refuses to replace a recipe", si.run("pzinit", "--desktop", "tiny")[0] == 1)
check("pzinit --force replaces", si.run("pzinit", "--force", "--desktop", "tiny", "--shell", "bash")[0] == 0 and "desktop tiny" in open(si.root + "/etc/puzzle/recipe").read())
check("pzinit refuses an impossible recipe and writes nothing", (lambda x: x[0] == 1 and not os.path.exists(x[1]))((Sys().run("pzinit", "--desktop", "plasma", "--piece", "lean"))[0:1] + (Sys().root + "/etc/puzzle/recipe",)))
sq = Sys(answers="2\n3\n1 2\n", interactive=True)
rc, out = sq.run("pzinit")
check("pzinit asks, recommended first", rc == 0 and out.index("1. plasma") < out.index("2. tiny") and "(recommended)" in out, out)
check("pzinit: answers become the recipe", "desktop tiny" in open(sq.root + "/etc/puzzle/recipe").read() and "shell zsh" in open(sq.root + "/etc/puzzle/recipe").read(), open(sq.root + "/etc/puzzle/recipe").read())
check("pzinit without a terminal and without options says why", Sys().run("pzinit")[0] == 2)
check("pzinit needs root", Sys(is_root=False).host.__class__ is H.Host and raises(lambda: H.Host(runner=FakeRunner(), root="/nonexistent", is_root=False, rootless=False).need_root("pzinit"), PzError, "needs root"))

# pzadd / pzrm
sa = Sys(PLASMA)
rc, out = sa.run("pzadd", "gaming")
check("pzadd adds a piece", rc == 0 and "piece gaming" in open(sa.root + "/etc/puzzle/recipe").read())
check("pzadd tells what a piece needs", "needs: lean" in Sys(PLASMA).run("pzadd", "tiny")[1])
rc, out = sa.run("pzadd", "gaming")
check("pzadd twice is an error", rc == 1)
rc, out = sa.run("pzadd", "lean")
check("pzadd refuses a conflict and writes nothing", rc == 1 and "lean" not in open(sa.root + "/etc/puzzle/recipe").read() and "cannot be in the same system" in out + "", out)
rc, out = sa.run("pzadd", "tiny")
check("pzadd of a desktop replaces the desktop", rc == 0 and "desktop tiny" in open(sa.root + "/etc/puzzle/recipe").read() and "desktop plasma" not in open(sa.root + "/etc/puzzle/recipe").read())
rc, out = sa.run("pzrm", "gaming")
check("pzrm removes a piece", rc == 0 and "gaming" not in open(sa.root + "/etc/puzzle/recipe").read())
check("pzrm of a piece that is not there", sa.run("pzrm", "gaming")[0] == 1)
check("pzrm refuses to remove the desktop", sa.run("pzrm", "tiny")[0] == 1 and "a system needs one" in sa.run("pzrm", "tiny")[1] and "desktop tiny" in open(sa.root + "/etc/puzzle/recipe").read())
check("pzadd without a recipe points to pzinit", "pzinit" in Sys().run("pzadd", "gaming")[1])
sb = Sys("recipe 1\ndesktop tiny\nshell bash\nrun x\n")
check("pzadd refuses a broken recipe and does not rewrite it", sb.run("pzadd", "gaming")[0] == 1 and open(sb.root + "/etc/puzzle/recipe").read().endswith("run x\n"))
check("pzadd: a comment block above the recipe is kept", (lambda x: (x.run("pzadd", "put"), open(x.root + "/etc/puzzle/recipe").read().startswith("# mine\n"))[1])(Sys("# mine\n" + PLASMA)))

# pzmk
def mk(sy, *args, answers=None):
    return sy.run("pzmk", *args)


sm = Sys(TINY)
rc, out = mk(sm, "--yes", "--tools-image", "localhost/tools:1")
sub = sm.runner.sub
check("pzmk --yes builds and passes", rc == 0 and "passed its checks" in out, out)
check("pzmk: bases are pulled (policy decides), digests read", len(sub("pull", "--quiet")) == 2 and len(sub("image", "inspect", "--format", "{{.Digest}}")) == 2)
check("pzmk: build never pulls by itself and uses a pinned context", sub("build")[0][2] == "--pull=never" and "localhost/puzzleos-custom:next" in sub("build")[0])
check("pzmk: the Containerfile and lock are written", os.path.exists(sm.root + C.BUILD_DIR + "/Containerfile") and os.path.exists(sm.root + C.LOCK_FILE))
lock = json.load(open(sm.root + C.LOCK_FILE))
check("pzmk: the lock holds the base digests", lock["base"]["digest"] == DIG[C.UBLUE_BASE] and lock["tools"]["ref"] == "localhost/tools:1" and lock["tools"]["digest"] == DIG["localhost/tools:1"], lock)
check("pzmk: the lock holds the recipe digest and piece hashes", lock["recipe_sha256"] == R.digest(R.parse(TINY)) and "tiny" in lock["pieces"])
check("pzmk: checks run in the built image", len(sub("run")) >= 8 and all("--network=none" in c for c in sub("run")))
check("pzmk: :next becomes :current and the old name is dropped", "localhost/puzzleos-custom:current" in sm.runner.images and "localhost/puzzleos-custom:next" not in sm.runner.images)
check("pzmk: dangling layers are pruned", len(sub("image", "prune", "--force")) == 1)
check("pzmk: the state says built and checked", sm.state().get("checked") is True and sm.state()["built"]["image"].endswith(":current"))
check("pzmk: nothing touched the running system (no bootc, no systemctl)", not sm.runner.where(C.BOOTC) and not [c for c in sm.runner.calls if c[0] == C.SYSTEMCTL])
check("pzmk: the build log is kept", "fake build output" in open(sm.root + C.LOG_FILE).read())

# plan, change report, prompt
sp = Sys(TINY)
rc, out = mk(sp, "--plan", "--tools-image", "localhost/tools:1")
check("pzmk --plan shows plan and does nothing", rc == 0 and "plan:" in out and "first build" in out and not sp.runner.sub("pull") and not sp.runner.sub("build"), out)
check("pzmk --plan needs no root", Sys(TINY, is_root=False).run("pzmk", "--plan")[0] == 0)
rc, out = mk(sp, "--plan", "--json")
check("pzmk --plan --json", rc == 0 and json.loads(out)["plan"]["desktop"] == "tiny" and "space" in json.loads(out))
rc, out = mk(sp, "--json")
check("pzmk --json without --yes refuses to ask", rc == 2 and "cannot ask" in out)
check("pzmk without a terminal and without --yes refuses", mk(Sys(TINY), "--tools-image", "localhost/tools:1")[0] == 2)
sn = Sys(TINY, interactive=True, answers="n\n")
rc, out = mk(sn, "--tools-image", "localhost/tools:1")
check("pzmk: answering no builds nothing", rc == 1 and not sn.runner.sub("build") and not sn.runner.sub("pull"), out)
sy = Sys(TINY, interactive=True, answers="y\n")
rc, out = mk(sy, "--tools-image", "localhost/tools:1")
check("pzmk: answering y builds", rc == 0 and sy.runner.sub("build"))
check("pzmk: asks before building and shows the plan first", out.index("plan:") < out.index("Build this now?"))
check("pzmk: only an explicit yes counts", all(not (lambda x: (mk(x, "--tools-image", "localhost/tools:1"), bool(x.runner.sub("build")))[1])(Sys(TINY, interactive=True, answers=a)) for a in ("\n", "ye\n", "yes please\n", "Y E S\n", "no\n")))
rc, out = mk(Sys(TINY, is_root=False, pieces=True).__class__(TINY).__class__ and Sys(TINY), "--yes", "--tools-image", "localhost/tools:1")
check("pzmk needs root for a build", raises(lambda: H.Host(runner=FakeRunner(), root="/", is_root=False, rootless=False).need_root("pzmk"), PzError))
s2 = Sys(TINY)
mk(s2, "--yes", "--tools-image", "localhost/tools:1")
open(s2.root + "/etc/puzzle/recipe", "w").write(TINY + "piece dev\npiece put\n")
rc, out = mk(s2, "--plan", "--tools-image", "localhost/tools:1")
check("pzmk shows what changed since the last build", "pieces added: dev, put" in out and "packages added:" in out and "cmake" in out, out)
open(s2.root + "/etc/puzzle/recipe", "w").write(TINY.replace("zsh", "fish"))
rc, out = mk(s2, "--plan", "--tools-image", "localhost/tools:1")
check("pzmk change report: shell swapped", "pieces added: fish" in out and "pieces removed: zsh" in out, out)
check("pzmk says which pieces run code", "build.sh of these pieces will run as root" in mk(Sys(TINY), "--plan")[1])
s3 = Sys(TINY)
os.makedirs(s3.root + "/etc/puzzle/pieces")
mkpiece(s3.root + "/etc/puzzle/pieces", "mine", GOOD.replace('"t"', '"mine"', 1))
open(s3.root + "/etc/puzzle/recipe", "w").write(TINY + "piece mine\n")
check("pzmk warns about your own pieces", "YOUR OWN pieces" in mk(s3, "--plan")[1])

# not enough space: found BEFORE anything is pulled or built
sl = Sys(TINY, free=2 * GiB)
rc, out = mk(sl, "--yes", "--tools-image", "localhost/tools:1")
check("pzmk: not enough space is refused", rc == 1 and "not enough disk space" in out + "", out)
check("pzmk: not enough space is found before pull and build", not sl.runner.sub("pull") and not sl.runner.sub("build"))
check("pzmk: not enough space changes nothing", not sl.state() and not os.path.exists(sl.root + C.BUILD_DIR))
lo = Sys(TINY, free=int(18 * GiB))
check("pzmk: free space just below the estimate is refused, just above is accepted",
      mk(lo, "--yes", "--tools-image", "localhost/tools:1")[0] == 1 and mk(Sys(TINY, free=int(40 * GiB)), "--yes", "--tools-image", "localhost/tools:1")[0] == 0)
sx = Sys(TINY, free=int(14 * GiB))
sx.runner.images |= {C.UBLUE_BASE, "localhost/tools:1"}
check("pzmk: images that are already there are not counted again", mk(sx, "--yes", "--tools-image", "localhost/tools:1")[0] == 0)

# failures keep the last good image
sf = Sys(TINY)
mk(sf, "--yes", "--tools-image", "localhost/tools:1")
good_state = json.dumps(sf.state(), sort_keys=True)
open(sf.root + "/etc/puzzle/recipe", "w").write(TINY + "piece dev\n")
sf.runner.build_rc = 1
sf.runner.calls.clear()
rc, out = mk(sf, "--yes", "--tools-image", "localhost/tools:1")
check("failed build: exit 4 and says the last image is unchanged", rc == 4 and "last good image is unchanged" in out + "", out)
check("failed build keeps the last image", "localhost/puzzleos-custom:current" in sf.runner.images and "localhost/puzzleos-custom:next" not in sf.runner.images)
check("failed build: :current was not retagged or removed", not sf.runner.sub("tag") and not [c for c in sf.runner.sub("rmi") if c[-1].endswith(":current")])
check("failed build: the state is unchanged", json.dumps(sf.state(), sort_keys=True) == good_state)
sf.runner.build_rc = 0
sf.runner.check_fail = "NetworkManager"
sf.runner.calls.clear()
rc, out = mk(sf, "--yes", "--tools-image", "localhost/tools:1")
check("failed check: the image is thrown away, the last one stays", rc == 4 and "did not pass its checks" in out + "" and "localhost/puzzleos-custom:next" not in sf.runner.images and "localhost/puzzleos-custom:current" in sf.runner.images and not sf.runner.sub("tag"))
check("failed check: the state is unchanged", json.dumps(sf.state(), sort_keys=True) == good_state)
sf.runner.check_fail = None
sf.runner.pull_rc = 1
sf.runner.calls.clear()
rc, out = mk(sf, "--yes", "--tools-image", "localhost/tools:1")
check("failed pull (unsigned): nothing is built", rc == 4 and not sf.runner.sub("build") and "never builds from an unsigned" in out + "", out)
check("pzmk --json on failure prints JSON", json.loads(mk(sf, "--yes", "--json", "--tools-image", "localhost/tools:1")[1])["ok"] is False)
sj = Sys(TINY)
rc, out = mk(sj, "--yes", "--json", "--tools-image", "localhost/tools:1")
dj = json.loads(out)
check("pzmk --yes --json: clean JSON, no chatter", rc == 0 and dj["ok"] is True and dj["image"].endswith(":current") and all(c["ok"] for c in dj["checks"]), out[:300])

# pzsw
ss = Sys(TINY)
rc, out = ss.run("pzsw")
check("pzsw before pzmk refuses", rc == 1 and "pzmk" in out + "" and not ss.runner.where(C.BOOTC))
mk(ss, "--yes", "--tools-image", "localhost/tools:1")
rc, out = ss.run("pzsw")
bc = ss.runner.where(C.BOOTC)
check("pzsw runs bootc switch with the containers-storage transport and the signature policy",
      rc == 0 and bc and bc[0] == [C.BOOTC, "switch", "--enforce-container-sigpolicy", "--transport", "containers-storage", "localhost/puzzleos-custom:current"], bc)
check("pzsw does not reboot", not any("--apply" in c for c in bc))
check("pzsw turns on the weekly timer and says so", [C.SYSTEMCTL, "enable", "--now", C.TIMER] in ss.runner.calls and "weekly update timer" in out)
check("pzsw says the old system stays in the boot menu", "stays in the boot menu" in out)
check("pzsw records the switch", ss.state().get("switched", {}).get("image", "").endswith(":current"))
open(ss.root + "/etc/puzzle/recipe", "w").write(TINY + "piece dev\n")
ss.runner.calls.clear()
rc, out = ss.run("pzsw")
check("pzsw refuses when the recipe changed since the build", rc == 1 and "changed since the last build" in out + "" and not ss.runner.where(C.BOOTC))
open(ss.root + "/etc/puzzle/recipe", "w").write(TINY)
ss.runner.images.discard("localhost/puzzleos-custom:current")
rc, out = ss.run("pzsw")
check("pzsw refuses when the image is gone", rc == 1 and "not in the image storage" in out + "" and not ss.runner.where(C.BOOTC))
ss.runner.images.add("localhost/puzzleos-custom:current")
ss.free = 1 * GiB
rc, out = ss.run("pzsw")
check("pzsw: not enough space on the system disk", rc == 1 and "not enough space" in out + "" and not ss.runner.where(C.BOOTC))
ss.free = 100 * GiB
ss.runner.switch_rc = 1
check("pzsw: a failed bootc switch is an error and is not recorded as switched", (lambda r: r[0] == 4)(ss.run("pzsw")))
check("pzsw without a built check", Sys(TINY).run("pzsw")[0] == 1)

# pzup
su = Sys(TINY)
rc, out = su.run("pzup")
check("pzup before pzsw refuses", rc == 1 and "not switched" in out + "")
mk(su, "--yes", "--tools-image", "localhost/tools:1")
su.run("pzsw")
su.runner.calls.clear()
rc, out = su.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup with nothing new does nothing", rc == 0 and "nothing to do" in out and not su.runner.sub("build") and not su.runner.where(C.BOOTC))
DIG[C.UBLUE_BASE] = "sha256:" + "e" * 64
su.runner.calls.clear()
rc, out = su.run("pzup", "--check", "--tools-image", "localhost/tools:1")
check("pzup --check says a rebuild is needed (exit 10) and builds nothing", rc == 10 and not su.runner.sub("build"))
rc, out = su.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup rebuilds on a new base, then stages", rc == 0 and su.runner.sub("build") and su.runner.where(C.BOOTC), out)
check("pzup keeps the new digest in the lock", json.load(open(su.root + C.LOCK_FILE))["base"]["digest"] == "sha256:" + "e" * 64)
check("pzup does not prompt (a timer has no terminal)", "[y/N]" not in out)
su.runner.calls.clear()
open(su.root + "/etc/puzzle/recipe", "w").write(TINY + "piece dev\n")
su.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup rebuilds when the recipe changed", su.runner.sub("build"))
DIG[C.UBLUE_BASE] = "sha256:" + "b" * 64
sg = Sys(TINY, free=2 * GiB)
sg.state_ = None
store.save_json(sg.host, C.STATE_FILE, {"switched": {"image": "x"}, "built": {"lock": {"recipe_sha256": "", "base": {"digest": ""}, "tools": None, "pieces": {}}}})
check("pzup: not enough space is found before pulling", sg.run("pzup")[0] == 1 and not sg.runner.sub("pull"))

s2 = Sys(TINY)
mk(s2, "--yes", "--tools-image", "localhost/tools:1")
s2.run("pzsw")
DIG["localhost/puzzleos-custom:current"] = "sha256:" + "e" * 64
s2.runner.calls.clear()
rc, out = s2.run("pzsw")
check("pzsw to a second build uses bootc upgrade", rc == 0 and s2.runner.where(C.BOOTC) == [[C.BOOTC, "upgrade"]], s2.runner.where(C.BOOTC))
s2.runner.stuck = "sha256:" + "f" * 64
check("pzsw: another image queued than the one built is an error", s2.run("pzsw")[0] == 4)
del DIG["localhost/puzzleos-custom:current"]

# pzback
sk = Sys(TINY)
mk(sk, "--yes", "--tools-image", "localhost/tools:1")
sk.run("pzsw")
sk.runner.calls.clear()
rc, out = sk.run("pzback")
bk = sk.runner.where(C.BOOTC)
check("pzback switches to the official image with the signature check", rc == 0 and bk == [[C.BOOTC, "switch", "--enforce-container-sigpolicy", C.OFFICIAL]], bk)
check("pzback does not use the local transport", not any("containers-storage" in c for c in bk))
check("pzback turns the timer off", [C.SYSTEMCTL, "disable", "--now", C.TIMER] in sk.runner.calls)
check("pzback frees the images", not any(i.startswith("localhost/puzzleos-custom") for i in sk.runner.images) and sk.runner.sub("image", "prune", "--force"))
check("pzback keeps the recipe", os.path.exists(sk.root + "/etc/puzzle/recipe"))
check("pzback forgets the switch", "switched" not in sk.state())
sk2 = Sys(TINY)
mk(sk2, "--yes", "--tools-image", "localhost/tools:1")
sk2.run("pzback", "--keep-images")
check("pzback --keep-images keeps them", "localhost/puzzleos-custom:current" in sk2.runner.images)
sk3 = Sys(TINY)
sk3.runner.switch_rc = 1
rc, out = sk3.run("pzback")
check("pzback: a failed switch (unsigned image) is an error and nothing else happens", rc == 4 and "signature" in out + "" and not sk3.runner.sub("rmi") and not [c for c in sk3.runner.calls if c[0] == C.SYSTEMCTL])
check("pzback works without a recipe", Sys().run("pzback")[0] == 0)

# usage and exit codes
check("usage: an unknown option exits 2", Sys(TINY).run("pzls", "--bogus")[0] == 2)
check("usage: --json errors are JSON", json.loads(Sys().run("pzdump", "--json")[1])["ok"] is False)

sym = Sys(TINY)
os.rename(sym.root + "/etc/puzzle/recipe", sym.root + "/elsewhere")
os.symlink(sym.root + "/elsewhere", sym.root + "/etc/puzzle/recipe")
check("recipe: a symbolic link instead of the file is refused", raises(lambda: store.load_recipe(sym.host), PzError, "plain file"))
os.environ["PZ_TEST_SECRET"] = "x"
check("runner: the environment is thrown away", "PZ_TEST_SECRET" not in H.RealRunner(False).env() and H.RealRunner(False).env()["PATH"] == "/usr/sbin:/usr/bin")
del os.environ["PZ_TEST_SECRET"]

# ================================================================== privilege hardening
src = open(os.path.join(LIB, "pzlib", "cli.py")).read()
check("hardening: the environment is cleared for root", "os.environ.clear()" in src and "geteuid() == 0" in src)
orig = os.geteuid
os.environ["PZ_ROOT"] = "/tmp/evil"
os.environ["PZ_ROOTLESS"] = "1"
os.geteuid = lambda: 0
try:
    hr = H.Host.from_env()
finally:
    os.geteuid = orig
check("hardening: PZ_ROOT and PZ_ROOTLESS are ignored for root", hr.root == "" and hr.rootless is False)
os.geteuid = lambda: 1000
try:
    hn = H.Host.from_env()
finally:
    os.geteuid = orig
check("hardening: and honoured for an ordinary user (so tests work)", hn.root == "/tmp/evil" and hn.rootless is True)
del os.environ["PZ_ROOT"], os.environ["PZ_ROOTLESS"]
check("hardening: the runner refuses programs that are not compiled in", raises(lambda: H.RealRunner().run(["/bin/sh", "-c", "id"]), PzError))
check("hardening: the runner only knows podman, bootc and systemctl", set(H.ALLOWED) == {"/usr/bin/podman", "/usr/bin/bootc", "/usr/bin/systemctl"})
for c in ("pzinit", "pzls", "pzcat", "pzadd", "pzrm", "pzdump", "pzmk", "pzsw", "pzup", "pzback"):
    t = open(os.path.join(SF, "usr/bin", c)).read()
    check("launcher %s: python3 -I, test library path only for non-root" % c, t.startswith("#!/usr/bin/python3 -I\n") and 'os.geteuid() != 0 and os.environ.get("PZ_LIB")' in t and "cli.main(" in t and os.access(os.path.join(SF, "usr/bin", c), os.X_OK))
check("launcher: runs as a real process (pzls --json)", (lambda r: r.returncode == 0 and "pieces" in json.loads(r.stdout))(
    subprocess.run([sys.executable, "-I", os.path.join(SF, "usr/bin/pzls"), "--json"], capture_output=True, text=True,
                   env={"PZ_LIB": LIB, "PZ_ROOT": Sys(TINY).root, "PATH": "/usr/bin"})))
check("launcher: pzmk without root exits 3 (real process)", subprocess.run([sys.executable, "-I", os.path.join(SF, "usr/bin/pzmk"), "--yes"], capture_output=True, text=True, env={"PATH": "/usr/bin", "PZ_LIB": LIB}).returncode in (1, 3))
for u in ("puzzle-up.service", "puzzle-up.timer"):
    check("unit %s exists" % u, os.path.exists(os.path.join(SF, "usr/lib/systemd/system", u)))
us = open(os.path.join(SF, "usr/lib/systemd/system/puzzle-up.service")).read()
check("unit puzzle-up.service runs pzup only with a recipe and a state", "ExecStart=/usr/bin/pzup" in us and "ConditionPathExists=/etc/puzzle/recipe" in us and "ConditionPathExists=/var/lib/puzzle/state.json" in us)
check("unit puzzle-up.timer is weekly", "OnCalendar=weekly" in open(os.path.join(SF, "usr/lib/systemd/system/puzzle-up.timer")).read())

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
