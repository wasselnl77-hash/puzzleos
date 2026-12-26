#!/usr/bin/python3
"""Tests of `puzzle changes`. No root, no ostree, no rpm: a stub plays them over a small fake disk. Run:
python3 tests/changes/test_changes.py (TEST_SF overrides system_files). Every rule can fail: see negative-control.sh.
SPDX-License-Identifier: Apache-2.0"""
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.environ.get("TEST_SF", os.path.join(ROOT, "system_files"))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(SF, "usr/lib/puzzle/pz"))
from pzlib import changes as X, cli, consts as C, host as H  # noqa: E402

fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="pz-changes-")
HOME = "/var/home/anna"
os.environ["HOME"] = HOME
REF = "ostree-unverified-registry:ghcr.io/wasselnl77-hash/puzzleos:"
T0 = 1_796_000_000
DAY = 86400


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:900]))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


BASE = """kernel 7.3.9-300.fc45
kernel-core 7.3.9-300.fc45
kernel-modules 7.3.9-300.fc45
mesa-dri-drivers 26.3.1-1.fc45
mesa-libGL 26.3.1-1.fc45
pipewire 1.6.1-1.fc45
NetworkManager 1:1.58.1-1.fc45
plasma-workspace 6.8.4-1.fc45
kf6-kcoreaddons 6.33.0-1.fc45
flatpak 1.16-1.fc45
openssl 3.5.1-1.fc45
bash 5.3-1.fc45
libfoo 1.0-1.fc45"""


def tsv(spec, built=T0):
    out = []
    for line in spec.split("\n"):
        if "\t" in line or "-" not in line.partition(" ")[2]:
            out.append(line)
            continue
        name, v = line.split(" ", 1)
        e, v = v.split(":", 1) if ":" in v else ("0", v)
        ver, rel = v.rsplit("-", 1)
        out.append("\t".join((name, e, ver, rel, "x86_64", str(built))))
    return "\n".join(out) + "\n"


def change(spec, **kw):
    """BASE with packages replaced (name="v-r"), removed (None) or added."""
    lines = dict(line.split(" ", 1) for line in spec.split("\n"))
    for k, v in kw.items():
        k = k.replace("_", "-")
        if v is None:
            del lines[k]
        else:
            lines[k] = v
    return "\n".join("%s %s" % kv for kv in lines.items())


