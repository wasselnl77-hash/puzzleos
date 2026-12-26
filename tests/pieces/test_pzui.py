#!/usr/bin/env python3
"""Drives the pzui screens in a pseudo terminal (80x25) and reads what the person would see. Needs pyte:
  distrobox-host-exec ~/puzzleos-work/qs-venv/bin/python tests/pieces/test_pzui.py       (TEST_LIB overrides the code under test)
No root, no podman: a stub plays podman, bootc and ostree. SPDX-License-Identifier: Apache-2.0"""
import curses
import fcntl
import json
import locale
import os
import pty
import re
import select
import shutil
import struct
import sys
import tempfile
import termios
import threading
import time

try:
    import pyte
except ImportError:
    print("NOT RUN  pyte is not installed (see the top of this file)")
    sys.exit(0)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "usr", "lib", "puzzle", "pz"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
sys.path.append(os.path.join(SF, "usr", "lib", "puzzle"))
import pzl10n  # noqa: E402
from pzlib import consts as C, host as H, jobs, puzzles as Z, tui, ui  # noqa: E402

tmp = tempfile.mkdtemp(prefix="pz-ui-")
fails, passes = [], 0
GiB = 1 << 30
BASE_REF, TINY_REF = "ghcr.io/x/puzzleos:t1", "localhost/puzzleos-custom-tiny:current"


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:700]))


class Stub:
    """podman, bootc, ostree and mount, in memory. Every call is appended to calls.log in the fake root."""

    def __init__(self, root, deps, build_rc=0, build_delay=0.0):
        self.root, self.deps, self.build_rc, self.delay = root, deps, build_rc, build_delay
        self.images = set()

    def run(self, argv, stream=False, log=None, stdin=None, timeout=None):
        with open(self.root + "/calls.log", "a") as f:
            f.write(" ".join(argv) + "\n")
        a = argv[1:]
        if argv[0] == C.OSTREE:
            if a[:2] == ["admin", "status"]:
                return H.Result(0, json.dumps({"deployments": [{"checksum": d["cs"] * 64, "index": i, "pinned": d.get("pinned", False)} for i, d in enumerate(self.deps)]}))
            if a[:2] == ["admin", "pin"]:
                self.deps[int(a[-1])]["pinned"] = "--unpin" not in a
            elif a[:2] == ["admin", "set-default"]:
                self.deps.insert(0, self.deps.pop(int(a[-1])))
            elif a[:2] == ["admin", "undeploy"]:
                del self.deps[int(a[-1])]
            elif a[:2] == ["admin", "finalize-staged"]:
                for d in self.deps:
                    d.pop("staged", None)
            return H.Result(0)
        if argv[0] == C.BOOTC and a[:1] == ["status"]:
            def ent(d):
                return {"image": {"image": {"image": d["ref"], "transport": d.get("tr", "registry")}, "timestamp": d.get("time", "2026-12-18T00:00:00Z"),
                                  "imageDigest": "sha256:" + d["cs"] * 64}, "pinned": d.get("pinned", False), "ostree": {"checksum": d["cs"] * 64}}
            st = {"booted": None, "staged": None, "rollback": None, "otherDeployments": []}
            for d in self.deps:
                if d.get("booted"):
                    st["booted"] = ent(d)
                elif d.get("staged"):
                    st["staged"] = ent(d)
                elif st["rollback"] is None:
                    st["rollback"] = ent(d)
                else:
                    st["otherDeployments"].append(ent(d))
            return H.Result(0, json.dumps({"spec": {"image": None}, "status": st}))
        if argv[0] == C.BOOTC:
            self.deps.insert(0, {"cs": "d", "ref": a[-1], "tr": "containers-storage", "staged": True})
            return H.Result(0)
        if argv[0] == C.DNF5:
            if "%{name}\\t%{summary}\\n" in a:
                return H.Result(0, "htop\tInteractive process viewer\nhtop-extra\tMore\n" if "*htop*" in a else "")
            return H.Result(0, "".join(x + "\n" for x in a[a.index("--queryformat") + 2:] if x in ("htop", "btop")))
        if argv[0] == C.FLATPAK:
            return H.Result(1, "", "error: Nothing matches %s in remote flathub" % a[-1]) if a[:1] == ["remote-info"] and a[-1] != "org.gimp.GIMP" else H.Result(0, "")
        if a[:2] == ["image", "exists"]:
            return H.Result(0 if a[2] in self.images else 1)
        if a[:1] == ["pull"]:
            self.images.add(a[-1])
            return H.Result(0)
        if a[:2] == ["image", "inspect"]:
            return H.Result(0, ("sha256:" + "d" * 64 if "{{.Digest}}" in a else str(4 * GiB)) + "\n")
        if a[:1] == ["build"]:
            time.sleep(self.delay)
            if self.build_rc == 0:
                self.images.add(a[a.index("--tag") + 1])
                with open(a[a.index("--iidfile") + 1], "w") as f:
                    f.write("sha256:" + "b" * 64)
            if log:
                log.write("STEP 1/2\n")
            return H.Result(self.build_rc)
        if a[:1] == ["tag"]:
            self.images.add(a[2])
        return H.Result(0)


