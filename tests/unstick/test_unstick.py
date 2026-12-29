#!/usr/bin/python3
"""Tests of unstick. No root, no ostree, no GRUB: a folder plays the file system and fake.py the programs.
Run: python3 tests/unstick/test_unstick.py   (TEST_SF overrides the code under test). Run as root (in a container) it only
checks that a home folder is touched with its owner's rights, nothing else. Every rule can fail: see negative-control.sh.
SPDX-License-Identifier: Apache-2.0"""
import builtins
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
SF = os.environ.get("TEST_SF", os.path.join(ROOT, "system_files"))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(SF, "usr/lib", d) for d in ("unstick", "put", "puzzle/pz", "puzzle")]
os.environ["LC_ALL"] = "C"  # the checks read English; test_german() switches by itself
os.environ.pop("LANGUAGE", None)
os.umask(0o022)
import boot as B  # noqa: E402
import cli  # noqa: E402
import core as C  # noqa: E402
import fsafe as F  # noqa: E402
import kinds as K  # noqa: E402

fails, passes, tmps = [], 0, []
SECRETS = ("hunter2-wifi", "ghp_tokentokentoken", "walletcontent", "snap-secret-psk")


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:700]))


def raises(fn, cls):
    try:
        fn()
    except cls:
        return True
    except Exception as e:  # noqa
        print("      other error: %r" % e)
    return False


def cs(c):
    return c * 64