class Sys:
    """The fake machine. systems: in boot order, each a dict (pk, day, booted, ...)."""

    def __init__(self, *systems, puzzles=()):
        self.root = tempfile.mkdtemp(dir=tmp)
        self.deps, self.notified, self.calls, self.fail = [], [], [], set()
        for i, s in enumerate(systems):
            c = "%064x" % (s.get("id", i) + 1)
            serial = s.get("serial", 0)    # one checksum may be on the disk twice
            d = self.root + "/sysroot/ostree/deploy/default/deploy/%s.%d" % (c, serial)
            db = d + "/usr/share/rpm"
            if s.get("pk") is not None:
                put(db + "/fake.tsv", tsv(s["pk"], s.get("built", T0)) if s["pk"] else "")
                put(db + "/notes.json", json.dumps(s.get("notes", {})))
            for f, text in s.get("files", {}).items():
                put(d + "/" + f, text)
            for f, name in s.get("apps", {}).items():
                put(d + "/usr/share/applications/%s.desktop" % f, "[Desktop Entry]\nType=Application\nName=%s\n" % name)
            put(d + ".origin", "[origin]\ncontainer-image-reference=%s\n" % s.get("ref", REF + "latest"))
            t = T0 + DAY * s.get("day", 0)
            os.utime(d, (t, t)) if os.path.isdir(d) else (os.makedirs(d), os.utime(d, (t, t)))
            self.deps.append({"checksum": c, "stateroot": "default", "serial": serial, "booted": bool(s.get("booted")),
                              "staged": bool(s.get("staged")), "pinned": bool(s.get("pinned")),
                              "label": s.get("label", "v%d" % s.get("day", 0))})
        for name, ref in puzzles:
            put(self.root + C.PUZZLES_DIR + "/%s/puzzle.json" % name, json.dumps({"name": name, "ref": ref}))

    def run(self, argv, **kw):
        self.calls.append(argv)
        if argv[0] == C.OSTREE and argv[1] == "admin":
            return H.Result(1) if "ostree" in self.fail else H.Result(0, json.dumps({"deployments": self.deps}))
        if argv[0] == C.OSTREE:
            label = next(d["label"] for d in self.deps if d["checksum"] == argv[-1])
            text = '{"config":{"Labels":{"org.opencontainers.image.version":"%s"}}}' % label
            return H.Result(0, '"%s"' % text.replace('"', '\\"'))
        if argv[0] == C.RPM:
            db = argv[2]
            if "-qa" in argv:
                with open(db + "/fake.tsv") as f:
                    return H.Result(1 if "rpm" in self.fail else 0, f.read())
            if "changelog" in self.fail:
                return H.Result(1)
            with open(db + "/notes.json") as f:
                notes = json.load(f)
            names = argv[argv.index("--qf") + 2:]
            return H.Result(0, "".join("\x02%s\n%s" % (n, "".join("%d\x01%s\x03" % tuple(e) for e in notes.get(n, [])))
                                       for n in names))
        if argv[0] == C.NOTIFY:
            if "notify" in self.fail:
                return H.Result(1)
            self.notified.append(argv[-2:])
            return H.Result(0)
        raise AssertionError(argv)

    def cmd(self, *argv, is_root=False, terminal=None):
        out, err = io.StringIO(), io.StringIO()
        os.environ["COLUMNS"] = str(terminal or 40)    # into a pipe (no terminal) it must not matter
        if terminal:
            out.isatty = lambda: True
        h = H.Host(runner=self, root=self.root, is_root=is_root, rootless=not is_root, out=out, inp=io.StringIO())
        real, sys.stderr = sys.stderr, err
        try:
            code = cli.main("puzzle", ["changes"] + list(argv), h)
        except Exception as e:  # noqa
            code = "crashed: %r" % e
        finally:
            sys.stderr = real
        return code, out.getvalue() + err.getvalue()

    def json(self, *argv):
        code, out = self.cmd("--json", *argv)
        try:
            return json.loads(out)
        except ValueError:
            return {"ok": False, "raw": out, "code": code}


def line(out, label):
    m = re.search(r"^  %s +(.*)$" % label, out, re.M)
    return m.group(1) if m else None


NEW = change(BASE, kernel="7.3.10-300.fc45", kernel_core="7.3.10-300.fc45", kernel_modules="7.3.10-300.fc45",
             mesa_dri_drivers="26.3.2-1.fc45", mesa_libGL="26.3.2-1.fc45", bash="5.3-2.fc45", htop="3.4-1.fc45")


def pair(old=BASE, new=NEW, **kw):
    return Sys(dict(pk=new, day=2, booted=True, **kw.get("new_kw", {})), dict(pk=old, day=1, **kw.get("old_kw", {})))


# ---- the report -------------------------------------------------------------------------------------------------------
s = pair(old_kw={"apps": {"a": "Kate", "gone": "Old Tool"}}, new_kw={"apps": {"a": "Kate", "b": "Ark", "c": "Htop"}})
code, out = s.cmd()
check("it runs", code == 0, out)
check("the header names both", "since the update of" in out and "(v1 -> v2)" in out, out)
check("kernel by version only", line(out, "kernel") == "7.3.9 -> 7.3.10", out)
check("graphics by a known name", line(out, "graphics") == "Mesa 26.3.1 -> 26.3.2", out)
check("unchanged groups say so", line(out, "sound") == "no change" and line(out, "network") == "no change", out)
check("programs added and removed by their menu names",
      line(out, "added") == "2 programs: Ark, Htop" and line(out, "removed") == "1 program: Old Tool", out)
check("the rest is a number", "and 2 smaller parts: --all" in out, out)
check("Flatpak apps are named honestly", "flatpak history" in out, out)
check("ends with the hint", out.rstrip().endswith("acting weird? unstick"), out)
check("no package names without --all", "bash" not in out and "mesa-libGL" not in out, out)
code, out = s.cmd("--all")
check("--all lists packages", "bash 5.3-1 -> 5.3-2" in out.replace(".fc45", "") and "+ htop 3.4-1" in out, out)
j = s.json()
check("--json", j["ok"] and j["groups"]["kernel"][0]["new"] == "7.3.10" and j["other_parts"] == 2 and "packages" not in j
      and j["to"]["booted"], j)