PLASMA = "recipe 1\ndesktop plasma\nshell bash\n"


def scene(deps=None, build_rc=0, delay=0.0, recipe=PLASMA, boot_kb=2 << 30):
    root = tempfile.mkdtemp(dir=tmp)
    os.makedirs(root + "/etc/puzzle")
    os.makedirs(root + "/usr/share/puzzle")
    shutil.copytree(os.path.join(SF, "usr/share/puzzle/pieces"), root + "/usr/share/puzzle/pieces")
    os.makedirs(root + C.BLS_DIR)
    os.makedirs(root + "/boot/grub2")
    open(root + C.CUSTOM_CFG, "w").write("set foo=1\n")
    if recipe:
        open(root + "/etc/puzzle/recipe", "w").write(recipe)
    deps = deps if deps is not None else [{"cs": "1", "ref": BASE_REF, "booted": True, "pinned": True},
                                          {"cs": "2", "ref": TINY_REF, "tr": "containers-storage", "pinned": True, "time": "2026-11-01T00:00:00Z"}]
    for i, d in enumerate(deps):
        os.makedirs("%s/ostree/boot.1/default/b%d" % (root, i))
        os.symlink("../../../deploy/default/deploy/%s.0" % (d["cs"] * 64), "%s/ostree/boot.1/default/b%d/0" % (root, i))
        open("%s/%s/ostree-%d.conf" % (root, C.BLS_DIR, len(deps) - i), "w").write(
            "title PuzzleOS x\nversion 1\nlinux /boot/ostree/default-%s/vmlinuz-1\ninitrd /boot/ostree/default-%s/initramfs-1.img\n"
            "options root=UUID=x rw ostree=/ostree/boot.1/default/b%d/0\n" % (d["cs"] * 64, d["cs"] * 64, i))
    stub = Stub(root, deps, build_rc, delay)
    host = H.Host(runner=stub, root=root, is_root=False, rootless=True, interactive=False,
                  free=lambda p: (1 << 30) if p == C.BOOT else 100 * GiB)
    for n, ref, tr in (("base", BASE_REF, "registry"), ("tiny", TINY_REF, "containers-storage")):
        if any(d["ref"] == ref for d in deps):
            Z.save_info(host, {"name": n, "ref": ref, "transport": tr, "kept": True})
    return root, host


