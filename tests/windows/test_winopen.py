#!/usr/bin/env python3
"""The question before a Windows program runs. Run: python3 tests/windows/test_winopen.py
On a PuzzleOS host it also builds the real dialogs without a screen (Qt offscreen, Gtk on a private broadwayd).
WINOPEN_UNDER_TEST, WINDOWS_ROOT override the code under test; SHOTS=DIR saves pictures of the dialogs."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib

sys.dont_write_bytecode = True
for k in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"):      # nothing may ever show on a real screen
    os.environ.pop(k, None)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("WINDOWS_ROOT") or os.path.join(HERE, "..", "..", "system_files")
PROG = os.environ.get("WINOPEN_UNDER_TEST") or os.path.join(ROOT, "usr/bin/puzzle-winopen")
loader = importlib.machinery.SourceFileLoader("winopen", PROG)
W = importlib.util.module_from_spec(importlib.util.spec_from_loader("winopen", loader))
loader.exec_module(W)

fails = 0


def check(name, ok, extra=""):
    global fails
    print("  %-72s %s" % (name, "ok" if ok else "FAIL " + str(extra)[:300]))
    fails += 0 if ok else 1


tmp = tempfile.mkdtemp()
NOWHERE = os.path.join(tmp, "nowhere")
yes = os.path.join(tmp, "yes")
open(yes, "w").write("#!/bin/sh\n")
os.chmod(yes, 0o755)


def world(wine=True, bottles=True, user=False):
    d = tempfile.mkdtemp(dir=tmp)
    env = {"HOME": d, "FLATPAK_SYSTEM_DIR": os.path.join(d, "system")}
    if bottles:
        base = os.path.join(d, ".local/share/flatpak") if user else env["FLATPAK_SYSTEM_DIR"]
        os.makedirs(os.path.join(base, "app", "com.usebottles.bottles", "current"))
    W.WINE, W.FLATPAK = (yes if wine else NOWHERE), yes
    return env


HEADS = {".msi": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", ".lnk": b"L\0\0\0\x01\x14\x02\0"}


def mkfile(name, data=None, sub="files"):
    if data is None:
        data = HEADS.get(os.path.splitext(name)[1].lower(), b"MZ") + b"\0" * 100
    d = tempfile.mkdtemp(prefix=sub, dir=tmp)
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    return p


def go(path, answer, env=None, argv=None):
    """Runs main with a scripted answer. Returns (exit code, dialogs shown, programs started, messages)."""
    seen, ran, said = [], [], []

    def ask(h, l, b):
        seen.append((h, l, b))
        return answer

    cwd = os.getcwd()
    rc = W.main(argv or [path], env=env if env is not None else world(), ask=ask,
                execv=lambda p, a: ran.append((a, os.getcwd())), tell=said.append)
    os.chdir(cwd)
    return rc, seen, ran, said


def labels(b):
    return [a for a, _ in b]


print("nothing runs without the answer")
exe = mkfile("setup.exe")
for answer in ("cancel", "", "yes", "Run", None, True):
    rc, seen, ran, _ = go(exe, answer)
    check("answer %r starts nothing" % (answer,), ran == [] and len(seen) == 1)
rc, seen, ran, said = go(exe, None)
check("no dialog possible: says so, exit 3", rc == 3 and "nothing was started" in said[0])
heading, lines, buttons = seen[0]
check("Cancel is there, last (the default)", buttons[-1] == ("cancel", "Cancel"), buttons)
check("Run and Open in Bottles offered", labels(buttons) == ["run", "bottles", "cancel"], buttons)
check("name, size and the warning are shown", "setup.exe" in heading and "102 bytes" in lines[0]
      and any("read and change your files" in x for x in lines), lines)
rc, seen, ran, _ = go(exe, "run")
check("Run: through the small shell line, in the file's folder", rc == 0 and ran[0][0] ==
      ["/bin/sh", "-c", W.RUN_SCRIPT, "puzzle-winopen", yes, W.NOTIFY, W.TITLE, W.FAILED, exe]
      and ran[0][1] == os.path.realpath(os.path.dirname(exe)), ran)
rc, seen, ran, _ = go(exe, "bottles")
check("Bottles: through the file portal, one file", ran[0][0] == [yes, "run", "--file-forwarding", "com.usebottles.bottles",
      "--executable", "@@", exe, "@@"], ran)

print("what Wine and the person really get")
fake, notes = os.path.join(tmp, "fake-wine"), os.path.join(tmp, "fake-notify")
for f, body in ((fake, 'printf "%s\\n" "$@" > "$OUT/wine"\nexit "${RC:-0}"\n'), (notes, 'printf "%s\\n" "$@" > "$OUT/notify"\n')):
    open(f, "w").write("#!/bin/sh\n" + body)
    os.chmod(f, 0o755)


def really(path, rc):
    out = tempfile.mkdtemp(dir=tmp)
    env = world()
    keep = W.NOTIFY
    W.WINE, W.NOTIFY = fake, notes
    cmd = W.command("run", path)
    W.NOTIFY = keep
    r = subprocess.run(cmd, env={"OUT": out, "RC": str(rc), "PATH": "/usr/bin:/bin"}, capture_output=True, timeout=30)
    got = lambda n: open(os.path.join(out, n), encoding="utf-8").read().split("\n")[:-1] if os.path.exists(os.path.join(out, n)) else None
    return r.returncode, got("wine"), got("notify")


for name in ("Mein Pr\u00fcfger\u00e4t (neu).exe", "-x.exe", "it's 100% $HOME & more.exe", "a;id;.exe", "*.exe"):
    p = mkfile(name, sub="Ordner mit Leerzeichen ")
    rc, wine, note = really(p, 0)
    check("wine gets exactly one path: %s" % name, rc == 0 and wine == ["start", "/unix", p] and note is None, (wine, note))
rc, wine, note = really(mkfile("s.exe"), 1)
check("Wine fails (broken .wine and such): the person is told what to do", note == ["--", "Windows program", W.FAILED], note)
check("the advice says what is lost with it", ".wine" in W.FAILED and "removed with it" in W.FAILED)

print("the name says .exe, the inside does not")
for name, data, why in (("setup.exe", b"#!/bin/sh\necho gotcha\n", "a shell script"), ("setup.exe", b"\x7fELF\2\1\1" + b"\0" * 60, "a Linux program"),
                        ("photo.exe", b"\xff\xd8\xff\xe0", "a picture"), ("empty.exe", b"", "an empty file"), ("a.msi", b"MZ\0\0", "an .msi that is no installer"),
                        ("a.lnk", b"#!/bin/sh\n", "an .lnk that is a script")):
    p = mkfile(name, data)
    os.chmod(p, 0o755)
    for answer in ("run", "bottles"):
        rc, seen, ran, _ = go(p, answer)
        check("%s, answer %s: only Close, nothing runs" % (why, answer), labels(seen[0][2]) == ["cancel"] and not ran
              and any("something else" in x for x in seen[0][1]), seen[0])
for name in ("SETUP.EXE", "old.exe"):
    check("a real program is offered: %s" % name, "run" in labels(go(mkfile(name, b"ZM\0\0" if name == "old.exe" else None), "cancel")[1][0][2]))
check("a shortcut: warned that it can start something else", any("something else than its name" in x for x in go(mkfile("g.lnk"), "cancel")[1][0][1]))
p = mkfile("locked.exe")
os.chmod(p, 0)
if os.geteuid() != 0:
    rc, seen, ran, _ = go(p, "run")
    check("unreadable file: only Close", labels(seen[0][2]) == ["cancel"] and not ran and "cannot be read" in " ".join(seen[0][1]), seen)

print("never as root")
real_uid = W.os.geteuid
W.os.geteuid = lambda: 0
rc, seen, ran, said = go(exe, "run")
W.os.geteuid = real_uid
check("root: no question, nothing runs, a message", rc == 1 and not seen and not ran and "not run as root" in said[0], (rc, seen, ran, said))

print("the first start takes a while")
env = world()
rc, seen, ran, said = go(exe, "run", env=env)
check("no .wine yet: the question says it takes a while", any("few minutes" in x for x in seen[0][1]), seen[0][1])
check("and again after Run, while Wine starts", ran and said == [W.FIRST_TIME], said)
rc, seen, ran, said = go(exe, "cancel", env=env)
check("Cancel: no message about setting up", said == [])
os.makedirs(os.path.join(env["HOME"], ".wine", "drive_c"))
rc, seen, ran, said = go(exe, "run", env=env)
check("half-made .wine (no registry yet): still announced", said == [W.FIRST_TIME], said)
open(os.path.join(env["HOME"], ".wine", "system.reg"), "w").write("WINE REGISTRY\n")
rc, seen, ran, said = go(exe, "run", env=env)
check(".wine is there: no such lines", ran and said == [] and not any("few minutes" in x for x in seen[0][1]), seen[0][1])
env = dict(world(), WINEPREFIX=os.path.join(env["HOME"], ".wine"))
check("WINEPREFIX counts", go(exe, "run", env=env)[3] == [])
env = world(wine=False)
rc, seen, ran, said = go(exe, "bottles", env=env)
check("without Wine there is nothing to set up", ran and said == [] and not any("few minutes" in x for x in seen[0][1]), seen[0][1])

print("what is installed")
rc, seen, ran, _ = go(exe, "bottles", env=world(bottles=False))
check("no Bottles: not offered, and the answer 'bottles' starts nothing", labels(seen[0][2]) == ["run", "cancel"] and not ran)
rc, seen, ran, _ = go(exe, "run", env=world(wine=False))
check("no Wine: no Run, and the answer 'run' starts nothing", labels(seen[0][2]) == ["bottles", "cancel"] and not ran)
rc, seen, ran, _ = go(exe, "cancel", env=world(user=True))
check("Bottles installed for one account counts", "bottles" in labels(seen[0][2]))
rc, seen, ran, _ = go(exe, "run", env=world(wine=False, bottles=False))
h, l, b = seen[0]
check("neither: says what can be done, only Close, nothing runs",
      b == [("cancel", "Close")] and any("flpkg install bottles" in x for x in l) and any("'windows'" in x for x in l) and not ran, l)

print("kinds")
for name, word in (("a.msi", "Windows installer"), ("A.MSI", "Windows installer"), ("a.lnk", "Windows shortcut"),
                   ("photo.jpg", "Windows program")):
    seen = go(mkfile(name), "cancel")[1]
    check("%s is a %s" % (name, word), seen[0][1][0].startswith(word), seen[0][1])

print("hostile names")
for name, why in (('a"b.exe', "quote"), ("a\nb.exe", "newline"), ("a\x07b.exe", "control"), ("a`id`.exe", "backtick"),
                  ("$(reboot).exe", "shell expansion"), ("a\\b.exe", "backslash")):
    p = mkfile(name)
    rc, seen, ran, _ = go(p, "run")
    h, l, b = seen[0]
    check("%s: only Close, nothing runs" % why, labels(b) == ["cancel"] and not ran and "Rename it" in " ".join(l), b)
    check("%s: every shown line is one line" % why, not any(c in "".join([h] + l) for c in "\n\r\x07"))
p = mkfile("x.exe", sub='bad"dir')
check("a quote in the folder name counts too", labels(go(p, "run")[1][0][2]) == ["cancel"])
p = mkfile("Tom's Game (64 bit) & more.exe")
rc, seen, ran, _ = go(p, "run")
check("apostrophe, brackets, & and spaces are ordinary names", ran and ran[0][0][-1] == p)
p = mkfile("-rf.exe")
rc, seen, ran, _ = go(p, "run", argv=["--", p])
check("leading dash: passed as a whole path, never an option", ran[0][0][-1] == p and ran[0][0][-1].startswith("/"))
os.chdir(os.path.dirname(p))
rc, seen, ran, _ = go(None, "run", argv=["-rf.exe"])
check("a bare '-rf.exe' is a file, not an option", bool(ran) and ran[0][0][-1].endswith("/-rf.exe"), ran)
os.chdir(HERE)
rlo = "invoice\u202etxt.exe"
h, l, b = go(mkfile(rlo), "cancel")[1][0]
check("bidirectional override is shown as a mark, not obeyed", "\u202e" not in h and "\ufffd" in h and h.endswith("txt.exe\u2069"), ascii(h))
check("and the person is told about hidden characters", any("hidden characters" in x for x in l), l)
for ch in ("\u200b", "\u2028", "\u3164", "\u00a0", "\u2066", "\x1b", "\x9b"):
    check("U+%04X never reaches the screen" % ord(ch), ch not in W.clean("a" + ch + "b"), ascii(W.clean("a" + ch + "b")))
check("isolates: the name is wrapped in LRI ... PDI", h.startswith("\u2066") and h.endswith("\u2069"))
h = go(mkfile("A" * 200 + ".exe"), "cancel")[1][0][0]
check("very long name: shortened, the ending stays", len(h) <= W.NAME_LIMIT + 2 and "\u2026" in h and h.endswith(".exe\u2069"), len(h))
h = go(mkfile("cat.jpg" + " " * 120 + ".exe"), "cancel")[1][0][0]
check("many spaces cannot push .exe out of sight", h.endswith(".exe\u2069") and "    " not in h, h)
check("stacked combining marks are cut", len(W.clean("a" + "\u0301" * 50)) <= 3)
p = os.fsencode(tempfile.mkdtemp(dir=tmp)) + b"/bad\xff.exe"
open(p, "wb").write(b"MZ")
p = os.fsdecode(p)
rc, seen, ran, _ = go(p, "run")
seen[0][0].encode("utf-8")
check("a name that is not UTF-8: shown with a mark, passed on unchanged", "\ufffd" in seen[0][0] and ran[0][0][-1] == p)

print("not a file")
os.mkfifo(os.path.join(tmp, "pipe.exe"))
for p, why in ((os.path.join(tmp, "pipe.exe"), "a pipe"), (tmp, "a folder"), (NOWHERE, "nothing")):
    rc, seen, ran, said = go(p, "run")
    check("%s: a message, no question, nothing runs" % why, rc == 1 and not seen and not ran and said)
check("two files or none: usage, exit 2", W.main([], env={}) == 2 and W.main(["a", "b"], env={}) == 2)
target = mkfile("real.exe")
link = os.path.join(tmp, "holiday.exe")
os.symlink(target, link)
check("a link shows where it leads", any("real.exe" in x for x in go(link, "cancel")[1][0][1]))

print("where it came from")
p = mkfile("dl.exe")
check("unknown: says so", "not recorded" in W.came_from(p))
try:
    os.setxattr(p, "user.xdg.origin.url", b"https://user:secret@cdn.example.org/a/b.exe?token=abc")
    xattrs = True
except OSError:
    xattrs = False
if xattrs:
    s = W.came_from(p)
    check("host only: no password, path or token", s == "Downloaded from: cdn.example.org", s)
    os.setxattr(p, "user.xdg.referrer.url", b"https://www.example.com/dl")
    check("the page is named when it is another host", W.came_from(p) == "Downloaded from: cdn.example.org (page: www.example.com)")
    os.removexattr(p, "user.xdg.referrer.url")
    os.setxattr(p, "user.xdg.origin.url", "https://\u0440aypal.com/x".encode())
    check("look-alike letters show as xn--", "xn--" in W.came_from(p), W.came_from(p))
    for bad in (b"javascript:alert(1)", b"https://[", b"\xff\xfe", b"file:///etc/passwd"):
        os.setxattr(p, "user.xdg.origin.url", bad)
        check("unreadable origin %r: not recorded" % bad[:12], "not recorded" in W.came_from(p), W.came_from(p))
    os.setxattr(p, "user.xdg.origin.url", b"https://a.example\n.evil/\x1b[31m")
    s = W.came_from(p)
    check("control characters in the address never reach the screen", "\n" not in s and "\x1b" not in s, ascii(s))
else:
    print("  SKIP: no user xattrs here")
check("sizes", [W.human(x) for x in (0, 999, 1000, 12400000, 999999999, 2 * 10**9)]
      == ["0 bytes", "999 bytes", "1.0 kB", "12.4 MB", "1.0 GB", "2.0 GB"])

print("dialog tools")
real = W.ask_qt, W.ask_gtk
tried = []


def broken(*a):
    tried.append("x")
    raise ImportError("missing")


W.ask_qt, W.ask_gtk = broken, broken
B = [("run", "Run"), ("cancel", "Cancel")]
check("no display: no answer, no toolkit loaded", W.ask("h", [], B, env={}) is None and not tried)
check("all toolkits missing: no answer", W.ask("h", [], B, env={"DISPLAY": ":99"}) is None and len(tried) == 3, tried)
W.ask_gtk = lambda *a: "cancel"
check("KDE without Qt falls back to Gtk", W.ask("h", [], B, env={"DISPLAY": ":99", "XDG_CURRENT_DESKTOP": "KDE"}) == "cancel")
W.ask_qt, W.ask_gtk = real
check("KDE asks with Qt first, others with Gtk, GNOME with Gtk 4", W.backends({"XDG_CURRENT_DESKTOP": "KDE"})[0] == "qt"
      and W.backends({"XDG_CURRENT_DESKTOP": "labwc:wlroots"})[0] == "3.0" and W.backends({})[0] == "3.0"
      and W.backends({"XDG_CURRENT_DESKTOP": "GNOME"})[0] == "4.0")
p = mkfile("z.exe")
e = world()
r = subprocess.run([sys.executable, PROG, p], env={"HOME": e["HOME"], "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=30)
check("the real program without any display: exit 3, nothing started", r.returncode == 3 and "nothing was started" in r.stderr, r.stderr)

print("the system's side")
read = lambda rel: open(os.path.join(ROOT, rel), encoding="utf-8").read()
desk = read("usr/share/applications/org.puzzleos.winopen.desktop")
mimes = [m for m in desk.split("MimeType=")[1].split("\n")[0].split(";") if m]
defaults = dict(l.split("=", 1) for l in read("etc/xdg/mimeapps.list").splitlines() if "=" in l and not l.startswith("#"))
check("the question is the default for every type it takes", set(defaults) == set(mimes)
      and set(defaults.values()) == {"org.puzzleos.winopen.desktop"}, defaults)
check("exe, msi and lnk are covered, old and new names", {"application/x-msdownload", "application/x-ms-dos-executable",
      "application/vnd.microsoft.portable-executable", "application/x-msi", "application/x-ms-shortcut"} <= set(mimes))
check("Exec takes one file, no shell, not in the menu", "Exec=/usr/bin/puzzle-winopen %f\n" in desk and "NoDisplay=true" in desk)
check("the program is executable", os.access(PROG, os.X_OK))
if shutil.which("gio"):
    x = tempfile.mkdtemp(dir=tmp)
    os.makedirs(os.path.join(x, "data/applications"))
    os.makedirs(os.path.join(x, "cfg"))
    # gio hides entries whose program is not installed
    open(os.path.join(x, "data/applications/org.puzzleos.winopen.desktop"), "w").write(desk.replace("/usr/bin/puzzle-winopen", "true"))
    shutil.copy(os.path.join(ROOT, "etc/xdg/mimeapps.list"), os.path.join(x, "cfg"))
    for n in ("com.usebottles.bottles", "wine"):
        open(os.path.join(x, "data/applications", n + ".desktop"), "w").write(
            "[Desktop Entry]\nType=Application\nName=%s\nExec=true %%f\nMimeType=%s;\n" % (n, ";".join(mimes)))
    env = {"PATH": "/usr/bin:/bin", "HOME": x, "XDG_DATA_HOME": x + "/h", "XDG_CONFIG_HOME": x + "/c",
           "XDG_DATA_DIRS": x + "/data:/usr/share", "XDG_CONFIG_DIRS": x + "/cfg", "LANG": "C"}
    out = {m: subprocess.run(["gio", "mime", m], env=env, capture_output=True, text=True).stdout.splitlines()[:1]
           for m in ("application/x-msdownload", "application/x-msi")}
    check("gio: the question beats Bottles' and Wine's own claim", all(o and "org.puzzleos.winopen" in o[0] for o in out.values()), out)

print("the piece")
piece = read("usr/share/puzzle/pieces/windows/piece.toml")
pkgs = tomllib.loads(piece)["packages"]
check("no 'wine', wine-desktop or wine-systemd (they run .exe without asking)",
      not {"wine", "wine-desktop", "wine-systemd"} & set(pkgs) and "wine-core" in pkgs, pkgs)
check("zenity is named (else winetricks may bring KDE)", "zenity" in pkgs)
mask = read("etc/binfmt.d/wine.conf")
check("every system masks Wine's binfmt rule, with or without the piece", mask.strip() != "" and all(l.startswith("#") for l in mask.splitlines()))
inf = os.path.join(tmp, "wine.inf")
open(inf, "w").write("[BaseInstall]\nAddReg=Misc\n\n[Misc]\nHKCU,Software\\Classes,,16\n\n[Other]\n")
sh = os.path.join(ROOT, "usr/share/puzzle/pieces/windows/build.sh")
fake = os.path.join(tmp, "fakebin")
os.mkdir(fake)
with open(os.path.join(fake, "semodule"), "w") as f:
    f.write('#!/bin/bash\n[ "$1" = -l ] && { cat "%s/mods" 2>/dev/null; exit 0; }\n[ "$1 $2" = "-n -i" ] && cat "$3" > "%s/rule" '
            '&& [ -z "$SEFAIL" ] && basename "$3" .cil >> "%s/mods"\nexit 0\n' % (fake, fake, fake))
os.chmod(os.path.join(fake, "semodule"), 0o755)
senv = dict(os.environ, PATH=fake + ":" + os.environ["PATH"])
r = subprocess.run(["bash", sh, inf], capture_output=True, text=True, env=senv)
check("build.sh: the SELinux rule for 32-bit programs, this one and no other",
      open(os.path.join(fake, "rule")).read() == "(allow kernel_t lib_t (file (execmod)))\n")
check("build.sh: file types off, right under [Misc]", r.returncode == 0 and
      '[Misc]\nHKCU,Software\\Wine\\FileOpenAssociations,"Enable",,"N"\n' in open(inf).read(), r.stderr)
os.remove(os.path.join(fake, "mods"))
check("build.sh fails the build if the rule did not get in", subprocess.run(["bash", sh, inf], capture_output=True, env=dict(senv, SEFAIL="1")).returncode != 0)
open(inf, "w").write("[Changed]\n")
check("build.sh fails the build if Wine's file changed its shape", subprocess.run(["bash", sh, inf], capture_output=True, env=senv).returncode != 0)
check("build.sh leaves the menu entries on", "winemenubuilder.exe=" not in read("usr/share/puzzle/pieces/windows/build.sh"))

# as the desktop starts it: a new process, where nobody has made the QApplication yet
FRESH = """
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
from PyQt6.QtWidgets import QDialog
l = importlib.machinery.SourceFileLoader("winopen", sys.argv[1])
W = importlib.util.module_from_spec(importlib.util.spec_from_loader("winopen", l))
l.exec_module(W)
def run(d):
    d.show()
    d.buttons["run"].click()
    return 0