check("nothing is changed on the disk", not os.path.exists(s.root + HOME))

s = pair(new=change(BASE, kernel_core="7.3.8-300.fc45", kernel="7.3.8-300.fc45", NetworkManager="2:1.0-1.fc45"))
out = s.cmd()[1]
check("a downgrade is called older", line(out, "kernel") == "7.3.9 -> 7.3.8 (older)", out)
check("an epoch wins over the version", line(out, "network") == "NetworkManager 1:1.58.1 -> 2:1.0", out)
s = pair(new=change(BASE, pipewire="1.6.1-2.fc45", mesa_libGL="26.3.1-2.fc45"))
out = s.cmd()[1]
check("only the release differs: shown", line(out, "sound") == "PipeWire 1.6.1-1 -> 1.6.1-2", out)
check("only a subpackage differs", line(out, "graphics") == "Mesa 26.3.1 (parts changed)", out)
multi = tsv(BASE) + tsv("kernel-core 7.3.10-300.fc45")
s = pair(new=multi.rstrip("\n"))
out = s.cmd()[1]
check("several kernels: the newest counts", line(out, "kernel") == "7.3.9 -> 7.3.10", out)
s = pair(old=multi.rstrip("\n"), new=(tsv(BASE.replace("kernel-core 7.3.9", "kernel-core 7.3.10")) +
                                      tsv("kernel-core 7.3.8-300.fc45")).rstrip("\n"))
out = s.cmd()[1]
check("several kernels: another one changed", line(out, "kernel") == "7.3.10 (parts changed)", out)
for a, b in (("1.0~rc1", "1.0"), ("1.0", "1.0^git1"), ("1.0^git1", "1.0.1"), ("1.9", "1.10"), ("1.0a", "1.0.1"),
             ("2.0", "2.0.1"), ("1.0~rc1", "1.0~rc2"), ("1.0^git1", "1.0A")):
    check("version order %s < %s" % (a, b), X._segments(a, b) == -1 and X._segments(b, a) == 1,
          (X._segments(a, b), X._segments(b, a)))
s = pair(new=change(BASE, iwd="2.12-1.fc45", pipewire=None))
out = s.cmd()[1]
check("new and removed things in a group",
      line(out, "network") == "Wi-Fi 2.12 (new)" and line(out, "sound") == "PipeWire removed", out)
check("a group that is not installed has no line", line(Sys(dict(pk="bash 1-1", day=2, booted=True),
      dict(pk="bash 1-1", day=1)).cmd()[1], "sound") is None)
s = pair(new=BASE, old=BASE)
out = s.cmd()[1]
check("the same packages", "no other packages changed" in out and line(out, "kernel") == "no change", out)

# ---- security: only from change notes written after the replaced package -----------------------------------------
notes = {"openssl": [[T0 + 5 * DAY, "- fix CVE-2026-1111"], [T0 - 50 * DAY, "- fix CVE-2024-2222"]],
         "bash": [[T0 + 5 * DAY, "- rebuild"]]}
up = change(BASE, openssl="3.5.2-1.fc45", bash="5.3-2.fc45")
s = pair(new=up, new_kw={"notes": notes})
out = s.cmd()[1]
check("security holes named in new notes", line(out, "security") == "the change notes name 1 security hole (CVE): --all",
      out)
check("older notes do not count (they may have been trimmed away)", "CVE-2024" not in s.cmd("--all")[1])
check("--all names them", "CVE-2026-1111  openssl" in s.cmd("--all")[1], s.cmd("--all")[1])
check("no notes, no security line", line(pair(new=up).cmd()[1], "security") is None)
s = pair(new=up, new_kw={"notes": notes})
s.fail.add("changelog")
out = s.cmd()[1]
check("unreadable notes: no security line, the rest stays", line(out, "security") is None and "smaller" in out, out)
s = pair(old=up, new=BASE, new_kw={"notes": notes})
check("going back is never called security", line(s.cmd()[1], "security") is None)