class Term:
    def __init__(self, root, host, first=None, lang="C.UTF-8"):
        self.root, self.host = root, host
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.environ.update(TERM="linux", ESCDELAY="25", LANG=lang)
            for k in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"):
                os.environ.pop(k, None)
            pzl10n.use()
            locale.setlocale(locale.LC_CTYPE, "C.UTF-8")
            threads = []

            def spawn(name, kind):
                h = H.Host(runner=host.runner, root=root, is_root=False, rootless=True, interactive=False, free=host._free)
                t = threading.Thread(target=jobs.work, args=(h, name, kind, open(root + jobs.log_path(name), "a", buffering=1)), daemon=True)
                t.start()
                threads.append(t)

            def run(scr):
                ui.App(tui.UI(scr), host, spawn=spawn).main(first)
            try:
                curses.wrapper(run)
                code = 0
            except BaseException as e:  # noqa
                sys.stderr.write("CRASH %r\n" % e)
                code = 7
            for t in threads:
                t.join(30)
            os._exit(code)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 25, 80, 0, 0))
        self.scr = pyte.Screen(80, 25)
        self.st = pyte.ByteStream(self.scr)
        self.pump(1.2)

    def pump(self, t=0.5):
        end = time.time() + t
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    self.st.feed(os.read(self.fd, 65536))
                except OSError:
                    return

    def text(self):
        return "\n".join(l.rstrip() for l in self.scr.display)

    def key(self, k, t=0.35):
        os.write(self.fd, {"E": b"\r", "D": b"\x1b[B", "U": b"\x1b[A", "ESC": b"\x1b"}.get(k, k.encode()))
        self.pump(t)

    def type(self, s):
        for ch in s:
            self.key(ch, 0.05)
        self.pump(0.2)

    def wait(self, needle, t=25):
        end = time.time() + t
        while time.time() < end:
            self.pump(0.3)
            if needle in self.text():
                return True
        return False

    def shot(self, name):
        shots = os.environ.get("SHOTS")
        if shots:
            os.makedirs(shots, exist_ok=True)
            open(os.path.join(shots, name + ".txt"), "w").write(self.text())

    def end(self):
        try:
            _, status = os.waitpid(self.pid, os.WNOHANG)
            if status == 0 and _ == 0:
                time.sleep(0.5)
                _, status = os.waitpid(self.pid, os.WNOHANG)
        except ChildProcessError:
            status = 0
        try:
            os.kill(self.pid, 9)
        except OSError:
            pass
        return status


def calls(root):
    try:
        return open(root + "/calls.log").read()
    except OSError:
        return ""


# ---------------------------------------------------------------- the list
root, host = scene()
t = Term(root, host)
tx = t.text()
check("list: every puzzle with its running and default state and age", "Your puzzles" in tx and "base" in tx and "running" in tx and "starts first" in tx
      and "tiny" in tx and "days" in tx, tx)
check("list: New puzzle and the boot menu time are there", "New puzzle" in tx and "Boot menu: starts the first puzzle at once" in tx, tx)
check("list: fits 80x25 and has the purple frame", all(len(l) <= 80 for l in t.scr.display) and any(c.fg == "magenta" or c.bg == "magenta" for row in t.scr.buffer.values() for c in row.values()))
t.shot("list")
check("list: update ready is shown only when it is known", "update ready" not in tx)
t.key("ESC")
check("list: Esc leaves, exit 0", t.end() == 0)

# ---------------------------------------------------------------- manage
root, host = scene()
t = Term(root, host)
t.key("D")
t.key("E")
tx = t.text()
check("manage: the actions of one puzzle", all(w in tx for w in ("Start it by default", "Rename", "Change pieces", "Update", "Export its recipe", "Import a recipe", "Remove")), tx)
t.shot("manage")
t.key("D"); t.key("D"); t.key("D"); t.key("E")
tx = t.text()
check("manage: update of a puzzle that is not running says why", "updated while it is running" in tx and "start 'tiny'" in tx, tx)
t.key("E")
t.key("U"); t.key("U"); t.key("E")
t.key("\x15"); t.type("Light (work)"); t.key("E", 1.0)
check("manage: rename shows the new title and the boot entry has it", "Light (work)" in t.text()
      and "title PuzzleOS Light (work)" in open(root + C.BLS_DIR + "/ostree-1.conf").read() + open(root + C.BLS_DIR + "/ostree-2.conf").read(), t.text())
