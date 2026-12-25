#!/usr/bin/python3
"""Tests of the spare piece (flshbos). No root, no disks, no GRUB: folders play the computer (the mock world of
tests/unstick). Run: python3 tests/flshbos/test_flshbos.py   (TEST_SF overrides the code under test).
Not covered here: a real boot. SPDX-License-Identifier: Apache-2.0"""
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading

FH = os.path.dirname(os.path.abspath(__file__))
UNSTICK_TESTS = os.path.join(os.path.dirname(FH), "unstick")
base = {"__file__": os.path.join(UNSTICK_TESTS, "test_unstick.py"), "__name__": "world"}
with open(base["__file__"], encoding="utf-8") as f:
    exec(compile(f.read().split("\nonly_root =")[0], base["__file__"], "exec"), base)
globals().update({k: v for k, v in base.items() if not k.startswith(("test_", "__"))})

SF = base["SF"]
ROOT = base["ROOT"]
BF = os.environ.get("TEST_BF", os.path.join(ROOT, "build_files"))
sys.path[:0] = [os.path.join(SF, "usr/lib/flshbos"), os.path.join(BF, "flshbos")]
import auth  # noqa: E402
import disk  # noqa: E402
import mkspare  # noqa: E402
import outside  # noqa: E402
import spare  # noqa: E402
import sparehost as H  # noqa: E402
from importlib.machinery import SourceFileLoader  # noqa: E402
import importlib.util  # noqa: E402

_l = SourceFileLoader("spare_init", os.path.join(SF, "usr/lib/flshbos/init.py"))
init = importlib.util.module_from_spec(importlib.util.spec_from_loader("spare_init", _l))
_l.exec_module(init)

passes, fails = 0, []
def no_pkexec(args):
    raise AssertionError("the tests must never start pkexec: %s" % args)


cli.helper = no_pkexec
HASH = auth.crypt(b"correct horse", b"$y$j9T$F5Jx5fExrKuPp53xLKQ..1$").decode()


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:700]))


def tmp():
    d = os.path.realpath(tempfile.mkdtemp(prefix="flshbos-test-"))
    tmps.append(d)
    return d


def accounts(d, shadow=None):
    put(d + "/etc/passwd", "root:x:0:0::/root:/bin/bash\ndaemon:x:2:2::/:/sbin/nologin\nsvc:x:900:900::/:/bin/sh\n"
        "anna:x:1000:1000::/var/home/anna:/bin/bash\nben:x:1001:1001::/home/ben:/bin/bash\n"
        "zed:x:1002:10::/var/home/zed:/bin/bash\n")
    put(d + "/etc/shadow", shadow or "root:%s:1::::::\ndaemon:%s:1::::::\nsvc:%s:1::::::\nanna:%s:1::::::\n"
        "ben:%s:1::::::\nzed:%s:1::::::\n" % ((HASH,) * 6))
    put(d + "/etc/group", "anna:x:1000:\n")
    put(d + "/usr/lib/group", "wheel:x:10:anna\n")


# ---- who gets in ----------------------------------------------------------------------------------------------------
def test_accounts():
    d = tmp()
    accounts(d)

    def login(name, pw="correct horse"):
        return auth.check(d + "/etc", d + "/usr/lib", name, pw)
    check("the right password of a person", login("anna") == ("anna", 1000, 1000, "/var/home/anna", True), login("anna"))
    check("administrator from the group file of the system image, or by main group",
          login("ben")[4] is False and login("zed")[4] is True)
    check("a wrong password is refused", login("anna", "Correct horse") is None)
    check("an empty password is refused", login("anna", "") is None)
    check("root is refused even with its password", login("root") is None)
    check("system accounts are refused", login("daemon") is None and login("svc") is None)
    for name in ("nobody", "anna:x", "../etc", "", "anna\n"):
        check("name refused: %r" % name, login(name) is None)
    for what, field in (("locked", "!" + HASH), ("star", "*"), ("no password", ""), ("disabled", "!!")):
        accounts(d, "anna:%s:1::::::\n" % field)
        check("account refused: " + what, login("anna") is None and login("anna", field or "x") is None)
    accounts(d, "anna:%s:1:::::2:\n" % HASH)
    check("an expired account is refused", login("anna") is None)
    accounts(d, "anna:%s:1::::::\nanna:%s:1::::::\n" % (HASH, HASH))
    check("two lines for one name: refused", login("anna") is None)


def test_login_loop():
    lay = disk.Layout(deploy="/d")
    answers = iter(["", "anna", "bad", "anna", "good"])
    menus, counts = [], [0]

    def count(add=0):
        counts[0] += add
        return counts[0]
    who = init.login(lay, None, {}, ask=lambda p, hidden=False: next(answers),
                     check=lambda e, u, n, p: (n, 1, 1, "/", False) if p == "good" else None,
                     menu=lambda *a: menus.append(1), count=count, restart=None, wait=lambda s: None)
    check("login returns only after the right password; Enter shows the choices", who and who[0] == "anna" and menus == [1])
    counts[0] = 0
    restarted = []
    tries = iter(["x"] * 40)
    who = init.login(lay, None, {}, ask=lambda p, hidden=False: next(tries), check=lambda *a: None, menu=None,
                     count=count, restart=restarted.append, wait=lambda s: None)
    check("five wrong passwords: restart, no account", who is None and restarted == ["reboot"] and counts[0] == 5)
    saved = init.ask
    old = builtins.input
    for ex in (KeyboardInterrupt, EOFError):
        def boom(prompt="", ex=ex):
            raise ex
        builtins.input, sys.stdout = boom, io.StringIO()
        try:
            got = saved("x")
        except BaseException as e:  # noqa
            got = e
        finally:
            builtins.input, sys.stdout = old, sys.__stdout__
        check("%s at a prompt is just Enter" % ex.__name__, got == "", repr(got))