# ---- which systems ----------------------------------------------------------------------------------------------------
s = Sys(dict(pk=NEW, day=3, staged=True), dict(pk=BASE, day=2, booted=True), dict(pk=BASE, day=1))
code, out = s.cmd()
check("default: the running one and the one before", "(v1 -> v2)" in out and "waiting for the next start" in out, out)
out = s.cmd("--next")[1]
check("--next: running against waiting", "(v2 -> v3)" in out and line(out, "kernel") == "7.3.9 -> 7.3.10", out)
out = s.cmd("3", "1")[1]
check("any two by number", "from v1 to v3" in out and line(out, "kernel") == "7.3.9 -> 7.3.10", out)
check("one number: against the running one", "from v1 to v2" in s.cmd("3")[1])
out = s.cmd("list")[1]
check("list", "1  v3" in out and "next start" in out and "running" in out, out)
check("list --json", len(s.json("list")["systems"]) == 3)
for argv, text in ((("9",), "no system 9"), (("2", "2"), "same system"), (("1", "2", "3"), "at most two"),
                   (("1", "--next"), "at most two"), (("x",), "no system x"), (("--bogus",), "unrecognized")):
    code, out = s.cmd(*argv)
    check("refused: %s" % " ".join(argv), code == 2 and text in out, (code, out))
code, out = Sys(dict(pk=BASE, booted=True)).cmd()
check("only one system on the disk", code == 0 and "only one version" in out and "waiting" not in out, out)
check("nothing waiting", "Nothing is waiting" in Sys(dict(pk=BASE, booted=True)).cmd("--next")[1])
s = Sys(dict(pk=NEW, day=3, booted=True), dict(pk=BASE, day=1), dict(pk=BASE, day=2))
check("the one that arrived last before, not the next in line", "(v2 -> v3)" in s.cmd()[1], s.cmd()[1])
s = Sys(dict(pk=BASE, day=1, booted=True), dict(pk=NEW, day=2))
check("after going back: compared with the one left", "from v2 to v1" in s.cmd()[1], s.cmd()[1])
MINE = "ostree-image-signed:containers-storage:localhost/puzzleos-custom-tiny:current"
s = Sys(dict(pk=NEW, day=3, booted=True), dict(pk="bash 5.3-1.fc45\nsway 1.11-1.fc45", day=2, ref=MINE, pinned=True),
        dict(pk=BASE, day=1), puzzles=[("tiny", "localhost/puzzleos-custom-tiny:current")])
out = s.cmd()[1]
check("another puzzle in between is skipped", "(v1 -> v3)" in out and "different systems" not in out, out)
out = s.cmd("2", "1")[1]
check("a puzzle with other packages", "different systems" in out and "Sway removed" in out and "KDE Plasma" in out, out)
check("the list names the puzzle", "puzzle tiny, kept" in s.cmd("list")[1], s.cmd("list")[1])
s = Sys(dict(pk=NEW, day=3, booted=True, ref=REF + "testing"), dict(pk=BASE, day=1))
check("another tag is the same system", "since the update" in s.cmd()[1], s.cmd()[1])

# ---- one version twice, what starts next ---------------------------------------------------------------------------
s = Sys(dict(pk=NEW, day=2, staged=True), dict(pk=BASE, day=1, booted=True))
out = s.cmd()[1]
check("a first update waiting: said, although there is nothing before", "only one version" in out
      and "an update is waiting" in out, out)
s = Sys(dict(pk=NEW, day=3, staged=True, id=7, serial=1), dict(pk=NEW, day=2, booted=True, id=7), dict(pk=BASE, day=1))
out = s.cmd()[1]
check("the same version waiting is no update", "since the update" in out and "waiting" not in out
      and "next start" not in out, out)
code, out = s.cmd("--next")
check("--next with the same version: one sentence, no table", code == 0 and "same version" in out
      and "no change" not in out, out)