def put(path, data, mode=0o644, mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.islink(path):
        os.unlink(path)
    with open(path, "wb") as f:
        f.write(data.encode() if isinstance(data, str) else data)
    os.chmod(path, mode)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def get(path):
    with open(path, "rb") as f:
        return f.read()


def meta(path):
    st = os.lstat(path)
    return stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid


def tree(base):
    out = {}
    for dp, dirs, files in os.walk(base):
        for n in files + [d for d in dirs if os.path.islink(os.path.join(dp, d))]:
            p = os.path.join(dp, n)
            out[os.path.relpath(p, base)] = os.readlink(p) if os.path.islink(p) else (get(p), meta(p))
    return out


def display(mhz, scale=1.0):
    return json.dumps([{"name": "outputs", "data": [{"connectorName": "HDMI-A-1", "edidHash": "ab", "scale": scale,
                        "mode": {"width": 1920, "height": 1080, "refreshRate": mhz}, "brightness": 0.5}]},
                       {"name": "setups", "data": [{"lidClosed": False, "outputs": [
                           {"enabled": True, "outputIndex": 0, "position": {"x": 0, "y": 0}, "priority": 0}]}]}], indent=4)


def panel(location, extra=""):
    return ("[ActionPlugins][0]\nRightButton;NoModifier=org.kde.contextmenu\n\n[Containments][1]\nplugin=org.kde.plasma.folder\n"
            "wallpaperplugin=org.kde.image\n\n[Containments][2]\nformfactor=%d\nlocation=%d\nplugin=org.kde.panel\n\n"
            "[Containments][2][Applets][3]\nplugin=org.kde.plasma.kickoff\n%s" % (3 if location > 4 else 2, location, extra))


class World:
    """A computer: home, one Put snapshot of it, /etc, /usr/etc, two or more system versions, the boot files."""

    def __init__(self, deps=None):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="unstick-test-"))
        tmps.append(self.root)
        self.home = self.root + "/var/home/anna"
        self.snap = self.root + "/var/home/.put/1/anna"
        self.now = time.time()
        for d in (self.home, self.snap, self.root + "/etc", self.root + "/usr/etc", self.root + "/boot/grub2",
                  self.root + "/boot/loader/entries", self.root + "/var/lib/unstick", self.root + "/usr/bin",
                  self.root + "/proc/sys/kernel/random"):
            os.makedirs(d, exist_ok=True)
        for n in ("ostree", "rpm-ostree", "grub2-editenv", "mount", "systemctl", "loginctl", "kscreen-doctor", "nmcli",
                  "dbus-send", "qdbus-qt6", "notify-send"):
            os.symlink(os.path.join(HERE, "fake.py"), self.root + "/usr/bin/" + n)
        put(self.root + "/var/home/.put/1.json", json.dumps(
            {"number": 1, "epoch": int(self.now - 7200), "kind": "hourly", "reason": "hourly"}))
        self.uptime(3600)
        put(self.root + "/proc/sys/kernel/random/boot_id", "boot-1\n")
        self.fake = {"deps": deps or [self.dep("a", "45.2", "2026-12-20 10:00:00", booted=True),
                                      self.dep("b", "45.1", "2026-12-10 10:00:00")]}
        self.save()
        put(self.root + "/proc/cmdline", "root=UUID=x ostree=/ostree/boot.1/default/%s/0 rhgb quiet\n" % ("aaaaaaaa"))
        self.s = C.Sys(self.root)
        os.environ["PUT_MOCK"] = self.root + "/var"
        os.environ["HOME"] = self.home
        self.who = C.person(self.s)

    def dep(self, c, version, date, **kw):
        checksum = cs(c)
        real = self.root + "/sysroot/ostree/deploy/default/deploy/%s.0" % checksum
        os.makedirs(real + "/etc", exist_ok=True)
        helper = real + "/usr/libexec/unstick/unstick-helper"
        if not kw.pop("plain", False):
            put(helper, "x")
        elif os.path.exists(helper):
            os.unlink(helper)
        link = self.root + "/ostree/boot.1/default/%s/0" % (c * 8)
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if not os.path.islink(link):
            os.symlink(os.path.relpath(real, os.path.dirname(link)), link)
        put(self.root + "/boot/loader/entries/ostree-%d.conf" % (ord(c) - 96),
            "title x\noptions root=UUID=x rw ostree=/ostree/boot.1/default/%s/0 rhgb quiet\nlinux /ostree/%s/vmlinuz\n"
            "initrd /ostree/%s/initramfs.img\n" % (c * 8, c, c))
        return dict({"checksum": checksum, "version": version, "date": date, "booted": False, "staged": False,
                     "pinned": False}, **kw)

    def save(self):
        put(self.root + "/fake.json", json.dumps(self.fake))

    def load(self):
        self.fake = json.loads(get(self.root + "/fake.json"))
        return self.fake

    def calls(self, name=None):
        try:
            lines = get(self.root + "/calls.log").decode().splitlines()
        except FileNotFoundError:
            return []
        return [c for c in map(json.loads, lines) if name is None or c[0] == name]

    def uptime(self, s):
        put(self.root + "/proc/uptime", "%d 0\n" % s)

    def cmdline(self, extra=""):
        put(self.root + "/proc/cmdline", "root=UUID=x ostree=/x rw %s\n" % extra)

    def both(self, rel, old, new, mode=0o644):
        if old is not None:
            put(self.snap + "/" + rel, old, mode, self.now - 9000)
        if new is not None:
            put(self.home + "/" + rel, new, mode, self.now - 60)

    def good(self, *ages, system=None):
        C.save_user(self.who, "good.json", [{"start": self.now - a, "system": system, "version": "x"} for a in ages])

    def items(self, back=0):
        return C.collect(self.s, self.who, back)["items"]

    def pick(self, kind):
        found = [i for i in self.items() if i["kind"] == kind]
        assert len(found) == 1, (kind, [(i["kind"], i.get("rel")) for i in self.items()])
        return found[0]

    def fix(self, kind, rel=None):
        it = self.pick(kind) if rel is None else next(i for i in self.items() if i["rel"].endswith(rel) and i["kind"] == kind)
        return C.home_put(self.s, self.who, it)

    def cli(self, *args):
        env = {"PATH": "/usr/bin", "UNSTICK_ROOT": self.root, "UNSTICK_LIB": os.path.join(SF, "usr/lib/unstick"),
               "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, os.path.join(SF, "usr/bin/unstick")] + list(args), env=env, text=True,
                           capture_output=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr


def test_german():
    import pzl10n
    where = tempfile.mkdtemp(prefix="unstick-l10n-")
    tmps.append(where)
    shutil.copytree(os.path.join(ROOT, "system_files/usr/share/puzzleos/po"), where + "/usr/share/puzzleos/po")
    pzl10n.build(where, kde=False)
    locales = where + "/usr/share/puzzleos/locale"
    w = settings_world()
    before = tree(w.home + "/.config")
    os.environ["PUZZLEOS_LOCALE_DIR"] = locales
    try:
        for lang in ("de_DE.UTF-8", "C"):
            pzl10n.use(lang)
            code, out = typed([""], lambda: cli.interactive(w.s, w.who, 0))
            want = "was soll zurück?" if lang != "C" else "put back which?"
            check("%s: asks in that language, Enter changes nothing" % lang, want in out and tree(w.home + "/.config") == before, out)
            check("%s: yes and no" % lang, typed(["j"], lambda: cli.yes("?"))[0] == (lang != "C")
                  and typed(["y"], lambda: cli.yes("?"))[0] and not typed(["n"], lambda: cli.yes("?"))[0])
        env = {"PATH": "/usr/bin", "UNSTICK_ROOT": w.root, "UNSTICK_LIB": os.path.join(SF, "usr/lib/unstick"),
               "PYTHONDONTWRITEBYTECODE": "1", "LANG": "de_DE.UTF-8", "PUZZLEOS_LOCALE_DIR": locales}
        r = subprocess.run([sys.executable, os.path.join(SF, "usr/bin/unstick"), "--help"], env=env, text=True, capture_output=True)
        check("command: help in German, command names as they are",
              r.returncode == 0 and r.stdout.startswith("Aufruf: unstick") and "unstick auto off" in r.stdout, r.stdout + r.stderr)
    finally:
        del os.environ["PUZZLEOS_LOCALE_DIR"]
        pzl10n.use("C")


def typed(answers, fn):
    """fn() with a terminal on which these answers are typed. Returns (result, everything printed)."""
    it = iter(answers)
    out = io.StringIO()
    old = builtins.input, sys.stdin, sys.stdout

    class Tty(io.StringIO):
        def isatty(self):
            return True

    def ask(prompt=""):
        out.write(prompt)
        return next(it, "")
    builtins.input, sys.stdin, sys.stdout = ask, Tty(), out
    try:
        return fn(), out.getvalue()
    finally:
        builtins.input, sys.stdin, sys.stdout = old


# ---- the file layer ------------------------------------------------------------------------------------------------------
def test_fsafe():
    w = World()
    base, outside = w.home, w.root + "/outside"
    put(outside + "/victim", "precious")
    for bad in ("../x", "/etc/passwd", "a/../../x", "", "a//b", ".", "a/.", "x\0y"):
        check("path refused: %r" % bad, raises(lambda: F.parts(bad), F.Unsafe))
    os.symlink(outside, base + "/dirlink")
    check("a linked folder on the way is refused (read)", raises(lambda: F.read(base, "dirlink/victim"), F.Unsafe))
    new = {"t": "file", "data": b"new", "mode": 0o600, "uid": os.getuid(), "gid": os.getgid(), "mtime": 1}
    check("a linked folder on the way is refused (write)", raises(lambda: F.write(base, "dirlink/victim", new), F.Unsafe))
    check("a linked folder on the way is refused (remove)", raises(lambda: F.write(base, "dirlink/victim", F.NONE), F.Unsafe))
    os.symlink(outside + "/victim", base + "/filelink")
    check("a link is read as a link", F.read(base, "filelink") == dict(F.read(base, "filelink"), t="link", to=outside + "/victim")
          and "data" not in F.read(base, "filelink"))
    F.write(base, "filelink", new)
    check("writing over a link replaces the link, not its target",
          get(outside + "/victim") == b"precious" and not os.path.islink(base + "/filelink") and get(base + "/filelink") == b"new")
    os.mkfifo(base + "/pipe")
    check("a pipe is refused, not opened", raises(lambda: F.read(base, "pipe"), F.Unsafe))
    put(base + "/big", b"x" * (F.MAX_BYTES + 1))
    check("a huge file is refused", raises(lambda: F.read(base, "big"), F.Unsafe))
    put(base + "/open/f", "x")
    os.chmod(base + "/open", 0o777)
    check("with trusted=, a folder others can write is refused",
          raises(lambda: F.write(base, "open/f", new, trusted=os.getuid()), F.Unsafe) and get(base + "/open/f") == b"x")
    put(base + "/exact", b"\xff\x00bytes\r\n", 0o751)
    gid = os.getgid()
    for g in os.getgroups():
        if g != os.getgid():
            try:
                os.chown(base + "/exact", -1, g)
                gid = g
                break
            except OSError:
                pass
    before = F.read(base, "exact")
    F.write(base, "exact", new)
    F.write(base, "exact", F.unpack(json.loads(json.dumps(F.pack(before)))))
    check("exact bytes, mode, group and time come back", get(base + "/exact") == b"\xff\x00bytes\r\n"
          and meta(base + "/exact") == (0o751, os.getuid(), gid) and os.stat(base + "/exact").st_mtime_ns == before["mtime"])
    check("no temporary files stay", not [n for n in os.listdir(base) if n.startswith(".unstick-")])
    seen, real = [], os.fchown
    os.fchown = lambda fd, u, g: seen.append((u, g))
    try:
        F.write(base, "owned", dict(new, uid=12345, gid=23456))
    finally:
        os.fchown = real
    check("the recorded owner and group are set", seen == [(12345, 23456)], seen)


# ---- what is listed ------------------------------------------------------------------------------------------------------
def settings_world():
    w = World()
    w.both(K.DISPLAY, display(60000), display(100000))
    w.both(K.APPLETS, panel(4), panel(5), 0o600)
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\nUse=true\n", "[Layout]\nLayoutList=us\nUse=true\n")
    w.both(".config/kdeglobals", "[General]\nColorScheme=BreezeLight\nXftHintStyle=a\n",
           "[General]\nColorScheme=BreezeDark\nXftHintStyle=a\n")
    os.utime(w.home + "/" + K.APPLETS, (w.now - 600, w.now - 600))
    w.good(3600)
    return w


def test_listing():
    w = settings_world()
    w.both(".config/dolphinrc", "[MainWindow]\nWidth=1\n[General]\nSort=a\n", "[MainWindow]\nWidth=2\n[General]\nSort=a\n")
    w.both(".config/kwinrc", None, None)
    names = {i["kind"]: i["what"] for i in w.items()}
    check("display in plain words", names.get("display-mode") == "60 Hz -> 100 Hz", names)
    check("panel in plain words", names.get("panel-place") == "moved to the left", names)
    check("keyboard in plain words", names.get("keyboard") == "de -> us", names)
    check("theme in plain words", names.get("theme") == "colours BreezeLight -> BreezeDark", names)
    check("window sizes are not a change", not any("dolphin" in (i.get("rel") or "") for i in w.items()), names)
    times = [i["time"] for i in w.items()]
    check("newest first", times == sorted(times, reverse=True) and w.items()[-1]["kind"] == "panel-place", names)
    code, out = w.cli("list")
    check("unstick list: header, numbers, no question", code == 0 and "changed since it last worked (" in out
          and "   1  " in out and "60 Hz -> 100 Hz" in out and "put back which" not in out, out)
    code, out = w.cli()
    check("without a terminal nothing is asked or changed", code == 0 and get(w.home + "/.config/kxkbrc").count(b"=us") == 1, out)


def test_noise():
    """What a VM showed: the first lines must be things a person did, not what the desktop and programs write down."""
    w = World()
    css = "@define-color borders_breeze #4c4e51;\n@define-color error_color_breeze #da4453;\n"
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", "[Layout]\nLayoutList=us\n")
    w.both(K.APPLETS, None, panel(5))
    w.both(".config/gtk-3.0/colors.css", css, css.replace("4c4e51", "000000"))
    w.both(".config/gtk-3.0/gtk.css", None, "@import 'colors.css';")
    w.both(".config/gtk-4.0/colors.css", css, None)
    w.both(".config/gtk-4.0/gtk.css", None, "window { font-size: 40px; }\n")
    w.both(".gtkrc-2.0", 'gtk-toolbar-style=3\ngtk-theme-name="Breeze"\n\n', 'gtk-toolbar-style=1\ngtk-theme-name="Breeze"\n\n')
    w.both(".config/kwinrc", "[Windows]\nPlacement=a\n", "[Windows]\nPlacement=a\n[Tiling][x][]\npadding=4\n")
    w.both(".config/kglobalshortcutsrc", "[kwin][$InverseAction]\nA=B\n", "[kwin][$InverseAction]\nB=A\n")
    w.both(".config/dolphinrc", "[General]\nViewMode=1\n", "[General]\nViewMode=2\n")
    os.utime(w.home + "/.config/dolphinrc", (w.now - 1, w.now - 1))
    put(w.root + "/etc/foomatic/hashes.d/opt-update", "x\n")
    w.good(3600)
    got = [(i["name"], i.get("rel")) for i in w.items()]
    check("desktop files, tiling, shortcut bookkeeping and printer hashes are not listed",
          sorted(n for n, _ in got) == [".config/dolphinrc", ".config/gtk-4.0/gtk.css", "keyboard"], got)
    check("a setting comes before a program's notes, though older", got and got[-1][0] == ".config/dolphinrc", got)
    w.both(".gtkrc-2.0", 'gtk-theme-name="Breeze"\n', 'gtk-theme-name="Other"\n')
    w.both(".Xresources", "a: 1\n", "a: 2\n")
    names = {i.get("rel"): i["name"] for i in w.items()}
    check("a GTK theme change is still listed", names.get(".gtkrc-2.0") == "theme", names)
    check("an X settings file is not called shell", names.get(".Xresources") == "x11", names)


def screens(n, **first):
    outputs = [{"connectorName": "HDMI-A-%d" % i, "edidHash": "e%d" % i} for i in range(n)]
    rows = [{"enabled": True, "outputIndex": i, "position": {"x": 1920 * i, "y": 0}, "priority": i} for i in range(n)]
    rows[0].update(first)
    return json.dumps([{"name": "outputs", "data": outputs}, {"name": "setups", "data": [{"lidClosed": False, "outputs": rows}]}])


def test_noise_shortcuts_and_screens():
    head = "[plasmashell]\n"
    old = head + "old=Meta+O,Meta+O,Open\n"
    w = World()
    w.both(".config/kglobalshortcutsrc", old, head + "old=Meta+O,Meta+O,Oeffnen\nshow=Meta+V,Meta+V,Show\nnone=none,none,No\n")
    w.good(3600)
    check("a program registering its shortcuts is not a change", not w.items(), w.items())
    w.both(".config/kglobalshortcutsrc", old, head + "old=Meta+X,Meta+O,Open\nshow=Meta+V,Meta+V,Show\n")
    got = w.items()
    check("a key the person rebound is", [i["kind"] for i in got] == ["shortcuts"] and [c[1] for c in got[0]["ini"]] == ["old"], got)
    os.unlink(w.home + "/.config/kglobalshortcutsrc")
    os.unlink(w.snap + "/.config/kglobalshortcutsrc")
    check("one screen renumbered by the desktop is not a change",
          not K.display_items(screens(1), screens(1, priority=1)), K.display_items(screens(1), screens(1, priority=1)))
    check("one screen switched off is", len(K.display_items(screens(1), screens(1, enabled=False))) == 1)
    check("two screens rearranged is", len(K.display_items(screens(2), screens(2, position={"x": 3840, "y": 0}))) == 1)


def test_changed_before_it_last_worked():
    w = World()
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", "[Layout]\nLayoutList=us\n")
    w.both(".bashrc", "a\n", "b\n")
    os.utime(w.home + "/.config/kxkbrc", (w.now - 5000, w.now - 5000))  # after the snapshot, before the session
    w.good(3600)
    got = [i["rel"] for i in w.items()]
    check("what was already so when the last good session began is not a change since", got == [".bashrc"], got)
    w.both(".config/systemd/user/x/a.service", "a\n", None)
    check("a removed file whose folder is gone too is still listed",
          ".config/systemd/user/x/a.service" in [i["rel"] for i in w.items()], w.items())


def test_version_names():
    w = World()
    w.fake["deps"][0]["quoted"] = True
    w.save()
    got = [d["version"] for d in C.deployments(w.s)]
    check("the version name is read in both ways ostree prints it", got == ["45.2", "45.1"], got)


def test_secrets_and_odd_names():
    w = World()
    w.good(3600)
    w.both(".config/kwalletrc", "a=1", "a=%s" % SECRETS[2])
    w.both(".config/gh-token.conf", "a=1", SECRETS[1])
    w.both(".config/google-chrome/Default/Cookies", "1", SECRETS[1])
    w.both(".config/brave/Login Data", "1", SECRETS[1])
    w.both(".local/share/keyrings/login.keyring", "1", SECRETS[0])
    w.both(".bashrc", "export A=1\n", "export GITHUB_TOKEN=%s\n" % SECRETS[1])
    w.both(".config/otherrc", "[x]\npassword=1\n", "[x]\npassword=%s\n" % SECRETS[0])
    w.both(".config/odd\nname\x1b[2Jrc", "[a]\nb=1\n", "[a]\nb=2\n")
    rels = [i["rel"] for i in w.items()]
    check("wallets, tokens, browser profiles and keyrings are not listed",
          not [r for r in rels if any(x in r.lower() for x in ("wallet", "token", "chrome", "brave", "keyring", "cookie"))], rels)
    check("the shell file is named", ".bashrc" in rels, rels)
    _, out = typed(["1"], lambda: cli.interactive(w.s, w.who, 0))
    code, listed = w.cli("list")
    check("no secret is ever printed", not [x for x in SECRETS if x in out + listed], out + listed)
    check("odd names cannot write to the terminal", "\x1b" not in out + listed and "odd\nname" not in out + listed, listed)


def test_links():
    w = World()
    w.good(3600)
    outside = w.root + "/outside"
    put(outside + "/passwd", "root:x")
    put(outside + "/dir/x.desktop", "evil")
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", None)
    os.makedirs(w.home + "/.config", exist_ok=True)
    os.symlink(outside + "/passwd", w.home + "/.config/kxkbrc")
    os.symlink(outside + "/dir", w.home + "/.config/autostart")
    put(w.snap + "/.config/autostart/x.desktop", "old")
    before = tree(outside)
    for it in w.items():
        try:
            C.home_put(w.s, w.who, it)
        except (C.Error, F.Unsafe, OSError):
            pass
    check("links in the home folder never lead a write outside", tree(outside) == before, tree(outside))
    check("the link itself was replaced by the old file", not os.path.islink(w.home + "/.config/kxkbrc")
          and b"de" in get(w.home + "/.config/kxkbrc"))
    C.home_undo(w.s, w.who)
    check("undo brings the link back as a link", os.path.islink(w.home + "/.config/kxkbrc")
          and os.readlink(w.home + "/.config/kxkbrc") == outside + "/passwd" and tree(outside) == before)
    w2 = World()
    w2.good(3600)
    put(w2.root + "/outside/secret", "kept")
    os.makedirs(w2.snap + "/.config")
    os.symlink(w2.root + "/outside/secret", w2.snap + "/.config/plainrc")
    w2.both(".config/plainrc", None, "[a]\nb=1\n")
    for it in w2.items():
        C.home_put(w2.s, w2.who, it)
    check("a link in the snapshot is put back as a link, its target is not copied in",
          os.path.islink(w2.home + "/.config/plainrc"))


# ---- put back and undo -----------------------------------------------------------------------------------------------------
def test_put_back_and_undo():
    w = settings_world()
    before = tree(w.home + "/.config")
    msg = w.fix("display-mode")
    d = json.loads(get(w.home + "/" + K.DISPLAY))
    check("the message names both", msg == "display is at 60 Hz. your 100 Hz is kept: unstick undo", msg)
    check("only the display changed", K.mode_of(d[0]["data"][0])[2] == 60000
          and {k for k, v in tree(w.home + "/.config").items() if before.get(k) != v} == {"kwinoutputconfig.json"})
    w.fix("panel-place")
    applets = get(w.home + "/" + K.APPLETS).decode()
    check("panel moved back, file mode kept", "location=4" in applets and "formfactor=2" in applets
          and meta(w.home + "/" + K.APPLETS)[0] == 0o600, applets)
    check("one change: theme and keyboard stay", "BreezeDark" in get(w.home + "/.config/kdeglobals").decode()
          and b"=us" in get(w.home + "/.config/kxkbrc"))
    check("what was put back is no longer listed", not [i for i in w.items() if i["kind"] in ("display-mode", "panel-place")])
    C.home_undo(w.s, w.who)
    C.home_undo(w.s, w.who)
    check("two undos: every file has its exact bytes, owner and mode again", tree(w.home + "/.config") == before)
    check("nothing left to undo", raises(lambda: C.home_undo(w.s, w.who), C.Error))
    C.save_user(w.who, "log.json", [{"rel": ".bashrc", "name": "a\x1b]0;x\x07", "what": "b\x1b[2J", "after": None,
                                     "before": {"t": "none"}}])
    said = C.home_undo(w.s, w.who, True)
    check("a crafted undo record cannot drive the terminal", said and said.isprintable() and "a?]0;x?" in said, repr(said))
    w.fix("theme")
    put(w.home + "/.config/kdeglobals", get(w.home + "/.config/kdeglobals") + b"[Later]\nx=1\n")
    C.home_undo(w.s, w.who)
    text = get(w.home + "/.config/kdeglobals").decode()
    check("undo keeps what was changed later", "BreezeDark" in text and "[Later]\nx=1" in text, text)
    w.both(".bashrc", "old\n", "new\n", 0o640)
    w.fix("whole", ".bashrc")
    put(w.home + "/.bashrc", "newer\n", 0o640)
    check("a file changed again is not overwritten without asking",
          C.home_undo(w.s, w.who) is None and get(w.home + "/.bashrc") == b"newer\n")
    code, out = w.cli("undo")
    check("without a terminal the answer is no", code == 0 and get(w.home + "/.bashrc") == b"newer\n", out)
    typed(["y"], lambda: cli.undo(w.s, w.who, cli.yes))
    check("after yes it is", get(w.home + "/.bashrc") == b"new\n" and meta(w.home + "/.bashrc")[0] == 0o640)
    mode = w.home + "/.config/autostart/thing.desktop"
    w.both(".config/autostart/thing.desktop", None, "[Desktop Entry]\n", 0o755)
    w.fix("whole", "thing.desktop")
    check("something added is removed", not os.path.exists(mode))
    C.home_undo(w.s, w.who)
    check("and undo brings it back with its mode", get(mode) == b"[Desktop Entry]\n" and meta(mode)[0] == 0o755)
    w.both(".config/autostart/gone.desktop", "was here\n", None)
    w.fix("whole", "gone.desktop")
    check("something removed comes back", get(w.home + "/.config/autostart/gone.desktop") == b"was here\n")


def test_one_of_two_in_one_file():
    w = World()
    wall = "\n[Containments][1][Wallpaper][org.kde.image][General]\nImage=%s\n"
    old, new = panel(4) + wall % "a.png", panel(5) + wall % "b.png"
    w.both(K.APPLETS, old, new)
    w.good(3600)
    w.fix("panel-place")
    text = get(w.home + "/" + K.APPLETS).decode()
    check("two changes in one file: only the picked one goes back", text == old.replace("a.png", "b.png"), text)
    check("the other is still listed", [i["kind"] for i in w.items()] == ["wallpaper"], w.items())
    C.home_undo(w.s, w.who)
    check("undo of one key change gives the exact file again", get(w.home + "/" + K.APPLETS).decode() == new)
    changed = K.ini_set(b"# c\n[a]\nx = 1\nkeep=\xff\r\n\n[b]\ny=2\n", [("[a]", "x", "3"), ("[b]", "y", None), ("[c]", "z", "4")])
    check("other lines of a settings file stay byte for byte", changed == b"# c\n[a]\nx=3\nkeep=\xff\r\n\n[c]\nz=4\n", changed)


def test_asking():
    w = settings_world()
    before = tree(w.home + "/.config")
    for answer in ("", "0", "99", "x", "-1"):
        typed([answer], lambda: cli.interactive(w.s, w.who, 0))
    check("no number, no change", tree(w.home + "/.config") == before)
    code, out = typed(["1"], lambda: cli.interactive(w.s, w.who, 0))
    check("the number picks that line", "put back which? " in out and "unstick undo" in out and tree(w.home + "/.config") != before, out)
    check("command: unknown words print the help, exit 2", w.cli("reset")[0] == 2 and w.cli("list", "--back", "x")[0] == 2)
    check("command: --help", w.cli("--help")[0] == 0 and "never resets everything" in w.cli("--help")[1])


def test_live_session():
    w = settings_world()
    put(w.root + "/run/user/%d/wayland-0" % os.getuid(), "")
    file_before = get(w.home + "/" + K.DISPLAY)
    w.fix("display-mode")
    check("running desktop: kscreen-doctor sets the display, the file is left to KWin",
          w.calls("kscreen-doctor")[-1][1:] == ["output.HDMI-A-1.mode.1920x1080@60"] and get(w.home + "/" + K.DISPLAY) == file_before)
    C.home_undo(w.s, w.who)
    check("undo sets the newer one again", w.calls("kscreen-doctor")[-1][1:] == ["output.HDMI-A-1.mode.1920x1080@100"])
    w.fake["kscreen_rc"] = 1
    w.save()
    check("refused by the desktop: nothing changed, nothing logged",
          raises(lambda: w.fix("display-mode"), C.Error) and C.home_log(w.who) == [] and get(w.home + "/" + K.DISPLAY) == file_before)
    w.fake.update(kscreen_rc=0, active=["plasma-plasmashell.service"])
    w.save()
    w.fix("panel-place")
    verbs = [c[2] for c in w.calls("systemctl") if c[1] == "--user"]
    check("the panel: plasmashell is stopped, then started", verbs == ["is-active", "stop", "start"] or verbs[-3:] == ["--quiet", "stop", "start"]
          or ("stop" in verbs and "start" in verbs and verbs.index("stop") < verbs.index("start")), verbs)
    w.fake["stop_fails"] = True
    w.save()
    before = get(w.home + "/" + K.APPLETS)
    check("if it cannot be stopped nothing is written", raises(lambda: C.home_undo(w.s, w.who), C.Error)
          and get(w.home + "/" + K.APPLETS) == before)


def test_good_points():
    w = World()
    w.uptime(100)
    C.session(w.s, w.who, "start")
    w.uptime(100 + C.WORKED_SECONDS - 1)
    C.session(w.s, w.who, "end")
    check("a short session is not a good point", C.points(w.who) == [])
    w.uptime(100 + C.WORKED_SECONDS)
    C.session(w.s, w.who, "end")
    check("a long one that ended is", len(C.points(w.who)) == 1 and C.points(w.who)[0]["system"] == cs("a"))
    put(w.root + "/proc/sys/kernel/random/boot_id", "boot-2\n")
    w.uptime(99999)
    C.session(w.s, w.who, "end")
    check("a session cut off by a power-off never counts", len(C.points(w.who)) == 1)
    w = World()
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", "[Layout]\nLayoutList=us\n")
    put(w.root + "/var/home/.put/2.json", json.dumps({"number": 2, "epoch": int(w.now - 1000), "kind": "hourly"}))
    put(w.root + "/var/home/.put/2/anna/.config/kxkbrc", "[Layout]\nLayoutList=us\n")
    w.good(5000, 500)
    res = C.collect(w.s, w.who)
    check("compared with the last good point", not res["items"] and res["older"], res)
    _, out = typed(["o", "1"], lambda: cli.interactive(w.s, w.who, 0))
    check("o looks further back", "nothing changed since it last worked" in out and b"=de" in get(w.home + "/.config/kxkbrc"), out)
    seen = World()
    seen.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", "[Layout]\nLayoutList=de\n")
    seen.s.outside, seen.s.since = True, "in the last 7 days"
    _, out = typed([], lambda: cli.table(C.collect(seen.s, seen.who)))
    check("an empty list from outside says nothing changed", "nothing changed in the last 7 days." in out, out)
    w = World()
    w.both(".config/kxkbrc", "[Layout]\nLayoutList=de\n", "[Layout]\nLayoutList=us\n")
    w.uptime(100)
    res = C.collect(w.s, w.who)
    check("no good point yet: says so, compares with before this start",
          res["header"].startswith("no session that worked is recorded yet") and len(res["items"]) == 1, res)
    os.unlink(w.root + "/var/home/.put/1.json")
    res = C.collect(w.s, w.who)
    check("no snapshot: says so instead of guessing", not res["items"] and any("snapshot" in n for n in res["notes"]), res)


# ---- /etc and the system version ---------------------------------------------------------------------------------------------
def etc_world():
    w = World()
    prev = w.root + "/sysroot/ostree/deploy/default/deploy/%s.0/etc" % cs("b")
    old, new = w.now - 90000, w.now - 60
    w.good(3600)

    def pair(rel, a, b, mode=0o644, t=new):
        if a is not None:
            put(prev + "/" + rel, a, mode, old)
        if b is not None:
            put(w.root + "/etc/" + rel, b, mode, t)
    pair("hostname", "anna-pc\n", "other\n", 0o640)
    pair("NetworkManager/system-connections/Home.nmconnection", "psk=snap-secret-psk\n", "psk=%s\n" % SECRETS[0], 0o600)
    pair("same", "x", "x")
    pair("untouched", "a", "b", t=old)
    pair("shadow", "a", "b")
    pair("passwd", "a", "b")
    pair("ssh/ssh_host_ed25519_key", None, "k")
    pair("fstab", None, "x")
    pair("added.conf", None, "new\n")
    pair("removed.conf", "back\n", None)
    os.utime(w.root + "/etc", (new, new))
    return w, prev


def test_etc():
    w, prev = etc_world()
    items = {i["rel"]: i for i in w.items() if i["scope"] == "etc"}
    check("/etc: changed, added and removed are listed", set(items) == {"hostname", "added.conf", "removed.conf",
          "NetworkManager/system-connections/Home.nmconnection"}, sorted(items))
    code, out = w.cli("list")
    check("network connections are named only", "connection Home changed" in out and SECRETS[0] not in out and "psk" not in out, out)
    before = tree(w.root + "/etc")
    for rel in list(items):
        C.etc_put(w.s, rel)
    check("put back: old contents", get(w.root + "/etc/hostname") == b"anna-pc\n" and not os.path.exists(w.root + "/etc/added.conf")
          and get(w.root + "/etc/removed.conf") == b"back\n")
    check("network is reloaded", ["nmcli", "connection", "reload"] in w.calls("nmcli"))
    log = w.root + "/var/lib/unstick/log.json"
    check("the copies of replaced files are readable by root only", meta(log)[0] == 0o600)
    stamp = os.lstat(w.root + "/etc/hostname").st_mtime_ns
    for _ in items:
        C.system_undo(w.s)
    check("an undone /etc file is the newest change (pzsync goes by time)",
          os.lstat(w.root + "/etc/hostname").st_mtime_ns > stamp)
    check("undo: exact bytes, owner and mode in /etc", tree(w.root + "/etc") == before, sorted(set(tree(w.root + "/etc")) ^ set(before)))
    for rel in ("cups/printers.conf", "rootonly.conf"):
        put(prev + "/" + rel, "a", mtime=w.now - 90000)
        put(w.root + "/etc/" + rel, "b")
    os.chmod(w.root + "/etc/rootonly.conf", 0)
    os.utime(w.root + "/etc", (w.now - 90000, w.now - 90000))
    os.makedirs(w.root + "/etc/audit")
    os.chmod(w.root + "/etc/audit", 0)
    os.makedirs(w.root + "/etc/NetworkManager/system-connections", exist_ok=True)
    os.chmod(w.root + "/etc/NetworkManager/system-connections", 0)
    res = C.collect(w.s, w.who)
    rels = [i["rel"] for i in res["items"]]
    os.chmod(w.root + "/etc/audit", 0o755)
    os.chmod(w.root + "/etc/NetworkManager/system-connections", 0o755)
    check("what cannot be compared is not called a change", "rootonly.conf" not in rels and "cups/printers.conf" not in rels, rels)
    check("only the network folder is mentioned as hidden", len(res["notes"]) == 1 and res["notes"][0].startswith("network:"), res["notes"])
    was = os.path.dirname(prev) + "/usr/etc"
    for rel in ("dropped.conf", "edited.conf"):
        put(was + "/" + rel, "shipped before")
        put(prev + "/" + rel, "shipped before" if rel == "dropped.conf" else "mine")
    for base in (was, prev):
        os.makedirs(base + "/systemd/system/a.wants", exist_ok=True)
        os.symlink("/usr/lib/systemd/system/old.service", base + "/systemd/system/a.wants/old.service")
    os.makedirs(w.root + "/etc/systemd/system/a.wants", exist_ok=True)
    put(w.root + "/etc/touch", "")
    os.unlink(w.root + "/etc/touch")
    rels = [i["rel"] for i in w.items()]
    check("files another system simply does not ship are not called removed by you",
          "dropped.conf" not in rels and "systemd/system/a.wants/old.service" not in rels, rels)
    check("a file you had changed and that is gone is still listed", "edited.conf" in rels, rels)
    put(prev + "/updated.conf", "of the old system", mtime=w.now - 90000)
    put(w.root + "/etc/updated.conf", "new default")
    put(w.root + "/usr/etc/updated.conf", "new default")
    check("what an update brought is not called a change", "updated.conf" not in [i["rel"] for i in w.items()])
    for bad in ("../var/lib/unstick/log.json", "/etc/hostname", "shadow", "passwd", "ssh/ssh_host_ed25519_key", "a/../shadow"):
        check("/etc refuses %r" % bad, raises(lambda: C.etc_put(w.s, bad), (C.Error, F.Unsafe)))
    check("an unchanged file is not rewritten", raises(lambda: C.etc_put(w.s, "same"), C.Error))
    outside = w.root + "/outside"
    put(outside + "/x", "keep")
    put(prev + "/linkdir/x", "old")
    os.symlink(outside, w.root + "/etc/linkdir")
    check("/etc: a linked folder is not written through", raises(lambda: C.etc_put(w.s, "linkdir/x"), (C.Error, F.Unsafe))
          and get(outside + "/x") == b"keep")
    os.makedirs(w.root + "/etc/loose")
    put(prev + "/loose/f", "old")
    put(w.root + "/etc/loose/f", "new")
    os.chmod(w.root + "/etc/loose", 0o777)
    check("/etc: a folder others can write is not trusted", raises(lambda: C.etc_put(w.s, "loose/f"), F.Unsafe))
    w.who.admin = False
    it = {"scope": "etc", "rel": "hostname"}
    put(w.root + "/etc/hostname", "other\n")
    check("without an administrator account no system change", raises(lambda: cli.apply(w.s, w.who, it), C.Error)
          and get(w.root + "/etc/hostname") == b"other\n")


def test_system_version():
    w = World()
    w.good(3600, system=cs("b"))
    it = w.pick("system")
    check("the system version is listed", it["what"] == "45.1 -> 45.2", it)
    msg = C.system_put(w.s, cs("b"))
    check("going back: previous version first, said so", w.load()["deps"][0]["checksum"] == cs("b") and "after a restart" in msg, msg)
    check("and the left version is not installed again", B.state(w.s)["hold"] == ["sha256:" + cs("a")])
    check("not listed twice", not [i for i in w.items() if i["kind"] == "system"])
    C.system_undo(w.s)
    check("undo: the newer one again", w.load()["deps"][0]["checksum"] == cs("a") and B.state(w.s)["hold"] == [])
    check("a version that is gone cannot be chosen", raises(lambda: C.system_put(w.s, cs("f")), C.Error))


# ---- two failed starts ---------------------------------------------------------------------------------------------------
def grub(w):
    """What GRUB does with our block at one start: returns the entry it makes the default (None: unchanged)."""
    cfg = get(w.root + "/boot/grub2/custom.cfg").decode()
    block = cfg[cfg.index(B.MARK_A):cfg.index(B.MARK_B)]
    keep, depth = [], 0
    for ln in block.split("\n"):
        if ln.startswith("menuentry "):
            depth = 1
        elif depth and ln == "}":
            depth = 0
        elif not depth:
            keep.append(ln)
    envf = w.root + "/boot/grub2/grubenv"
    env = get(envf).decode() if os.path.exists(envf) else ""
    head = "".join("%s\n" % ln for ln in env.splitlines() if ln)
    script = ('default=\nset() { export "$1"; }\nsave_env() { echo "SAVE $1=${!1}"; }\n' + head + "\n".join(keep)
              + '\necho "DEFAULT $default"\n')
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout
    for ln in out.splitlines():
        if ln.startswith("SAVE "):
            w.s.run(["/usr/bin/grub2-editenv", envf, "set", ln[5:]])
    return out.split("DEFAULT ")[1].strip() or None


def update_world(**kw):
    """Running a (which worked); an update b has just been put first."""
    w = World()
    old = w.dep("a", "45.1", "2026-12-10 10:00:00", booted=True)
    new = w.dep("b", "45.2", "2026-12-20 10:00:00", **kw)
    pin = w.dep("c", "44.0", "2026-10-01 10:00:00", pinned=True)
    w.fake = {"deps": [new, old, pin]}
    w.save()
    w.s.save("state.json", {"ok": [cs("a")]})
    B.shutdown(w.s)
    return w


def boot_into(w, c, extra=""):
    w.load()
    for d in w.fake["deps"]:
        d["booted"] = d["checksum"] == cs(c)
    w.save()
    w.cmdline(extra)
    w.uptime(30)
    B.boot(w.s)


def cfg(w):
    return get(w.root + "/boot/grub2/custom.cfg").decode()


def test_boot_entry():
    w = World()
    put(w.root + "/boot/grub2/custom.cfg", "# mine\nset menu_color_normal=light-gray/black\n")
    B.boot(w.s)
    text = cfg(w)
    check("boot entry Unstick: text target, same kernel, no splash", 'menuentry "Unstick" --id unstick {' in text
          and "linux /ostree/a/vmlinuz" in text and "systemd.unit=unstick.target" in text and "rhgb" not in text, text)
    check("no root shell words in the entry", not [x for x in ("init=", "single", "rd.break", "emergency", "rescue") if x in text])
    check("what was in custom.cfg stays", text.startswith("# mine\nset menu_color_normal"))
    check("nothing counts without a new version", "unstick_try" not in text)
    n = len(w.calls("mount"))
    B.boot(w.s)
    check("/boot is not written again without a change", len(w.calls("mount")) == n and cfg(w) == text)
    check("/boot is read-only again afterwards", w.calls("mount")[-1][2] == "remount,ro")


def test_undo_right_after_going_back():
    """'unstick undo' before the previous version has run for two minutes: the new one must really start next."""
    w = update_world()
    for _ in range(3):
        grub(w)
    boot_into(w, "a", "unstick.fell=" + cs("b")[:16])
    check("undo early: we are on the previous one, still being counted", B.state(w.s)["armed"]["stage"] == 2)
    code, out = w.cli("undo")
    check("undo early: the new one is first again", code == 0 and w.load()["deps"][0]["checksum"] == cs("b"), out)
    w.fake = w.load()
    B.shutdown(w.s)
    check("undo early: the new one gets two fresh starts", B.counter(w.s) == "0" and "stage" not in B.state(w.s)["armed"]
          and B.state(w.s)["armed"]["fallback"] == cs("a"), (B.counter(w.s), B.state(w.s)["armed"]))
    check("undo early: GRUB starts the new one", grub(w) is None and grub(w) is None and grub(w) == "unstick-previous")


def test_two_failed_starts():
    w = update_world()
    home = tree(w.home)
    check("armed at shutdown", B.state(w.s)["armed"]["fallback"] == cs("a") and B.counter(w.s) == "0")
    check("GRUB, first start of the new one", grub(w) is None and B.counter(w.s) == "1")
    boot_into(w, "b")
    check("a start of the new one does not reset the count", B.counter(w.s) == "1")
    B.shutdown(w.s)
    check("turning it off early does not reset it either", B.counter(w.s) == "1" and B.state(w.s)["armed"])
    boot_into(w, "a")
    B.shutdown(w.s)
    check("nor does a visit to the previous one picked in the menu", B.counter(w.s) == "1" and B.state(w.s)["armed"])
    boot_into(w, "b")
    check("GRUB, second start", grub(w) is None and B.counter(w.s) == "2")
    check("GRUB, third start takes the previous one", grub(w) == "unstick-previous" and B.counter(w.s) == "fell")
    check("GRUB keeps taking it, nothing swings back", grub(w) == "unstick-previous" and grub(w) == "unstick-previous")
    fell = "unstick.fell=" + cs("b")[:16]
    check("that entry boots the previous kernel and says why", "linux /ostree/a/vmlinuz" in cfg(w) and fell in cfg(w))
    real, now = time.time, time.time()
    time.time = lambda: now  # both notices in the same second
    boot_into(w, "a", fell)
    check("the previous version is made the default", w.load()["deps"][0]["checksum"] == cs("a"))
    check("now the previous one is counted", B.state(w.s)["armed"]["stage"] == 2 and B.counter(w.s) == "fell2"
          and "unstick_try" in cfg(w))
    check("the pinned version is still there", [d["pinned"] for d in w.load()["deps"]].count(True) == 1 and len(w.fake["deps"]) == 3
          and not [c for c in w.calls() if "undeploy" in c or "pin" in c])
    check("home folders are not touched", tree(w.home) == home)
    B.shutdown(w.s)
    check("turning the previous one off early keeps the count", B.state(w.s)["armed"]["stage"] == 2)
    w.fake = w.load()
    w.uptime(300)
    w.fake.update(sessions=[{"session": "2", "class": "user"}], session_mono=100 * 1000000)
    w.save()
    check("no loop: once the previous one works, nothing counts", B.ok(w.s) and B.state(w.s)["armed"] is None
          and B.counter(w.s) == "" and "unstick_try" not in cfg(w) and grub(w) is None)
    text = cli.notice(w.s, w.who)
    check("said at the next login, once", text and "did not start twice" in text and "45.2" in text and "unstick undo" in text
          and cli.notice(w.s, w.who) is None, text)
    w.fake["deps"].insert(0, w.dep("b", "45.2", "2026-12-20 10:00:00", staged=True))
    w.fake["deps"].pop(2) if w.fake["deps"][2]["checksum"] == cs("b") else None
    w.save()
    check("the same version staged again is removed", B.held(w.s) and not [d for d in w.load()["deps"] if d.get("staged")]
          and [d["pinned"] for d in w.fake["deps"]].count(True) == 1)
    told = cli.notice(w.s, w.who)
    check("and that is said, once", told and "was not installed" in told and "unstick undo" in told, told)
    time.time = real
    w.fake["deps"].insert(0, w.dep("b", "45.2", "2026-12-20 10:00:00", staged=True))
    w.save()
    B.held(w.s)
    check("not again the next day", cli.notice(w.s, w.who) is None)
    w.load()
    w.fake["deps"].insert(0, w.dep("d", "45.3", "2026-12-22 10:00:00", staged=True))
    w.save()
    check("a newer one is left alone", not B.held(w.s) and w.load()["deps"][0]["checksum"] == cs("d"))
    w.fake["deps"][0] = w.dep("b", "45.2", "2026-12-20 10:00:00", staged=True, pinned=True)
    w.save()
    check("a pinned version is never removed", not B.held(w.s))
    w.fake["deps"].pop(0)
    if not [d for d in w.fake["deps"] if d["checksum"] == cs("b")]:
        w.fake["deps"].append(w.dep("b", "45.2", "2026-12-20 10:00:00"))
    w.save()
    C.system_undo(w.s)
    check("unstick undo tries the new one again", w.load()["deps"][0]["checksum"] == cs("b") and B.state(w.s)["hold"] == [])


def test_start_that_works():
    w = update_world()
    grub(w)
    boot_into(w, "b")
    w.uptime(300)
    w.fake.update(sessions=[{"session": "c1", "class": "greeter"}], session_mono=1000000)
    w.save()
    check("five minutes at the login screen alone is not yet a start that worked", not B.ok(w.s) and B.state(w.s)["armed"])
    w.fake.update(sessions=[{"session": "2", "class": "user"}], session_mono=250 * 1000000)
    w.save()
    check("a session of 50 seconds is too short", not B.ok(w.s))
    w.fake["session_mono"] = 100 * 1000000
    w.save()
    check("a session of two minutes and more: it worked", B.ok(w.s) and B.state(w.s)["armed"] is None and "unstick_try" not in cfg(w)
          and cs("b") in B.state(w.s)["ok"] and B.counter(w.s) == "")
    w = update_world()
    boot_into(w, "b")
    w.uptime(700)
    check("ten minutes up but the login screen is dead: not good", not B.ok(w.s))
    w.fake["active"] = ["display-manager.service"]
    w.save()
    check("ten minutes up with the login screen: good", B.ok(w.s))
    boot_into(w, "a")
    w.fake["deps"].sort(key=lambda d: d["checksum"] != cs("b"))
    w.save()
    B.shutdown(w.s)
    check("a version that has started once is never counted again", B.state(w.s)["armed"] is None)


def test_not_armed_and_switch():
    w = World()
    old = w.dep("a", "45.2", "2026-12-20 10:00:00", booted=True)
    w.fake = {"deps": [w.dep("b", "45.1", "2026-12-10 10:00:00"), old]}
    w.save()
    B.shutdown(w.s)
    check("an older version is never counted", B.state(w.s)["armed"] is None)
    w = update_world(plain=True)
    check("a version without unstick is never counted: it could not say that it started", B.state(w.s)["armed"] is None
          and "unstick_try" not in cfg(w))
    check("and the boot entry is then made from one that has it", "linux /ostree/a/vmlinuz" in cfg(w), cfg(w))
    w = update_world()
    B.auto(w.s, False)
    check("auto off: counter and block gone at once", B.state(w.s)["armed"] is None and B.counter(w.s) == ""
          and "unstick_try" not in cfg(w) and 'menuentry "Unstick"' in cfg(w))
    B.shutdown(w.s)
    check("auto off: nothing is armed", B.state(w.s)["armed"] is None)
    B.auto(w.s, True)
    B.shutdown(w.s)
    check("auto on again", B.state(w.s)["armed"] is not None)
    fell = "unstick.fell=" + cs("b")[:16]
    boot_into(w, "a", fell)
    check("the previous entry picked by hand changes nothing", w.load()["deps"][0]["checksum"] == cs("b")
          and not os.path.exists(w.root + "/var/lib/unstick/notice.json"))
    w = update_world()
    for _ in range(3):
        grub(w)
    w.load()["set_default_fails"] = True
    w.save()
    boot_into(w, "a", "unstick.fell=" + cs("b")[:16])
    check("if the order cannot be changed: stays on the previous one and says so", B.counter(w.s) == "fell"
          and grub(w) == "unstick-previous" and "could not be made the default" in cli.notice(w.s, w.who))
    w = update_world()
    w.fake = w.load()
    w.fake["deps"].sort(key=lambda d: d["checksum"] != cs("a"))
    w.save()
    B.shutdown(w.s)
    check("switching back by hand stops the count", B.state(w.s)["armed"] is None and B.counter(w.s) == "")


def test_screen_and_notice():
    w = settings_world()
    before = tree(w.home + "/.config")
    _, out = typed(["1", "u", ""], lambda: cli.interactive(w.s, w.who, 0, True))
    check("the boot screen: put back, undo, leave", "u: undo" in out and "Enter: restart" in out and tree(w.home + "/.config") == before, out)
    _, out = typed(["99", ""], lambda: cli.interactive(w.s, w.who, 0, True))
    check("the boot screen: a wrong number asks again", out.count("put back which?") == 2, out)
    w.s.save("notice.json", {"id": 7, "text": "something happened\x1b[2J"})
    text = cli.notice(w.s, w.who, mark=False)
    check("a notice cannot drive the terminal", text == "something happened?[2J", repr(text))
    os.unlink(w.root + "/usr/bin/notify-send")
    w.cli("_notice")
    check("a notification that failed does not count as told", cli.notice(w.s, w.who, mark=False) is not None)
    os.symlink(os.path.join(HERE, "fake.py"), w.root + "/usr/bin/notify-send")
    w.cli("_notice")
    check("one that was shown does", cli.notice(w.s, w.who, mark=False) is None and w.calls("notify-send"))


def test_odd_state():
    w = World()
    put(w.home + "/.local/state/unstick/good.json", '[{"start": 1e300}, {"start": "x"}, 5]')
    check("a broken list of good points is ignored", C.points(w.who) == [])
    put(w.home + "/.local/state/unstick/good.json", '{"a": 1}')
    check("so is one of the wrong shape", C.points(w.who) == [])
    w.good(3600)
    put(w.root + "/outside-state", "[]")
    put(w.home + "/.local/state/unstick/log.json", '[{"rel": "../../../etc/x", "before": {"t": "none"}, "time": 1}]')
    before = tree(w.root + "/etc")
    code, out = w.cli("undo")
    check("a forged undo log cannot reach outside the home folder", code == 1 and "Traceback" not in out and tree(w.root + "/etc") == before, out)


# ---- the files of the feature ---------------------------------------------------------------------------------------------
def test_files():
    def text(p):
        return open(os.path.join(SF, p), encoding="utf-8").read()
    from pzlib import consts
    mine = []
    for dp, dirs, files in os.walk(SF):
        for n in files + [d for d in dirs if os.path.islink(os.path.join(dp, d))]:
            rel = "/" + os.path.relpath(os.path.join(dp, n), SF)
            if "unstick" in rel.lower() and "__pycache__" not in rel:
                mine.append(rel)
    missing = [p for p in mine if not any(p == t or p.startswith(t + "/") for t in consts.TOOLS)
               and not p.startswith("/usr/share/polkit-1/actions/")]
    check("every file is in the tool list of other desktops", not missing, missing)
    bs = open(os.path.join(ROOT, "build_files/build.sh")).read()
    check("build.sh makes both programs executable", "/usr/bin/unstick" in bs and "/usr/libexec/unstick/unstick-helper" in bs)
    for p in ("usr/bin/unstick", "usr/libexec/unstick/unstick-helper"):
        check("%s: isolated python, test path never for root" % p, text(p).startswith("#!/usr/bin/python3 -I\n")
              and 'os.geteuid() != 0 and os.environ.get("UNSTICK_LIB")' in text(p) and os.access(os.path.join(SF, p), os.X_OK))
    ml = text("usr/lib/puzzle/menu-login")
    check("login screen: password first, normal accounts, no shell", "systemd.unit=unstick.target" in ml and "getpwnam(user).pw_uid >= 1000" in ml
          and 'if allowed(user) and check(user, pw):' in ml and '["/usr/bin/unstick", "--screen"]' in ml and "bash" not in ml
          and "allowed = account if unstick else admin" in ml)
    sd = "usr/lib/systemd/system/"
    check("unit: runs at shutdown after the finalizer", "Before=ostree-finalize-staged.service" in text(sd + "unstick-boot.service")
          and "ExecStop=/usr/libexec/unstick/unstick-helper shutdown" in text(sd + "unstick-boot.service"))
    check("unit: no permanently running process", all("Type=oneshot" in text(sd + u) for u in ("unstick-boot.service", "unstick-ok.service", "unstick-held.service"))
          and "Type=oneshot" in text("usr/lib/systemd/user/unstick-session.service"))
    check("unit: the Unstick screen needs no desktop", "Requires=basic.target" in text(sd + "unstick.target")
          and "multi-user" not in text(sd + "unstick.target"))
    pol = text("usr/share/polkit-1/actions/org.puzzleos.unstick.policy")
    check("polkit: always the administrator password", pol.count("<allow_") == 3 and pol.count(">auth_admin<") == 3)
    h = C.mock_root
    os.environ["UNSTICK_ROOT"] = "/tmp"
    os.environ["PKEXEC_UID"] = "1000"
    check("the test hook is ignored under pkexec", h() == "")
    del os.environ["PKEXEC_UID"], os.environ["UNSTICK_ROOT"]
    w = World()
    env = {"PATH": "/usr/bin", "UNSTICK_ROOT": w.root, "UNSTICK_LIB": os.path.join(SF, "usr/lib/unstick"), "PKEXEC_UID": "1000"}
    r = subprocess.run([sys.executable, os.path.join(SF, "usr/libexec/unstick/unstick-helper"), "boot"], env=env, capture_output=True, text=True)
    check("the helper does nothing without root", r.returncode == 1, r.stderr)
    if shutil.which("grub2-script-check"):
        w = update_world()
        r = subprocess.run(["grub2-script-check", w.root + "/boot/grub2/custom.cfg"], capture_output=True, text=True)
        check("grub2-script-check accepts the block", r.returncode == 0, r.stderr)
    else:
        print("      (grub2-script-check not here: not run)")


def test_as_root():
    if os.geteuid() != 0:
        print("      (not root: the drop to the owner's rights is not tested in this run)")
        return
    d = tempfile.mkdtemp(prefix="unstick-root-")
    tmps.append(d)
    os.chmod(d, 0o755)
    os.mkdir(d + "/home")
    os.chown(d + "/home", 65534, 65534)
    put(d + "/rootfile", "root", 0o600)
    who = C.Person("nobody", 65534, 65534, d + "/home", False)
    check("home work runs as the owner", C.as_user(who, lambda: os.getuid()) == 65534)
    check("and cannot reach what the owner cannot", raises(lambda: C.as_user(who, lambda: get(d + "/rootfile").decode()), C.Error))


only_root = os.geteuid() == 0  # as root the test folder is ignored by design: only the privilege drop is tried
for t in [test_as_root] if only_root else [v for k, v in dict(globals()).items() if k.startswith("test_")]:
    try:
        t()
    except Exception as e:  # noqa
        import traceback
        fails.append(t.__name__)
        print("FAIL  %s crashed: %r" % (t.__name__, e))
        traceback.print_exc(limit=4)
for d in tmps:
    shutil.rmtree(d, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
sys.exit(1 if fails else 0)