def test_no_shell_without_password():
    src = {n: get(os.path.join(SF, "usr/lib/flshbos", n)).decode() for n in ("init.py", "spare.py", "disk.py", "outside.py")}
    check("flsh is started in two places only", sum(t.count('"/usr/bin/flsh",') for t in src.values()) == 2)
    check("no other shell is named anywhere", not [n for n, t in src.items()
          if re.search(r"/bin/(ba|da|z)?sh\b|shell=True|os\.system|emergency|rescue\.target", t)])
    packed = set(mkspare.PROGRAMS) | set(mkspare.TOOLS) | set(mkspare.EDITORS)
    check("no other shell, no systemd, no dracut goes into the initramfs",
          not packed & {"sh", "bash", "dash", "zsh", "busybox", "systemd", "dracut", "su", "sudo", "sulogin", "agetty"})
    check("process 1 catches everything and restarts", re.search(r"except BaseException:.*\n(.*\n){0,4}\s+power\(\"reboot\"\)",
          src["init.py"]) is not None)
    check("nothing on the kernel command line but our own words is read",
          disk.params("init=/usr/bin/flsh rd.break single 1 flshbos.shell=1 flshbos.root=ab-12 flshbos.keymap=$(x) "
                      "flshbos.boot=cd") == {"root": "ab-12", "boot": "cd"})
    main = src["init.py"][src["init.py"].index("def session("):src["init.py"].index("def why(")]
    check("the shell is started after the login and only with an account",
          main.index("who = login(") < main.index("if who:") < main.index("start_shell(who"))
    check("both shells read names as UTF-8",
          re.search(r'execute\("/usr/bin/flsh",[^)]*"LC_ALL": "C\.UTF-8"', src["init.py"]) is not None
          and re.search(r'"SPARE_ROOT_SHELL"[^}]*"LC_ALL": "C\.UTF-8"', src["spare.py"]) is not None)
    lay = disk.Layout(deploy="/d", sysroot="/s")
    who = C.Person("ben", 1001, 1001, "/h", False)

    class S:
        pass
    s = S()
    s.lay = lay
    started = []
    check("no root shell without an administrator",
          raises(lambda: spare.rootshell(s, who, ask=lambda p: "x", start=lambda *a, **k: started.append(1)), C.Error))
    who.admin = True
    check("no root shell with a wrong password",
          raises(lambda: spare.rootshell(s, who, ask=lambda p: "x", start=lambda *a, **k: started.append(1)), C.Error)
          and not started)
    if os.geteuid() != 0:
        err, old = io.StringIO(), sys.stderr
        sys.stderr = err
        try:
            rc = spare.main(["0", "rootshell"])
        finally:
            sys.stderr = old
        check("the commands do nothing without the set-user-ID wrapper", rc == 1 and "type help" in err.getvalue())
    c = get(BF + "/flshbos/spare-root.c").decode()
    check("the wrapper: fixed verbs, fixed program, its own environment",
          re.search(r'verbs\[\] = \{"unstick", "back", "rootshell", "reboot", "poweroff"\}', c) is not None
          and '"/usr/bin/python3", "-I", "/usr/lib/flshbos/spare.py"' in c and "execve(args[0], args, env)" in c
          and "execvp" not in c)


def test_nothing_left_for_the_next_one():
    d = tmp()
    put(d + "/t/home-1000/.config/flsh/flshrc", "echo planted\n")
    os.mkdir(d + "/empty")
    os.symlink(d + "/empty", d + "/t/home-1001")
    for n in (1000, 1001):
        check("a folder or link planted as the next person's home is refused (%d)" % n,
              raises(lambda: init.fresh_home(d + "/t/home-%d" % n, os.getuid(), os.getgid()), FileExistsError))
    init.fresh_home(d + "/t/home-1002", os.getuid(), os.getgid())
    check("otherwise the home is new and private", meta(d + "/t/home-1002")[0] == 0o700)
    calls = []
    init.clear(run=calls.append, top=d + "/t")
    check("between two people the shared folder is replaced by a new one, nothing is deleted",
          [c[0].rsplit("/", 1)[1] for c in calls] == ["umount", "mount"] and calls[0][1] == "-l"
          and calls[1][2] == "tmpfs" and os.path.exists(d + "/t/home-1000/.config/flsh/flshrc"), calls)
    src = get(os.path.join(SF, "usr/lib/flshbos/init.py")).decode()
    loop = src[src.index("def main():"):]
    check("process 1 does that between two people", loop.index("os.kill(-1") < loop.index("        clear()\n") and
          "fresh_home(mine, uid, gid)" in src and "rmtree" not in src)


def test_open_screen():
    devs = [{"DEVNAME": "/dev/x2", "TYPE": "crypto_LUKS", "UUID": "1111-22"}]
    opened, asked = [], []
    answers = iter(["", "wrong", "correct"])

    def unlock(d, pw):
        if pw == "correct":
            opened.append(d["UUID"])
            devs.clear()
            return True
        return False

    def menu(console, state, extra=()):
        asked.append(state["keymap"])
        state["keymap"] = "de"
        return ""
    out, old = io.StringIO(), sys.stdout
    sys.stdout = out
    try:
        lay = init.open_screen({}, None, {"keymap": "us"}, devices=lambda: list(devs), unlock=unlock,
                               opener=lambda w, d: "layout", ask=lambda p, h=False: next(answers), menu=menu)
    finally:
        sys.stdout = old
    check("disk: Enter offers the keyboard, a wrong passphrase is said, the right one opens",
          lay == "layout" and opened == ["1111-22"] and asked == ["us"] and "did not open" in out.getvalue(), out.getvalue())


def test_coldplug_and_why():
    d = tmp()
    put(d + "/a/modalias", "usb:v1p1\n")
    put(d + "/b/modalias", "pci:v2\n")
    calls = []
    init.coldplug(run=lambda a: calls.append(a), top=d, rounds=6, pause=0)
    check("drivers: the fixed list, then what the machine says it has", "usbhid" in calls[0] and
          calls[1][-2:] == ["pci:v2", "usb:v1p1"] and len(calls) == 2, calls)
    w = tmp() + "/boot"
    for tries, want in (("spare", True), ("spare-try", True), ("fell", False)):
        ran = []

        def run(argv, data=None):
            ran.append(argv)
            if argv[0].endswith("/mount"):
                os.makedirs(argv[-1] + "/grub2", exist_ok=True)
            return (0, "unstick_try=%s\n" % tries) if "editenv" in argv[0] else (0, "")
        devs = [{"DEVNAME": "/dev/b", "TYPE": "ext4"}]
        text, unconfirmed = init.why({}, run=run, devs=devs, where=w)
        check("says why it started only when it did by itself (%s)" % tries, bool(text) == want, text)
        check("coming up alone confirms nothing (%s)" % tries,
              unconfirmed == (tries == "spare-try") and not [a for a in ran if "set" in a], ran)
    ran = []
    init.confirm({}, run=run, devs=devs, where=w)
    at = [n for n, a in enumerate(ran) if "set" in a]
    check("a key press writes spare, on a writable mount",
          len(at) == 1 and ran[at[0]][-1] == "unstick_try=spare"
          and [a for a in ran[:at[0]] if a[0].endswith("/mount")][-1][2].startswith("rw,"), ran)
    master, slave = os.openpty()
    name = os.ttyname(slave)
    got = []
    os.write(master, b"typed before\n")
    t = threading.Thread(target=lambda: got.append(init.any_key(name)), daemon=True)
    t.start()
    t.join(0.5)
    check("a key typed before the message does not count", t.is_alive())
    os.write(master, b"x")
    t.join(5)
    check("one key is enough, no Enter", not t.is_alive())
    os.close(master)
    os.close(slave)
    src = get(os.path.join(SF, "usr/lib/flshbos/init.py")).decode()
    main = src[src.index("def main():"):]
    check("the start is confirmed only after a key", "        any_key(console)\n        confirm(want)\n" in main
          and main.count("confirm(") == 1)
    d = tmp()
    put(d + "/serial", "tty0 ttyS0\n")
    put(d + "/only", "ttyS0\n")
    check("a screen wins over a serial console; serial only without a screen",
          init.console_path(d + "/serial", d + "/none") == "/dev/tty1" and init.console_path(d + "/only", d) == "/dev/tty1"
          and init.console_path(d + "/only", d + "/none") == "/dev/ttyS0")


