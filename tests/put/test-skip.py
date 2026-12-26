#!/usr/bin/python3
"""put skip / put unskip: nothing may be lost, whatever happens. SPDX-License-Identifier: Apache-2.0

Run: python3 tests/put/test-skip.py                    fake subvolumes, any file system
     PUT_BTRFS_DIR=DIR python3 tests/put/test-skip.py  also for real, with files made inside DIR (on btrfs, no root)
TEST_LIB / TEST_LIBEXEC / TEST_BIN override the code under test."""
import contextlib
import fcntl
import json
import os
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files", "usr")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "lib", "put"))
LIBEXEC = os.environ.get("TEST_LIBEXEC", os.path.join(SF, "libexec", "put"))
BIN = os.environ.get("TEST_BIN", os.path.join(SF, "bin", "put"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
import putlib as P  # noqa: E402
import skiplib as S  # noqa: E402

fails, passes, mode = [], 0, "fake"


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append("%s: %s" % (mode, name))
        print("FAIL  %s: %s  %s" % (mode, name, str(detail)[:600]))
        if os.environ.get("PUT_STOP"):   # the negative control needs only the first one
            sys.exit(1)


def remove(path):
    """Also removes subvolumes and snapshots (empty, then rmdir) and read-only folders."""
    if os.path.isdir(path) and not os.path.islink(path):
        os.chmod(path, 0o700)
        for n in os.listdir(path):
            remove(os.path.join(path, n))
        os.rmdir(path)
    elif os.path.lexists(path):
        os.unlink(path)


def picture(root):
    """Everything about a folder that has to survive, told without the code under test."""
    out, inodes = {}, {}

    def one(path, rel):
        st = os.lstat(path)
        kind = stat.S_IFMT(st.st_mode)
        xattrs = {n: os.getxattr(path, n, follow_symlinks=False) for n in os.listxattr(path, follow_symlinks=False)
                  if n != "user.put.skip"}
        row = [kind, stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid, st.st_mtime_ns, sorted(xattrs.items())]
        if kind == stat.S_IFLNK:
            row.append(os.readlink(path))
        if kind == stat.S_IFREG:
            with open(path, "rb") as f:
                row.append(f.read())
        if kind != stat.S_IFDIR:
            row.append(inodes.setdefault(st.st_ino, rel))   # hard links stay one file
        out[rel] = row
        if kind == stat.S_IFDIR:
            for n in sorted(os.listdir(path)):
                one(os.path.join(path, n), rel + "/" + n)
    one(root, ".")
    return out


class Env:
    count = 0

    def __init__(self, base):
        Env.count += 1
        self.d = os.path.join(base, "e%d" % Env.count)
        os.makedirs(os.path.join(self.d, "bin"))
        self.sub = os.path.join(self.d, "home")
        self.home = os.path.join(self.sub, "alice")
        self.os = {"PUT_MOCK": self.d, "PUT_MOCK_REAL": "1" if mode == "btrfs" else "0", "PUT_LIB": LIB,
                   "PUT_LIBEXEC": LIBEXEC, "HOME": self.home, "XDG_STATE_HOME": os.path.join(self.d, "state"),
                   "PATH": os.path.join(self.d, "bin") + ":/usr/bin:/bin"}
        if mode == "btrfs":
            fd = os.open(self.d, os.O_RDONLY)
            fcntl.ioctl(fd, S.SUBVOL_CREATE, bytearray(struct.pack("q4088s", 0, b"home")), True)
            os.close(fd)
        os.makedirs(self.home)
        self.games = os.path.join(self.home, "Games")
        self.other = os.path.join(self.home, ".Games.put-skip")

    @contextlib.contextmanager
    def inside(self):
        """Call the library itself, with this fake system."""
        old = dict(os.environ)
        os.environ.update(self.os)
        try:
            yield
        finally:
            os.environ.clear()
            os.environ.update(old)

    def put(self, *args, text=None, pre=None):
        cmd = [sys.executable, "-I", "-B", BIN] + list(args)
        if pre:   # the program with one function of skiplib replaced
            code = ("import os, signal, sys, runpy\nsys.path.insert(0, %r)\nimport skiplib as S\n%s\n"
                    "sys.argv = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (LIB, pre, [BIN] + list(args), BIN))
            cmd = [sys.executable, "-I", "-B", "-c", code]
        p = subprocess.run(cmd, env=self.os, input=text or "", capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr

    def write(self, rel, data="x", mode_=None, mtime=1700000000):
        p = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        os.utime(p, ns=(mtime * 10**9, mtime * 10**9 + 123456789))
        if mode_ is not None:
            os.chmod(p, mode_)
        return p

    def games_tree(self):
        g = self.games
        self.write("Games/save.dat", "level 3")
        self.write("Games/big.bin", os.urandom(300000))
        self.write("Games/empty", "")
        self.write("Games/run.sh", "#!/bin/sh\n", 0o755)
        self.write("Games/frozen", "read only", 0o400)
        self.write("Games/a b/ü 'q'\n.txt", "odd name")
        self.write("Games/locked/inner", "in a read-only folder")
        os.setxattr(g + "/save.dat", "user.note", b"mine")
        os.setxattr(g + "/a b", "user.colour", b"purple")
        os.symlink("save.dat", g + "/link")
        os.symlink("/nowhere/at/all", g + "/dangling")
        os.symlink("../outside.txt", g + "/out")
        self.write("outside.txt", "not to be touched")
        os.link(g + "/big.bin", g + "/a b/same")
        os.mkfifo(g + "/pipe", 0o640)
        os.chmod(g + "/locked", 0o555)
        os.chmod(g, 0o750)
        for d in ("locked", "a b", ""):
            os.utime(os.path.join(g, d), ns=(10**18, 10**18 + d.__len__()))
        return picture(g)

    def left_out(self, path=None):
        with self.inside():
            return P.left_out_dir(os.lstat(path or self.games))

    def snapshot(self):
        if mode != "btrfs":
            rc, out, err = self.put("snap", "t", "--json")
            assert rc == 0, out + err
            return json.loads(out)["number"]
        pd = os.path.join(self.sub, ".put")
        os.makedirs(pd, exist_ok=True)
        n = len([x for x in os.listdir(pd) if x.endswith(".json")]) + 1
        src, dst = os.open(self.sub, os.O_RDONLY), os.open(pd, os.O_RDONLY)
        # writable, unlike Put's own: a read-only one could not be removed again without root
        fcntl.ioctl(dst, 0x50009417, bytearray(struct.pack("qQQ32x4040s", src, 0, 0, str(n).encode())), True)
        os.close(src)
        os.close(dst)
        with open(os.path.join(pd, "%d.json" % n), "w") as f:
            json.dump({"number": n, "epoch": int(time.time()) + n, "date": "2026-12-26T12:00:00+00:00", "kind": "manual",
                       "reason": "t"}, f)
        return n


def refused(e, what, words, before=None, path=None, code=1):
    if before is None:
        before = picture(e.games) if os.path.isdir(e.games) else {}
    rc, out, err = e.put("skip", path or e.games, "--yes")
    check(what + ": refused and says why", rc == code and all(w in err for w in words), (rc, out, err))
    if before:
        check(what + ": nothing changed", picture(e.games) == before and not os.path.lexists(e.other)
              and not e.left_out(), os.listdir(e.home))


# ---------------------------------------------------------------------------------------------------------------
def t_there_and_back(base):
    e = Env(base)
    before = e.games_tree()
    rc, out, err = e.put("skip", "~/Games", "--yes")
    check("skip: works", rc == 0 and "is left out of Put now" in out, (rc, out, err))
    check("skip: the folder is a subvolume of its own", e.left_out())
    check("skip: everything is as before (names, content, times, modes, attributes, links)", picture(e.games) == before,
          [k for k in before if picture(e.games).get(k) != before[k]])
    check("skip: no half copy or old copy stays", sorted(os.listdir(e.home)) == ["Games", "outside.txt"], os.listdir(e.home))
    check("skip: the mark of a copy is gone", "user.put.skip" not in os.listxattr(e.games))
    check("skip: what a link points to is untouched", open(os.path.join(e.home, "outside.txt")).read() == "not to be touched")
    rc, out, err = e.put("skip", e.games, "--yes")
    check("skip twice: says so, changes nothing", rc == 0 and "already left out" in out, (rc, out, err))
    rc, out, err = e.put("skip", e.games + "/a b", "--yes")
    check("skip inside a skipped folder: says so", rc == 1 and "already left out" in err, (rc, out, err))
    rc, out, err = e.put("unskip", e.games + "/a b", "--yes")
    check("unskip inside a skipped folder: names the outer one", rc == 1 and "left out as a whole" in err, (rc, out, err))
    rc, out, err = e.put("skip", "--list")
    check("list: names it", rc == 0 and out.split("\n")[:2] == ["Left out of Put:", "  Games"], (rc, out, err))
    rc, out, err = e.put("unskip", e.games, text="no\n")
    check("unskip: asks first", rc == 1 and "Nothing from the time it was left out" in out and e.left_out(), (rc, out, err))
    rc, out, err = e.put("unskip", e.games, "--yes")
    check("unskip: works", rc == 0 and "in Put again" in out and not e.left_out(), (rc, out, err))
    check("unskip: everything is as before", picture(e.games) == before)
    check("unskip: no leftovers", sorted(os.listdir(e.home)) == ["Games", "outside.txt"])
    rc, out, err = e.put("skip", "--list")
    check("list: empty again", rc == 0 and out == "Nothing is left out.\n", out)
    rc, out, err = e.put("unskip", e.games)
    check("unskip of an ordinary folder: says so", rc == 0 and "is not left out" in out, (rc, out, err))


def t_odd_places(base):
    e = Env(base)
    e.write("shut/file", "x")
    os.chmod(e.home + "/shut", 0o555)
    rc, out, err = e.put("skip", e.home + "/shut", "--yes")
    check("a read-only folder: works", rc == 0 and e.left_out(e.home + "/shut")
          and stat.S_IMODE(os.lstat(e.home + "/shut").st_mode) == 0o555 and os.listdir(e.home) == ["shut"]
          and "user.put.skip" not in os.listxattr(e.home + "/shut"), (rc, out, err))
    rc, out, err = e.put("unskip", e.home + "/shut", "--yes")
    check("a read-only folder: and back", rc == 0 and not e.left_out(e.home + "/shut")
          and stat.S_IMODE(os.lstat(e.home + "/shut").st_mode) == 0o555, (rc, out, err))
    for name in ("Spiele & 'more'", "-dash", "new\nline", "..."):
        e.write("x/" + name + "/f", name)
        p = e.home + "/x/" + name
        rc, out, err = e.put("skip", p, "--yes")
        check("name %r: works" % name, rc == 0 and e.left_out(p) and open(p + "/f").read() == name, (rc, out, err))
    e.write(".config/app/f", "x")
    rc, out, err = e.put("skip", "--yes", e.home + "/.config/app")
    rc, out, err = e.put("skip", "--list")
    check("list: hidden folders too", "  .config/app\n" in out, out)


def t_question(base):
    e = Env(base)
    before = e.games_tree()
    for answer in ("", "no\n", "y\n", "\n"):
        rc, out, err = e.put("skip", e.games, text=answer)
        check("question: %r is not a yes" % answer, rc == 1 and "Nothing was changed" in err and picture(e.games) == before
              and not e.left_out(), (rc, out, err))
    check("question: says there is no way back and that old snapshots keep the old files",
          "NO way back" in out and "still hold the old files" in out and "until the snapshots are deleted" in out, out)
    rc, out, err = e.put("skip", e.games, "--json")
    check("question: --json without --yes is refused", rc == 1 and "--yes" in out and not e.left_out(), (rc, out, err))
    rc, out, err = e.put("skip", e.games, text="yes\n")
    check("question: yes does it", rc == 0 and e.left_out() and picture(e.games) == before, (rc, out, err))


def t_refusals(base):
    e = Env(base)
    e.games_tree()
    os.symlink("Games", os.path.join(e.home, "shortcut"))
    refused(e, "a link to a folder", ["is a link"], path=e.home + "/shortcut")
    refused(e, "a link with a slash after it", ["is a link"], path=e.home + "/shortcut/")
    for p in (e.home, "~", e.home + "/Games/.."):
        refused(e, "the home folder as %s" % p[-8:], ["whole home"], path=p)
    refused(e, "a folder outside home", ["not inside your home"], path=e.d)
    refused(e, "a file", ["not a folder"], path=e.home + "/outside.txt")
    refused(e, "a folder that is not there", ["not a folder"], path=e.home + "/nothing")
    os.link(e.games + "/save.dat", e.home + "/save-again")
    refused(e, "a hard link out of the folder", ["hard linked", "save.dat"])
    os.unlink(e.home + "/save-again")
    s = socket.socket(socket.AF_UNIX)
    old = os.getcwd()
    os.chdir(e.games)
    s.bind("sock")
    os.chdir(old)
    refused(e, "a socket", ["socket or a device"], before={})
    s.close()
    os.unlink(e.games + "/sock")
    os.chmod(e.games + "/save.dat", 0)
    refused(e, "a file that cannot be read", ["cannot read"], before={})
    os.chmod(e.games + "/save.dat", 0o644)
    os.chmod(e.games + "/a b", 0)
    rc, out, err = e.put("skip", e.games, "--yes")
    os.chmod(e.games + "/a b", 0o755)
    check("a folder that cannot be read: plain words, no traceback", rc == 1 and "cannot look at all" in err
          and "Traceback" not in err and not e.left_out() and not os.path.lexists(e.other), (rc, out, err))
    os.mkdir(e.other)
    refused(e, "a folder of the user's in the way", ["still here", "rm -rf"], before={})
    os.rmdir(e.other)
    open(e.other, "w").close()
    refused(e, "a file in the way", ["is in the way"], before={})
    os.unlink(e.other)
    os.makedirs(e.games + "/nested")
    os.rmdir(e.games + "/nested")
    with e.inside():
        S.make_subvolume(e.games + "/nested")
    refused(e, "a subvolume inside", ["subvolume", "put unskip"], before={})
    check("a subvolume inside: it is still there", e.left_out(e.games + "/nested"))


def t_in_use(base):
    e = Env(base)
    e.games_tree()
    before = picture(e.games)
    holders = (("a file open in a program", "stdin", "/save.dat", ["in use", "sleep"]),
               ("a program standing in it", "cwd", "/a b", ["in use", "cd ~"]),
               ("a folder held open", "stdin", "/a b", ["in use"]))
    for what, how, name, words in holders:
        if how == "cwd":
            p = subprocess.Popen(["sleep", "60"], cwd=e.games + name)
        else:
            fd = os.open(e.games + name, os.O_RDONLY)
            p = subprocess.Popen(["sleep", "60"], stdin=fd)
            os.close(fd)   # only the other program has it
        refused(e, what, words, before)
        p.kill()
        p.wait()
    # mapped, with no open file left: only the lease sees it
    code = ("import ctypes,os,sys,time\nf=os.open(sys.argv[1],os.O_RDONLY)\nc=ctypes.CDLL(None)\n"
            "c.mmap.restype=ctypes.c_void_p\nc.mmap(None,ctypes.c_size_t(4096),1,1,f,ctypes.c_long(0))\n"
            "os.close(f)\nprint(1,flush=True)\ntime.sleep(60)")   # python's own mmap would keep a second file open
    p = subprocess.Popen([sys.executable, "-I", "-c", code, e.games + "/big.bin"], stdout=subprocess.PIPE)
    p.stdout.readline()
    refused(e, "a mapped file", ["open in a program"], before)
    p.kill()
    p.wait()
    p.stdout.close()


def t_faked_refusals(base):
    """What an ordinary user cannot set up for real."""
    e = Env(base)
    e.games_tree()

    def says(what, words, obj, name, value):
        old = getattr(obj, name)
        setattr(obj, name, value)
        try:
            with e.inside():
                S.check(e.games, True)
            got = "accepted"
        except P.PutError as ex:
            got = str(ex)
        finally:
            setattr(obj, name, old)
        check(what + ": refused", all(w in got for w in words), got)
    uid, gid = os.getuid(), os.getgid()
    says("files of another user", ["another user"], os, "getuid", lambda: uid + 1)
    real_lstat = os.lstat

    def other_group(p, *a, **k):
        st = list(real_lstat(p, *a, **k))
        if str(p).endswith("save.dat"):
            st[5] = gid + 4242
        return os.stat_result(st)
    says("a group you are not in", ["group you are not in"], os, "lstat", other_group)
    says("a mount point", ["mount point"], S, "mount_points", lambda: ["/", e.games])
    says("something mounted inside", ["mount point"], S, "mount_points", lambda: ["/", e.games + "/a b"])
    says("an unchangeable file", ["unchangeable"], S, "get_flags", lambda p: S.IMMUTABLE if p.endswith("save.dat") else 0)
    st = os.statvfs(e.home)
    says("a full disk", ["Not enough free space"], os, "statvfs",
         lambda p: os.statvfs_result((st[0], st[1], st[2], st[3], 1000) + tuple(st)[5:]))
    says("a read-only snapshot", ["is read-only"], os, "access", lambda p, m: m != os.W_OK)
    says("run with sudo", ["without sudo"], os, "geteuid", lambda: 0)


def t_stopped(base):
    """The program fails, is stopped or is killed at every stage."""
    half = ("real = S.clone\ndef clone(a, b, n):\n    real(a, b, n)\n    if a.endswith('big.bin'): %s\nS.clone = clone")
    after = "real = S.%s\ndef f(*a):\n    real(*a)\n    %s\nS.%s = f"
    before_ = "real = S.%s\ndef f(*a):\n    %s\n    real(*a)\nS.%s = f"
    die = "os.kill(os.getpid(), signal.SIGKILL)"
    full = "raise OSError(28, 'No space left on device')"
    term = "os.kill(os.getpid(), signal.SIGTERM)"
    ctrlc = "raise KeyboardInterrupt"
    unswitched = [("disk full in the middle of the copy", half % full, 1, "Nothing was changed"),
                  ("Ctrl+C in the middle of the copy", half % ctrlc, 1, "Nothing was changed"),
                  ("told to end in the middle of the copy", half % term, 1, "Nothing was changed"),
                  ("the subvolume cannot be made", "def f(p): " + full + "\nS.make_subvolume = f", 1, "Nothing was changed"),
                  ("disk full while comparing", after % ("compare", full, "compare"), 1, "Nothing was changed"),
                  ("the switch is not possible", "def f(a, b): raise OSError(22, 'Invalid argument')\nS.exchange = f", 1,
                   "Nothing was changed"),
                  ("killed as the new folder appears", after % ("make_subvolume", die, "make_subvolume"), -9, ""),
                  ("killed in the middle of the copy", half % die, -9, ""),
                  ("killed just before the switch", before_ % ("exchange", die, "exchange"), -9, "")]
    for what, pre, code, words in unswitched:
        e = Env(base)
        before = e.games_tree()
        rc, out, err = e.put("skip", e.games, "--yes", pre=pre)
        check(what + ": ends so", rc == code and words in err, (rc, out, err))
        check(what + ": the folder is untouched and usable", picture(e.games) == before and not e.left_out())
        if code != -9:
            check(what + ": the half copy is gone", not os.path.lexists(e.other), os.listdir(e.home))
        unmarked = os.path.lexists(e.other) and "user.put.skip" not in os.listxattr(e.other)
        rc, out, err = e.put("skip", e.games, "--yes")
        if unmarked:   # killed between making the folder and marking it: it is empty, and is not removed unasked
            check(what + ": the empty rest is named, nothing is removed", rc == 1 and ".Games.put-skip" in err
                  and os.listdir(e.other) == [] and picture(e.games) == before, (rc, err))
        else:
            check(what + ": the next run finishes the job", rc == 0 and e.left_out() and picture(e.games) == before
                  and not os.path.lexists(e.other), (rc, out, err))

    switched = [("killed right after the switch", after % ("exchange", die, "exchange"), -9, True),
                ("stopped right after the switch", after % ("exchange", ctrlc, "exchange"), 1, True),
                ("killed while the old copy is removed",
                 "def f(p):\n    os.unlink(os.path.join(p, 'save.dat'))\n    " + die + "\nS.remove_tree = f", -9, False),
                ("removing the old copy fails", "def f(p): " + full + "\nS.remove_tree = f", 1, True)]
    for what, pre, code, whole in switched:
        e = Env(base)
        before = e.games_tree()
        rc, out, err = e.put("skip", e.games, "--yes", pre=pre)
        check(what + ": ends so", rc == code, (rc, out, err))
        check(what + ": the folder is complete and usable", picture(e.games) == before and e.left_out())
        check(what + ": the old copy is kept", os.path.isdir(e.other) and (not whole or picture(e.other) == before))
        if code == 1:
            check(what + ": says where the old copy is", "rm -rf '%s'" % e.other in err, err)
        rc, out, err = e.put("skip", e.games, "--yes")
        check(what + ": the next run says where it is and removes nothing",
              rc == 1 and e.other in err and os.path.isdir(e.other), (rc, out, err))
        rc, out, err = e.put("skip", "--list")
        check(what + ": list shows the rest", "interrupted" in out and ".Games.put-skip" in out, out)

    # the same when a folder is taken back
    e = Env(base)
    before = e.games_tree()
    e.put("skip", e.games, "--yes")
    rc, out, err = e.put("unskip", e.games, "--yes", pre=half % die)
    check("unskip killed in the copy: untouched", rc == -9 and e.left_out() and picture(e.games) == before, (rc, err))
    rc, out, err = e.put("unskip", e.games, "--yes", pre=after % ("exchange", die, "exchange"))
    check("unskip killed after the switch: complete, old one kept", rc == -9 and not e.left_out()
          and picture(e.games) == before and picture(e.other) == before, (rc, err))


def t_stale_mark(base):
    """Killed right after a switch, the folder in use still carries the mark of a copy. It must lose it before it is
    ever the old one, or the next run would take it for a half copy and remove it."""
    e = Env(base)
    before = e.games_tree()
    os.chmod(e.games, 0o750)
    os.setxattr(e.games, "user.put.skip", b"copy")
    rc, out, err = e.put("skip", e.games, "--yes",
                         pre="real = S.exchange\ndef f(*a):\n    real(*a)\n    os.kill(os.getpid(), signal.SIGKILL)\nS.exchange = f")
    check("a marked original: the old copy does not carry the mark", rc == -9 and os.path.isdir(e.other)
          and "user.put.skip" not in os.listxattr(e.other), (rc, err))
    e.put("skip", e.games, "--yes")
    check("a marked original: the old copy is not removed", os.path.isdir(e.other) and picture(e.other) == before)


def t_meddling(base):
    """Something else writes while the program works."""
    cases = [("a file changes while it is copied", "compare", "open(a[0] + '/save.dat', 'a').write('!')", False),
             ("a file appears while it is copied", "compare", "open(a[0] + '/new', 'w').write('!')", False),
             ("somebody writes into the old folder during the switch", "exchange",
              "open(a[1] + '/save.dat', 'a').write('!')", True),
             ("somebody renames in the old folder during the switch", "exchange",
              "os.rename(a[1] + '/empty', a[1] + '/renamed')", True),
             ("a program opens a file of the old folder during the switch", "exchange",
              "import subprocess; S.P_ = subprocess.Popen(['sleep', '5'], stdin=open(a[1] + '/save.dat'))", True)]
    for what, name, deed, switched in cases:
        e = Env(base)
        before = e.games_tree()
        pre = "real = S.%s\ndef f(*a):\n    real(*a)\n    %s\nS.%s = f" % (name, deed, name)
        rc, out, err = e.put("skip", e.games, "--yes", pre=pre)
        check(what + ": noticed", rc == 1 and ("both are kept" in err) == switched, (rc, out, err))
        if switched:
            check(what + ": both folders are there", os.path.isdir(e.other) and picture(e.games) == before
                  and os.path.exists(e.other + "/save.dat"), os.listdir(e.home))
        else:
            check(what + ": the folder stays as it was, with the change", not e.left_out() and not os.path.lexists(e.other)
                  and picture(e.games) != before and os.path.exists(e.games + "/big.bin"))
    e = Env(base)
    e.games_tree()
    rc, out, err = e.put("skip", e.games, "--yes",
                         pre="real = S.marks\nn = [0]\ndef marks(*a, **k):\n    n[0] += 1\n    if n[0] == 2:\n"
                             "        S.P_ = open(a[0] + '/save.dat')\n        import subprocess\n"
                             "        S.Q = subprocess.Popen(['sleep', '5'], stdin=S.P_)\n    return real(*a, **k)\n"
                             "S.marks = marks")
    check("a file opened while copying: noticed before the switch", rc == 1 and "in use" in err and not e.left_out()
          and not os.path.lexists(e.other), (rc, out, err))


def t_bad_copy(base):
    """A copy that is not like the original is never put in its place."""
    breaks = [("content", "real = S.clone\ndef clone(a, b, n):\n    real(a, b, n)\n    if a.endswith('save.dat'):\n"
                          "        open(b, 'r+b').write(b'L')\nS.clone = clone"),
              ("a time", "real = os.utime\ndef utime(p, *a, **k):\n    real(p, *a, **k)\n"
                         "    if str(p).endswith('put-skip/save.dat'): real(p, ns=(1, 1))\nos.utime = utime"),
              ("an attribute", "real = os.setxattr\ndef x(p, n, v, *a, **k):\n"
                               "    if n != 'user.note': real(p, n, v, *a, **k)\nos.setxattr = x"),
              ("a mode", "real = os.chmod\ndef ch(p, m, *a, **k):\n"
                         "    real(p, m & ~0o100 if str(p).endswith('put-skip/run.sh') else m, *a, **k)\nos.chmod = ch"),
              ("a hard link", "real = os.link\ndef ln(a, b, **k):\n    import shutil\n    shutil.copy2(a, b)\nos.link = ln"),
              ("a missing file", "real = os.mkfifo\nos.mkfifo = lambda *a: None\nsm = S.set_metadata\n"
                                 "def f(a, b, st):\n    if not b.endswith('pipe'): sm(a, b, st)\nS.set_metadata = f")]
    for what, pre in breaks:
        e = Env(base)
        before = e.games_tree()
        rc, out, err = e.put("skip", e.games, "--yes", pre=pre)
        check("bad copy (%s): refused, original in place" % what, rc == 1 and "Nothing was changed" in err
              and picture(e.games) == before and not e.left_out() and not os.path.lexists(e.other), (rc, out, err))


def t_put_tells_the_truth(base):
    e = Env(base)
    e.write("Games/save.dat", "old save", mtime=1700000000)
    e.write("Games/gone-before", "deleted while still in Put")
    e.write("Documents/letter", "v1", mtime=1700000000)
    e.write("Documents/note", "delete me")
    first = e.snapshot()
    rc, out, err = e.put("skip", e.games, "--yes")
    assert rc == 0, out + err
    e.write("Games/save.dat", "new save, longer", mtime=1700000100)
    e.write("Games/fresh", "made after leaving out")
    os.unlink(e.games + "/gone-before")
    e.write("Documents/letter", "v2 longer", mtime=1700000100)
    os.unlink(e.home + "/Documents/note")
    second = e.snapshot()

    rc, out, err = e.put("changed", str(first), "now")
    check("changed: the rest is compared", rc == 0 and "  Documents/letter" in out and "  Documents/note" in out, out + err)
    check("changed: nothing of the left-out folder is listed, and it says so",
          "  Games/" not in out and "Left out of Put (put skip), so not looked at: Games" in out, out)
    rc, out, err = e.put("changed", str(second), "now", "--in", e.games)
    check("changed --in a left-out folder: says so, lists nothing", rc == 0 and "not looked at: Games" in out
          and "New (0)" in out and "Deleted (0)" in out, out + err)
    rc, out, err = e.put("changed", str(first), str(second), "--json")
    r = json.loads(out)
    check("changed between before and after: not shown as all deleted", r["deleted"] == ["Documents/note"]
          and r["left_out"] == ["Games"], r)
    rc, out, err = e.put("deleted")
    check("deleted: the rest is listed", rc == 0 and "Documents/note" in out, out + err)
    check("deleted: says what is left out", "not looked at: Games" in out and "  (snapshot" in out
          and "Games/save.dat  (" not in out, out)
    rc, out, err = e.put("deleted", e.games)
    check("deleted in a left-out folder: says so, not 'no deleted files'", rc == 0 and "not looked at: Games" in out
          and "No deleted files" not in out, out + err)
    rc, out, err = e.put("back", e.games + "/fresh")
    check("back, made after: says it is left out", rc == 1 and "Games is left out of Put" in err, (rc, out, err))
    rc, out, err = e.put("back", e.games + "/save.dat", "--from", str(second))
    check("back from a later snapshot: says it was left out", rc == 1 and "was left out of Put" in err, (rc, out, err))
    rc, out, err = e.put("back", e.games + "/save.dat")
    check("back: an old snapshot still has the old file", rc == 0 and "Put back as:" in out, (rc, out, err))
    check("back: and says that the folder is left out now", "Games is left out of Put now" in out, out)
    check("back: it is the old content", any(open(os.path.join(e.games, n), "rb").read() == b"old save"
                                             for n in os.listdir(e.games) if n.startswith("save (")), os.listdir(e.games))
    rc, out, err = e.put("back", e.games + "/gone-before", "--from", str(first))
    check("back of a file deleted since: from the old snapshot", rc == 0 and "left out of Put now" in out, (rc, out, err))
    rc, out, err = e.put("back", e.home + "/Documents/letter")
    check("back elsewhere: no word about it", rc == 0 and "left out" not in out, out + err)
    os.makedirs(e.home + "/Documents/deep")
    os.rename(e.games, e.home + "/Documents/deep/Spiele")
    rc, out, err = e.put("skip", "--list")
    check("list: finds it wherever it was moved to", "  Documents/deep/Spiele" in out and "  Games" not in out, out)


def t_nocow(base):
    """Virtual machine disks often have copy-on-write switched off (chattr +C): that has to survive."""
    if mode != "btrfs":
        return
    e = Env(base)
    os.makedirs(e.games)
    S.set_flags(e.games, 0x00800000)
    e.write("Games/disk.img", os.urandom(200000))   # made inside, so it has the flag of the folder
    alone = e.games + "/plain/alone.img"            # the flag on one file only, in a folder without it
    os.mkdir(e.games + "/plain")
    S.set_flags(e.games + "/plain", 0)
    open(alone, "w").close()
    S.set_flags(alone, 0x00800000)
    with open(alone, "wb") as f:
        f.write(os.urandom(100000))
    assert S.get_flags(alone) & 0x00800000 and not S.get_flags(e.games + "/plain") & 0x00800000
    before = picture(e.games)
    assert S.get_flags(e.games + "/disk.img") & 0x00800000, "the test disk does not have the flag"
    rc, out, err = e.put("skip", e.games, "--yes")
    check("no-COW: skip works", rc == 0 and picture(e.games) == before, (rc, out, err))
    check("no-COW: the flag is kept on folder and file", S.get_flags(e.games) & 0x00800000
          and S.get_flags(e.games + "/disk.img") & 0x00800000)
    check("no-COW: one file's own flag is kept, its folder stays without", S.get_flags(alone) & 0x00800000
          and not S.get_flags(e.games + "/plain") & 0x00800000)
    rc, out, err = e.put("unskip", e.games, "--yes")
    check("no-COW: and back", rc == 0 and picture(e.games) == before and S.get_flags(e.games + "/disk.img") & 0x00800000,
          (rc, out, err))


TESTS = (t_there_and_back, t_odd_places, t_question, t_refusals, t_in_use, t_faked_refusals, t_stopped, t_stale_mark, t_meddling, t_bad_copy,
         t_put_tells_the_truth, t_nocow)


def run(where, base):
    global mode
    mode = where
    os.makedirs(base, exist_ok=True)
    work = tempfile.mkdtemp(prefix="put-skip-test-", dir=base)
    try:
        for t in TESTS:
            try:
                t(work)
            except Exception as ex:   # a crashing test is a failing test
                import traceback
                traceback.print_exc()
                check(t.__name__ + " ran to the end", False, repr(ex))
    finally:
        remove(work)


run("fake", tempfile.gettempdir())
real = os.environ.get("PUT_BTRFS_DIR")
if real:
    assert P.fstype_of(real) == "btrfs", real + " is not on btrfs"
    run("btrfs", real)
else:
    print("not run on real btrfs (set PUT_BTRFS_DIR)")
print("\n%d passed, %d failed" % (passes, len(fails)))
for f in fails:
    print("  FAILED: " + f)
sys.exit(1 if fails else 0)