code, out = s.cmd("1", "2")
check("two numbers of one version", code == 0 and "are the same version" in out and "no change" not in out, out)
check("... also with --json", s.json("1", "2").get("nothing", "").startswith("Systems 1 and 2"), s.json("1", "2"))
s = Sys(dict(pk=BASE, booted=True, day=2, id=7, serial=1), dict(pk=BASE, day=1, id=7))
check("only copies of one version", "only one version" in s.cmd()[1], s.cmd()[1])
s = Sys(dict(pk=BASE, day=1), dict(pk=NEW, day=2, booted=True))
out, nxt = s.cmd()[1], s.cmd("--next")[1]
check("going back at the next start is not called an update", "next start uses a different system" in out
      and "update is waiting" not in out, out)
check("... nor by --next", nxt.startswith("the next start, compared") and "the update of" not in nxt, nxt)
s = Sys(dict(pk=NEW, day=3, ref=MINE), dict(pk=BASE, day=1, booted=True))
check("another puzzle starting next is not an update", "update is waiting" not in s.cmd()[1]
      and "the update of" not in s.cmd("--next")[1], s.cmd()[1])
s = Sys(dict(pk=NEW, day=2, booted=True, label="v7"), dict(pk=BASE, day=1, label="v7"))
check("one version number, two builds: said", "two different builds" in s.cmd()[1], s.cmd()[1])
check("... and only then", "two different builds" not in pair().cmd()[1])

# ---- what a normal person reads ---------------------------------------------------------------------------------------
s = pair(old=change(BASE, firefox="143.0-1.fc45"), new=change(NEW, firefox="144.0-1.fc45"))
out = s.cmd()[1]
check("a browser from the system is named", line(out, "browser") == "Firefox 143.0 -> 144.0", out)
check("kernel, desktop and browser come first", re.findall(r"^  (kernel|desktop|browser|graphics|sound|network) ", out,
      re.M) == ["kernel", "desktop", "browser", "graphics", "sound", "network"], out)
s = pair(new=change(BASE, pipewire="1.6.1-1.fc46"))
check("only the Fedora number differs: still readable", line(s.cmd()[1], "sound") == "PipeWire 1.6.1-1.fc45 -> 1.6.1-1.fc46",
      s.cmd()[1])
both = tsv(BASE).replace("x86_64", "i686", 0) + "libfoo\t0\t1.0\t1.fc45\ti686\t%d" % T0
s = pair(new=both)
check("--all says when only an architecture came", "libfoo 1.0-1.fc45.x86_64 -> 1.0-1.fc45.i686, 1.0-1.fc45.x86_64"
      in s.cmd("--all")[1], s.cmd("--all")[1])
many = {"p%03d" % i: "Program %03d" % i for i in range(300)}
big = BASE + "".join("\nlib%04d 1.0-1.fc45" % i for i in range(3000))
s = pair(old=big, new=big.replace("1.0-1", "1.1-1"), new_kw={"apps": dict(many, z="Kate")}, old_kw={"apps": {"z": "Kate"}})
out = s.cmd()[1]
check("very long lists stay short", len(out.split("\n")) < 30 and "and 296 more" in out and "Program 004" not in out
      and "and 3001 smaller parts" in out, out)
out = s.cmd("--all")[1]
check("--all names every program", "Program 299" in out and "more" not in line(out, "added"), out[:900])
check("--all has every package", out.count(" -> 1.1-1") == 3001, out.count(" -> "))
s = pair(old_kw={"apps": {"old-id": "Dolphin"}}, new_kw={"apps": {"new-id": "Dolphin"}})
out = s.cmd()[1]
check("a renamed menu file is neither added nor removed", line(out, "added") == "none" and line(out, "removed") == "none",
      out)

# ---- narrow terminal, pipe ------------------------------------------------------------------------------------------
s = pair(old_kw={"apps": {"z": "Kate"}},
         new_kw={"apps": {"z": "Kate", "a": "A Program With A Long Name", "b": "Another Long One"}})
for width in (80, 60, 40):
    code, out = s.cmd(terminal=width)
    check("a terminal of %d columns: nothing sticks out" % width, code == 0 and
          max(map(len, out.split("\n"))) <= width and "Another Long" in out.replace("\n", " "), out)