# ---- the disks ------------------------------------------------------------------------------------------------------
class Disks:
    """mount and umount copy folders; every call is written down."""

    def __init__(self, fstab="", luks=False):
        self.d = tmp()
        self.calls = []
        root = self.d + "/dev-root/root"
        dep = root + "/ostree/deploy/default/deploy/%s.0" % cs("a")
        old = root + "/ostree/deploy/default/deploy/%s.0" % cs("b")
        accounts(dep)
        accounts(old)
        put(dep + "/etc/fstab", fstab or "UUID=root-1 /var btrfs subvol=var 0 0\nUUID=root-1 /home btrfs subvol=home 0 0\n")
        os.makedirs(root + "/ostree/deploy/default/var")
        os.utime(old, (1, 1))
        os.makedirs(self.d + "/dev-root/var")
        put(self.d + "/dev-root/home/anna/f", "x")
        os.makedirs(self.d + "/dev-boot/grub2")
        self.devs = [{"DEVNAME": "/dev/root", "TYPE": "btrfs", "UUID": "root-1"},
                     {"DEVNAME": "/dev/boot", "TYPE": "ext4", "UUID": "boot-1"}]
        self.fail = ()

    def run(self, argv, data=None):
        self.calls.append(argv[1:])
        if argv[0].endswith("/mount") and argv[1] == "-o" and not argv[2].startswith("remount"):
            opts, src, where = argv[2], argv[3], argv[4]
            sub = re.search(r"subvol=(\w*)", opts)
            path = self.d + "/dev-" + src.split("/")[-1] + ("/" + (sub.group(1) if sub else "root") if "root" in src else "")
            if not os.path.isdir(path) or any(f in opts for f in self.fail):
                return 1, "no"
            shutil.copytree(path, where, dirs_exist_ok=True, symlinks=True)
        if argv[0].endswith("/umount"):
            shutil.rmtree(argv[1])
        return 0, ""

    def opts(self):
        return [c[1] for c in self.calls if c[0] == "-o"]


def test_mounting():
    k = Disks()
    mnt = k.d + "/mnt"
    want = {"root": "root-1", "boot": "boot-1", "rootflags": "subvol=root"}
    lay = disk.open_system(want, k.devs, mnt=mnt, run=k.run, frozen=False)
    check("found: system, /var, homes, deployment", lay.deploy.endswith(cs("a") + ".0") and lay.home == mnt + "/var/home"
          and lay.stateroot == "default" and os.path.exists(lay.home + "/anna/f"), lay.dump())
    check("everything is mounted read-only, without set-user-ID programs",
          k.opts() and all(o.startswith("ro,nosuid,nodev,noexec") for o in k.opts()), k.opts())
    k.calls.clear()
    with disk.writable(lay, "home", run=k.run):
        during = list(k.calls)
    check("writable only for the change", during == [["-o", "remount,rw", lay.home]]
          and k.calls[-1] == ["-o", "remount,ro", lay.home], k.calls)
    k.calls.clear()
    try:
        with disk.writable(lay, "sysroot", "boot", run=k.run):
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    check("read-only again also after an interrupted change",
          [c[1] for c in k.calls] == ["remount,rw", "remount,rw", "remount,ro", "remount,ro"], k.calls)
    k = Disks()
    lay = disk.open_system(want, k.devs, mnt=k.d + "/mnt", run=k.run, frozen=True)
    check("hibernated: no journal replay", "ro,nosuid,nodev,noexec,subvol=root,rescue=nologreplay" in k.opts()
          and any(o.endswith(",noload") for o in k.opts()), k.opts())
    check("hibernated: the system is not changed",
          raises(lambda: disk.writable(lay, "home", run=k.run).__enter__(), disk.Error))
    k.calls.clear()
    with disk.writable(lay, "boot", run=k.run):
        pass
    check("but the boot partition may still be told where to start", k.calls)
    check("hibernation is seen from the swap and from the firmware variable",
          disk.hibernated([{"TYPE": "swsuspend"}], "/nonexistent") and disk.hibernated([], __file__)
          and not disk.hibernated([{"TYPE": "swap"}], "/nonexistent"))
    k = Disks()
    k.fail = ("subvol=var,",)
    lay = disk.open_system(want, k.devs, mnt=k.d + "/mnt", run=lambda a, d=None: (1, "bad") if any(
        "subvol=var" in x for x in a) else k.run(a, d), frozen=False)
    check("no /var subvolume: the system's own var folder, bound read-only",
          lay.bound == [lay.var] and ["-o", "remount,bind,ro,nosuid,nodev,noexec", lay.var] in k.calls, k.calls)
    lay.damaged = "x"
    check("a damaged disk is not changed", raises(lambda: disk.writable(lay, "var", run=k.run).__enter__(), disk.Error))
    check("no PuzzleOS on any disk: said, not guessed",
          raises(lambda: disk.open_system({}, k.devs[1:], mnt=tmp(), run=k.run, frozen=False), disk.Error))
    d = tmp()
    os.makedirs(d + "/var/home/anna")
    os.symlink("/etc", d + "/var/home/evil")
    lay = disk.Layout(var=d + "/var")
    check("a home folder is never outside the installed system's /var",
          disk.real_home(lay, "/home/anna") == d + "/var/home/anna"
          and disk.real_home(lay, "/var/home/evil").startswith(d + "/var/")
          and disk.real_home(lay, "/var/home/../../..").startswith(d + "/var")
          and raises(lambda: disk.real_home(lay, "/etc"), disk.Error))


# ---- the copy on /boot ------------------------------------------------------------------------------------------------
class Cut(BaseException):
    """The power goes."""


