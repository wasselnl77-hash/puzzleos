#!/usr/bin/python3
"""Tests of puzzle-look, Welcome and the theme maker. No root, no desktop: fake.py plays the settings tools, HOME and /
are throwaway folders. Run: python3 tests/welcome/test_welcome.py   (TEST_SF overrides the system_files under test)
TEST_FULL=1 cuts off after every single write (slow); TEST_QUICK=1 cuts off at a few points only and draws nothing (for negative-control.sh).
The pages are also drawn offscreen if PyQt6 is there (PUZZLE_WELCOME_SHOTS=DIR keeps the pictures).
Every check can fail: see negative-control.sh. SPDX-License-Identifier: Apache-2.0"""
import atexit
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.environ.get("TEST_SF", os.path.join(ROOT, "system_files"))
LOOK = os.path.join(SF, "usr/lib/puzzle/look/look.py")
THEMES = os.path.join(SF, "usr/lib/puzzle/look/themes.py")
APP = os.path.join(SF, "usr/share/puzzle-welcome")
sys.dont_write_bytecode = True
QUICK = bool(os.environ.get("TEST_QUICK"))


def points(total):
    """Where to cut off: every write at the start, then every fourth; all of them with TEST_FULL=1."""
    if QUICK:
        return sorted({1, 2, total // 2, total})
    if os.environ.get("TEST_FULL"):
        return range(1, total + 1)
    return sorted(set(range(1, min(total, 8) + 1)) | set(range(12, total + 1, 4)) | {total})


fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="welcome-test-")
atexit.register(shutil.rmtree, tmp, ignore_errors=True)


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:600]))


