#!/usr/bin/python3
"""pry fork on a fake machine: a real overlay tree, made-up package databases, recorded pz commands. Then the build script
runs for real on a made-up root. Run: python3 tests/pry/test-fork.py"""
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SF = os.path.join(ROOT, "system_files")
sys.path.insert(0, os.path.join(SF, "usr/lib/pry"))
import forklib as F  # noqa: E402
import prylib as P  # noqa: E402

BIN = os.path.join(SF, "usr/bin/pry")
CS = "ab" * 32
BASE = "/sysroot/ostree/deploy/default/deploy/%s.0" % CS
UP = "/sysroot/ostree/deploy/default/backing/%s.0/usr-transient/upper" % CS
T0 = 1797700000
passed, failed = 0, []
tmp = tempfile.mkdtemp()


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
        print("PASS  " + name)
    else:
        failed.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:900]))


def rpm(*pk):
    return "".join("%s\t%s\t0:%s\n" % p for p in pk)


class Box:
    n = 0

    def __init__(self, unlocked="development", custom=False):
        Box.n += 1
        self.d = "%s/w%d" % (tmp, Box.n)
        os.makedirs(self.d + "/fs/etc")
        self.old = [("bash", "x86_64", "5"), ("mesa", "x86_64", "1"), ("kate", "x86_64", "1")]
        self.new = [("bash", "x86_64", "5"), ("mesa", "x86_64", "2"), ("niri", "x86_64", "26"), ("libniri", "x86_64", "26"),
                    ("quickshell", "x86_64", "1"), ("steam", "i686", "1")]
        self.tags = {"FILENAMES": [("niri.x86_64", "/usr/sbin/niri"), ("libniri.x86_64", "/usr/lib64/libniri.so"), ("mesa.x86_64", "/usr/lib64/mesa.so"),
                                   ("kate.x86_64", "/usr/bin/kate"), ("quickshell.x86_64", "/usr/bin/qs"), ("steam.i686", "/usr/bin/steam")],
                     "REQUIRENAME": [("niri.x86_64", "libniri.so.1"), ("quickshell.x86_64", "bash")],
                     "PROVIDENAME": [("niri.x86_64", "niri"), ("libniri.x86_64", "libniri.so.1"), ("quickshell.x86_64", "quickshell")]}
        self.repo = [("niri", "x86_64", "fedora"), ("quickshell", "x86_64", "copr:qs"), ("steam", "i686", "fedora"), ("steam", "x86_64", "fedora")]
        self.verify = ""
        self.recipe = None
        self.w = {"wall": T0, "boottime": 5000, "hostname": "puzzlebox", "free_bytes": 50 << 30, "put": [], "answers": {},
                  "users": {"alice": {"uid": 1000, "gid": 1000, "home": "/home/alice"}},
                  "deployments": [{"booted": True, "staged": False, "pinned": True, "unlocked": unlocked, "checksum": CS, "serial": 0, "osname": "default",
                                   "container-image-reference": "ostree-unverified-image:containers-storage:localhost/puzzleos-custom:current" if custom
                                   else "ostree-image-signed:docker://ghcr.io/wasselnl77-hash/puzzleos:latest"}]}
        for p, t in (("/etc/machine-id", "1484"), ("/proc/sys/kernel/random/boot_id", "b98c"), ("/sys/class/power_supply/AC/type", "Mains"),
                     ("/sys/class/power_supply/AC/online", "1")):
            self.fs(p, t)
        for f in ("bin/kate", "lib64/mesa.so", "bin/tool", "share/foo.conf", "share/gone"):
            self.fs(BASE + "/usr/" + f, "orig")
        self.side = {"whiteouts": [], "opaque": {}, "redirect": {}}
        self.up("bin/niri", "elf"); self.up("lib64/libniri.so", "elf"); self.up("lib64/mesa.so", "new"); self.up("bin/qs", "elf"); self.up("bin/steam", "x")
        self.up("share/rpm/rpmdb.sqlite", "db"); self.up("share/glib-2.0/schemas/gschemas.compiled", "x")
        self.gone("bin/kate")

    def fs(self, p, text):
        full = self.d + "/fs" + p
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)
        return full

    def up(self, rel, text):
        return self.fs(UP + "/" + rel, text)

    def gone(self, rel):
        self.side["whiteouts"].append(self.up(rel, ""))

    def notes(self, *lines):
        self.fs(F.NOTES, "\n".join(lines) + "\n")

    def read(self, p):
        try:
            with open(self.d + "/fs" + p) as f:
                return f.read()
        except OSError:
            return ""

    def run(self, *args, sentence=True, json_=False):
        a = self.w["answers"]
        a.clear()
        a["/usr/bin/rpm --dbpath %s/usr/share/rpm -qa" % BASE] = [0, rpm(*self.old), ""]
        a["/usr/bin/rpm --dbpath /usr/share/rpm -qa"] = [0, rpm(*self.new), ""]
        for t, rows in self.tags.items():
            for db in (BASE + "/usr/share/rpm", "/usr/share/rpm"):
                a["/usr/bin/rpm --dbpath %s -q --qf [%%{=NAME}.%%{=ARCH}\\t%%{%s}" % (db, t)] = [0, "".join("%s\t%s\n" % r for r in rows), ""]
        a["/usr/bin/rpm -V"] = [1 if self.verify else 0, self.verify, ""]
        a["/usr/bin/dnf5 repoquery"] = [0, "".join("%s\t%s\t%s\n" % r for r in self.repo), ""]
        a["/usr/bin/pzdump"] = [0, json.dumps({"recipe": self.recipe}), ""] if self.recipe else [1, '{"ok": false, "error": "there is no recipe"}', ""]
        json.dump(self.w, open(self.d + "/world.json", "w"))
        json.dump(self.side, open(self.d + "/overlay.json", "w"))
        open(self.d + "/calls.log", "w").close()
        day = __import__("time").strftime("%Y-%m-%d", __import__("time").localtime(T0))
        r = subprocess.run([sys.executable, "-I", BIN, *(["--json"] if json_ else []), "fork", *args], capture_output=True, text=True,
                           input="I accept that puzzlebox may break on %s\n" % day if sentence else "no\n",
                           env={"PATH": os.environ["PATH"], "PRY_MOCK": self.d, "PRY_LIB": SF + "/usr/lib/pry", "SUDO_USER": "alice", "SUDO_UID": "1000", "PRY_TTY": "1"})
        self.w = json.load(open(self.d + "/world.json"))
        return r

    def pz(self):
        with open(self.d + "/calls.log") as f:
            return [" ".join(c["argv"][:4]).replace("/usr/bin/", "") for c in map(json.loads, f) if "/pz" in c["argv"][0] and "pzdump" not in c["argv"][0]]

    def fork(self):
        return json.loads(self.read(F.PIECE_DIR + "/" + F.DATA + "/fork.json") or "{}")

    def tar(self):
        with tarfile.open(self.d + "/fs" + F.PIECE_DIR + "/" + F.DATA + "/files.tar") as t:
            return {m.name: (t.extractfile(m).read().decode() if m.isreg() else m.linkname, m.mode) for m in t.getmembers()}