def payload(w, built, content="one"):
    d = w.root + H.PAYLOAD
    shutil.rmtree(d, ignore_errors=True)
    files = {}
    for n in H.FILES:
        put(d + "/" + n, n + " " + content)
        files[n] = {"size": os.path.getsize(d + "/" + n), "sha256": H.sha256(d + "/" + n)}
    put(d + "/version.json", json.dumps({"built": built, "kernel": "7.0", "files": files}))


def boot_world(**kw):
    w = World(**kw)
    put(w.root + "/boot/grub2/custom.cfg", "# mine\n")
    put(w.root + "/proc/cmdline", "BOOT_IMAGE=x root=UUID=1a64c65e-cdb2 rootflags=subvol=/root rw boot=UUID=a9640c65-0cea "
        "rootflags=compress=zstd:1 ostree=/x console=ttyS0,115200 rhgb quiet\n")
    put(w.root + "/etc/vconsole.conf", 'KEYMAP="de-nodeadkeys"\nXKBLAYOUT=de\n')
    return w


def custom(w):
    return get(w.root + "/boot/grub2/custom.cfg").decode()


def entry_ok(w):
    """The boot entry points at files that are there and whole."""
    m = re.search(r"linux \S*/flshbos/([0-9-]+)/vmlinuz", custom(w))
    return bool(m and H.intact(w.root + "/boot/flshbos/" + m.group(1)))


def version_of(w):
    n = H.active(w.s)
    return n and H.meta(w.root + "/boot/flshbos/" + n)["built"]


def plenty(path):
    return 1 << 30


def test_install():
    w = boot_world()
    check("nothing to copy: nothing happens", H.install(w.s) == "" and custom(w) == "# mine\n")
    payload(w, 100)
    check("first copy", H.install(w.s, free=plenty) == "installed" and entry_ok(w) and version_of(w) == 100, custom(w))
    text = custom(w)
    check("the entry: name, disks, keyboard, no SELinux, no splash, the serial console kept",
          'menuentry "The spare piece" --id spare-piece {' in text and "flshbos.root=1a64c65e-cdb2" in text
          and "flshbos.boot=a9640c65-0cea" in text and "flshbos.rootflags=subvol=/root" in text
          and "flshbos.keymap=de-nodeadkeys" in text and "selinux=0" in text and "console=ttyS0,115200" in text
          and "ostree=" not in text and "rhgb" not in text and text.startswith("# mine\n"), text)
    check("no root shell words in the entry",
          not re.search(r"\b(init|rdinit)=|single|rd\.break|emergency|rescue|systemd\.", text), text)
    check("the path GRUB needs is taken from ostree's entries", "linux /flshbos/100/vmlinuz" in text
          and "initrd /flshbos/100/initramfs.img" in text)
    put(w.root + "/boot/loader/entries/ostree-1.conf", "title x\nlinux /boot/ostree/a/vmlinuz\n")
    H.sync(w.s)
    check("with a /boot prefix where ostree uses one", "linux /boot/flshbos/100/vmlinuz" in custom(w)
          and custom(w).count("spare-piece") == 1)
    put(w.root + "/etc/vconsole.conf", "XKBLAYOUT=fr,us\nXKBVARIANT=oss,\n")
    check("the keyboard follows the system's setting", H.sync(w.s) and "flshbos.keymap=fr-oss " in custom(w))
    check("/boot is read-only afterwards", w.calls("mount")[-1][2] == "remount,ro")
    n = len(w.calls("mount"))
    check("same content again: nothing copied", H.install(w.s, free=plenty, copy=None) == "kept" and version_of(w) == 100)
    payload(w, 200)
    check("the same content built later: not copied either", H.install(w.s, free=plenty, copy=None) == "kept")
    payload(w, 200, "two")
    check("a newer one is written beside the old, then swapped", H.install(w.s, free=plenty) == "installed"
          and version_of(w) == 200 and entry_ok(w) and os.path.isdir(w.root + "/boot/flshbos/100"), custom(w))
    H.install(w.s, free=plenty, copy=None)
    check("the old copy goes at the next good start", os.listdir(w.root + "/boot/flshbos") == ["200"])
    payload(w, 150, "older")
    check("an older system does not replace a newer spare piece", H.install(w.s, free=plenty, copy=None) == "kept"
          and version_of(w) == 200)
    put(w.root + "/boot/flshbos/200/initramfs.img", "bitrot")
    check("a damaged copy is written again", H.install(w.s, free=plenty) == "installed" and entry_ok(w) and version_of(w) == 150)
    check("status says which one", "built 1970-01-01" in H.status(w.s))
    os.chmod(w.root + "/boot/grub2/custom.cfg", 0)
    check("status works for someone who cannot read the boot menu", "built 1970-01-01" in H.status(w.s))
    os.chmod(w.root + "/boot/grub2/custom.cfg", 0o644)


def test_no_space():
    w = boot_world()
    payload(w, 100)
    H.install(w.s, free=plenty)
    payload(w, 200, "two")
    text = custom(w)
    need = sum(f["size"] for f in H.meta(w.root + H.PAYLOAD)["files"].values())
    check("short of space: the old one stays", H.install(w.s, free=lambda p: H.RESERVE + need - 1) == "no room"
          and custom(w) == text and entry_ok(w) and os.listdir(w.root + "/boot/flshbos") == ["100"])
    check("and why is kept", "short of space" in H.status(w.s))
    check("exactly enough: copied", H.install(w.s, free=lambda p: H.RESERVE + need) == "installed" and version_of(w) == 200)
    check("room for the next system update is kept", H.RESERVE >= 260 << 20)


def test_power_cuts():
    from pzlib import store
    saved = (os.rename, store.write_atomic, H.sync_dir, os.replace)

    def nth(fn, n):
        left = [n]

        def wrapped(*a, **k):
            left[0] -= 1
            if not left[0]:
                raise Cut
            return fn(*a, **k)
        return wrapped
    steps = [("first file", lambda: {"copy": nth(H.copy, 1)}), ("second file", lambda: {"copy": nth(H.copy, 2)}),
             ("version file", lambda: {"copy": nth(H.copy, 3)}),
             ("folder rename", lambda: setattr(os, "rename", nth(saved[0], 1))),
             ("boot entry write", lambda: setattr(store, "write_atomic", nth(saved[1], 1))),
             ("the rename of custom.cfg", lambda: setattr(os, "replace", nth(saved[3], 1)))]
    steps += [("sync %d" % n, lambda n=n: setattr(H, "sync_dir", nth(saved[2], n))) for n in (1, 2, 3, 4)]
    for what, arm in steps:
        w = boot_world()
        payload(w, 100)
        H.install(w.s, free=plenty)
        payload(w, 200, "two")
        kw = arm() or {}
        try:
            H.install(w.s, free=plenty, **kw)
            cut = False
        except Cut:
            cut = True
        finally:
            os.rename, store.write_atomic, H.sync_dir, os.replace = saved
        check("power cut at %s: the entry still starts a whole spare piece" % what,
              cut and entry_ok(w) and version_of(w) in (100, 200), (cut, version_of(w), custom(w)))
        H.install(w.s, free=plenty)
        H.install(w.s, free=plenty)
        check("after %s: the next start finishes the job" % what,
              version_of(w) == 200 and entry_ok(w) and os.listdir(w.root + "/boot/flshbos") == ["200"],
              os.listdir(w.root + "/boot/flshbos"))

    def wrong(src, dst):
        put(dst, "garbage")

    def full(src, dst):
        raise OSError(28, "No space left on device")
    for what, fn in (("a copy that differs", wrong), ("a full disk in the middle", full)):
        w = boot_world()
        payload(w, 100)
        H.install(w.s, free=plenty)
        payload(w, 200, "two")
        text = custom(w)
        check(what + ": the old one stays", H.install(w.s, free=plenty, copy=fn) == "failed" and custom(w) == text
              and entry_ok(w) and os.listdir(w.root + "/boot/flshbos") == ["100"], H.status(w.s))