t.key("U"); t.key("E")
check("manage: start by default tells ostree", "set-default 1" in calls(root), calls(root))
t.key("ESC"); t.key("ESC")
check("manage: Esc goes back to the list and leaves", t.end() == 0)

root, host = scene()
t = Term(root, host)
t.key("E")
for _ in range(7):
    t.key("D", 0.1)
t.key("E")
tx = t.text()
check("remove: the running puzzle is refused with the reason", "is running" in tx and "Start another puzzle first" in tx, tx)
t.key("E")
t.key("ESC"); t.key("D"); t.key("E")
for _ in range(7):
    t.key("D", 0.1)
t.key("E")
tx = t.text()
check("remove: it asks first, and the default answer is no", "Remove 'tiny'?" in tx and "> No, keep it" in tx, tx)
t.shot("remove-ask")
t.key("E")
check("remove: answering no keeps it", os.path.exists(root + Z.pdir("tiny")) and "undeploy" not in calls(root))
t.key("E") if False else None
for _ in range(7):
    t.key("D", 0.1)
t.key("E"); t.key("D"); t.key("E", 1.0)
check("remove: yes removes it (unpin, undeploy, files)", "undeploy" in calls(root) and not os.path.exists(root + Z.pdir("tiny")), calls(root))
t.key("E")
tx = t.text()
check("remove: the list no longer has it", "tiny" not in tx and "base" in tx, tx)
t.key("U")
t.key("E")
for _ in range(7):
    t.key("D", 0.1)
t.key("E")
check("remove: the last puzzle cannot be removed", "only puzzle" in t.text() or "is running" in t.text(), t.text())
t.end()

# ---------------------------------------------------------------- waiting time
root, host = scene()
t = Term(root, host)
t.key("D"); t.key("D"); t.key("D"); t.key("D"); t.key("E")
check("waiting time: the choices", "Hidden" in t.text() and "10 seconds" in t.text(), t.text())
t.key("D"); t.key("D"); t.key("E", 1.0)
cfg = open(root + C.CUSTOM_CFG).read()
check("waiting time: written to the boot menu, entries there", "set timeout=10" in cfg and "set timeout_style=menu" in cfg and 'menuentry "Manage puzzles"' in cfg, cfg)
check("waiting time: the list shows it", "waits 10 seconds" in t.text(), t.text())
t.end()

# ---------------------------------------------------------------- new puzzle
root, host = scene(delay=2.0)
t = Term(root, host, first="new")
check("new: starts at the name", "Name of the new puzzle" in t.text() and "step 1 of 6" in t.text(), t.text())
t.shot("new-name")
t.type("Bad Name"); t.key("E")
check("new: a bad name is explained in one sentence", "Small letters, digits and -" in t.text(), t.text())
t.key("\x15")
t.type("games"); t.key("E")
check("new: desktop choice, plasma first", "Which desktop?" in t.text() and "> plasma" in t.text(), t.text())
t.key("D"); t.key("ESC")
check("new: Esc goes back one step", "Name of the new puzzle" in t.text(), t.text())
t.key("E")
for _ in range(20):
    if "> xfce" in t.text():
        break
    t.key("D")
t.key("E")
check("new: xfce asks for the look, still step 2", "How should xfce look?" in t.text() and "as it comes" in t.text() and "step 2 of 6" in t.text(), t.text())
t.shot("new-look")
t.key("E")
check("new: the shell comes after the look", "Which shell?" in t.text() and "step 3 of 6" in t.text(), t.text())
t.key("ESC")
check("new: Esc on the shell goes back to the look", "How should xfce look?" in t.text(), t.text())
t.key("ESC")
for _ in range(20):
    if "> plasma" in t.text():
        break
    t.key("U")