code, out = s.cmd()
check("into a pipe: the full width, whatever COLUMNS says", max(map(len, out.split("\n"))) > 60, out)
s = pair()
rd, wr = os.pipe()
os.close(rd)
gone = os.fdopen(wr, "w")
h = H.Host(runner=s, root=s.root, is_root=False, rootless=True, out=gone, inp=io.StringIO())
try:
    code = cli.main("puzzle", ["changes"], h)
    gone.close()    # what Python does at exit: nothing may be left to fail
except BrokenPipeError:
    code = "broken pipe reached the user"
check("the reader of a pipe goes away: quiet", code == 0, code)

# ---- root, the spare piece -------------------------------------------------------------------------------------------
code, out = pair().cmd(is_root=True)
check("as root it works too", code == 0 and "since the update" in out, out)
code, out = pair().cmd("notice", "off", is_root=True)
check("sudo ... notice: says to leave sudo out", code == 2 and "without sudo" in out, (code, out))
s = pair(old_kw={"files": {"usr/lib/flshbos/init.py": "a", "usr/lib/flshbos/payload/vmlinuz": "1"}},
         new_kw={"files": {"usr/lib/flshbos/init.py": "a", "usr/lib/flshbos/payload/vmlinuz": "2"}})
check("a new build of the spare piece's kernel alone is no change", line(s.cmd()[1], "our programs") == "no change",
      s.cmd()[1])
s = pair(new_kw={"files": {"usr/lib/flshbos/init.py": "b"}}, old_kw={"files": {"usr/lib/flshbos/init.py": "a"}})
check("the spare piece counts", line(s.cmd()[1], "our programs") == "spare piece changed", s.cmd()[1])

# ---- our own programs ---------------------------------------------------------------------------------------------------
s = pair(old_kw={"files": {"usr/lib/unstick/cli.py": "a", "usr/bin/put": "p"}},
         new_kw={"files": {"usr/lib/unstick/cli.py": "b", "usr/bin/put": "p", "usr/bin/flpkg": "f"}})
out = s.cmd()[1]
check("our programs by their files", line(out, "our programs") == "Unstick changed, flpkg (new)", out)
check("no files to compare: no line", line(pair().cmd()[1], "our programs") is None)

# ---- broken, missing and hostile data ---------------------------------------------------------------------------------
for name, s in (("no database", pair(old=None)), ("empty database", pair(old=""))):
    code, out = s.cmd()
    check("%s: an error, never 'no change'" % name, code == 4 and "cannot read the package list of v1" in out
          and "no change" not in out, (code, out))
s = pair()
s.fail.add("rpm")
check("rpm fails: an error", s.cmd()[0] == 4 and s.json()["ok"] is False, s.cmd())
s = pair()
s.fail.add("ostree")
code, out = s.cmd()
check("no ostree: said so", code == 4 and "cannot read the systems" in out, out)
s = pair(new=tsv(NEW) + "garbage line\nx\ty\tz")
check("unreadable entries are counted", "2 entries" in s.cmd()[1], s.cmd()[1])
s = pair(new=change(NEW, mesa_dri_drivers="26\x1b[31m.3-1.fc45") + "\nevil\x1b]0;x\x07 1-1\n--root=/x 2-1",
         old=BASE + "\n--root=/x 1-1",
         new_kw={"apps": {"e": "Bad\x1b[2JName"}, "label": "v\x1b[1m"}, old_kw={"apps": {}})
for argv in ((), ("--all",), ("list",)):
    code, out = s.cmd(*argv)
    check("control characters never reach the terminal (%s)" % " ".join(argv),
          code == 0 and not re.search(r"[\x00-\x09\x0b-\x1f\x7f]", out), (code, repr(out)))
check("an odd package name is never an argument of rpm -q",
      not any("--root=/x" in a or "evil\x1b]0;x\x07" in a for a in s.calls), s.calls)
check("only this command may run rpm and notify-send",
      set(X.runner(False).allowed) == {C.OSTREE, C.RPM, C.NOTIFY} and C.RPM not in H.RealRunner().allowed
      and C.NOTIFY not in H.RealRunner().allowed)