# ---- the third step ---------------------------------------------------------------------------------------------------
def spare_update_world():
    w = update_world()
    payload(w, 100)
    H.install(w.s, free=plenty)
    B.sync_menu(w.s)
    return w


def works(w):
    w.load()
    w.uptime(300)
    w.fake.update(sessions=[{"session": "2", "class": "user"}], session_mono=100 * 1000000)
    w.save()
    return B.ok(w.s)


def test_third_step():
    w = spare_update_world()
    text = custom(w)
    check("one rescue to remember: the Unstick entry is gone once the spare piece is there",
          'menuentry "Unstick" ' not in text and 'menuentry "The spare piece"' in text
          and 'menuentry "Unstick: previous system"' in text, text)
    seen = [grub(w), grub(w), grub(w)]
    check("two starts of the new one, then the previous", seen == [None, None, "unstick-previous"], seen)
    fell = "unstick.fell=" + cs("b")[:16]
    boot_into(w, "a", fell)
    check("the previous one is counted as well", B.state(w.s)["armed"]["stage"] == 2 and B.counter(w.s) == "fell")
    B.shutdown(w.s)
    grub(w)
    check("its second start", B.counter(w.s) == "fell2")
    boot_into(w, "a")
    check("still counted while it has not worked", B.counter(w.s) == "fell2" and "spare" in custom(w))
    check("then the spare piece starts", grub(w) == "spare-piece" and B.counter(w.s) == "spare-try")
    w.s.run(["/usr/bin/grub2-editenv", w.root + "/boot/grub2/grubenv", "set", "unstick_try=spare"])  # a key was pressed
    seen = [grub(w), grub(w), grub(w)]
    check("and stays: no going round", seen == ["spare-piece"] * 3 and B.counter(w.s) == "spare", seen)
    w.s.run(["/usr/bin/grub2-editenv", w.root + "/boot/grub2/grubenv", "set", "unstick_try=spare-try"])  # no key
    seen = [(grub(w), B.counter(w.s)) for _ in range(6)]
    check("nobody there to press a key: two starts of the default, two of the previous, then the spare piece again",
          seen == [(None, "1"), (None, "2"), ("unstick-previous", "fell"), ("unstick-previous", "fell2"),
                   ("spare-piece", "spare-try"), (None, "1")], seen)
    w.s.run(["/usr/bin/grub2-editenv", w.root + "/boot/grub2/grubenv", "set", "unstick_try=spare"])
    boot_into(w, "a")
    B.shutdown(w.s)
    check("a visit to the system from the menu that does not work keeps it", B.counter(w.s) == "spare")
    check("a start that works ends it", works(w) and B.counter(w.s) == "" and B.state(w.s)["armed"] is None
          and B.MARK_A not in custom(w) and "unstick_try" not in custom(w))
    w = spare_update_world()
    for _ in range(3):
        grub(w)
    boot_into(w, "a", fell)
    B.rearm(w.s)
    seen = [grub(w), grub(w), grub(w)]
    check("after a choice in the spare piece: two starts, then back to it",
          seen == [None, "unstick-previous", "spare-piece"] and B.counter(w.s) == "spare-try", seen)
    B.auto(w.s, False)
    check("auto off: no counter, no third step, the entry stays", B.counter(w.s) == "" and "unstick_try" not in custom(w)
          and 'menuentry "The spare piece"' in custom(w))
    B.rearm(w.s)
    check("auto off: a choice arms nothing", B.counter(w.s) == "" and B.state(w.s)["armed"] is None)
    w = boot_world(deps=[])
    payload(w, 100)
    H.install(w.s, free=plenty)
    B.boot(w.s)
    check("the entry stays when no version can be read at all", entry_ok(w) and "spare-piece" in custom(w))
    w = update_world()
    check("without a spare piece the Unstick entry is still there, and nothing points at a missing one",
          'menuentry "Unstick" ' in custom(w) and "spare-piece" not in custom(w))
    payload(w, 100)
    boot_into(w, "b")
    w.uptime(30)
    B.ok(w.s)
    check("not copied before the start has worked", not os.path.exists(w.root + "/boot/flshbos"))
    works(w)
    check("copied once it has", entry_ok(w))


def test_picked_by_hand():
    for how in ("spare", "spare-try", "fell2"):
        w = spare_update_world()
        w.s.run(["/usr/bin/grub2-editenv", w.root + "/boot/grub2/grubenv", "set", "unstick_try=" + how])
        boot_into(w, "a")  # the previous version, chosen in the menu: no unstick.fell on the command line
        check("a start picked by hand that works clears the spare piece and the count (%s)" % how,
              works(w) and B.counter(w.s) == "" and B.state(w.s)["armed"] is None, (B.counter(w.s), B.state(w.s)))
    w = spare_update_world()
    for _ in range(3):
        grub(w)
    w.fake["set_default_fails"] = True
    w.save()
    boot_into(w, "a", "unstick.fell=" + cs("b")[:16])
    check("GRUB's own fall back that could not be made the default keeps counting", works(w) and B.counter(w.s) == "fell",
          B.counter(w.s))