t.key("E")
check("new: shell choice, plasma has no look question", "Which shell?" in t.text() and "step 3 of 6" in t.text(), t.text())
t.key("ESC")
check("new: Esc skips the look question of plasma", "Which desktop?" in t.text(), t.text())
t.key("E")
t.key("E")
check("new: extras are checkboxes", "Extras" in t.text() and "[ ]" in t.text() and "look " not in t.text(), t.text())
t.shot("new-extras")
t.key(" "); t.key("E")
check("new: 'Anything else?' asks for names", "Anything else?" in t.text() and "step 5 of 6" in t.text(), t.text())
t.shot("new-else")
t.type("htop nosuch org.no.Such"); t.key("E")
check("new: unknown names are named and asked again", "Not found: nosuch, org.no.Such" in t.text() and "Anything else?" in t.text(), t.text())
t.key("\x15"); t.type("?htop"); t.key("E")
check("new: a search shows names with one line each", "package htop  Interactive process viewer" in t.text(), t.text())
t.key("E")
t.key("\x15"); t.type("htop org.gimp.GIMP"); t.key("E", 1.0)
tx = t.text()
check("new: the summary has the choices, download and space", "Ready to make 'games'" in tx and "Desktop:  plasma" in tx and "Programs: htop org.gimp.GIMP" in tx and "Download: about" in tx and "Disk space: about" in tx, tx)
t.shot("new-summary")
t.key("E", 0.3)
check("new: the build is shown with a bar", t.wait("Working on 'games'", 5) and "%" in t.text(), t.text())
t.shot("new-progress")
check("new: the recipe is its own file, the running recipe is untouched", open(root + "/etc/puzzle/recipe").read() == PLASMA
      and "desktop plasma" in open(root + Z.pdir("games") + "/recipe").read())
ok = t.wait("It is in the boot menu now", 40)
t.shot("new-done")
check("new: it ends with 'It is in the boot menu now'", ok, t.text())
c = calls(root)
check("new: built for that name, staged, put in the menu, the old default stays first",
      "podman build" in c and "--tag localhost/puzzleos-custom-games:next" in c and "finalize-staged" in c and "admin pin" in c and "set-default" in c, c)
t.key("E")
check("new: the list now has it", "games" in t.text(), t.text())
t.key("ESC")
check("new: leaves cleanly", t.end() == 0)

root, host = scene(build_rc=1)
t = Term(root, host, first="new")
t.type("games"); t.key("E"); t.key("E"); t.key("E"); t.key("E"); t.key("E"); t.key("E", 0.5)
check("new failing: it says it did not work and nothing changed", t.wait("It did not work", 40) and "Nothing was" in t.text(), t.text())
t.shot("new-failed")
t.key("E")
check("new failing: no recipe, no files, no puzzle left", not os.path.exists(root + Z.pdir("games")) and "games" not in t.text(), t.text())
check("new failing: nothing was staged", "finalize-staged" not in calls(root) and "bootc switch" not in calls(root))
t.end()

root, host = scene()
host._free = lambda p: (100 << 20) if p == C.BOOT else 100 * GiB
t = Term(root, host, first="new")
check("new: a full /boot is explained before anything is asked", "No room for another puzzle" in t.text() and "/boot" in t.text(), t.text())
t.end()

# ---------------------------------------------------------------- change pieces and export
root, host = scene()
t = Term(root, host)
t.key("E"); t.key("D"); t.key("D"); t.key("E")
check("change: the running puzzle with a recipe starts from its desktop", "Which desktop?" in t.text(), t.text())
t.key("E"); t.key("E")
t.key(" "); t.key("E"); t.key("E", 1.0)
check("change: the summary says when it starts", "Rebuild 'base'?" in t.text() and "after the next restart" in t.text(), t.text())
t.key("ESC") if False else None
t.key("D"); t.key("E")
check("change: Cancel changes nothing", open(root + "/etc/puzzle/recipe").read() == PLASMA, open(root + "/etc/puzzle/recipe").read())
t.end()