QDialog.exec = run
print(W.ask_qt("h", ["x"], [("run", "Run"), ("cancel", "Cancel")]))
"""
shots = os.environ.get("SHOTS")
h, lines, buttons = W.question(mkfile("WWWW_Setup_" + "W" * 60 + ".exe"), os.stat(exe), True, True)
try:
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtCore import QEvent
    from PyQt6.QtWidgets import QApplication
except ImportError:
    print("Qt dialog\n  SKIP: no PyQt6 here")
else:
    print("Qt dialog")
    r = subprocess.run([sys.executable, "-c", FRESH, PROG], capture_output=True, text=True, timeout=60)
    check("in a process of its own the dialog shows and answers", r.stdout == "run\n", r.stdout + r.stderr)
    app = QApplication.instance() or QApplication(["t"])

    def press(key, buttons=buttons, how=None):
        d = W.qt_dialog(h, lines, buttons)
        d.show()
        app.processEvents()

        def act():
            if how:
                how(d)
            else:
                target = d.focusWidget() or d
                for t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):    # a button clicks on release
                    QApplication.sendEvent(target, QKeyEvent(t, key, Qt.KeyboardModifier.NoModifier))

        QTimer.singleShot(0, act)
        QTimer.singleShot(1500, d.reject)
        d.exec()
        return d

    d = W.qt_dialog(h, lines, buttons)
    d.show()
    app.processEvents()
    if shots:
        d.grab().save(os.path.join(shots, "qt.png"))
    check("Cancel is the default button and has the focus", d.buttons["cancel"].isDefault() and d.focusWidget() is d.buttons["cancel"])
    check("no other button can become default by itself", not any(b.isDefault() or b.autoDefault() for a, b in d.buttons.items() if a != "cancel"))
    check("labels are plain text", all(x.textFormat() == Qt.TextFormat.PlainText for x in d.labels))
    check("nothing is cut off", all(x.width() >= x.minimumSizeHint().width() for x in d.labels))
    d.close()
    for key, why in ((Qt.Key.Key_Return, "Enter"), (Qt.Key.Key_Escape, "Escape"), (Qt.Key.Key_Space, "Space")):
        check("%s answers cancel" % why, press(key).answer == "cancel")
    check("closing the window answers cancel", press(None, how=lambda d: d.close()).answer == "cancel")
    check("clicking Run answers run", press(None, how=lambda d: d.buttons["run"].click()).answer == "run")

broadwayd = shutil.which("broadwayd")
try:
    import gi
except ImportError:
    gi = None
if gi:
    try:
        gi.require_version("Gtk", "3.0")
    except ValueError:
        gi = None
if not (gi and broadwayd):
    print("Gtk dialog\n  SKIP: no Gtk with broadwayd here")
else:
    print("Gtk dialog")
    run = tempfile.mkdtemp(dir=tmp)
    os.environ.update(XDG_RUNTIME_DIR=run, GDK_BACKEND="broadway", BROADWAY_DISPLAY=":7", NO_AT_BRIDGE="1")
    server = subprocess.Popen([broadwayd, "-a", "127.0.0.1", "-p", str(20000 + os.getpid() % 20000), ":7"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        Gtk = W.gtk_load("3.0")
        from gi.repository import GLib

        def spin():
            for _ in range(60):
                while GLib.MainContext.default().iteration(False):
                    pass
                time.sleep(0.005)

        def window(buttons=buttons):
            got = []
            w = W.gtk_window(Gtk, h, lines, buttons, lambda a: got.append(a) or False)
            w.show_all()
            w.buttons["cancel"].grab_focus()
            spin()
            return w, got

        w, got = window()
        if shots:
            import cairo
            size = w.get_allocation()
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size.width, size.height)
            w.draw(cairo.Context(surface))
            surface.write_to_png(os.path.join(shots, "gtk.png"))
        check("Cancel is the default and has the focus", w.get_default_widget() is w.buttons["cancel"]
              and w.get_focus() is w.buttons["cancel"])
        check("labels are plain text", not any(x.get_use_markup() or x.get_use_underline() for x in w.labels))
        w.activate_default()
        spin()
        check("Enter (the default) answers cancel", got == ["cancel"], got)
        w.destroy()
        for why, do, want in (("Escape", lambda w: escape(w), "cancel"), ("closing", lambda w: w.close(), "cancel"),
                              ("clicking Run", lambda w: w.buttons["run"].clicked(), "run")):
            from gi.repository import Gdk

            def escape(w):
                ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                ev.key.keyval = Gdk.KEY_Escape
                ev.key.window = w.get_window()
                w.emit("key-press-event", ev)

            w, got = window()
            do(w)
            spin()
            check("%s answers %s" % (why, want), got[:1] == [want], got)
            w.destroy()
        W.gtk_window, keep = (lambda G, a, b, c, done: GLib.timeout_add(100, done, "cancel") and keep(G, a, b, c, done)), W.gtk_window
        check("the whole Gtk question returns the answer", W.ask_gtk("3.0", h, lines, buttons) == "cancel")
        W.gtk_window = keep
    finally:
        server.terminate()
        server.wait(timeout=10)

# Gtk 4 is used on GNOME; one Gtk version per process, so it runs in a child
GTK4 = """
import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("winopen", sys.argv[1])
W = importlib.util.module_from_spec(importlib.util.spec_from_loader("winopen", l))
l.exec_module(W)
try:
    Gtk = W.gtk_load("4.0")
