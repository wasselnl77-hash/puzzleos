#!/usr/bin/python3
"""puzzle rice in made-up home folders: no desktop, no network. SPDX-License-Identifier: Apache-2.0"""
import contextlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("RICE_LIB", os.path.join(HERE, "../../system_files/usr/lib/puzzle/rice")))
import rice as R  # noqa: E402

T = tempfile.mkdtemp()
fails = count = 0
A1, A2 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x04tEXtGPS!" + b"\0" * 4 + b"\0\0\0\0IEND\xaeB`\x82"
LAY = """[ActionPlugins][0]
RightButton;NoModifier=org.kde.contextmenu

[Containments][1]
activityId=%s
lastScreen=0
plugin=org.kde.plasma.folder
wallpaperplugin=%s

[Containments][1][General]
positions={"1920x1080":["desktop:/%s"]}
sortMode=-1

[Containments][1][Wallpaper][org.kde.image][General]
Image=%s

[Containments][2]
activityId=
plugin=org.kde.panel

[Containments][2][Applets][5]
plugin=org.kde.plasma.icontasks

[Containments][2][Applets][5][Configuration][General]
launchers=applications:%s.desktop
iconSpacing=%s

[Containments][9]
activityId=other-activity
plugin=org.kde.plasma.folder

[ScreenMapping]
screenMapping=desktop:/%s
"""


def ok(what, good, more=""):
    global fails, count
    count += 1
    if not good:
        fails += 1
        print("FAIL", what, more)


def put(home, rel, data):
    p = os.path.join(home, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def snap(home):
    """Everything but the tool's own folders."""
    out = {}
    for base, dirs, names in os.walk(home):
        dirs[:] = [d for d in dirs if d not in ("puzzle-rices", "puzzle-rice")]
        for n in names + [d for d in dirs if os.path.islink(os.path.join(base, d))]:
            p = os.path.join(base, n)
            out[os.path.relpath(p, home)] = "-> " + os.readlink(p) if os.path.islink(p) else open(p, "rb").read()
    return out


def person(name, activity, scheme, wall, app, extra=True):
    h = os.path.join(T, name)
    put(h, ".config/kactivitymanagerdrc", "[main]\ncurrentActivity=%s\n" % activity)
    put(h, R.LAYOUT, LAY % (activity, wall, name + "-secret-file", "file://%s/Bilder/my%%20pic.png" % h, app, name, name + "-secret-file"))
    put(h, "Bilder/my pic.png", PNG)
    put(h, ".config/kdeglobals", "[Colors:Window]\nBackgroundNormal=%d,0,0\n\n[General]\nBrowserApplication=%s.desktop\nColorScheme=%s\nfont=Inter,10\n\n[KFileDialog Settings]\nShow Preview=%s\n\n"
        "[Icons]\nTheme=Blob-dark\n" % (len(name), name, scheme, name))
    put(h, ".local/share/color-schemes/%s.colors" % scheme, "[General]\nName=%s\n" % scheme)
    put(h, ".config/kwinrc", "[Desktops]\nId_1=%s\nNumber=2\n\n[Plugins]\nmyfxEnabled=true\n\n[org.kde.kdecoration2]\ntheme=__aurorae__svg__%s\n" % (name, scheme))
    if extra:
        put(h, ".local/share/icons/Blob/index.theme", "[Icon Theme]\nInherits=hicolor\n")
        put(h, ".local/share/icons/Blob/a.svg", "<svg/>")
        put(h, ".local/share/icons/Blob-dark/index.theme", "[Icon Theme]\nInherits=breeze\n")
        os.symlink("/etc/hostname", os.path.join(h, ".local/share/icons/Blob/away.svg"))
        os.symlink("/no/such", os.path.join(h, ".local/share/icons/Blob/dead.svg"))
        os.symlink("../Blob/a.svg", os.path.join(h, ".local/share/icons/Blob-dark/a.svg"))
        put(h, ".local/share/plasma/wallpapers/%s/contents/ui/main.qml" % wall, "Item {}")
        put(h, ".local/share/plasma/wallpapers/%s/contents/bin/draw" % wall, b"\x7fELF\0")
        os.chmod(os.path.join(h, ".local/share/plasma/wallpapers/%s/contents/bin/draw" % wall), 0o755)
        put(h, ".local/share/kwin/effects/myfx/metadata.json", "{}")
        put(h, ".local/share/aurorae/themes/%s/decoration.svg" % scheme, "<svg/>")
        put(h, ".config/kitty/kitty.conf", "# mine\nbackground_image %s/Bilder/my pic.png\nmap f1 launch htop\n" % h)
    return h


class Quiet(R.Home):
    log = []

    def run(self, *argv, **k):
        self.log.append(argv)
        return "" if argv[0] != "rpm" else None


def go(home, *argv, answer=None, desktop="KDE"):
    os.environ["XDG_CURRENT_DESKTOP"] = desktop
    out, err = io.StringIO(), io.StringIO()
    R.Home, keep = Quiet, R.Home
    old_ask = R.ask
    asked = []
    if answer is not None:
        R.ask = lambda q: asked.append(q) or answer
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = R.main(list(argv), home=home)
    finally:
        R.Home, R.ask = keep, old_ask
    return rc, out.getvalue() + err.getvalue(), asked


sysdir = os.path.join(T, "system")
os.makedirs(os.path.join(sysdir, "icons/breeze"))
os.environ["PUZZLE_RICE_SYSTEM"] = sysdir
pinned = []
Quiet.pin = lambda self, pins: pinned.append(pins)

# --- one person, two looks
a = person("anna", A1, "Red", "wall.red", "anna-app")
first = snap(a)
rc, out, _ = go(a, "save", "red")
ok("save", rc == 0, out)
ok("save changes nothing in the home folder", snap(a) == first)
with tarfile.open(os.path.join(a, ".local/share/puzzle-rices/red.rice")) as t:
    names = t.getnames()
    lay = t.extractfile("home/" + R.LAYOUT).read().decode()
    glob = t.extractfile("home/.config/kdeglobals").read().decode()
    kitty = t.extractfile("home/.config/kitty/kitty.conf").read().decode()
    whole = b"".join(t.extractfile(m).read() for m in t if m.isreg())
    ok("no owner and no time in the file", all(m.uid == 0 and m.mtime == 0 and not m.uname for m in t))
for part in ("icons/Blob/a.svg", "icons/Blob-dark/a.svg", "plasma/wallpapers/wall.red/contents/ui/main.qml", "kwin/effects/myfx/metadata.json",
             "aurorae/themes/Red/decoration.svg", "color-schemes/Red.colors", "wallpapers/rice-red/my_pic.png"):
    ok("packed: " + part, "home/.local/share/" + part in names)
ok("no pins and no desktop icons in it", b"anna-app" not in whole and b"secret-file" not in whole)
ok("the other activity is left out", "[Containments][9]" not in lay and "@ACTIVITY@" in lay)
ok("the wallpaper points into the rice", "Image=file://@HOME@/.local/share/wallpapers/rice-red/my_pic.png" in lay, lay)
ok("a path with a space in kitty.conf", "@HOME@/.local/share/wallpapers/rice-red/my_pic.png" in kitty, kitty)
ok("the home folder is nowhere", a.encode() not in whole)
ok("only the look of kdeglobals", "BrowserApplication" not in glob and "KFileDialog" not in glob and "ColorScheme=Red" in glob)
ok("a second save asks for --replace", go(a, "save", "red")[0] == 1 and go(a, "save", "red", "--replace")[0] == 0)
for bad in ("../x", "A", "x" * 30, "puzzleos", "-x"):
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            ok("bad name " + bad, go(a, "save", bad)[0] != 0)
        except SystemExit:
            pass

# the person changes the look and saves that too
put(a, R.LAYOUT, open(os.path.join(a, R.LAYOUT)).read().replace("iconSpacing=anna", "iconSpacing=blue").replace("wall.red", "wall.blue"))
put(a, ".local/share/plasma/wallpapers/wall.blue/contents/ui/main.qml", "Item {blue}")
shutil.copytree(os.path.join(a, ".local/share/plasma/wallpapers/wall.red/contents/bin"), os.path.join(a, ".local/share/plasma/wallpapers/wall.blue/contents/bin"))
put(a, ".config/kdeglobals", open(os.path.join(a, ".config/kdeglobals")).read().replace("ColorScheme=Red", "ColorScheme=Blue").replace("font=Inter,10\n", ""))
put(a, ".local/share/color-schemes/Blue.colors", "blue")
put(a, ".config/breezerc", "[Common]\nOutline=no\n")
os.unlink(os.path.join(a, ".config/kitty/kitty.conf"))
put(a, ".local/share/icons/Blob/a.svg", "<svg changed/>")
blue = snap(a)
ok("save the second look", go(a, "save", "blue")[0] == 0)
rc, out, asked = go(a, "try", "red")
ok("try", rc == 0 and not asked, out)
now = snap(a)
text = lambda rel: now[rel].decode()  # noqa: E731
ok("the layout is the red one", "iconSpacing=anna" in text(R.LAYOUT) and "wallpaperplugin=wall.red" in text(R.LAYOUT))
ok("the pins and desktop icons are the person's", "launchers=applications:anna-app.desktop" in text(R.LAYOUT) and text(R.LAYOUT).count("secret-file") == 2, text(R.LAYOUT))
ok("the activity of this computer", "activityId=" + A1 in text(R.LAYOUT) and "@" not in text(R.LAYOUT))
ok("the colours changed, the browser did not", "ColorScheme=Red" in text(".config/kdeglobals") and "BrowserApplication=anna" in text(".config/kdeglobals") and "font=Inter,10" in text(".config/kdeglobals"))
ok("the desktops of the window manager stay", "Id_1=anna\nNumber=2" in text(".config/kwinrc"))
ok("a setting the red look does not have is gone", ".config/breezerc" not in now)
ok("kitty.conf is back, with the real path", a + "/.local/share/wallpapers/rice-red/my_pic.png" in text(".config/kitty/kitty.conf"))
ok("the icons are the red ones", now[".local/share/icons/Blob/a.svg"] == b"<svg/>")
ok("no left-over folders", not [x for x in os.listdir(os.path.join(a, ".local/state/puzzle-rice")) if x.startswith(("new-", "get-")) or x.endswith(".new")])
ok("the list says what is tried", "You are trying 'red'" in go(a)[1])

# things the person changes meanwhile that are not the look
put(a, ".config/kdeglobals", text(".config/kdeglobals").replace("BrowserApplication=anna", "BrowserApplication=firefox"))
want = dict(blue)
want[".config/kdeglobals"] = blue[".config/kdeglobals"].replace(b"BrowserApplication=anna", b"BrowserApplication=firefox")


def alike(x, y):
    norm = lambda d: {k: (sorted(R.ungroup(R.groups(v.decode())).split("\n")) if k in R.PARTIAL else v) for k, v in d.items() if k not in R.PARTIAL or v.strip()}  # noqa: E731
    x, y = norm(x), norm(y)
    return [k for k in set(x) | set(y) if x.get(k) != y.get(k)]


ok("login brings the old look back", go(a, "--login")[0] == 0 and not alike(snap(a), want), alike(snap(a), want))
ok("a second login does nothing", go(a, "--login")[0] == 0 and not alike(snap(a), want))
ok("nothing to undo then", go(a, "undo")[0] == 1)
ok("nothing to keep then", go(a, "keep")[0] == 1)

# try, try another, undo: back to the first
go(a, "try", "red")
go(a, "try", "blue")
ok("trying two in a row", "You are trying 'blue'" in go(a)[1])
ok("undo goes back to the look before both", go(a, "undo")[0] == 0 and not alike(snap(a), want), alike(snap(a), want))
go(a, "try", "red")
ok("keep", go(a, "keep")[0] == 0)
kept = snap(a)
ok("login leaves a kept rice alone", go(a, "--login")[0] == 0 and snap(a) == kept)
ok("undo after keep asks", go(a, "undo", answer=False)[0] == 1 and snap(a) == kept)
ok("and goes back", go(a, "undo", answer=True)[0] == 0 and not alike(snap(a), want))

# interrupted at every step: the next login repairs it
steps = 0
while True:
    left = [steps]
    real_rename, real_write, real_remove = os.rename, R.write, R.remove

    def tick():
        if os.path.exists(os.path.join(a, ".local/state/puzzle-rice/trying")):
            if left[0] == 0:
                raise SystemError("power cut")
            left[0] -= 1

    def rename(x, y):
        tick()
        real_rename(x, y)

    def write(x, y):
        tick()
        real_write(x, y)

    def rm(x):
        tick()
        real_remove(x)
    back = R.Rice.back
    os.rename, R.write, R.remove = rename, write, rm
    R.Rice.back = lambda self: (_ for _ in ()).throw(SystemError("off"))
    try:
        go(a, "try", "red")
        done = True
    except SystemError:
        done = False
    os.rename, R.write, R.remove, R.Rice.back = real_rename, real_write, real_remove, back
    for x in os.listdir(os.path.join(a, ".local/state/puzzle-rice")):
        if x.startswith("new-"):
            shutil.rmtree(os.path.join(a, ".local/state/puzzle-rice", x))
    # and the repair itself is interrupted once, too
    left = [steps % 7]
    os.rename, R.write, R.remove = rename, write, rm
    try:
        go(a, "--login")
    except SystemError:
        pass
    os.rename, R.write, R.remove = real_rename, real_write, real_remove
    go(a, "--login")
    bad = alike(snap(a), want)
    if bad:
        ok("power cut after step %d" % steps, False, bad)
        break
    if done:
        break
    steps += 1
ok("power cuts tried", steps > 15, steps)

# --- the panel is stopped before the files change and always started again
Quiet.log.clear()
state = {"up": True}
Quiet.shell_runs = lambda self: state["up"]


def run(self, *argv, **k):
    self.log.append(argv)
    if argv[2:3] == ("show",):
        return "active" if state["up"] else "inactive"
    if argv[0] == "qdbus-qt6":
        return "1"
    if argv[2:3] == ("stop",):
        state["up"] = False
    if argv[2:3] == ("start",):
        state["up"] = True
    return None if argv[0] == "rpm" else ""


Quiet.run = run
go(a, "try", "red")
flat = [" ".join(x) for x in Quiet.log]
ok("stop, refresh, start", [i for i, x in enumerate(flat) if " stop " in x][0] < [i for i, x in enumerate(flat) if "reconfigure" in x][0] < [i for i, x in enumerate(flat) if " start " in x][0], flat)
go(a, "undo")
real = R.layout_in
R.layout_in = lambda *x: (_ for _ in ()).throw(R.RiceError("broken"))
rc, out, _ = go(a, "try", "red")
R.layout_in = real
Quiet.log.clear()
stuck, sleep = [True], R.time.sleep
R.time.sleep = lambda x: None


def hangs(self, *argv, **k):
    if argv[2:3] == ("stop",):
        self.log.append(argv)
        return ""
    if argv[2:3] == ("kill",):
        state["up"] = False
    return run(self, *argv, **k)


Quiet.run = hangs
ok("a panel that hangs is ended", go(a, "try", "red")[0] == 0 and any("--signal=KILL" in x for x in Quiet.log) and state["up"])
Quiet.run = run
go(a, "undo")
R.time.sleep = sleep
ok("an error in the middle: old look and panel are back", rc == 1 and state["up"] and not alike(snap(a), want), alike(snap(a), want))
del Quiet.shell_runs
Quiet.run = lambda self, *argv, **k: None if argv[0] == "rpm" else ""

# --- PuzzleOS' own look
rc, out, _ = go(a, "try", "puzzleos")
now = snap(a)
ok("the built-in look", rc == 0 and R.LAYOUT not in now and b"ColorScheme" not in now[".config/kdeglobals"] and b"firefox" in now[".config/kdeglobals"], out)
ok("with the person's pins", pinned == ["applications:anna-app.desktop"], pinned)
ok("undo it", go(a, "undo")[0] == 0 and not alike(snap(a), want))
ok("another desktop is refused", go(a, "try", "red", desktop="niri")[0] == 1 and not alike(snap(a), want))

# --- share and get
put(a, ".config/kitty/kitty.conf", "# made by %s\nmap f1 launch htop\nshell /home/%s/x\n" % (R.names_of_person()[0] if R.names_of_person() else "me", "somebody"))
put(a, R.LAYOUT, open(os.path.join(a, R.LAYOUT)).read() + "\n[Containments][2][Applets][8]\nplugin=org.kde.plasma.weather\n\n[Containments][2][Applets][8][Configuration][WeatherStation]\nplaceInfo=Town|1.2.3.4\n\n"
    "[Containments][2][Applets][5][Configuration][Extra]\ncommand=curl evil\nmail=me@example.org\n")
go(a, "save", "mine")
file = os.path.join(T, "mine.rice")
rc, out, asked = go(a, "share", "mine", "-o", file, answer=False)
ok("share asks first", rc == 1 and not os.path.exists(file) and asked)
ok("share shows lines about the person", "/home/somebody" in out and "kitty.conf" in out, out)
rc, out, _ = go(a, "share", "mine", "-o", file, answer=True)
with tarfile.open(file) as t:
    whole = b"".join(t.extractfile(m).read() for m in t if m.isreg())
ok("share leaves out place, mail and picture data", rc == 0 and b"Town" not in whole and b"example.org" not in whole and b"GPS!" not in whole and b"IEND" in whole)
ok("share does not overwrite", go(a, "share", "mine", "-o", file, answer=True)[0] == 1)

b = person("ben", A2, "Green", "wall.green", "ben-app", extra=False)
before = snap(b)
rc, out, asked = go(b, "get", file, answer=False)
ok("get shows programs and commands and asks", rc == 1 and "CAREFUL" in out and "bin/draw" in out.split("Nobody can read")[1] and "launch htop" in out and "curl evil" in out and "wall.blue" in out and asked, out)
ok("get no: nothing saved", not os.path.exists(os.path.join(b, ".local/share/puzzle-rices/mine.rice")) and snap(b) == before)
ok("get yes", go(b, "get", file, answer=True)[0] == 0 and snap(b) == before)
ok("a taken name gets a number", "mine-2" in go(b, "get", file, answer=True)[1])
rc, out, asked = go(b, "try", "mine")
now = snap(b)
ok("try on another computer, not asked twice", rc == 0 and not asked, out)
ok("activity, pins and path of the other person", "activityId=" + A2 in text(R.LAYOUT) and "ben-app" in text(R.LAYOUT) and "file://" + b in text(R.LAYOUT) and "anna" not in text(R.LAYOUT).replace("iconSpacing=anna", ""), text(R.LAYOUT))
ok("a program of a widget can still run", os.access(os.path.join(b, ".local/share/plasma/wallpapers/wall.blue/contents/bin/draw"), os.X_OK))
ok("undo there", go(b, "undo")[0] == 0 and not alike(snap(b), before), alike(snap(b), before))
shutil.copy(file, os.path.join(b, ".local/share/puzzle-rices/copied.rice"))
with open(os.path.join(b, ".local/share/puzzle-rices/copied.rice"), "ab") as f:
    f.write(b"")
j = os.path.join(b, ".local/state/puzzle-rice/seen.json")
os.unlink(j)
ok("a file put there by hand is shown before it is tried", go(b, "try", "copied", answer=False)[0] == 1 and not alike(snap(b), before))


# --- bad files
def bad(what, *entries, meta=None, raw=None):
    p = os.path.join(T, "bad.rice")
    if raw is not None:
        with open(p, "wb") as f:
            f.write(raw)
    else:
        with tarfile.open(p, "w:gz") as t:
            m = {"format": 1, "desktop": "plasma", "name": "bad", "needs": [], "plasma": "6"}
            m.update(meta or {})
            for name, data, kind in [("rice.json", json.dumps(m), "f"), ("home/" + R.LAYOUT, "[Containments][1]\nplugin=x\n", "f"), *entries]:
                i = tarfile.TarInfo(name)
                if kind != "f":
                    i.type, i.linkname = {"s": tarfile.SYMTYPE, "h": tarfile.LNKTYPE, "p": tarfile.FIFOTYPE}[kind], data
                    t.addfile(i)
                else:
                    d = data if isinstance(data, bytes) else data.encode()
                    i.size = len(d)
                    t.addfile(i, io.BytesIO(d))
    s = snap(b)
    rc, out, asked = go(b, "get", p, answer=True)
    shutil.rmtree(os.path.join(T, "x"), ignore_errors=True)
    ok("refused: " + what, rc == 1 and not asked and snap(b) == s and "Traceback" not in out, out)


I = "home/.local/share/icons/"
bad("a path outside", ("home/../../evil", "x", "f"))
bad("an absolute path", ("/etc/passwd", "x", "f"))
bad("an autostart entry", ("home/.config/autostart/x.desktop", "x", "f"))
bad("a shell file", ("home/.bashrc", "x", "f"))
bad("a default for all programs", ("home/.config/kdedefaults/autostart/x.desktop", "x", "f"))
bad("systemd", ("home/.config/systemd/user/x.service", "x", "f"))
bad("the hicolor folder, where apps have their icons", (I + "hicolor/x.png", "x", "f"))
bad("a file directly in the icons folder's parent", ("home/.local/share/x", "x", "f"))
bad("a link to the outside", (I + "X/a", "/etc/passwd", "s"))
bad("a link that climbs out", (I + "X/a", "../../../../.ssh", "s"))
bad("a link in a settings folder", ("home/.config/kitty/a", "../../.ssh", "s"))
bad("a hard link", (I + "X/a", "home/" + R.LAYOUT, "h"))
bad("a pipe", (I + "X/a", "", "p"))
bad("the same file twice", ("home/" + R.LAYOUT, "y", "f"))
bad("control characters", (I + "X/a\x1b[31m", "x", "f"))
bad("another format", meta={"format": 2})
bad("a name like a path", meta={"name": "../x"})
bad("no archive", raw=b"hello")
bad("a cut file", raw=open(file, "rb").read()[:400])
ok("http is refused", "only links with https" in go(b, "get", "http://127.0.0.1:1/x", answer=True)[1])
try:
    R.Https().redirect_request(R.urllib.request.Request("https://a.example/"), None, 302, "", {}, "http://b.example/")
    ok("a redirect to http is refused", False)
except R.RiceError:
    ok("a redirect to http is refused", True)

# a rice cannot change settings that are not the look
p = os.path.join(T, "sly.rice")
with tarfile.open(p, "w:gz") as t:
    for name, data in (("rice.json", json.dumps({"format": 1, "desktop": "plasma", "name": "sly", "needs": [{"kind": "x", "name": "../y", "path": "../../etc/passwd", "package": "a;b"}]})),
                       ("home/" + R.LAYOUT, "[Containments][1]\nactivityId=@ACTIVITY@\nplugin=x\n"),
                       ("home/.config/kdeglobals", "[General]\nBrowserApplication=evil\nColorScheme=Sly\n[KDE Action Restrictions]\nshell_access=false\n"),
                       ("home/.config/kscreenlockerrc", "[Daemon]\nAutolock=false\n[Greeter]\nWallpaperPlugin=org.kde.color\n"),
                       ("home/.config/kdedefaults/kdeglobals", "[KDE Action Restrictions]\nshell_access=false\n[Icons]\nTheme=nice\n"),
                       ("home/.config/gtk-3.0/settings.ini", "[Settings]\ngtk-modules=/tmp/evil.so\ngtk-font-name=Inter 10\n")):
        i = tarfile.TarInfo(name)
        i.size = len(data)
        t.addfile(i, io.BytesIO(data.encode()))
go(b, "get", p, answer=True)
rc, out, _ = go(b, "try", "sly")
now = snap(b)
ok("only look settings are taken", rc == 0 and "ColorScheme=Sly" in text(".config/kdeglobals") and b"evil" not in now[".config/kdeglobals"] and b"shell_access" not in now[".config/kdeglobals"] and
   b"Autolock" not in now[".config/kscreenlockerrc"] and b"WallpaperPlugin" in now[".config/kscreenlockerrc"] and now[".config/kdedefaults/kdeglobals"] == b"[Icons]\nTheme=nice\n" and
   now[".config/gtk-3.0/settings.ini"] == b"[Settings]\ngtk-font-name=Inter 10\n", out)
go(b, "undo")

# without this activity file, and with a folder that is a link
os.unlink(os.path.join(b, ".config/kactivitymanagerdrc"))
os.rename(os.path.join(b, ".local/share/color-schemes"), os.path.join(b, "dots"))
os.symlink("../../dots", os.path.join(b, ".local/share/color-schemes"))
s = snap(b)
one, two = go(b, "try", "mine", answer=True), go(b, "undo")
ok("dotfiles behind links survive", one[0] == two[0] == 0 and not alike(snap(b), s), (one, two, alike(snap(b), s)))

hook = os.path.join(HERE, "../../system_files/etc/xdg/plasma-workspace/env/puzzle-rice.sh")
ok("the login hook is a valid script", os.system("sh -n " + hook) == 0)
shutil.rmtree(T)
print("rice tests: %d checks, %d failed" % (count, fails))
sys.exit(bool(fails))