root, host = scene(recipe=None)
t = Term(root, host)
t.key("E"); t.key("D"); t.key("D"); t.key("E")
check("change: plain Base has no recipe and says so", "plain PuzzleOS Base" in t.text(), t.text())
t.end()

root, host = scene()
os.makedirs(root + "/home")
t = Term(root, host)
t.key("E")
for _ in range(4):
    t.key("D", 0.1)
t.key("E")
check("export: asks where", "Export the recipe" in t.text(), t.text())
t.key("\x15"); t.type("/home/b.recipe"); t.key("E", 0.8)
check("export: the file is the recipe", os.path.exists(root + "/home/b.recipe") and open(root + "/home/b.recipe").read() == PLASMA)
t.key("E")
t.key("D"); t.key("D"); t.key("D"); t.key("D"); t.key("E") if False else None
t.end()

# ---------------------------------------------------------------- share a puzzle, get a shared one
def through(t, needle):
    for _ in range(8):
        if needle in t.text():
            break
        t.key("E")


root, host = scene()
os.makedirs(root + "/home")
t = Term(root, host)
check("share: the list offers to get a shared puzzle", "Get a shared puzzle" in t.text(), t.text())
t.key("E")
for _ in range(6):
    t.key("D", 0.1)
t.key("E")
check("share: asks for the name in the file", "name written into the file" in t.text() and "> base" in t.text(), t.text())
t.key("E"); t.type("For my friend"); t.key("E")
check("share: the whole file is on the screen first", "puzzleos-share 1" in t.text() and "| desktop plasma" in t.text(), t.text())
t.shot("share-read")
through(t, "Save the file")
t.key("\x15"); t.type("/home/b.puzzle"); t.key("E", 0.8)
check("share: saved where asked", os.path.exists(root + "/home/b.puzzle") and "description For my friend" in open(root + "/home/b.puzzle").read(), t.text())
t.end()

open(root + "/home/g.puzzle", "w").write("puzzleos-share 1\nname games\nrecipe 1\ndesktop tiny\nshell bash\npackage openssh-server\n")
for answer in ("no", "yes"):
    t = Term(root, host)
    t.key("D"); t.key("D"); t.key("D"); t.key("E")
    t.type(root + "/home/g.puzzle"); t.key("E", 0.8)
    check("get (%s): the file is shown first" % answer, "| package openssh-server" in t.text() and "Save it as" not in t.text(), t.text())
    t.shot("get-read")
    seen = t.text()
    for _ in range(8):
        if "Save it as" in t.text():
            break
        t.key("E")
        seen += t.text()
    check("get (%s): the warning and the honest sentence were on the screen" % answer,
          "can let other computers connect" in seen and "can still do damage" in seen, seen)
    check("get (%s): the default answer is no" % answer, "> No, do not save it" in t.text(), t.text())
    if answer == "no":
        t.key("E")
        check("get: no saves nothing", not os.path.exists(root + Z.pdir("games")) and "Your puzzles" in t.text(), t.text())
    else:
        t.key("D"); t.key("E", 1.0)
        check("get: yes saves the recipe and names the next command",
              os.path.exists(root + Z.pdir("games") + "/recipe") and "not built yet" in t.text(), t.text())
        check("get: nothing was built", "podman build" not in calls(root) and "podman pull" not in calls(root), calls(root))
        t.shot("get-saved")
    t.end()

open(root + Z.pdir("games") + "/recipe", "w").write("recipe 1\ndesktop tiny\nshell bash\npackage htop\n")   # the stub knows htop only
t = Term(root, host)
check("saved: the list shows it as not built yet", "games" in t.text() and "not built yet" in t.text(), t.text())
t.key("D"); t.key("D"); t.key("E")
check("saved: it offers to build or remove", "Build it now" in t.text() and "Remove it" in t.text(), t.text())
t.key("E")
check("saved: the summary first", "Ready to make 'games'" in t.text() and "Desktop:  tiny" in t.text(), t.text())
t.shot("saved-summary")
t.key("E", 0.3)
check("saved: built with a bar, then in the boot menu", t.wait("It is in the boot menu now", 40), t.text())
c = calls(root)
check("saved: built under its name and staged", "--tag localhost/puzzleos-custom-games:next" in c and "finalize-staged" in c, c)
t.key("E")
check("saved: no longer 'not built yet'", "games" in t.text() and "not built yet" not in t.text(), t.text())
t.end()