def test_no_stale_entry():
    o = Out()
    cfg = o.w.root + "/boot/grub2/custom.cfg"
    mine = 'menuentry "mine" {\n  true\n}\n'
    block = "\n".join([B.MARK_A, 'menuentry "Unstick: previous system" --id unstick-previous {',
                       "  linux /v ostree=/ostree/boot.0/default/x/0", "  initrd /i", "}"] + B.steps(True) + [B.MARK_B, ""])
    put(cfg, mine + block)
    with o.s.writable("system"):
        C.set_default(o.s, cs("b"))
    text = get(cfg).decode()
    check("after a new default no entry of ours names an old ostree= path",
          "ostree=" not in text and "set default=unstick-previous" not in text, text)
    check("the count and other people's entries stay",
          mine in text and "set default=spare-piece" in text and '"retry"' in text and text.count(B.MARK_A) == 1, text)
    tool = shutil.which("grub2-script-check") or shutil.which("grub-script-check")
    if tool:
        r = subprocess.run([tool, cfg], capture_output=True, text=True)
        check("GRUB accepts it", r.returncode == 0, r.stderr)


def test_grub_syntax():
    tool = shutil.which("grub2-script-check") or shutil.which("grub-script-check")
    if not tool:
        print("      (grub2-script-check not here: not run)")
        return
    w = spare_update_world()
    r = subprocess.run([tool, w.root + "/boot/grub2/custom.cfg"], capture_output=True, text=True)
    check("GRUB accepts the whole custom.cfg", r.returncode == 0, r.stderr)


# ---- from outside -----------------------------------------------------------------------------------------------------
class Out:
    def __init__(self, **kw):
        self.w = w = settings_world()
        w.fake = {"deps": [w.dep("a", "45.2", "2026-12-20 10:00:00"), w.dep("b", "45.1", "2026-12-10 10:00:00")]}
        w.save()
        dep = w.root + "/sysroot/ostree/deploy/default/deploy/%s.0" % cs("a")
        os.makedirs(dep + "/usr", exist_ok=True)
        os.symlink("../boot", w.root + "/sysroot/boot")
        self.lay = disk.Layout(sysroot=w.root + "/sysroot", var=w.root + "/var", home=w.root + "/var/home", deploy=dep,
                               **kw)
        self.mounts = []
        self.s = outside.Outside(self.lay, programs=w.root, run=self.mount)
        self.who = C.Person("anna", os.getuid(), os.getgid(), w.home, True)

    def mount(self, argv, data=None):
        self.mounts.append(argv[1:])
        return 0, ""

    def rw(self):
        return [c[2] for c in self.mounts if c[:2] == ["-o", "remount,rw"]]

    def ro(self):
        return [c[2] for c in self.mounts if c[:2] == ["-o", "remount,ro"]]


def test_from_outside():
    o = Out()
    s, w = o.s, o.w
    check("paths of the installed system are mapped", s.p("/etc/hostname") == o.lay.deploy + "/etc/hostname"
          and s.p("/var/lib/unstick") == w.root + "/var/lib/unstick" and s.p("/boot/grub2") == w.root + "/sysroot/boot/grub2"
          and s.p("/sysroot/x") == w.root + "/sysroot/x" and s.p("/proc/x") == "/proc/x"
          and s.p("/variable") == o.lay.deploy + "/variable")
    got = [s.run([p, "daemon-reload"]) for p in (C.SYSTEMCTL, C.NMCLI, C.KSCREEN, C.RPM_OSTREE)]
    check("no program of the installed system or its desktop is run", all(g == (0, "") for g in got)
          and not w.calls("systemctl") and not w.calls("nmcli") and not w.calls("kscreen-doctor")
          and not w.calls("rpm-ostree"), (got, w.calls()))
    deps = C.deployments(s)
    check("from outside, the default counts as the running one", deps and deps[0]["booted"] and len(deps) == 2, deps)
    check("ostree is pointed at the mounted system",
          [c for c in w.calls("ostree") if c[1] == "admin"][0][-1] == "--sysroot=" + o.lay.sysroot)
    before = get(w.home + "/.config/kxkbrc")
    _, out = typed([""], lambda: cli.run([], s, o.who))
    check("the same list as in the running system, read without any remount",
          "put back which?" in out and "keyboard" in out and not o.mounts and get(w.home + "/.config/kxkbrc") == before, out)
    n = str(next(i for i, x in enumerate(C.collect(s, o.who)["items"], 1) if x["name"] == "keyboard"))
    _, out = typed([n], lambda: cli.run([], s, o.who))
    check("put one thing back from outside", b"LayoutList=de" in get(w.home + "/.config/kxkbrc"), out)
    check("writable only for that: home, then read-only", o.rw() == [o.lay.home] and o.ro() == [o.lay.home], o.mounts)
    o.mounts.clear()
    _, out = typed([], lambda: cli.run(["undo"], s, o.who))
    check("and undo from outside", b"LayoutList=us" in get(w.home + "/.config/kxkbrc") and o.ro() == [o.lay.home], out)
    o.mounts.clear()
    put(w.root + "/sysroot/boot/grub2/grubenv", "unstick_try=spare\n")
    out, old = io.StringIO(), sys.stdout
    sys.stdout = out
    try:
        rc = spare.back(s, o.who, ask=lambda p: False)
        check("back: says both versions and changes nothing without yes", rc == 0 and "45.2" in out.getvalue()
              and "45.1" in out.getvalue() and not o.mounts and w.load()["deps"][0]["checksum"] == cs("a"), out.getvalue())
        spare.back(s, o.who, ask=lambda p: True)
    finally:
        sys.stdout = old
    check("back: the previous version is the default", w.load()["deps"][0]["checksum"] == cs("b"), out.getvalue())
    check("back: the left one is not installed again", B.state(s)["hold"] == ["sha256:" + cs("a")])
    check("back: system and boot writable, read-only afterwards",
          set(o.rw()) >= {o.lay.sysroot, o.lay.sysroot + "/boot", o.lay.var} and sorted(o.rw()) == sorted(o.ro()), o.mounts)
    check("a choice was made: the spare piece is no longer the default", B.counter(s) == "retry", B.counter(s))
    check("back again does not go forward", raises(lambda: spare.back(s, o.who, ask=lambda p: True), C.Error)
          and w.load()["deps"][0]["checksum"] == cs("b"))
    typed([], lambda: cli.run(["undo"], s, o.who))
    check("unstick undo takes back going back", w.load()["deps"][0]["checksum"] == cs("a") and B.state(s)["hold"] == [])
    other = C.Person("ben", os.getuid(), os.getgid(), w.home, False)
    check("back is for administrators", raises(lambda: spare.back(s, other, ask=lambda p: True), C.Error))
    o.mounts.clear()
    typed([], lambda: cli.run(["auto", "off"], s, o.who))
    check("auto off works from outside", B.auto_off(s) and B.counter(s) == "" and sorted(o.rw()) == sorted(o.ro()))
    put(w.root + "/sysroot/boot/grub2/grubenv", "unstick_try=spare\n")
    o.mounts.clear()
    spare.chose(s, lambda p: False)
    check("restart without saying yes: the spare piece stays the default", B.counter(s) == "spare" and not o.mounts)
    put(w.root + "/sysroot/boot/grub2/grubenv", "")
    spare.chose(s, lambda p: True)
    check("started by hand, nothing is counted and nothing is armed", B.counter(s) == "" and not o.mounts)
    put(w.root + "/sysroot/boot/grub2/grubenv", "unstick_try=spare\n")
    os.unlink(s.p("/var/lib/unstick/auto-off"))
    spare.chose(s, lambda p: True)
    check("restart with yes: two new tries", B.counter(s) == "retry" and B.state(s)["armed"]["stage"] == 2
          and sorted(o.rw()) == sorted(o.ro()))
    o = Out(frozen=True)
    n = str(next(i for i, x in enumerate(C.collect(o.s, o.who)["items"], 1) if x["name"] == "keyboard"))
    before = tree(o.w.home + "/.config")
    err, old = io.StringIO(), sys.stderr
    sys.stderr = err
    try:
        typed([n], lambda: cli.run([], o.s, o.who))
    finally:
        sys.stderr = old
    check("hibernated: nothing is changed, and that is said", "hibernated" in err.getvalue()
          and tree(o.w.home + "/.config") == before and not o.mounts, err.getvalue())