def code(r):
    m = re.search(r"error\[(P\d{4})\]", r.stderr)
    return m.group(1) if m else None


ALL = ["pzinit --desktop plasma --shell", "pzadd forked", "pzmk --yes", "pzsw"]
REPO = "/etc/yum.repos.d/_copr_qs.repo"

b = Box(unlocked="none")
r = b.run()
check("closed system: refused, nothing done", code(r) == "P0802" and not b.pz(), r.stderr)

b = Box()
b.fs(REPO, "[copr:qs]\nenabled=1\n")
r = b.run()
check("first run stops and asks for the reasons", code(r) == "P0712" and "? %s" % REPO in b.read(F.NOTES) and not b.pz(), r.stderr + b.read(F.NOTES))
check("files of packages and generated files are not asked for", b.read(F.NOTES).count("\n? ") == 1, b.read(F.NOTES))
b.notes("keep %s" % REPO)
check("a line without a reason does not count", code(b.run()) == "P0712")
b.notes("drop %s" % REPO)
r = b.run()
check("a package from a repository that stays behind", code(r) == "P0713" and "unreachable: quickshell" in r.stderr, r.stderr)
b.notes("keep %s the bar comes from here" % REPO)
r = b.run(sentence=False)
check("the sentence is needed, and nothing is written before it", code(r) == "P0108" and not b.pz() and not os.path.exists(b.d + "/fs" + F.PIECE_DIR), r.stderr)
r = b.run()
f = b.fork()
check("works: recipe, piece, build, switch", r.returncode == 0 and b.pz() == ALL, r.stderr + str(b.pz()))
check("the last line", r.stdout.rstrip().endswith("you stayed.") and "return while" not in r.stdout, r.stdout)
check("only what was asked for, not what came with it", f["packages"] == ["niri", "steam.i686"], f)
check("own repository: installed after its file is there", f["extra"] == ["quickshell"] and f["repos"] == ["copr:qs"], f)
check("removed packages", f["remove"] == ["kate"], f)
check("another version of a package is named, not taken", "own version: mesa" in r.stderr, r.stderr)
toml = b.read(F.PIECE_DIR + "/piece.toml")
check("piece.toml", 'name = "forked"' in toml and '"niri", "steam.i686"' in toml and 'remove = ["kate"]' in toml, toml)
sys.path.insert(0, SF + "/usr/lib/puzzle/pz")
from pzlib import host as PH, pieces as PP  # noqa: E402
try:
    pc = PP.load_piece(PH.Host(root=b.d + "/fs", is_root=False), F.PIECE_DIR.rsplit("/", 1)[0], "forked", "yours")
    check("the pieces tool accepts it", pc.has_build and pc.has_files and pc.packages == ["niri", "steam.i686"], vars(pc))