def put(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def get(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


# ---- a fake computer ----------------------------------------------------------------------------------------------
BIN = os.path.join(tmp, "bin")
os.makedirs(BIN)
for tool in ("gsettings", "dconf", "gdbus", "xfce4-panel", "xrandr"):
    shutil.copy(os.path.join(HERE, "fake.py"), os.path.join(BIN, tool))
    os.chmod(os.path.join(BIN, tool), 0o755)

APPLETS = {"menu@cinnamon.org": {"menu-custom": False, "menu-icon": "cinnamon-symbolic", "menu-label": "Menu"},
           "grouped-window-list@cinnamon.org": {"pinned-apps": ["nemo.desktop", "org.mozilla.firefox.desktop"]},
           "calendar@cinnamon.org": {"use-custom-format": False, "custom-format": "%A, %B %e, %H:%M"}}


def make_root(path, themes=True):
    for uuid, keys in APPLETS.items():
        d = os.path.join(path, "usr/share/cinnamon/applets", uuid)
        put(os.path.join(d, "settings-schema.json"),
            json.dumps({k: {"type": "generic", "default": v} for k, v in keys.items()}))
        put(os.path.join(d, "metadata.json"), json.dumps({"uuid": uuid, "max-instances": -1}))
    for app in ("org.mozilla.firefox", "xfce4-terminal", "nemo", "thunar", "org.gnome.Nautilus"):
        put(os.path.join(path, "usr/share/applications", app + ".desktop"))
    put(os.path.join(path, "usr/share/wallpapers/PuzzleOS-Facets/contents/images/3840x2160.png"))
    put(os.path.join(path, "usr/share/puzzle-welcome/plain-dark.png"))
    if themes:
        for f in ("usr/share/themes/PuzzleOS/cinnamon/cinnamon.css", "usr/share/themes/PuzzleOS/gtk-3.0/gtk.css",
                  "usr/share/themes/PuzzleOS/gtk-4.0/puzzleos.css", "usr/share/themes/PuzzleOS/xfwm4/themerc",
                  "usr/share/xfce4/panel/plugins/whiskermenu.desktop", "usr/share/xfce4/panel/plugins/docklike.desktop",
                  "usr/share/gnome-shell/extensions/dash-to-panel@jderose9.github.com/metadata.json"):
            put(os.path.join(path, f))
    return path


# what a person may already have, per desktop
BEFORE = {
    "cinnamon": {"dconf": {"/org/cinnamon/desktop/interface/gtk-theme": "'Mint-Y-Purple'",
                           "/org/cinnamon/panels-enabled": "['1:0:top']", "/org/nemo/desktop/font": "'Sans 9'"}},
    "xfce": {"xfconf": {"xsettings": {"/Net/ThemeName": "'Adwaita'", "/Net/DoubleClickTime": "400"},
                        "xfce4-panel": {"/panels": "[<1>, <2>]", "/panels/panel-1/position": "'p=6;x=0;y=0'",
                                        "/panels/panel-1/plugin-ids": "[<1>, <2>]", "/panels/panel-1/size": "uint32 26",
                                        "/panels/panel-2/position": "'p=10;x=0;y=0'", "/plugins/plugin-1": "'applicationsmenu'"},
                        "xfce4-desktop": {"/backdrop/screen0/monitorVGA-1/workspace0/last-image": "'/usr/share/a.png'"}}},
    "gnome": {"dconf": {"/org/gnome/desktop/interface/color-scheme": "'prefer-dark'",
                        "/org/gnome/shell/enabled-extensions": "['gsconnect@andyholmes.github.io']",
                        "/org/gnome/desktop/interface/clock-show-seconds": "true"}},
}


# Starting a new Python for every command of every tool takes many minutes on a small computer. So the core runs in a
# forked copy of this process and its tools are fake.py's functions; only plain=True and real=True start real programs.
with open(LOOK) as f:
    LOOK_CODE = compile(f.read(), LOOK, "exec")
spec = importlib.util.spec_from_file_location("fake", os.path.join(HERE, "fake.py"))
fake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fake)


def forked(env, args):
    """Run look.py's main in a child process. Returns (exit code, stdout, stderr); a negative code is the signal."""
    with tempfile.TemporaryFile("w+", dir=tmp) as out, tempfile.TemporaryFile("w+", dir=tmp) as err:
        sys.stdout.flush()
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.environ.clear()
                os.environ.update(env)
                os.dup2(out.fileno(), 1)
                os.dup2(err.fileno(), 2)
                sys.stdout, sys.stderr = open(1, "w", closefd=False), open(2, "w", closefd=False)
                fake.STATE = env["FAKE_STATE"]
                fake.die_hook = lambda: os.kill(os.getpid(), signal.SIGKILL)
                look = {"__name__": "look_under_test", "__file__": LOOK}
                exec(LOOK_CODE, look)
                real = look["run"]

                def run(*argv):
                    name = os.path.basename(argv[0])
                    if name not in ("gsettings", "dconf", "gdbus", "xfce4-panel", "xrandr"):
                        return real(*argv)
                    o, e, rc = io.StringIO(), io.StringIO(), 0
                    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
                        try:
                            fake.main(name, list(argv[1:]))
                        except SystemExit as stop:
                            rc = stop.code or 0
                    return rc, o.getvalue().strip(), e.getvalue().strip()

                look["run"] = run
                code = look["main"](list(args)) or 0
            except SystemExit as stop:
                code = stop.code or 0
            except BaseException:
                traceback.print_exc()
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(code)
        _, status = os.waitpid(pid, 0)
        out.seek(0)
        err.seek(0)
        return os.waitstatus_to_exitcode(status), out.read(), err.read()


class World:
    def __init__(self, name, desktop, themes=True, before=None):
        self.dir = os.path.join(tmp, name)
        shutil.rmtree(self.dir, ignore_errors=True)
        self.root = make_root(os.path.join(self.dir, "root"), themes)
        self.home = os.path.join(self.dir, "home")
        os.makedirs(self.home)
        self.state = os.path.join(self.dir, "fake.json")
        self.desktop = desktop
        start = {"dconf": {}, "xfconf": {}, "plasma": {"panels": ["left"], "desktops": [["org.kde.image", "file:///a.png"]]}}
        start.update(json.loads(json.dumps(BEFORE.get(desktop, {}) if before is None else before)))
        put(self.state, json.dumps(start, sort_keys=True))
        self.env = {"PATH": BIN + ":" + os.environ["PATH"], "HOME": self.home, "PUZZLE_ROOT": self.root,
                    "FAKE_STATE": self.state, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
                    "XDG_CURRENT_DESKTOP": {"cinnamon": "X-Cinnamon", "xfce": "XFCE", "gnome": "GNOME",
                                            "plasma": "KDE"}[desktop]}

    def run(self, *args, die_after=None, plain=False, real=False):
        env = dict(self.env, FAKE_DIE_AFTER=str(die_after or ""))
        argv = ([] if plain else ["--json"]) + list(args)
        if plain or real:
            r = subprocess.run([sys.executable, LOOK] + argv, env=env, capture_output=True, text=True, timeout=300)
            if plain:
                return r
            rc, stdout, stderr = r.returncode, r.stdout, r.stderr
        else:
            rc, stdout, stderr = forked(env, argv)
        try:
            out = json.loads(stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            out = {"crashed": rc, "stderr": stderr}
        out["rc"] = rc
        return out

    def data(self):
        return json.loads(get(self.state))

    def set_data(self, d):
        put(self.state, json.dumps(d, sort_keys=True))

    def panel_log(self):
        return (get(self.state + ".panel") or "").split()

    def settings(self):
        """Everything a desktop would see: the databases and every file below ~/.config."""
        d = self.data()
        files = {}
        for folder, _, names in os.walk(os.path.join(self.home, ".config")):
            for n in names:
                path = os.path.join(folder, n)
                files[os.path.relpath(path, self.home)] = get(path)
        return {"dconf": d["dconf"], "xfconf": {c: v for c, v in d["xfconf"].items() if v}, "plasma": d["plasma"],
                "files": files}

    def journal(self):
        return os.path.join(self.home, ".local/state/puzzleos/look-%s.json" % self.desktop)


def meaning(world, settings):
    """Cinnamon's applet files are made by Cinnamon itself and stay; what counts is every value being the default."""
    for name, text in list(settings["files"].items()):
        if "/cinnamon/spices/" in name:
            uuid = name.split("/")[-2]
            data = json.loads(text)
            if all(data[k]["value"] == APPLETS[uuid][k] for k in data if not k.startswith("__")):
                del settings["files"][name]
    return settings


# ---- apply and undo ------------------------------------------------------------------------------------------------
EXPECT = {
    "cinnamon": {"/org/cinnamon/desktop/interface/gtk-theme": "'PuzzleOS'", "/org/cinnamon/theme/name": "'PuzzleOS'",
                 "/org/cinnamon/desktop/interface/icon-theme": "'PuzzleOS'", "/org/cinnamon/panels-enabled": "['1:0:bottom']",
                 "/org/cinnamon/panels-height": "['1:48']", "/org/nemo/window-state/start-with-menu-bar": "false",
                 "/org/nemo/desktop/desktop-layout": "'false::false'", "/org/nemo/desktop/font": "'Sans 9'",
                 "/org/nemo/preferences/disable-menu-warning": "true"},
    "gnome": {"/org/gnome/desktop/interface/color-scheme": "'prefer-dark'", "/org/gnome/desktop/interface/accent-color": "'purple'",
              "/org/gnome/shell/enabled-extensions": "['gsconnect@andyholmes.github.io', 'dash-to-panel@jderose9.github.com']",
              "/org/gnome/shell/favorite-apps": "['org.mozilla.firefox.desktop', 'xfce4-terminal.desktop', 'org.gnome.Nautilus.desktop']",
              "/org/gnome/shell/extensions/dash-to-panel/panel-positions": "'{\"0\":\"TOP\"}'",
              "/org/gnome/desktop/interface/clock-show-seconds": "true"},
}

# the real commands, with the fake tools found in PATH, and a real kill from outside
w = World("real", "cinnamon")
before = w.settings()
r = w.run("apply", real=True)
check("the real command: apply through the tools in PATH", r["rc"] == 0 and r.get("changed", 0) > 8, r)
w.run("undo", real=True)
check("... and undo", meaning(w, w.settings()) == before, meaning(w, w.settings()))
w = World("real", "cinnamon")
r = w.run("apply", die_after=5, real=True)
w.run("undo", real=True)
check("... killed in the middle, then undo", r["rc"] < 0 and meaning(w, w.settings()) == before, r)

for desk in ("cinnamon", "xfce", "gnome"):
    w = World(desk, desk)
    before = w.settings()
    r = w.run("apply")
    check("%s apply: succeeds" % desk, r["rc"] == 0 and r.get("changed", 0) > 8, r)
    now = w.settings()
    if desk in EXPECT:
        wrong = {k: now["dconf"].get(k) for k, v in EXPECT[desk].items() if now["dconf"].get(k) != v}
        check("%s apply: the settings are the look's" % desk, not wrong, wrong)
    st = w.run("status")
    check("%s status after apply: on, all rows" % desk, st.get("look") is True and st["rows"]["colours"] == ["dark", "light"]
          and st["rows"]["bar"] and st["bar"] == {"cinnamon": "bottom", "xfce": "top", "gnome": "top"}[desk], st)
    r = w.run("undo")
    after = meaning(w, w.settings())
    check("%s undo: everything exactly as before" % desk, after == before, (r, {k: (before[k], after[k]) for k in before if before[k] != after[k]}))
    check("%s undo: the record is gone, status off" % desk, not os.path.exists(w.journal()) and w.run("status").get("look") is False)

    # twice, then light, then back
    w = World(desk + "-twice", desk)
    before = w.settings()
    w.run("apply"), w.run("apply"), w.run("set", "colours", "light"), w.run("set", "bar", "left")
    st = w.run("status")
    check("%s: set colours and bar are kept and reported" % desk, st.get("colours") == "light" and st.get("bar") == "left", st)
    w.run("apply")
    check("%s apply again: keeps light" % desk, w.run("status").get("colours") == "light")
    w.run("undo")
    check("%s twice, light, left, undo: exactly as before" % desk, meaning(w, w.settings()) == before, meaning(w, w.settings()))

    # cut off after every single write of apply
    w = World(desk + "-cut", desk)
    before = w.settings()
    w.run("apply")
    total = w.data()["writes"]
    bad = []
    for n in points(total):
        w = World(desk + "-cut", desk)
        r = w.run("apply", die_after=n)
        if r["rc"] >= 0:
            bad.append((n, "was not killed", r["rc"]))
            continue
        w.run("undo")
        if meaning(w, w.settings()) != before:
            bad.append((n, meaning(w, w.settings())))
    check("%s apply cut off during its %d writes: undo puts all back" % (desk, total), total > 8 and not bad, bad[:1])

    # undo cut off, run again
    w = World(desk + "-cutundo", desk)
    w.run("apply")
    at = w.data()["writes"]
    w.run("undo")
    undo_writes = w.data()["writes"] - at
    bad = []
    for n in points(undo_writes):
        w = World(desk + "-cutundo", desk)
        w.run("apply")
        d = w.data()
        d["writes"] = 0
        w.set_data(d)
        w.run("undo", die_after=n)
        w.run("undo")
        if meaning(w, w.settings()) != before:
            bad.append((n, meaning(w, w.settings())))
    check("%s undo cut off during its %d writes: a second undo finishes" % (desk, undo_writes), undo_writes > 8 and not bad, bad[:1])

# a change by hand
w = World("hand", "cinnamon")
before = w.settings()
w.run("apply")
d = w.data()
d["dconf"]["/org/cinnamon/theme/name"] = "'Mine'"
w.set_data(d)
r = w.run("undo")
now = w.settings()
check("undo keeps what was changed by hand, and says so", r.get("kept") == ["org.cinnamon.theme name"]
      and now["dconf"]["/org/cinnamon/theme/name"] == "'Mine'", r)
check("... the rest is put back", now["dconf"].get("/org/cinnamon/desktop/interface/gtk-theme") == "'Mint-Y-Purple'"
      and "/org/cinnamon/panels-height" not in now["dconf"])
check("... and it can still be put back later", os.path.exists(w.journal()))
r = w.run("undo", plain=True)
check("undo in words: names the setting and the way to force it", "org.cinnamon.theme name" in r.stdout and "undo --force" in r.stdout, r.stdout)
r = w.run("undo", "--force")
check("undo --force: exactly as before", not r.get("kept") and meaning(w, w.settings()) == before and not os.path.exists(w.journal()), r)
w = World("hand3", "cinnamon")
w.run("apply")
d = w.data()
d["dconf"]["/org/cinnamon/theme/name"] = "'Mine'"
w.set_data(d)
w.run("undo"), w.run("apply"), w.run("undo")
check("on again after such an undo: the own value is what comes back", w.settings()["dconf"].get("/org/cinnamon/theme/name") == "'Mine'",
      w.settings()["dconf"])
w = World("hand2", "cinnamon")
w.run("apply")
d = w.data()
d["dconf"]["/org/cinnamon/theme/name"] = "'Mine'"
w.set_data(d)
r = w.run("apply")
check("apply over a change by hand says so", r.get("overwritten") == ["org.cinnamon.theme name"], r)

# own pins are not replaced
w = World("pins", "gnome", before={"dconf": {"/org/gnome/shell/favorite-apps": "['mine.desktop']"}})
w.run("apply")
check("gnome: pinned programs the person chose stay", w.settings()["dconf"]["/org/gnome/shell/favorite-apps"] == "['mine.desktop']")
w = World("pins-c", "cinnamon")
put(os.path.join(w.home, ".config/cinnamon/spices/grouped-window-list@cinnamon.org/2.json"),
    json.dumps({"pinned-apps": {"type": "generic", "default": [], "value": ["mine.desktop"]}, "__md5__": "x"}))
w.run("apply")
data = json.loads(get(os.path.join(w.home, ".config/cinnamon/spices/grouped-window-list@cinnamon.org/2.json")))
check("cinnamon: pinned programs the person chose stay", data["pinned-apps"]["value"] == ["mine.desktop"] and data["__md5__"] == "x", data)
menu = json.loads(get(os.path.join(w.home, ".config/cinnamon/spices/menu@cinnamon.org/0.json")))
check("cinnamon: the menu button gets our logo and no word, and Cinnamon is told", menu["menu-custom"]["value"] is True
      and menu["menu-icon"]["value"].endswith("puzzleos-menu.svg") and menu["menu-label"]["value"] == ""
      and ["menu@cinnamon.org", "0", "menu-label"] in [a[:3] for a in w.data()["told"]], menu)

# gtk.css of the person on GNOME
w = World("css", "gnome")
css = os.path.join(w.home, ".config/gtk-4.0/gtk.css")
put(css, "window { color: red; }\n")
before = w.settings()
w.run("apply")
text = get(css)
check("gnome gtk.css: ours imported first, theirs kept", text.startswith('@import url("file:///usr/share/themes/PuzzleOS/gtk-4.0/puzzleos.css");\n')
      and "window { color: red; }" in text, text)
w.run("set", "colours", "light")
text = get(css)
check("gnome gtk.css: light replaces dark, one import", text.count("@import") == 1 and "PuzzleOS-Light/" in text and "color: red" in text, text)
w.run("undo")
check("gnome gtk.css: undo restores the person's file", w.settings() == before, w.settings())

# what the desktop itself writes differently is not a change by hand
w = World("dtp", "gnome")
before = w.settings()
w.run("apply")
d = w.data()
dtp = "/org/gnome/shell/extensions/dash-to-panel/"
for name in ("panel-positions", "panel-sizes", "panel-element-positions"):
    d["dconf"][dtp + name] = d["dconf"][dtp + name].replace('"0":', '"ABC-0x1":')
w.set_data(d)
r = w.run("undo")
check("gnome: Dash to Panel renaming the screen is not a change by hand", not r.get("kept") and w.settings() == before, r)
w = World("light", "gnome")
w.run("apply"), w.run("set", "colours", "light")
now = w.settings()["dconf"]
check("gnome light: the shell turns light too, and the bar takes the shell's colour",
      now.get("/org/gnome/desktop/interface/color-scheme") == "'prefer-light'" and now.get(dtp + "trans-use-custom-bg") == "false", now)
code = get(LOOK)
code = code[code.index("def gnome("):code.index("# ---- wallpaper")]
check("gnome: the bar's version is known before the bar is switched on (no 'has been updated' message)",
      code.index('"extension-version"') < code.index('"org.gnome.shell enabled-extensions", as_list(on'))
w = World("snap", "xfce")
before = w.settings()
w.run("apply")
d = w.data()
d["xfconf"]["xfce4-panel"]["/panels/panel-1/position"] = "'p=6;x=640;y=24'"
w.set_data(d)
r = w.run("undo")
check("xfce: the panel writing its coordinates is not a change by hand", not r.get("kept") and w.settings() == before, r)
w = World("snap2", "xfce")
w.run("apply")
d = w.data()
d["xfconf"]["xfce4-panel"]["/panels/panel-1/position"] = "'p=8;x=640;y=780'"
w.set_data(d)
check("... but a panel dragged elsewhere is", w.run("undo").get("kept") == ["xfce4-panel /panels/panel-1/position"])

# xfce panel
w = World("panel", "xfce")
w.run("apply")
x = w.data()["xfconf"]["xfce4-panel"]
check("xfce: one panel with the menu, the old dock only taken out of the list", x["/panels"] == "[<1>]"
      and x["/panels/panel-2/position"] == "'p=10;x=0;y=0'" and x["/plugins/plugin-101"] == "'whiskermenu'"
      and x["/panels/panel-1/plugin-ids"].startswith("[<101>, <102>"), x)
check("xfce: the panel is stopped before and started after", w.panel_log()[:1] == ["--quit"], w.panel_log())
rc = get(os.path.join(w.home, ".config/xfce4/panel/docklike-102.rc"))
check("xfce: pinned programs for the new taskbar", rc.startswith("[user]\npinned=org.mozilla.firefox;xfce4-terminal;thunar;\n"), rc)
check("xfce: icons of a sane size and a purple line, not the blue one", "\nforceIconSize=true\niconSize=28\n" in rc
      and "\nindicatorColorFromTheme=false\nindicatorColor=rgb(154,79,207)\n" in rc and x["/panels/panel-1/icon-size"] == "uint32 22"
      and x["/plugins/plugin-104/square-icons"] == "true", rc)
w.run("set", "bar", "right")
x = w.data()["xfconf"]["xfce4-panel"]
check("xfce: bar right is a vertical panel at the right edge", x["/panels/panel-1/position"] == "'p=2;x=0;y=0'"
      and x["/panels/panel-1/mode"] == "uint32 1", x)

# wallpaper, without the look
for desk, key, plain in (("cinnamon", "/org/cinnamon/desktop/background/picture-uri", "plain-dark.png"),
                         ("gnome", "/org/gnome/desktop/background/picture-uri-dark", "plain-dark.png")):
    w = World("wall-" + desk, desk)
    before = w.settings()
    r = w.run("set", "wallpaper", "plain")
    s = w.settings()
    check("%s: wallpaper without the look changes the wallpaper only" % desk, r["rc"] == 0 and s["dconf"][key].endswith(plain + "'")
          and not s["files"] and len(set(s["dconf"]) - set(before["dconf"])) <= 3, (r, s))
    st = w.run("status")
    check("%s: that is not the look; no colours row" % desk, st["look"] is False and st["rows"]["colours"] is None
          and st["changes"] > 0 and (st["rows"]["bar"] is None) == (desk == "gnome"), st)
    w.run("undo")
    check("%s: wallpaper undone" % desk, w.settings() == before, w.settings())
w = World("wall-x", "xfce")
before = w.settings()
own = os.path.join(w.home, "my picture.jpg")
put(own, "x")
w.run("set", "wallpaper", own)
x = w.data()["xfconf"]["xfce4-desktop"]
check("xfce wallpaper: every known and every connected screen", x.get("/backdrop/screen0/monitorVGA-1/workspace0/last-image") == "'%s'" % own
      and x.get("/backdrop/screen0/monitorVirtual-1/workspace0/last-image") == "'%s'" % own
      and "/backdrop/screen0/monitorHDMI-1/workspace0/last-image" not in x, x)
w.run("undo")
check("xfce wallpaper undone", w.settings() == before, w.settings())
r = w.run("set", "wallpaper", "/nowhere.png")
check("a picture that is not there is refused, nothing changes", r["rc"] == 1 and "nowhere" in r.get("error", "") and w.settings() == before, r)

# plasma: bar and wallpaper only
w = World("plasma", "plasma")
before = w.settings()
st = w.run("status")
check("plasma status: no colours row, no look", st["rows"]["colours"] is None and st["possible"] is False and st["bar"] == "left", st)
w.run("set", "bar", "bottom"), w.run("set", "wallpaper", "facets")
s = w.data()["plasma"]
check("plasma: bar and wallpaper are set", s["panels"] == ["bottom"] and s["desktops"][0] == ["org.kde.image", "file:///usr/share/wallpapers/PuzzleOS-Facets/"], s)
w.run("undo")
check("plasma: undone", w.settings() == before, w.settings())
check("plasma without the widget: no music bars", st["rows"]["dav"] is None and w.run("set", "dav", "on")["rc"] == 1 and w.settings() == before)
os.makedirs(os.path.join(w.root, "usr/share/plasma/plasmoids/org.puzzleos.dav"))
check("music bars are off until somebody switches them on", w.run("status")["dav"] == "off" and w.settings() == before)
w.run("set", "dav", "on")
check("music bars: on, undo takes them out again", w.run("status")["dav"] == "on" and w.run("undo")["rc"] == 0 and w.run("status")["dav"] == "off")
check("music bars: only on or off", w.run("set", "dav", "loud")["rc"] == 1)
check("plasma: colours and the look are refused", w.run("set", "colours", "light")["rc"] == 1 and w.run("apply")["rc"] == 1 and w.settings() == before)

# refusals
w = World("nothemes", "cinnamon", themes=False)
before = w.settings()
r = w.run("apply")
check("without the themes apply does nothing at all", r["rc"] == 1 and w.settings() == before and not os.path.exists(w.journal()), r)
w = World("damaged", "cinnamon")
w.run("apply")
put(w.journal(), "{")
now = w.settings()
r = w.run("undo")
check("a damaged record stops with a message and changes nothing", r["rc"] == 1 and "damaged" in r.get("error", "") and w.settings() == now, r)
w = World("elsewhere", "cinnamon")
w.env["XDG_CURRENT_DESKTOP"] = "sway"
r = w.run("apply")
check("another desktop is refused", r["rc"] == 1 and w.settings() == w.settings() and "Cinnamon" in r.get("error", ""), r)
src = get(LOOK)
check("never as root", "os.geteuid() == 0 and not ROOT" in src)

w = World("onlyhome", "cinnamon")
listing = lambda: sorted(os.path.relpath(os.path.join(f, n), w.root) for f, _, ns in os.walk(w.root) for n in ns)
files = listing()
w.run("apply"), w.run("set", "colours", "light"), w.run("undo")
check("nothing is written outside the home folder", listing() == files)
made = sorted({os.path.relpath(f, w.home).split("/")[0] for f, _, ns in os.walk(w.home) for n in ns})
check("in it only ~/.config and ~/.local", set(made) <= {".config", ".local"}, made)
w.run("apply")
check("the record is readable by the person only", os.stat(w.journal()).st_mode & 0o077 == 0)


# ---- Welcome: when it opens, what is missing -----------------------------------------------------------------------
def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sys.path.insert(0, APP)
sys.path.append(os.path.join(SF, "usr/lib/puzzle/look"))
look = load_module("look", LOOK)
missing = load_module("missing", os.path.join(APP, "missing.py"))
welcome = load_module("welcome", os.path.join(APP, "welcome.py"))


def computer(name, files=(), osname="PuzzleOS Custom 45"):
    base = os.path.join(tmp, "pc-" + name)
    shutil.rmtree(base, ignore_errors=True)
    put(base + "/usr/lib/os-release", 'NAME="PuzzleOS"\nPRETTY_NAME="%s"\n' % osname)
    for f in files:
        put(base + f)
    look.ROOT = missing.ROOT = base
    return base


home = os.path.join(tmp, "whome")
os.makedirs(home)
os.environ["XDG_STATE_HOME"] = home
os.environ["PUZZLE_CMDLINE"] = os.path.join(tmp, "cmdline")
put(os.environ["PUZZLE_CMDLINE"], "BOOT_IMAGE=x root=UUID=1 rw")
real_uid = os.getuid
os.getuid = lambda: 1000
computer("plain")
check("first login: opens", welcome.should_open("cinnamon") is True)
check("... not for an unknown desktop", welcome.should_open(None) is False)
os.getuid = lambda: 42
check("... not for a system account (login screen)", welcome.should_open("gnome") is False)
os.getuid = lambda: 1000
computer("manual", ["/etc/puzzle/sealed"])
check("... not after an install by hand", welcome.should_open("cinnamon") is False)
computer("iso", ["/etc/puzzle/live"])
check("... not on the installer", welcome.should_open("cinnamon") is False)
computer("live")
put(os.environ["PUZZLE_CMDLINE"], "root=live:x rd.live.image quiet")
check("... not on a live stick", welcome.should_open("cinnamon") is False)
put(os.environ["PUZZLE_CMDLINE"], "root=UUID=1")
welcome.mark_seen("cinnamon")
check("... only once", welcome.should_open("cinnamon") is False)
check("... once per desktop: another puzzle shares the home folder", welcome.should_open("xfce") is True)
os.getuid = real_uid
sealer = get(os.path.join(ROOT, "console_files/usr/lib/puzzle/puzzlelib/inst.py"))
check("the install by hand still writes the file Welcome looks for", '"etc/puzzle/sealed"' in sealer)
w = World("first", "cinnamon")
r = subprocess.run([sys.executable, os.path.join(APP, "welcome.py"), "--first-login"],
                   env=dict(w.env, PUZZLE_CMDLINE="/dev/null", XDG_CURRENT_DESKTOP="sway"), capture_output=True, text=True, timeout=60)
check("--first-login on a desktop it does not know: silent, exit 0", r.returncode == 0 and not r.stdout and not r.stderr, r)

computer("bare", ["/usr/sbin/NetworkManager", "/usr/bin/pipewire-pulse", "/usr/libexec/oo7-daemon", "/usr/bin/flatpak",
                  "/etc/puzzle/recipe"])
m = missing.check()
ids = [i["id"] for i in m["missing"]]
check("missing: bluetooth, printing and an app store", ids == ["bluetooth", "printing", "store"], ids)
check("missing: the commands", m["missing"][0]["commands"] == ["sudo pzadd bluetooth", "sudo pzmk", "sudo pzsw"], m["missing"][0])
check("missing: no adapter is said", "No Bluetooth adapter" in m["missing"][0]["note"])
check("missing: flpkg works already", m["missing"][2]["commands"] == ["flpkg search NAME", "flpkg install NAME"])
check("present: sentence", missing.sentence(m["present"]) == "Already here: network, sound and password storage.", m["present"])
computer("full", ["/usr/libexec/bluetooth/bluetoothd", "/usr/sbin/cupsd", "/usr/libexec/oo7-daemon", "/usr/bin/gnome-software"])
check("missing: nothing where all is there", missing.check()["missing"] == [], missing.check())
computer("nokeys", ["/etc/puzzle/recipe"])
m = missing.check()["missing"]
check("missing: passwords by hand, no command", [i for i in m if i["id"] == "passwords"][0]["commands"] == [], m)
check("missing: without flatpak the flpkg piece comes first", [i for i in m if i["id"] == "store"][0]["commands"][0] == "sudo pzadd flpkg", m)
computer("own", ["/var/lib/puzzle/puzzles/tiny/recipe"], "PuzzleOS tiny")
check("missing: a puzzle with its own recipe", missing.add_commands("printing")
      == ["sudo pzadd printing", "sudo pzmk --puzzle tiny", "sudo pzsw --puzzle tiny"], missing.add_commands("printing"))
computer("named", ["/etc/puzzle/recipe"], "PuzzleOS base")
check("missing: a named puzzle with the usual recipe needs no --puzzle", missing.add_commands("printing")[1] == "sudo pzmk")
computer("norecipe", [], "PuzzleOS Base 45")
check("missing: without a recipe pzinit comes first", missing.add_commands("printing")[0] == "sudo pzinit")
computer("hand", ["/etc/puzzle/hand/Containerfile"])
it = missing.piece_item("printing", "t", "x")
check("missing: built by hand: no recipe commands", it["commands"] == [] and "Containerfile" in it["intro"], it)
pieces = os.path.join(SF, "usr/share/puzzle/pieces")
check("missing: the pieces it names exist", all(os.path.isfile(os.path.join(pieces, n, "piece.toml")) for n in ("bluetooth", "printing", "flpkg")))
check("missing runs nothing", not re.search(r"subprocess|os\.system|popen", get(os.path.join(APP, "missing.py"))))


# ---- the themes ----------------------------------------------------------------------------------------------------
share = os.path.join(tmp, "themeroot/usr/share")
put(share + "/themes/adw-gtk3-dark/gtk-3.0/gtk.css", "/* adw */")
put(share + "/themes/adw-gtk3/gtk-3.0/gtk.css", "/* adw */")
for t in ("Mint-Y-Dark-Purple", "Mint-Y-Purple"):
    put(share + "/themes/%s/cinnamon/cinnamon.css" % t, ".a { color: #8C5DD9; background: #222226; border-color: rgba(140, 93, 217, 0.3); }")
for t in ("breeze-dark", "breeze"):
    put(share + "/icons/%s/places/48/folder.svg" % t, '<svg><style>.ColorScheme-Accent { color: #3daee9; }</style></svg>')
    put(share + "/icons/%s/places/48/user-trash.svg" % t, "<svg>grey</svg>")
    os.symlink("folder.svg", share + "/icons/%s/places/48/inode-directory.svg" % t)
    put(share + "/icons/%s/places/48/user-desktop.svg" % t, '<svg id="screen" fill="#3daee9"/>')
    put(share + "/icons/%s/places/48/folder-desktop.svg" % t, '<svg id="folder" fill="#3daee9"/>')
r = subprocess.run([sys.executable, THEMES, os.path.join(tmp, "themeroot")], capture_output=True, text=True)
check("themes: made", r.returncode == 0, r.stderr)
css = get(share + "/themes/PuzzleOS/cinnamon/cinnamon.css") or ""
check("themes: Cinnamon recoloured, our panel rule added", "#9a4fcf" in css and "#8C5DD9" not in css and "rgba(154, 79, 207, 0.3)" in css
      and "#222226" not in css and ".panel-bottom" in css, css[:300])
gtk = get(share + "/themes/PuzzleOS/gtk-3.0/gtk.css") or ""
check("themes: GTK on top of adw-gtk3 with our accent", gtk.startswith('@import url("../../adw-gtk3-dark/gtk-3.0/gtk.css");')
      and "@define-color accent_bg_color #9a4fcf;" in gtk and "gradient" not in gtk, gtk)
light = get(share + "/themes/PuzzleOS-Light/gtk-3.0/gtk.css") or ""
check("themes: text on the light Xfce bar is dark", "@define-color panel_fg_color #232629;" in light
      and "@define-color panel_bg_color #dee0e2;" in light and "@define-color panel_bg_color #202326;" in gtk, light)
check("themes: GNOME css only speaks in its own style",
      (get(share + "/themes/PuzzleOS/gtk-4.0/puzzleos.css") or "").startswith("@media (prefers-color-scheme: dark)"))
icon = get(share + "/icons/PuzzleOS/places/48/folder.svg") or ""
index = get(share + "/icons/PuzzleOS/index.theme") or ""
check("themes: purple folders only, breeze-dark inherited", "#9a4fcf" in icon and not os.path.exists(share + "/icons/PuzzleOS/places/48/user-trash.svg")
      and os.path.exists(share + "/icons/PuzzleOS/places/48/inode-directory.svg") and "Inherits=breeze-dark,breeze,hicolor" in index
      and "Directories=places/48" in index, index)
check("themes: the Desktop folder is a folder, not Breeze's little screen",
      get(share + "/icons/PuzzleOS/places/48/user-desktop.svg") == '<svg id="folder" fill="#9a4fcf"/>')
rc = get(share + "/themes/PuzzleOS/xfwm4/themerc") or ""
xpm = get(share + "/themes/PuzzleOS/xfwm4/close-active.xpm") or ""
rows = [l[1:l.rindex('"')] for l in xpm.splitlines()[3:] if l.startswith('"')]
colours = int(xpm.splitlines()[2].split()[2]) if xpm else 0
check("themes: xfwm4 frames, well formed", "full_width_title=true" in rc and len(rows) == 30 + colours
      and all(len(x) == 30 for x in rows[colours:]), (colours, len(rows)))
for n in ("title-%d-active" % i for i in range(1, 6)):
    if not get(share + "/themes/PuzzleOS/xfwm4/%s.xpm" % n):
        check("themes: xfwm4 " + n, False)
r = subprocess.run([sys.executable, THEMES, os.path.join(tmp, "emptyroot")], capture_output=True, text=True)
check("themes: without the sources only the frames are made", r.returncode == 0 and "xfwm4" in r.stdout and "gtk" not in r.stdout, r.stdout)


# ---- files of the feature ------------------------------------------------------------------------------------------
sys.path.insert(0, os.path.join(SF, "usr/lib/puzzle/pz"))
from pzlib import consts as C  # noqa: E402

need = ["/usr/bin/puzzle-welcome", "/usr/bin/puzzle-look", "/usr/share/puzzle-welcome", "/usr/bin/puzzle-help",
        "/usr/share/puzzle-help", "/usr/share/icons/hicolor/scalable/apps/puzzle-welcome.svg", "/usr/lib/puzzle"]
check("tools list: other bases get Welcome, the look and the Help Center", all(x in C.TOOLS for x in need))
check("tools list: no menu entry for desktops without them", not any(x.endswith((".desktop",)) and ("welcome" in x or "help" in x) for x in C.TOOLS))
toml = get(os.path.join(pieces, "look", "piece.toml"))
check("piece look: packages, desktops and setup", all('"%s"' % x in toml for x in ("python3-pyqt6", "adw-gtk3-theme", "breeze-icon-theme",
      "xfce4-whiskermenu-plugin", "xfce4-docklike-plugin", "gnome-shell-extension-dash-to-panel"))
      and "setup-piece" in (get(os.path.join(pieces, "look", "build.sh")) or ""), toml)
others = [n for n in os.listdir(pieces) if n != "look"]
check("no other piece gets them: the person decides", not any(w in (get(os.path.join(pieces, n, f)) or "") for n in others
      for f in ("piece.toml", "build.sh") for w in ("pyqt6", "adw-gtk3", "setup-piece")))
setup = get(os.path.join(SF, "usr/lib/puzzle/look/setup-piece"))
for src in re.findall(r"(?:\$entries|/usr/share/puzzle-help)/[\w.-]+\.desktop", setup):
    path = src.replace("$entries", "/usr/share/puzzle-welcome/entries")
    check("setup-piece: %s exists as a plain file" % os.path.basename(path), os.path.isfile(SF + path) and not os.path.islink(SF + path))
for link in ("usr/share/applications/org.puzzleos.welcome.desktop", "etc/xdg/autostart/org.puzzleos.welcome.desktop",
             "usr/share/applications/puzzle-help.desktop"):
    check("Base: %s" % link, os.path.isfile(os.path.join(SF, link)))
auto = get(os.path.join(SF, "etc/xdg/autostart/org.puzzleos.welcome.desktop")) or ""
check("autostart asks only for the first login", "Exec=puzzle-welcome --first-login\n" in auto)
menu = get(os.path.join(SF, "usr/share/applications/org.puzzleos.welcome.desktop")) or ""
check("menu entry opens it every time", "Exec=puzzle-welcome\n" in menu and "NoDisplay" not in menu)
check("launchers are executable", all(os.access(os.path.join(SF, "usr/bin", x), os.X_OK) for x in ("puzzle-welcome", "puzzle-look")))
qml = get(os.path.join(APP, "main.qml"))
bare = [t for t in re.findall(r'(?:text|title|label|sub):\s*"([^"]+)"', qml) if re.search("[A-Za-z]{2}", t)]
check("every word in the window goes through the translation", not bare, bare)
check("no accent picker, no gradient", not re.search(r"Gradient|Accent colour", qml))

# the Help Center's pages for the other desktops
helpdir = os.path.join(SF, "usr/share/puzzle-help")
WORDS = r"Discover|Dolphin|kitty|Quick Settings|Schnelleinstellungen|taskbar"
for lang in ("en", "de"):
    others = sorted(f for f in os.listdir(helpdir + "/content/" + lang) if f.endswith("-other.md"))
    wrong = [f for f in others if re.search(WORDS + ("" if f == "welcome-other.md" else "|Plasma"), get(helpdir + "/content/" + lang + "/" + f))]
    check("help: %s pages for other desktops name nothing of Plasma" % lang, len(others) == 5 and not wrong, (others, wrong))
code = "import importlib.util,os,sys\ns=importlib.util.spec_from_file_location('h',sys.argv[1]);h=importlib.util.module_from_spec(s)\n" \
       "import types\nfor m in ('PyQt6','PyQt6.QtCore','PyQt6.QtGui','PyQt6.QtQml'):\n x=types.ModuleType(m);x.QObject=object;x.QUrl=None\n x.pyqtSlot=lambda *a,**k:(lambda f:f);x.QGuiApplication=x.QIcon=x.QQmlApplicationEngine=None;sys.modules[m]=x\n" \
       "s.loader.exec_module(h)\nprint(''.join(p['title'] + p['text'] for p in h.load_pages()))"
for lang, mine, both in (("C.UTF-8", "panel sits on the left", "Installing apps"), ("de_DE.UTF-8", "am linken Rand", "Apps installieren")):
    texts = {}
    for desk in ("KDE", "X-Cinnamon"):
        r = subprocess.run([sys.executable, "-c", code, helpdir + "/puzzle-help.py"], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "XDG_CURRENT_DESKTOP": desk, "LANG": lang})
        texts[desk] = r.stdout + r.stderr
    check("help: Plasma keeps its pages, " + lang, all(w in texts["KDE"] for w in ("Discover", mine, both)), texts["KDE"][:200])
    check("help: Cinnamon gets the others, " + lang, not re.search(WORDS, texts["X-Cinnamon"]) and both in texts["X-Cinnamon"]
          and "flpkg" in texts["X-Cinnamon"], texts["X-Cinnamon"][:200])


# ---- the window, offscreen ------------------------------------------------------------------------------------------
if QUICK:
    print("SKIP  the pages were not drawn (TEST_QUICK)")
elif importlib.util.find_spec("PyQt6") is None:
    print("SKIP  the pages were not drawn: no PyQt6 for", sys.executable)
else:
    for desk, pages in (("cinnamon", 4), ("xfce", 4), ("gnome", 4), ("plasma", 3)):
        w = World("shot-" + desk, desk)
        put(w.root + "/usr/sbin/NetworkManager"), put(w.root + "/usr/bin/pipewire-pulse"), put(w.root + "/usr/libexec/oo7-daemon")
        put(w.root + "/etc/puzzle/recipe")
        shutil.copy(os.path.join(ROOT, "system_files/usr/share/wallpapers/PuzzleOS-Facets/contents/images/3840x2160.png"),
                    w.root + "/usr/share/wallpapers/PuzzleOS-Facets/contents/images/3840x2160.png")
        for icon in ("puzzleos-menu.svg", "puzzle-help.svg"):
            put(w.root + "/usr/share/icons/hicolor/scalable/apps/" + icon,
                get(os.path.join(ROOT, "system_files/usr/share/icons/hicolor/scalable/apps", icon)))
        put(os.path.join(w.home, "look"), "#!/bin/sh\nexec %s %s \"$@\"\n" % (sys.executable, LOOK))
        os.chmod(os.path.join(w.home, "look"), 0o755)
        out = os.path.join(os.environ.get("PUZZLE_WELCOME_SHOTS") or os.path.join(tmp, "shots"), desk)
        os.makedirs(out, exist_ok=True)
        r = subprocess.run([sys.executable, os.path.join(APP, "welcome.py")], capture_output=True, text=True, timeout=120,
                           env=dict(w.env, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", PUZZLE_WELCOME_SHOTS=out,
                                    PUZZLE_LOOK=os.path.join(w.home, "look"), XDG_RUNTIME_DIR=w.dir))
        got = sorted(f for f in os.listdir(out) if f.endswith(".png"))
        noise = [l for l in r.stderr.splitlines() if "qml" in l.lower() or "Error" in l or "Traceback" in l]
        check("window on %s: %d pages drawn, no QML complaints" % (desk, pages), r.returncode == 0 and len(got) == pages + 1 and not noise,
              (r.returncode, got, noise or r.stderr[-400:]))
        check("window on %s: Next on the Look page applies the look" % desk if desk != "plasma" else
              "window on plasma: going through the pages changes nothing",
              os.path.exists(w.journal()) is (desk != "plasma"), w.journal())

print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