def test_labels():
    o = Out()
    conf = o.lay.deploy + "/etc/selinux/targeted/contexts/files/file_contexts"
    put(conf, "x")
    saved = outside.label
    outside.label = lambda p: None
    try:
        with o.s.writable("home", ".config/kxkbrc", o.who):
            os.makedirs(o.who.home + "/.local/state/unstick", exist_ok=True)
        with o.s.writable("etc", "hostname"):
            put(o.lay.deploy + "/etc/hostname", "x")
    finally:
        outside.label = saved
    calls = [c for c in o.mounts if "-F" in c]
    mnt = os.path.dirname(o.lay.var)
    check("files written from outside get the installed system's SELinux labels",
          any(c[2] == mnt and o.who.home + "/.config/kxkbrc" in c for c in calls)
          and any(c[2] == o.lay.deploy and o.lay.deploy + "/etc/hostname" in c for c in calls)
          and all(c[3] == conf for c in calls), calls)


# ---- what is built ------------------------------------------------------------------------------------------------------
def test_archive():
    d = tmp()
    stage = mkspare.Stage("/nonexistent", d + "/t")
    put(d + "/t/usr/bin/spare-root", "x", 0o4755)
    put(d + "/t/init", "y", 0o755)
    out = io.BytesIO()
    mkspare.cpio(stage.top, out, 5)
    data, entries, i = out.getvalue(), {}, 0
    while True:
        f = [int(data[i + 6 + 8 * n:i + 14 + 8 * n], 16) for n in range(13)]
        name = data[i + 110:i + 110 + f[11] - 1].decode()
        i += (110 + f[11] + 3) // 4 * 4 + (f[6] + 3) // 4 * 4
        if name == "TRAILER!!!":
            break
        entries[name] = (f[1], f[2], f[3], f[9], f[10])
    check("the archive: everything root's, the console node, one set-user-ID program",
          all(e[1] == e[2] == 0 for e in entries.values()) and entries["dev/console"][0] == 0o020600
          and entries["dev/console"][3:] == (5, 1) and entries["init"][0] == 0o100755
          and [n for n, e in entries.items() if e[0] & 0o6000 and e[0] & 0o170000 == 0o100000] == ["usr/bin/spare-root"], entries)
    check("parents come before what is in them", list(entries).index("usr") < list(entries).index("usr/bin")
          < list(entries).index("usr/bin/spare-root"))
    sh = get(BF + "/flshbos/mkspare.py").decode()
    check("set-user-ID is given to one file only", sh.count("0o4755") == 1)
    check("the compiler stays in its build stage",
          "COPY --from=flshbos /out /flshbos-bin" in get(ROOT + "/Containerfile").decode()
          and "gcc" not in get(BF + "/build.sh").decode())
    v = get(BF + "/flshbos/flsh/VENDORED").decode()
    check("flsh: named commit, license and notice", re.search(r"Commit: [0-9a-f]{40}", v)
          and os.path.exists(BF + "/flshbos/flsh/LICENSE") and os.path.exists(BF + "/flshbos/flsh/NOTICE"))


# ---- found by review --------------------------------------------------------------------------------------------------
def test_only_the_named_disk():
    k = Disks()
    check("another system plugged in is not taken for the one the boot entry names",
          raises(lambda: disk.open_system({"root": "gone-1"}, k.devs, mnt=k.d + "/mnt", run=k.run, frozen=False),
                 disk.Error) and not k.calls, k.calls)
    check("nor another boot partition", disk.find_boot(k.devs, "gone-2", k.d + "/b", True, k.run) is None and not k.calls,
          k.calls)
    lay = disk.open_system({}, k.devs, mnt=k.d + "/mnt2", run=k.run, frozen=False)
    check("an entry without a disk name still looks around", lay.deploy.endswith(cs("a") + ".0"))


def test_default_without_passwords():
    k = Disks()
    put(k.d + "/dev-root/root/ostree/deploy/default/deploy/%s.0/etc/shadow" % cs("a"), "anna:!:1::::::\n")
    lay = disk.open_system({"root": "root-1", "boot": "boot-1"}, k.devs, mnt=k.d + "/mnt", run=k.run, frozen=False)
    check("changes still go to the default version, passwords come from the older one",
          lay.deploy.endswith(cs("a") + ".0") and lay.accounts.endswith(cs("b") + ".0"), lay.dump())
    seen = []
    old = sys.stdout
    sys.stdout = io.StringIO()
    try:
        answers = iter(["anna", "pw"])
        init.login(lay, None, {}, ask=lambda p, h=False: next(answers), count=lambda add=0: 0,
                   check=lambda e, u, n, p: seen.append(e) or (n, 1, 1, "/", False))
    finally:
        sys.stdout = old
    check("the login looks there", seen == [lay.accounts + "/etc"], seen)
    k = Disks("UUID=root-1 /var btrfs subvol=var 0 0\n")
    lay = disk.open_system({}, k.devs, mnt=k.d + "/mnt", frozen=False, run=lambda a, d=None: (1, "bad") if any(
        "subvol=var" in x for x in a) else k.run(a, d))
    check("fstab names a /var that does not mount: nothing is written beside it",
          raises(lambda: disk.writable(lay, "var", run=k.run).__enter__(), disk.Error), lay.damaged)