except Exception:
    print("SKIP")
    sys.exit()
from gi.repository import GLib
real = W.gtk_window
B = [("run", "Run"), ("cancel", "Cancel")]
for name, act in (("default", lambda w: w.get_default_widget().activate()), ("close", lambda w: w.close()),
                  ("run", lambda w: w.buttons["run"].emit("clicked"))):
    def window(G, h, lines, buttons, done):
        w = real(G, h, lines, buttons, done)
        def go():
            print("plain", not any(x.get_use_markup() or x.get_use_underline() for x in w.labels))
            print("focus", w.get_default_widget() is w.buttons["cancel"])
            act(w)
            return False
        GLib.timeout_add(300, go)
        GLib.timeout_add(4000, done, "timeout")
        return w
    W.gtk_window = window
    print(name, W.ask_gtk("4.0", "<b>x", ["y_z"], B))
"""
bw4 = shutil.which("gtk4-broadwayd")
if not (gi and bw4):
    print("Gtk 4 dialog\n  SKIP: no gtk4-broadwayd here")
else:
    print("Gtk 4 dialog")
    run = tempfile.mkdtemp(dir=tmp)
    env = dict(os.environ, XDG_RUNTIME_DIR=run, GDK_BACKEND="broadway", BROADWAY_DISPLAY=":8", NO_AT_BRIDGE="1", GTK_A11Y="none")
    server = subprocess.Popen([bw4, "-a", "127.0.0.1", "-p", str(40000 + os.getpid() % 20000), ":8"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        out = subprocess.run([sys.executable, "-c", GTK4, PROG], env=env, capture_output=True, text=True, timeout=60).stdout.split("\n")
        if "SKIP" in out:
            print("  SKIP: no Gtk 4 here")
        else:
            check("labels are plain text, Cancel is the default", out.count("plain True") == 3 and out.count("focus True") == 3, out)
            check("Enter (the default) and closing answer cancel", "default cancel" in out and "close cancel" in out, out)
            check("clicking Run answers run", "run run" in out, out)
    finally:
        server.terminate()
        server.wait(timeout=10)

shutil.rmtree(tmp)
print()
print("windows tests: PASS" if not fails else "windows tests: %d FAILED" % fails)
sys.exit(1 if fails else 0)