except Exception as e:  # noqa: BLE001
    check("the pieces tool accepts it", False, repr(e))

b = Box()
b.repo[1] = ("quickshell", "x86_64", "updates")
b.fs(BASE + "/usr/share/icons/hicolor/x", "x")
for i in range(3):
    b.up("share/icons/My Icons/%d.svg" % i, "svg")
b.up("bin/tool", "patched"); b.up("share/foo.conf", "mine"); b.gone("share/gone")
os.chmod(b.up("bin/own", "#!/bin/sh"), 0o4755)
os.symlink("own", b.d + "/fs" + UP + "/bin/alias")
b.verify = "S.5....T.  c /usr/bin/niri\n.......T.    /usr/bin/qs\n"
r = b.run()
n = b.read(F.NOTES)
check("a new directory is one line, a name with a space in quotes", '? "/usr/share/icons/My Icons/"' in n and "0.svg" not in n, n)
check("a file of a new package, changed afterwards, is asked for", "? /usr/bin/niri" in n and "/usr/bin/qs" not in n, n)
b.notes('keep "/usr/share/icons/My Icons/" my icons', "keep /usr/bin/ my tools", "drop /usr/bin/alias", "force /usr/share/foo.conf mine", "keep /usr/share/gone not wanted")
r = b.run()
f, t = b.fork(), b.tar() if r.returncode == 0 else {}
check("lines for folders, the longest one wins", r.returncode == 0 and "usr/bin/own" in t and "usr/bin/alias" not in t and "usr/share/icons/My Icons/2.svg" in t, r.stderr + str(t))
check("mode is kept, also setuid", t.get("usr/bin/own", (0, 0))[1] == 0o4755, t)
check("deleted files", f.get("deleted") == ["/usr/share/gone"], f)
check("fingerprint for a changed file, not for 'force' or a new one", list(f.get("base", {})) == ["/usr/bin/tool"], f)
first = b

b = Box()
b.repo[1] = ("quickshell", "x86_64", "updates")
b.up("lib/modules/7.3/extra/x.ko", "ko")
b.notes("keep /usr/lib/modules/ my driver")
r = b.run()
check("a kernel module cannot come along", code(r) == "P0712" and "not portable: /usr/lib/modules/7.3/extra/x.ko" in r.stderr, r.stderr)
b.notes("drop /usr/lib/modules/")
b.w["fail"] = {"/usr/bin/pzmk --yes": "the build failed"}
r = b.run()
check("failed build: everything is put back", code(r) == "P0730" and b.pz() == ALL[:3] + ["pzrm forked"] and not os.path.exists(b.d + "/fs" + F.PIECE_DIR), r.stderr + str(b.pz()))
check("failed build: no closing line", "you stayed" not in r.stdout + r.stderr)
b.w["fail"] = {}
r = b.run(json_=True)
doc = json.loads(r.stdout)
check("--json", doc["ok"] and doc["closing"] == "you stayed." and doc["result"]["packages"] == ["niri", "quickshell", "steam.i686"] and not r.stderr.startswith("pry: fork"), r.stdout)

b = Box(); b.notes("what is this")
check("a line it cannot read", code(b.run()) == "P0712" and F.NOTES + ":1" in b.run().stderr)
b = Box(); b.recipe = {"desktop": "tiny", "shell": "bash", "pieces": []}
check("plain Base with the recipe of another desktop: refused", code(b.run()) == "P0802")
b = Box(); b.w["deployments"][0]["pinned"] = False
check("the running system must be pinned", code(b.run()) == "P0207")
b = Box(); b.new = [("bash", "x86_64", "5"), ("mesa", "x86_64", "1"), ("kate", "x86_64", "1")]
for x in ("bin/niri", "lib64/libniri.so", "lib64/mesa.so", "bin/qs", "bin/steam", "bin/kate"):
    os.unlink(b.d + "/fs" + UP + "/" + x)
r = b.run()
check("nothing changed: refused", code(r) == "P0802" and "changes: 0" in r.stderr, r.stderr)

# ---- a fork of a fork
b = Box(custom=True)
shutil.copytree(first.d + "/fs" + F.PIECE_DIR, b.d + "/fs" + F.PIECE_DIR)
b.recipe = {"desktop": "plasma", "shell": "bash", "pieces": ["forked"]}
b.old = [("bash", "x86_64", "5"), ("mesa", "x86_64", "2"), ("niri", "x86_64", "26"), ("quickshell", "x86_64", "1"), ("steam", "i686", "1"), ("libniri", "x86_64", "26")]
b.new = [x for x in b.old if x[0] != "steam"] + [("htop", "x86_64", "3")]
b.repo.append(("htop", "x86_64", "fedora"))
for x in ("bin/niri", "lib64/libniri.so", "lib64/mesa.so", "bin/qs", "bin/kate"):
    os.unlink(b.d + "/fs" + UP + "/" + x)