def test_guessing_and_shells():
    lay = disk.Layout(deploy="/d")
    counts, restarted = [0], []

    def count(add=0):
        counts[0] += add
        return counts[0]

    def once(passwords):
        answers = iter(x for p in passwords for x in ("anna", p))
        return init.login(lay, None, {}, ask=lambda p, h=False: next(answers), count=count, wait=lambda s: None,
                          check=lambda e, u, n, p: (n, 1, 1, "/", False) if p == "good" else None,
                          restart=restarted.append)
    old = sys.stdout
    sys.stdout = io.StringIO()
    try:
        for _ in range(8):
            once(["good"])
        check("right passwords never add up to a restart", not restarted and counts[0] == 0, counts)
        once(["x", "x", "x", "x", "good"])
        check("a right password does not forget the wrong ones", once(["x", "good"]) is None and restarted == ["reboot"],
              (restarted, counts))
    finally:
        sys.stdout = old
    d = tmp()
    accounts(d)
    for shell in ("/sbin/nologin", "/usr/sbin/nologin", "/bin/false"):
        put(d + "/etc/passwd", "anna:x:1000:1000::/var/home/anna:%s\n" % shell)
        check("an account that may not log in: " + shell,
              auth.check(d + "/etc", d + "/usr/lib", "anna", "correct horse") is None)


def test_damaged_disk_waits():
    tries, menus = [], []

    def opener(want, devs):
        tries.append(1)
        if len(tries) == 1:
            raise OSError(117, "Structure needs cleaning")
        return "layout"
    old = sys.stdout
    sys.stdout = io.StringIO()
    try:
        got = init.open_screen({}, None, {"keymap": "us"}, devices=lambda: [], opener=opener,
                               menu=lambda *a: menus.append(1))
    except OSError as e:
        got = e
    finally:
        sys.stdout = old
    check("an error from the disk is said and waits, it does not end the login", got == "layout" and menus == [1], got)


def test_read_only_again():
    d = tmp()
    code = """import os, signal, sys
sys.path.insert(0, sys.argv[1])
import disk
log = open(sys.argv[2], "a", buffering=1)
def run(argv, data=None):
    log.write(argv[2] + "\\n")
    return 0, ""
try:
    with disk.writable(disk.Layout(sysroot="/s", var="/v", home="/h"), "home", run=run):
        held = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        if {signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP} <= held:
            log.write("held\\n")
        os.kill(os.getpid(), int(sys.argv[3]))
        log.write("done\\n")
except KeyboardInterrupt:
    log.write("interrupted\\n")
"""
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        log = d + "/%d" % sig
        r = subprocess.run([sys.executable, "-B", "-c", code, os.path.join(SF, "usr/lib/flshbos"), log, str(int(sig))],
                           capture_output=True, timeout=60)
        lines = get(log).decode().split()
        check("signal %d during a change: read-only again first, then it counts" % sig,
              lines[:4] == ["remount,rw", "held", "done", "remount,ro"]
              and (lines[4:] == ["interrupted"] if sig == signal.SIGINT else r.returncode == -sig), (lines, r.returncode))
    err, old = io.StringIO(), sys.stderr
    sys.stderr = err
    try:
        with disk.writable(disk.Layout(home="/h"), "home",
                           run=lambda a, d=None: (32, "mount point is busy") if a[2] == "remount,ro" else (0, "")):
            pass
    finally:
        sys.stderr = old
    check("it cannot be made read-only again: said", "stays writable" in err.getvalue() and "busy" in err.getvalue(),
          err.getvalue())


def test_choice_without_var():
    for what, kw in (("hibernated", {"frozen": True}), ("damaged", {"damaged": "x"}), ("full", {})):
        o = Out(**kw)
        put(o.w.root + "/sysroot/boot/grub2/grubenv", "unstick_try=spare\n")
        real = B.rearm
        if what == "full":
            def full(s):
                raise OSError(28, "No space left on device")
            B.rearm = full
        try:
            spare.chose(o.s, lambda p: True)
        finally:
            B.rearm = real
        check("%s system: the choice still ends the spare piece as the default" % what,
              B.counter(o.s) == "retry" and o.rw()[-1:] == [o.lay.sysroot + "/boot"] and sorted(o.rw()) == sorted(o.ro()),
              (B.counter(o.s), o.mounts))


def test_labels_stay_at_home():
    o = Out()
    put(o.lay.deploy + "/etc/selinux/targeted/contexts/files/file_contexts", "x")
    put(o.who.home + "/../other/f", "x")
    os.symlink("../other", o.who.home + "/away")
    saved = outside.label
    outside.label = lambda p: None
    try:
        for rel in ("../other/f", "away/f", os.path.realpath(o.who.home + "/../other/f")):
            o.mounts.clear()
            with o.s.writable("home", rel, o.who):
                pass
            check("a name from the person's log labels nothing outside their home: %s" % rel[-12:],
                  not [c for c in o.mounts if any(a.endswith("/f") for a in c)], o.mounts)
    finally:
        outside.label = saved


def test_child_stays_a_child():
    d, me = tmp(), os.getpid()
    saved = (os.geteuid, os.setuid, os.setgid, os.initgroups)
    os.geteuid, os.setuid, os.setgid, os.initgroups = lambda: 0, *([lambda *a: None] * 3)

    def interrupted():
        raise KeyboardInterrupt
    try:
        C.as_user(C.Person("ben", 1001, 1001, d, False), interrupted)
    except BaseException:  # noqa
        pass
    finally:
        os.geteuid, os.setuid, os.setgid, os.initgroups = saved
        if os.getpid() != me:
            put(d + "/escaped", "x")
            os._exit(0)
    check("Ctrl+C in the process that reads a home does not let it run on", not os.path.exists(d + "/escaped"))


def test_no_names_from_disk_run():
    rc = get(os.path.join(SF, "usr/lib/flshbos/flshrc")).decode()
    ps1 = re.search(r"^PS1=(.*)$", rc, re.M).group(1)
    check("the prompt does not put the folder name into text that is expanded again (flsh does that with \\w)",
          not re.search(r"\\[wW]", ps1), ps1)
    for n in ("complete.c", "highlight.c"):
        c = get(BF + "/flshbos/flsh/" + n).decode()
        check("flsh never expands a ~word with $ or a backquote by itself: " + n,
              all('strpbrk' in line for line in c.splitlines() if "[0] == '~'" in line and "expand_word" in line)
              and (n != "complete.c" or "&& !strpbrk(dirpart, \"$`\")" in c))


only = [v for k, v in dict(globals()).items() if k.startswith("test_")]
for t in only:
    try:
        t()
    except Exception as e:  # noqa
        import traceback
        fails.append(t.__name__)
        print("FAIL  %s crashed: %r" % (t.__name__, e))
        traceback.print_exc(limit=6)
for d in tmps:
    shutil.rmtree(d, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
sys.exit(1 if fails else 0)