h = H.Host(runner=H.RealRunner(True), root=tmp, is_root=False, rootless=True, out=io.StringIO())
X.main(h, ["_notice"])
check("the real runner is swapped for it", C.RPM in h.runner.allowed)


# ---- the notice -------------------------------------------------------------------------------------------------------
def state(s):
    try:
        with open(s.root + HOME + X.STATE) as f:
            return json.load(f)["told"]
    except OSError:
        return []


s = pair()
code, out = s.cmd("_notice")
check("a notice after an update", code == 0 and not out and len(s.notified) == 1, (out, s.notified))
check("two short lines", s.notified[0][0] == "PuzzleOS was updated" and "kernel, graphics" in s.notified[0][1]
      and "puzzle changes" in s.notified[0][1] and "\n" not in s.notified[0][1], s.notified)
s.cmd("_notice")
check("only once", len(s.notified) == 1 and len(state(s)) == 1, s.notified)
s = pair()
s.cmd("notice", "off")
s.cmd("_notice")
check("switched off: nothing", not s.notified and "is off" in s.cmd("notice")[1], s.notified)
s.cmd("notice", "on")
s.cmd("_notice")
check("switched on again", len(s.notified) == 1 and "is on" in s.cmd("notice")[1], s.notified)
check("a wrong switch word", s.cmd("notice", "maybe")[0] == 2)
s = pair()
s.fail.add("notify")
s.cmd("_notice")
check("not shown: not counted as told", not state(s), state(s))
s.fail.clear()
s.cmd("_notice")
check("told at the next login", len(s.notified) == 1)
s = pair(new=change(BASE, bash="5.3-2.fc45", pipewire="2-1.fc45"))
s.cmd("_notice")
check("small update: quiet, remembered", not s.notified and len(state(s)) == 1, s.notified)
s = pair(new=change(BASE, grub2_common="2-2.fc45"), old=change(BASE, grub2_common="2-1.fc45"))
s.cmd("_notice")
check("a boot loader alone is no kernel change", not s.notified, s.notified)
s = pair(new=change(BASE, plasma_workspace="6.8.5-1.fc45"))
s.cmd("_notice")
check("the desktop counts", len(s.notified) == 1 and "desktop" in s.notified[0][1], s.notified)
for name, s in (("after going back", Sys(dict(pk=NEW, day=2, booted=True), dict(pk=NEW, day=3), dict(pk=BASE, day=1))),
                ("an older version", pair(old=NEW, new=BASE)),
                ("only one system", Sys(dict(pk=BASE, booted=True))),
                ("another puzzle", pair(new_kw={"ref": MINE})),
                ("unreadable data", pair(old=None))):
    code, out = s.cmd("_notice")
    check("no notice: %s" % name, code == 0 and not out and not s.notified, (code, out, s.notified))
s = pair(old=None)
s.cmd("_notice")
check("unreadable data is tried again later", not state(s))
s = pair()
s.fail.add("ostree")
check("not an installed system: quiet", s.cmd("_notice") == (0, ""))
s = pair()
s.cmd("_notice", is_root=True)
check("never as root", not s.notified and not state(s))
s = pair()
put(s.root + HOME + "/.local/state", "a file where a folder should be")
code, out = s.cmd("_notice")
check("it cannot be remembered: not told at every login", code == 0 and not out and not s.notified, (out, s.notified))
s = pair()
put(s.root + HOME + X.STATE, "{\"told\": 5}")
check("a broken state file", s.cmd("_notice")[0] == 0 and len(s.notified) == 1)
with open(os.path.join(SF, "etc/xdg/autostart/puzzle-changes-notice.desktop")) as f:
    entry = f.read()
check("the autostart entry runs the notice", "Exec=/usr/bin/puzzle changes _notice\n" in entry, entry)

# ---- the handbook -----------------------------------------------------------------------------------------------------
with open(os.path.join(ROOT, "docs/manual/ref-changes.md")) as f:
    page = f.read()
missing = [w for w in ("puzzle changes", "--next", "--all", "--json", "list", "notice off", "notice on", X.OFF[1:],
                       X.STATE[1:]) if w not in page]
check("the reference page has every option and file", not missing, missing)

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