b.side["whiteouts"] = []; b.gone("bin/steam"); b.fs(BASE + "/usr/bin/steam", "x")
b.up("bin/own", "second"); b.fs(BASE + "/usr/bin/own", "#!/bin/sh")
b.up("bin/tool", "patched again"); b.gone("share/icons/My Icons/0.svg"); b.fs(BASE + "/usr/share/icons/My Icons/0.svg", "svg")
b.notes('keep "/usr/share/icons/My Icons/" my icons', "keep /usr/bin/ my tools", "drop /usr/bin/alias", "force /usr/share/foo.conf mine", "keep /usr/share/gone not wanted")
r = b.run()
g, t = b.fork(), b.tar()
check("fork again: adds to the first one", r.returncode == 0 and b.pz() == ["pzmk --yes", "pzsw"] and g["packages"] == ["htop", "niri", "quickshell"], r.stderr + str(b.pz()) + str(g))
check("fork again: a package that came with the fork is just gone", g["remove"] == ["kate"], g)
check("fork again: new content wins, the rest stays", t["usr/bin/own"][0] == "second" and t["usr/share/foo.conf"][0] == "mine" and "usr/share/icons/My Icons/0.svg" not in t and "usr/share/icons/My Icons/1.svg" in t, t)
check("fork again: the fingerprint of the image stays the first one", g["base"] == first.fork()["base"], g["base"])
b.w["deployments"][0]["unlocked"] = "none"
r = b.run()
check("closed and no new decision: nothing to do", code(r) == "P0802" and "changes: 0" in r.stderr, r.stderr)
b.notes('keep "/usr/share/icons/My Icons/" my icons', "force /usr/bin/tool still mine", "drop /usr/bin/own", "force /usr/share/foo.conf mine")
r = b.run()
check("closed: the notes can change their mind", r.returncode == 0 and b.fork()["base"] == {} and "usr/bin/own" not in b.tar() and "usr/bin/tool" in b.tar(), r.stderr + str(b.fork()))

# ---- the build script, for real, on a made-up root
root = tmp + "/root"
shutil.copytree(first.d + "/fs" + F.PIECE_DIR + "/files", root)
for p, x in (("usr/bin/tool", "orig"), ("usr/share/gone", "x"), ("usr/share/foo.conf", "changed by the image")):
    os.makedirs(os.path.dirname(root + "/" + p), exist_ok=True)
    open(root + "/" + p, "w").write(x)
py = F.BUILD_SH[F.BUILD_SH.index("'PY'\n") + 5:F.BUILD_SH.rindex("PY")].replace('"/usr', '"%s/usr' % root).replace('"/usr/bin/dnf5"', '"false"')
py = py.replace('p = "/" + m.name', 'p = "%s/" + m.name' % root).replace('clear("/" + m.name)', 'clear("%s/" + m.name)' % root).replace('t.extract(m, "/"', 't.extract(m, "%s"' % root)
py = py.replace("digest(p) != h", 'digest("%s" + p) != h' % root).replace('for p in fork["deleted"]:\n    clear(p)', 'for p in fork["deleted"]:\n    clear("%s" + p)' % root)
shutil.copytree(root, root + "2")
r = subprocess.run([sys.executable, "-I", "-c", py], capture_output=True, text=True)
get = lambda p, q=root: open(q + p).read() if os.path.exists(q + p) else None  # noqa: E731
check("build: files in place, deleted ones gone, no leftovers", r.returncode == 0 and get("/usr/bin/tool") == "patched" and get("/usr/share/gone") is None
      and get("/usr/share/foo.conf") == "mine" and not os.path.exists(root + "/usr/lib/pry-fork"), r.stderr)
open(root + "2/usr/bin/tool", "w").write("a newer image")
r = subprocess.run([sys.executable, "-I", "-c", py.replace(root, root + "2")], capture_output=True, text=True)
check("build: stops when the image has changed the same file", r.returncode == 1 and "/usr/bin/tool" in r.stdout and get("/usr/bin/tool", root + "2") == "a newer image", r.stdout + r.stderr)

check("circles give one name", F.wanted([("a", "x86_64"), ("b", "x86_64")], {"a.x86_64": {"b"}, "b.x86_64": {"a"}}, {"a.x86_64": {"a"}, "b.x86_64": {"b"}}, {}) == ["a"])
shutil.rmtree(tmp)
print("\n%d passed, %d failed" % (passed, len(failed)))
sys.exit(1 if failed else 0)