for rc_build, label in ((1, "failed"), (0, "removed")):
    root, host = scene(build_rc=rc_build)
    Z.save_info(host, {"name": "got", "ref": C.IMAGE + "-got:current", "transport": "containers-storage", "kept": False, "own_recipe": True})
    open(root + Z.pdir("got") + "/recipe", "w").write(PLASMA)
    t = Term(root, host)
    t.key("D"); t.key("D"); t.key("E")
    if rc_build:
        t.key("E"); t.key("E", 0.5)
        check("saved, failing build: it says so", t.wait("It did not work", 40), t.text())
        t.key("E")
        check("saved, failing build: the recipe stays", os.path.exists(root + Z.pdir("got") + "/recipe") and "not built yet" in t.text(), t.text())
    else:
        t.key("D"); t.key("E"); t.key("D"); t.key("E", 1.0)
        check("saved: remove asks and removes", not os.path.exists(root + Z.pdir("got")) and "got" not in t.text(), t.text())
    t.end()

# ---------------------------------------------------------------- German
os.environ["PUZZLEOS_LOCALE_DIR"] = os.path.join(tmp, "locale")
for name in ("de",):
    path = os.path.join(tmp, "locale", name, "LC_MESSAGES", "puzzleos.mo")
    os.makedirs(os.path.dirname(path))
    open(path, "wb").write(pzl10n.mo_bytes(pzl10n.read_po(os.path.join(SF, "usr/share/puzzleos/po", name + ".po"))))
root, host = scene()
t = Term(root, host, lang="de_DE.UTF-8")
seen = []


def german(what, *words):
    tx = t.text()
    seen.append(tx)
    t.shot("de-" + what)
    check("German: " + what, all(w in tx for w in words), tx)


german("list", "Deine Puzzles", "l\u00e4uft, startet zuerst", "Tage", "Neues Puzzle", "Bootmen\u00fc: startet das erste Puzzle sofort", "Esc: verlassen")
t.key("D"); t.key("E")
german("manage", "Von allein starten lassen", "Teile \u00e4ndern", "pers\u00f6nlichen Ordner")
t.key("ESC"); t.key("n")
german("name", "Name des neuen Puzzles", "Schritt 1 von 6")
t.type("spiele"); t.key("E")
german("desktop", "Welcher Desktop?", "KDE Plasma, das normale PuzzleOS", "Schritt 2 von 6")
for _ in range(20):
    if "> xfce" in t.text():
        break
    t.key("D")
t.key("E")
german("look", "Wie soll xfce aussehen?", "PuzzleOS-Look", "wie geliefert")
t.key("E")
german("shell", "Welche Shell?", "bash, die \u00fcbliche")
t.key("E")
german("extras", "ankreuzen", "Drucker und Scanner")
t.key("E")
german("more", "Noch etwas?", "Leer lassen")
t.key("E", 1.5)
german("ready", "'spiele' kann gebaut werden", "Jetzt bauen", "Download: etwa", "15 bis 40 Minuten")
t.key("ESC"); t.key("ESC"); t.key("ESC"); t.key("ESC"); t.key("ESC"); t.key("ESC"); t.key("ESC")
check("German: no English is left on these screens", not re.search(r"\b(the|your|you|puzzle is|step|choose|Extras: +none|with|and)\b", "\n".join(seen)),
      re.findall(r".*\b(?:the|your|you|step|choose|with|and)\b.*", "\n".join(seen)))
t.end()

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
