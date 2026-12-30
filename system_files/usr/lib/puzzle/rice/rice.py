"""puzzle rice: keep whole KDE looks as files, try them without risk, share them. docs/manual/rice.md
Runs as the person, never as root. SPDX-License-Identifier: Apache-2.0"""
import argparse
import fcntl
import hashlib
import io
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request

FORMAT = 1
MAX_PACKED, MAX_UNPACKED, MAX_ENTRIES = 300 << 20, 900 << 20, 120000
NAME = re.compile(r"[a-z][a-z0-9-]{0,23}")
PART = re.compile(r"[^/\0\n]{1,200}")
IMAGE = r"png|jpe?g|webp|svgz?|gif|avif|jxl|bmp|mp4|webm|mkv"
LAYOUT = ".config/plasma-org.kde.plasma.desktop-appletsrc"
# settings files of which only the look belongs to a rice: (group, keys)
PARTIAL = {
    ".config/kdeglobals": ((r"Colors:.*|ColorEffects:.*|WM|Icons|Toolbar style", None),
                           (r"General", r"ColorScheme.*|.*[aA]ccentColor.*|font|fixed|menuFont|smallestReadableFont|toolBarFont|XftSubPixel|XftAntialias|XftHintStyle"),
                           (r"KDE", r"widgetStyle|contrast|frameContrast|LookAndFeelPackage|AnimationDurationFactor|ShowIconsOnPushButtons|ShowIconsInMenuItems")),
    ".config/kwinrc": ((r"org\.kde\.kdecoration2|Plugins|Effect-.*|Script-.*", None), (r"TabBox", r"LayoutName")),
    ".config/kcminputrc": ((r"Mouse", r"cursorTheme|cursorSize"),),
    ".config/plasmarc": ((r"Theme.*", None),),
    ".config/plasmashellrc": ((r"PlasmaViews.*", None),),
    ".config/ksplashrc": ((r"KSplash", None),),
    ".config/kscreenlockerrc": ((r"Greeter.*", r"WallpaperPlugin|WallpaperPluginId|Theme|Image|PreviewImage|Color|FillMode|Blur"),),
    ".config/konsolerc": ((r"Desktop Entry", r"DefaultProfile"),),
    **{".config/gtk-%s.0/settings.ini" % v: ((r"Settings", r"gtk-(theme-name|icon-theme-name|cursor-theme-(name|size)|font-name|application-prefer-dark-theme|button-images|"
       r"menu-images|decoration-layout|enable-animations|toolbar-style|toolbar-icon-size|xft-[a-z]+)"),) for v in "34"},
}
# KDE's defaults of a global theme: a folder KDE reads like /etc/xdg, so nothing else may land in it
DEFAULTS = {".config/kdedefaults/" + n for n in ("package", "kdeglobals", "kwinrc", "kcminputrc", "plasmarc", "ksplashrc")}
KDE_WHOLE = (".config/breezerc", ".config/kdedefaults", ".config/gtk-3.0/gtk.css", ".config/gtk-3.0/colors.css",
             ".config/gtk-3.0/window_decorations.css", ".config/gtk-3.0/assets", ".config/gtk-4.0/gtk.css",
             ".config/gtk-4.0/colors.css", ".config/gtk-4.0/window_decorations.css", ".config/gtk-4.0/assets")
# replaced only when the rice brings them
OTHERS = (".config/kitty", ".config/fastfetch", ".config/Kvantum", ".config/btop", ".config/cava", ".config/starship.toml",
          ".config/fontconfig/fonts.conf", ".local/share/konsole")
SHARE = ".local/share/"
ROOTS = tuple(SHARE + x for x in ("plasma/desktoptheme", "plasma/plasmoids", "plasma/wallpapers", "plasma/look-and-feel", "icons", "color-schemes",
              "aurorae/themes", "kwin/scripts", "kwin/effects", "kwin/decorations", "kwin/tabbox", "themes", "wallpapers", "fonts")) + (".icons", ".themes")
TASKS = ("org.kde.plasma.icontasks", "org.kde.plasma.taskmanager")
FOLDER_KEYS = r"positions|changedPositions|sortMode|lastResolution|arrangement|url|labelMode"
CODE = re.compile(r"\.(qml|js|mjs|sh|bash|py|pl|rb|lua|so|desktop)$", re.I)
COMMANDS = ((r"\.config/kitty/.*", r"\s*(shell|startup_session|watcher|include|globinclude|envinclude|geninclude|editor|open_url_with|exe_search_path|allow_remote_control|map\b.*\b(launch|kitten|pipe|remote_control|send_text)|mouse_map\b.*\blaunch)\b.*"),
            (r"\.config/fastfetch/.*", r'.*("command"|"(preRun|shell)"|"text").*'),
            (r"\.config/starship\.toml", r"\s*(\[custom.*|command\s*=.*|shell\s*=.*|when\s*=.*)"),
            (r"\.local/share/konsole/.*", r"\s*Command.*=.*"),
            (r"\.config/plasma-.*", r"[^=]*([cC]ommand|[sS]cript|[eE]xec)[^=]*=.+"))
PRIVATE_GROUP = re.compile(r"\[(WeatherStation|Weather|ScreenMapping|Accounts?)\]")
PRIVATE_KEY = re.compile(r"(selectedTimeZones|lastSelectedTimezone|noteId|url|urls|feeds?|feedUrls?|place.*|city.*|latitude|longitude|source|weather.*|token|api_?key|"
                         r"pass(word|wd)?|user(name)?|login|email|calendar.*|enabledCalendarPlugins|favorite.*|sharedFolders?|history|recent.*|usersWallpapers)", re.I)


class RiceError(Exception):
    pass


def say(text=""):
    print(text, flush=True)


def ask(question):
    if not sys.stdin.isatty():
        raise RiceError("this needs your answer, so run it in a terminal")
    return input(question + " [y/N] ").strip().lower() in ("y", "yes", "j", "ja")


# ---- KDE settings files, kept line by line

def groups(text):
    """[[header, [line, ...]], ...]; the first header is empty."""
    out = [["", []]]
    for line in text.splitlines():
        if line.startswith("["):
            out.append([line.strip(), []])
        elif line.strip():
            out[-1][1].append(line)
    return out


def ungroup(parts):
    return "\n\n".join("\n".join(([h] if h else []) + lines) for h, lines in parts if h or lines).strip("\n") + "\n" if parts else ""


def key_of(line):
    return re.sub(r"(\[[^\]]*\])+$", "", line.split("=", 1)[0].strip())


def value_of(line):
    return line.split("=", 1)[1].strip() if "=" in line else ""


def is_look(spec, header, line=None):
    name = re.sub(r"\[\$i\]$", "", header)[1:-1]
    for group, keys in spec:
        if re.fullmatch(group, name):
            return keys is None or (line is not None and bool(re.fullmatch(keys, key_of(line))))
    return False


def split(text, spec):
    """(look, rest) of a settings file."""
    look, rest = [], []
    for header, lines in groups(text):
        a = [x for x in lines if is_look(spec, header, x)]
        b = [x for x in lines if not is_look(spec, header, x)]
        if a:
            look.append([header, a])
        if b or header == "":
            rest.append([header, b])
    return look, rest


def join(rest, look):
    out = [[h, list(lines)] for h, lines in rest]
    where = {h: i for i, (h, _) in enumerate(out)}
    for header, lines in look:
        if header in where:
            out[where[header]][1].extend(lines)
        else:
            where[header] = len(out)
            out.append([header, list(lines)])
    return ungroup(out)


def get(parts, header, key):
    for h, lines in parts:
        if h == header:
            for x in lines:
                if key_of(x) == key and "[$d]" not in x.split("=", 1)[0]:
                    return value_of(x)
    return None


class Home:
    def __init__(self, home=None):
        self.home = home or pwd.getpwuid(os.getuid()).pw_dir
        env = os.environ
        self.rices = os.path.join(self.home, ".local/share/puzzle-rices")
        self.state = os.path.join(env.get("XDG_STATE_HOME") or os.path.join(self.home, ".local/state"), "puzzle-rice") if home is None else \
            os.path.join(home, ".local/state/puzzle-rice")
        user = pwd.getpwuid(os.getuid()).pw_name
        self.homes = sorted({self.home, os.path.realpath(self.home), "/home/" + user, "/var/home/" + user}, key=len, reverse=True)
        self.system = os.environ.get("PUZZLE_RICE_SYSTEM", "/usr/share")

    def p(self, rel):
        return os.path.join(self.home, rel)

    def text(self, rel):
        try:
            with open(self.p(rel), encoding="utf-8", errors="surrogateescape", newline="") as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None

    def run(self, *argv, check=False, timeout=30):
        try:
            r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
            return r.stdout if r.returncode == 0 or not check else None
        except (OSError, subprocess.TimeoutExpired):
            return None

    # -- the running desktop
    def shell_runs(self):
        return "true" in (self.run("busctl", "--user", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "NameHasOwner", "s", "org.kde.plasmashell") or "")

    def service(self):
        return (self.run("systemctl", "--user", "show", "-P", "ActiveState", "plasma-plasmashell.service") or "").strip()

    def stop_shell(self):
        """A panel that is stopped while it starts can hang; Fedora would let it crash after 40 seconds."""
        if not self.shell_runs():
            return False
        if self.service() == "active":
            self.run("systemctl", "--user", "stop", "--no-block", "plasma-plasmashell.service")
        else:
            self.run("kquitapp6", "plasmashell")
        for i in range(100):
            if not self.shell_runs() and self.service() in ("inactive", "failed", ""):
                return True
            if i == 50:
                self.run("systemctl", "--user", "kill", "--signal=KILL", "plasma-plasmashell.service")
            time.sleep(.2)
        self.start_shell()
        raise RiceError("the panel does not stop, so nothing was changed")

    def start_shell(self):
        self.run("systemctl", "--user", "reset-failed", "plasma-plasmashell.service")
        self.run("systemctl", "--user", "start", "plasma-plasmashell.service", timeout=60)
        for _ in range(30):     # until the panels are there
            if re.search(r"[1-9]", self.script("print(panels().length)")):
                time.sleep(1)
                return
            time.sleep(.5)

    def script(self, text):
        return self.run("qdbus-qt6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", text, timeout=5) or ""

    def pin(self, pins):
        """The person's pinned apps for a panel that Plasma has just made itself."""
        script = ("var n = 0; panels().forEach(p => p.widgets().forEach(w => { if (%s.indexOf(w.type) >= 0) { w.currentConfigGroup = ['General']; "
                  "w.writeConfig('launchers', %s); w.reloadConfig(); n++; } })); print(n);" % (json.dumps(TASKS), json.dumps(pins.split(","))))
        for _ in range(20):
            if re.search(r"[1-9]", self.script(script)):
                return
            time.sleep(1)

    def changed(self, name, what):
        """The signal KDE's own settings pages send. WHAT: {group: [key, ...]}"""
        args = [str(len(what))]
        for group, keys in what.items():
            args += [group, str(len(keys))]
            for k in keys:
                args += [str(len(k)), *(str(b) for b in k.encode())]
        self.run("busctl", "--user", "emit", "/" + name, "org.kde.kconfig.notify", "ConfigChanged", "a{saay}", *args)

    def refresh(self):
        """Tell the open programs: palette, fonts, style, settings, cursor, icons."""
        self.changed("kdeglobals", {"General": ["ColorScheme", "AccentColor", "font", "fixed", "menuFont", "smallestReadableFont", "toolBarFont"],
                                    "KDE": ["widgetStyle", "AnimationDurationFactor"], "Icons": ["Theme"], "WM": ["activeBackground", "inactiveBackground"]})
        self.changed("kcminputrc", {"Mouse": ["cursorTheme", "cursorSize"]})
        for kind in (0, 1, 2, 3, 5):
            self.run("dbus-send", "--session", "--type=signal", "/KGlobalSettings", "org.kde.KGlobalSettings.notifyChange", "int32:%d" % kind, "int32:0")
        for group in range(6):
            self.run("dbus-send", "--session", "--type=signal", "/KIconLoader", "org.kde.KIconLoader.iconChanged", "int32:%d" % group)
        self.run("dbus-send", "--session", "--type=method_call", "--dest=org.kde.KWin", "/KWin", "org.kde.KWin.reconfigure")
        self.run("pkill", "-USR1", "-U", str(os.getuid()), "-x", "kitty")


def remove(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.unlink(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.islink(src):
        os.symlink(os.readlink(src), dst)
    elif os.path.isdir(src):
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.islink(path):
        os.unlink(path)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    tmp = path + ".puzzle-rice"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        os.fchmod(f.fileno(), mode)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def same(a, b):
    """Two files or folders with the same content."""
    if os.path.islink(a) or os.path.islink(b):
        return os.path.islink(a) and os.path.islink(b) and os.readlink(a) == os.readlink(b)
    if os.path.isdir(a) and os.path.isdir(b):
        x, y = sorted(os.listdir(a)), sorted(os.listdir(b))
        return x == y and all(same(os.path.join(a, n), os.path.join(b, n)) for n in x)
    if os.path.isfile(a) and os.path.isfile(b) and os.path.getsize(a) == os.path.getsize(b):
        with open(a, "rb") as f, open(b, "rb") as g:
            while True:
                p, q = f.read(1 << 20), g.read(1 << 20)
                if p != q:
                    return False
                if not p:
                    return True
    return False


# ---- the layout: panels, widgets, wallpaper

def containment(header):
    m = re.match(r"\[Containments\]\[(\d+)\]", header)
    return m.group(1) if m else None


def desktops(parts):
    """{number: activity} of the desktops (not the panels)."""
    out = {}
    for header, lines in parts:
        if re.fullmatch(r"\[Containments\]\[\d+\]", header):
            activity = next((value_of(x) for x in lines if key_of(x) == "activityId"), "")
            if activity:
                out[containment(header)] = activity
    return out


def activity_of(h, parts):
    now = get(groups(h.text(".config/kactivitymanagerdrc") or ""), "[main]", "currentActivity")
    known = desktops(parts)
    if now and (now in known.values() or not known):
        return now
    return next(iter(known.values()), now or "")


def pins_of(parts):
    for _, lines in parts:
        for x in lines:
            if key_of(x) == "launchers" and value_of(x):
                return value_of(x)
    return None


def layout_out(h, text):
    """The layout as it goes into a rice: this activity only, without the pins and the icons on the desktop."""
    parts = groups(text)
    mine, all_ = activity_of(h, parts), desktops(parts)
    drop = {n for n, a in all_.items() if a != mine}
    out = []
    for header, lines in parts:
        if containment(header) in drop or header == "[ScreenMapping]":
            continue
        folder = re.fullmatch(r"\[Containments\]\[(\d+)\]\[General\]", header) and containment(header) in all_
        lines = ["activityId=@ACTIVITY@" if key_of(x) == "activityId" and value_of(x) else x for x in lines
                 if key_of(x) != "launchers" and not (folder and re.fullmatch(FOLDER_KEYS, key_of(x)))]
        if lines:
            out.append([header, lines])
    return ungroup(out)


def layout_in(h, text, current):
    """The layout of a rice for this computer: its activity, the pins and the desktop icons the person has."""
    parts, old = groups(text), groups(current or "")
    activity = activity_of(h, old)
    pins = pins_of(old)
    pinfile = os.path.join(h.state, "pins")
    if pins:
        write(pinfile, pins)
    elif os.path.exists(pinfile):
        with open(pinfile, encoding="utf-8") as f:
            pins = f.read()
    tasks = []
    for header, lines in parts:
        for i, x in enumerate(lines):
            if value_of(x) == "@ACTIVITY@":
                lines[i] = "activityId=" + activity
            if key_of(x) == "plugin" and value_of(x) in TASKS:
                tasks.append(header + "[Configuration][General]")
    olds, news = desktops(old), desktops(parts)
    icons = [x for n in olds if olds[n] == activity for g, lines in old if g == "[Containments][%s][General]" % n
             for x in lines if re.fullmatch(FOLDER_KEYS, key_of(x))]
    add = [[t, ["launchers=" + pins]] for t in tasks] if pins else []
    add += [["[Containments][%s][General]" % n, list(icons)] for n in list(news)[:1] if icons]
    add += [[g, lines] for g, lines in old if g == "[ScreenMapping]"]
    return join(parts, add)


# ---- collecting a look

class Collector:
    def __init__(self, h, name):
        self.h, self.name = h, name
        self.files = {}      # path in the rice -> bytes, or the path of the original
        self.needs = []      # {"kind", "name", "package"}
        self.notes = []
        self.seen = set()

    def tree(self, src, rel):
        """A theme or picture of the person's own, links inside kept."""
        if rel in self.seen:
            return
        self.seen.add(rel)
        if os.path.isdir(src) and not os.path.islink(src):
            for base, dirs, names in os.walk(src):
                for n in names + [d for d in dirs if os.path.islink(os.path.join(base, d))]:
                    full = os.path.join(base, n)
                    if "__pycache__" not in full and "/.git/" not in full:
                        self.files[rel + full[len(src):]] = full
        elif os.path.exists(src) or os.path.islink(src):
            self.files[rel] = src

    def theme(self, kind, name, roots, system):
        """Find one theme by name: in the home folder it goes into the rice, otherwise it is noted as needed."""
        if not name or not PART.fullmatch(name) or name in (".", "..", "hicolor"):
            return None
        for root in roots:
            path = self.h.p(root + "/" + name)
            if os.path.exists(path) or os.path.islink(path):
                self.tree(path, root + "/" + name)
                if os.path.islink(path):
                    other = os.path.basename(os.path.realpath(path))
                    if os.path.dirname(os.path.realpath(path)) == os.path.realpath(self.h.p(root)):
                        self.theme(kind, other, roots, system)
                return path
        path = os.path.join(self.h.system, system, name)
        if not any(n["kind"] == kind and n["name"] == name for n in self.needs):
            owner = (self.h.run("rpm", "-qf", "--qf", "%{NAME}\n", path, check=True) or "").split("\n")[0] if os.path.exists(path) else ""
            self.needs.append({"kind": kind, "name": name, "path": system + "/" + name, "package": owner if re.fullmatch(r"[A-Za-z0-9._+-]+", owner) else ""})
        return None

    def icons(self, name, depth=0):
        path = self.theme("icons", name, (SHARE + "icons", ".icons"), "icons")
        if not path or depth > 4:
            return
        try:
            with open(os.path.join(path, "index.theme"), encoding="utf-8", errors="replace") as f:
                parents = re.search(r"^Inherits\s*=(.*)$", f.read(), re.M)
        except OSError:
            parents = None
        base = os.path.dirname(path)
        for link in self.links(path):    # icon sets point into their brothers
            other = os.path.relpath(link, os.path.realpath(base)).split("/")[0]
            if other not in ("..", name) and os.path.isdir(os.path.join(base, other)) and depth < 4:
                self.icons(other, depth + 1)
        for other in (parents.group(1).split(",") if parents else ()):
            if other.strip() and other.strip() != name:
                self.icons(other.strip(), depth + 1)

    @staticmethod
    def links(path):
        out = set()
        for base, dirs, names in os.walk(path):
            for n in names + dirs:
                full = os.path.join(base, n)
                if os.path.islink(full):
                    out.add(os.path.realpath(full))
        return out

    def picture(self, path):
        """The new place of a picture that settings point to, or None if it stays where it is."""
        real = path
        for home in self.h.homes:
            if real.startswith(home + "/"):
                rel = real[len(home) + 1:]
                break
        else:
            return None
        full = self.h.p(rel)
        for root in ROOTS:
            if rel.startswith(root + "/") and "/puzzle-" not in rel:
                top = root + "/" + rel[len(root) + 1:].split("/")[0]
                self.tree(self.h.p(top), top)
                return rel
        if not os.path.isfile(full) or not re.search(r"\.(%s)$" % IMAGE, rel, re.I):
            self.notes.append("not packed, it is not a picture: ~/" + rel if os.path.exists(full) else "missing: ~/" + rel)
            return rel
        if os.path.getsize(full) > 100 << 20:
            self.notes.append("not packed, over 100 MB: ~/" + rel)
            return rel
        folder = SHARE + "wallpapers/rice-" + self.name
        new = folder + "/" + re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(rel))
        while new in self.files and self.files[new] != os.path.realpath(full):
            new = folder + "/x" + os.path.basename(new)
        self.files[new] = os.path.realpath(full)
        return new

    def paths(self, text):
        """Replace the paths of this home folder: pictures are packed, everything else becomes @HOME@."""
        homes = "|".join(re.escape(x) for x in self.h.homes)

        def picture(m):
            quoted = bool(m.group(1))
            path = urllib.parse.unquote(m.group(2)) if quoted else m.group(2)
            if path.startswith("~/"):
                path = self.h.home + path[1:]
            new = self.picture(path)
            if new is None:
                return m.group(0)
            return (m.group(1) or "") + "@HOME@/" + (urllib.parse.quote(new) if quoted else new)
        text = re.sub(r"(file://)?((?:%s|(?<![\w.])~)/[^\"'\n,;]*?\.(?:%s))(?![\w.])" % (homes, IMAGE), picture, text, flags=re.I)
        return re.sub(r"(file://)?(?:%s)(?=/|$|[\"'\s,;])" % homes, lambda m: (m.group(1) or "") + "@HOME@", text)

    def config(self, rel, text):
        self.files[rel] = self.paths(text).encode("utf-8", "surrogateescape")

    def whole(self, rel):
        path = self.h.p(rel)
        if os.path.isdir(path):
            for base, _, names in os.walk(path, followlinks=False):
                for n in names:
                    self.one(os.path.join(base, n), rel + os.path.join(base, n)[len(path):])
        elif os.path.isfile(path):
            self.one(path, rel)

    def one(self, path, rel):
        if not os.path.isfile(path) or os.path.getsize(path) > 100 << 20 or rel.endswith((".puzzle-rice", "~", ".bak", ".lock", ".log")):
            return
        with open(path, "rb") as f:
            data = f.read()
        try:
            self.config(rel, data.decode("utf-8")) if b"\0" not in data else self.files.__setitem__(rel, data)
        except UnicodeDecodeError:
            self.files[rel] = data

    def collect(self):
        h = self.h
        layout = h.text(LAYOUT)
        if not layout:
            raise RiceError("there is no KDE Plasma layout in this home folder")
        layout = layout_out(h, layout)
        self.config(LAYOUT, layout)
        looks = {}
        for rel, spec in PARTIAL.items():
            looks[rel] = split(h.text(rel) or "", spec)[0]
            if looks[rel]:
                self.config(rel, ungroup(looks[rel]))
        for rel in KDE_WHOLE + OTHERS:
            self.whole(rel)
        g, d = looks[".config/kdeglobals"], groups(h.text(".config/kdedefaults/kdeglobals") or "")
        kwin, dkwin = looks[".config/kwinrc"], groups(h.text(".config/kdedefaults/kwinrc") or "")

        def value(rel, group, key):
            name = os.path.basename(rel)
            return get(looks.get(rel, []), group, key) or get(groups(h.text(".config/kdedefaults/" + name) or ""), group, key)
        plugins = {value_of(x) for _, lines in groups(layout) for x in lines if key_of(x) == "plugin"}
        walls = {value_of(x) for _, lines in groups(layout) for x in lines if key_of(x) == "wallpaperplugin"}
        lock = get(looks[".config/kscreenlockerrc"], "[Greeter]", "WallpaperPlugin")
        for x in sorted(plugins):
            if os.path.exists(h.p(SHARE + "plasma/plasmoids/" + x)):
                self.theme("widget", x, (SHARE + "plasma/plasmoids",), "plasma/plasmoids")
            elif x and not x.startswith(("org.kde.", "org.puzzleos.")):
                self.theme("widget", x, (), "plasma/plasmoids")
        for x in sorted(walls | ({lock} if lock else set())):
            self.theme("wallpaper type", x, (SHARE + "plasma/wallpapers",), "plasma/wallpapers")
        self.theme("Plasma theme", value(".config/plasmarc", "[Theme]", "name"), (SHARE + "plasma/desktoptheme",), "plasma/desktoptheme")
        scheme = get(g, "[General]", "ColorScheme") or get(d, "[General]", "ColorScheme")
        self.theme("colour scheme", scheme and scheme + ".colors", (SHARE + "color-schemes",), "color-schemes")
        self.icons(get(g, "[Icons]", "Theme") or get(d, "[Icons]", "Theme") or "")
        self.icons(value(".config/kcminputrc", "[Mouse]", "cursorTheme") or "")
        deco = get(kwin, "[org.kde.kdecoration2]", "theme") or get(dkwin, "[org.kde.kdecoration2]", "theme") or ""
        if deco.startswith("__aurorae__svg__"):
            self.theme("window frame", deco[16:], (SHARE + "aurorae/themes",), "aurorae/themes")
        elif deco.startswith("kwin4_decoration_qml_"):
            self.theme("window frame", deco, (SHARE + "kwin/decorations",), "kwin/decorations")
        for _, lines in (x for x in kwin if x[0] == "[Plugins]"):
            for x in lines:
                if key_of(x).endswith("Enabled") and value_of(x) == "true":
                    for kind in ("scripts", "effects"):
                        if os.path.exists(h.p(SHARE + "kwin/%s/%s" % (kind, key_of(x)[:-7]))):
                            self.theme("window " + kind[:-1], key_of(x)[:-7], (SHARE + "kwin/" + kind,), "kwin/" + kind)
        tab = get(kwin, "[TabBox]", "LayoutName")
        if tab and os.path.exists(h.p(SHARE + "kwin/tabbox/" + tab)):
            self.theme("window switcher", tab, (SHARE + "kwin/tabbox",), "kwin/tabbox")
        for x in {get(g, "[KDE]", "LookAndFeelPackage"), (h.text(".config/kdedefaults/package") or "").strip(), value(".config/ksplashrc", "[KSplash]", "Theme"),
                  get(looks[".config/kscreenlockerrc"], "[Greeter]", "Theme")}:
            if x and x != "None":
                self.theme("global theme", x, (SHARE + "plasma/look-and-feel",), "plasma/look-and-feel")
        gtk = re.search(r"^gtk-theme-name\s*=\s*(.+)$", h.text(".config/gtk-3.0/settings.ini") or "", re.M)
        if gtk:
            self.theme("GTK theme", gtk.group(1).strip().strip('"'), (".themes", SHARE + "themes"), "themes")
        style = get(g, "[KDE]", "widgetStyle") or ""
        if style.lower().startswith("kvantum"):
            self.needs.append({"kind": "app style", "name": "Kvantum", "path": "../lib64/qt6/plugins/styles/libkvantum.so", "package": "kvantum"})
        self.fonts(g)
        for rel, src in list(self.files.items()):
            link = not isinstance(src, bytes) and os.path.islink(src)
            if not allowed(rel) or (link and not link_ok(rel, os.readlink(src)) and not os.path.isfile(src)):
                del self.files[rel]
                if link:
                    self.notes.append("not packed, a link out of the look: ~/" + ascii(rel)[1:-1])
            elif link and not link_ok(rel, os.readlink(src)):
                self.files[rel] = os.path.realpath(src)
        return self

    def fonts(self, g):
        names = {value_of(x).split(",")[0] for h_, lines in g if h_ == "[General]" for x in lines if key_of(x) in
                 ("font", "fixed", "menuFont", "smallestReadableFont", "toolBarFont")}
        names |= {m.strip().strip('"') for rel, d in self.files.items() if rel.startswith(".config/kitty/") and isinstance(d, bytes)
                  for m in re.findall(r"^\s*font_family\s+(?:family=)?(.+)$", d.decode("utf-8", "replace"), re.M)}
        root = os.path.realpath(self.h.p(SHARE + "fonts"))
        for name in sorted(x for x in names if x and re.fullmatch(r"[\w .+-]{1,80}", x)):
            hits = [x.rstrip(": ") for x in (self.h.run("fc-list", name.replace("-", r"\-"), "file") or "").split("\n") if x.strip()]
            for x in hits:
                x = os.path.realpath(x)
                if x.startswith(root + "/"):
                    top = x[len(root) + 1:].split("/")[0]
                    self.tree(os.path.join(root, top), SHARE + "fonts/" + top)
            if not hits and name not in ("monospace", "Sans", "Monospace", "sans-serif", "auto"):
                self.notes.append("font not found here either: " + name)


# ---- the file

def allowed(rel):
    if any(x in ("", ".", "..") for x in rel.split("/")) or not re.fullmatch(r"[^\0-\x1f\x7f]{1,400}", rel):
        return False
    if rel.startswith(".config/kdedefaults/"):
        return rel in DEFAULTS
    if rel == LAYOUT or rel in PARTIAL or any(rel == x or rel.startswith(x + "/") for x in KDE_WHOLE + OTHERS):
        return True
    return any(rel.startswith(r + "/") and rel[len(r) + 1:].split("/")[0] != "hicolor" for r in ROOTS)


def top_of(rel):
    for r in ROOTS:
        if rel.startswith(r + "/"):
            return r + "/" + rel[len(r) + 1:].split("/")[0]
    return None


def pack(path, meta, files):
    """Same content, same file: no names, times or owners inside."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".rice-")
    try:
        with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz", compresslevel=6, format=tarfile.PAX_FORMAT) as t:
            def put(name, data=None, link=None, mode=0o644):
                info = tarfile.TarInfo(name)
                info.mode = mode
                if link is not None:
                    info.type, info.linkname = tarfile.SYMTYPE, link
                    t.addfile(info)
                else:
                    info.size = len(data)
                    t.addfile(info, io.BytesIO(data))
            put("rice.json", json.dumps(meta, indent=1, sort_keys=True).encode())
            for rel in sorted(files):
                src = files[rel]
                if isinstance(src, bytes):
                    put("home/" + rel, src)
                elif os.path.islink(src):
                    put("home/" + rel, link=os.readlink(src))
                else:
                    with open(src, "rb") as f:
                        put("home/" + rel, f.read(), mode=0o755 if os.fstat(f.fileno()).st_mode & 0o100 else 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def link_ok(rel, target):
    """A link inside a rice may only point to something below the same kind of folder."""
    root = next((r for r in ROOTS if rel.startswith(r + "/")), None)
    if root is None or target.startswith("/"):
        return False
    end = os.path.normpath(os.path.join(os.path.dirname(rel), target))
    return end.startswith(root + "/")


def unpack(path, into):
    """Check every entry of a rice and write it below INTO. Returns the meta data."""
    if os.path.islink(path) or not os.path.isfile(path):
        raise RiceError("not a plain file: %s" % path)
    if os.path.getsize(path) > MAX_PACKED:
        raise RiceError("the file is over 300 MB")
    meta, size, count, links = None, 0, 0, []
    try:
        with tarfile.open(path, "r|gz") as t:
            for m in t:
                count += 1
                size += m.size
                if size > MAX_UNPACKED or count > MAX_ENTRIES:
                    raise RiceError("too much in this rice")
                if count == 1:
                    if m.name != "rice.json" or not m.isreg() or m.size > 1 << 20:
                        raise RiceError("this is not a rice")
                    meta = check_meta(json.loads(t.extractfile(m).read().decode("utf-8")))
                    continue
                rel = m.name[5:] if m.name.startswith("home/") else ""
                if not allowed(rel) or not (m.isreg() or m.issym()):
                    raise RiceError("this rice wants to write where a look has no business: %s" % ascii(m.name)[:120])
                dest = os.path.join(into, rel)
                if m.issym():
                    if not link_ok(rel, m.linkname):
                        raise RiceError("a link in this rice leaves its folder: %s" % ascii(rel)[:120])
                    links.append((m.linkname, dest))
                    continue
                if os.path.lexists(dest):
                    raise RiceError("the same file twice: %s" % ascii(rel)[:120])
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "xb") as f:
                    f.write(t.extractfile(m).read())
                    if m.mode & 0o100 and top_of(rel):
                        os.fchmod(f.fileno(), 0o755)
        for target, dest in links:  # last, so that no file is written through one
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.symlink(target, dest)
    except (tarfile.TarError, EOFError, OSError, ValueError, UnicodeError) as e:
        raise RiceError("the file is damaged or not a rice (%s)" % ascii(str(e))[:100])
    if meta is None or not os.path.isfile(os.path.join(into, LAYOUT)):
        raise RiceError("this is not a rice")
    return meta


def check_meta(meta):
    if not isinstance(meta, dict) or meta.get("format") != FORMAT or meta.get("desktop") != "plasma":
        raise RiceError("this rice is for another version of puzzle rice, or not for KDE Plasma")
    if not isinstance(meta.get("name"), str) or not NAME.fullmatch(meta["name"]):
        raise RiceError("the name in this rice is not valid")
    needs = [n for n in meta.get("needs", []) if isinstance(n, dict) and all(isinstance(n.get(k), str) and re.fullmatch(r"[\w ./+-]{0,200}", n[k])
             for k in ("kind", "name", "path", "package"))][:200]
    return {"format": FORMAT, "desktop": "plasma", "name": meta["name"], "needs": needs,
            "plasma": meta["plasma"] if re.fullmatch(r"[0-9.]{1,20}", str(meta.get("plasma"))) else ""}


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def risky(folder):
    """(files that are programs, the compiled ones, settings that can start a command) in an unpacked rice."""
    code, compiled, commands = [], [], []
    for base, _, names in os.walk(folder):
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.relpath(full, folder)
            if os.path.islink(full):
                continue
            with open(full, "rb") as f:
                start = f.read(4)
            if start == b"\x7fELF":
                compiled.append(rel)
                continue
            if CODE.search(n) or start[:2] == b"#!" or os.stat(full).st_mode & 0o100:
                code.append(rel)
                continue
            if top_of(rel) or os.path.getsize(full) > 2 << 20:
                continue
            with open(full, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "$(" in line or "`" in line or any(re.fullmatch(where, rel) and re.fullmatch(what, line.rstrip("\n")) for where, what in COMMANDS):
                        if not line.lstrip().startswith("#"):
                            commands.append((rel, ascii(line.strip())[1:-1][:160]))
    return code, compiled, commands


# ---- sharing: what must not go out

def strip_picture(data):
    """Photos carry the place and the camera: leave that out."""
    if data[:2] == b"\xff\xd8":
        out, i = bytearray(data[:2]), 2
        while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
            n = int.from_bytes(data[i + 2:i + 4], "big") + 2
            if data[i + 1] not in (0xE1, 0xED, 0xFE):
                out += data[i:i + n]
            i += n
        return bytes(out + data[i:])
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        out, i = bytearray(data[:8]), 8
        while i + 12 <= len(data):
            n = int.from_bytes(data[i:i + 4], "big") + 12
            if data[i + 4:i + 8] not in (b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"):
                out += data[i:i + n]
            i += n
        return bytes(out)
    return data


def names_of_person():
    me = pwd.getpwuid(os.getuid())
    real = me.pw_gecos.split(",")[0]
    words = {me.pw_name, socket.gethostname().split(".")[0], real, *real.split()}
    common = {"puzzleos", "localhost", "fedora", "user", "linux", "home", "root", "admin", "plasma"}
    return sorted(w for w in words if len(w) > 2 and w.lower() not in common)


def clean(folder):
    """Take the private things out of an unpacked rice. Returns (lines left out, places to look at)."""
    out, look = 0, []
    who = re.compile(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])|[\w.+-]+@[\w-]+\.[a-z]{2,}|/(?:var/)?home/(?!@)\w+|\b\d{1,3}(?:\.\d{1,3}){3}\b" %
                     "|".join([re.escape(x) for x in names_of_person()] or ["(?!)"]), re.I)
    for base, _, names in os.walk(folder):
        for n in names:
            full = os.path.join(base, n)
            rel = os.path.relpath(full, folder)
            if os.path.islink(full):
                continue
            with open(full, "rb") as f:
                data = f.read()
            if re.search(r"\.(jpe?g|png)$", n, re.I):
                new = strip_picture(data)
                if new != data:
                    with open(full, "wb") as f:
                        f.write(new)
                continue
            if data[:4] == b"\x7fELF":
                m = who.search(data.decode("latin-1"))
                if m and m.group(0) not in ("127.0.0.1", "0.0.0.0"):
                    look.append((rel, 0, "a compiled program with '%s' inside" % ascii(m.group(0))[1:-1][:60]))
                continue
            if b"\0" in data[:4096] or len(data) > 4 << 20 or n.endswith((".svg", ".svgz")):
                continue
            text = data.decode("utf-8", "surrogateescape")
            if rel == LAYOUT or rel in PARTIAL:
                parts = []
                for header, lines in groups(text):
                    kept = [x for x in lines if not (rel == LAYOUT and PRIVATE_GROUP.search(header)) and
                            not (rel == LAYOUT and "Wallpaper" not in header and PRIVATE_KEY.fullmatch(key_of(x))) and not who.search(value_of(x))]
                    out += len(lines) - len(kept)
                    if kept:
                        parts.append([header, kept])
                with open(full, "w", encoding="utf-8", errors="surrogateescape") as f:
                    f.write(ungroup(parts))
            else:
                look += [(rel, i, ascii(x.strip())[1:-1][:120]) for i, x in enumerate(text.splitlines(), 1) if who.search(x) and
                         not re.search(r"copyright|author|SPDX|maintain|@charset|@import|@define|\"Email\"|\"Website\"", x, re.I)]
    return out, look


# ---- applying and going back

def meta_of(path):
    try:
        with tarfile.open(path, "r|gz") as t:
            m = t.next()
            if m and m.name == "rice.json" and m.size < 1 << 20:
                return check_meta(json.loads(t.extractfile(m).read().decode()))
    except (tarfile.TarError, EOFError, OSError, ValueError, UnicodeError):
        pass
    raise RiceError("the file is damaged or not a rice: %s" % path)


class Rice:
    def __init__(self, h):
        self.h = h
        self.before, self.trying = os.path.join(h.state, "before"), os.path.join(h.state, "trying")

    def file(self, name):
        if not NAME.fullmatch(name):
            raise RiceError("a name has 1 to 24 characters: a to z, digits and '-', and starts with a letter")
        return os.path.join(self.h.rices, name + ".rice")

    def existing(self, name):
        path = self.file(name)
        if not os.path.isfile(path):
            raise RiceError("there is no rice '%s'. See: puzzle rice" % name)
        return path

    def note(self):
        try:
            with open(os.path.join(self.before, "before.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def own(self, path, add=False):
        """Rices the person made or looked at. Others are shown again before they are tried."""
        book = os.path.join(self.h.state, "seen.json")
        try:
            with open(book, encoding="utf-8") as f:
                seen = json.load(f)
        except (OSError, ValueError):
            seen = []
        d = digest(path)
        if add and d not in seen:
            write(book, json.dumps((seen + [d])[-500:]))
        return d in seen

    def backup(self, tops, others, name):
        """Write down the look of now. The themes that change are moved here later, one by one."""
        new = self.before + ".new"
        remove(new)
        os.makedirs(new, mode=0o700)
        h = self.h
        for rel, spec in PARTIAL.items():
            write(os.path.join(new, "part", rel), ungroup(split(h.text(rel) or "", spec)[0]))
        whole = [LAYOUT, *KDE_WHOLE, *others]
        for rel in whole:
            if os.path.lexists(h.p(rel)):
                copy(h.p(rel), os.path.join(new, "whole", rel))
        write(os.path.join(new, "before.json"), json.dumps({"rice": name, "when": time.strftime("%Y-%m-%d %H:%M"), "whole": whole,
              "tops": [[t, os.path.lexists(h.p(t))] for t in tops]}, indent=1))
        remove(self.before)
        os.rename(new, self.before)
        write(self.trying, name + "\n")

    def back(self):
        """The look before. Can be interrupted and started again."""
        h, note = self.h, self.note()
        if note is None:
            raise RiceError("there is no look to go back to")
        for rel, spec in PARTIAL.items():
            part = os.path.join(self.before, "part", rel)
            with open(part, encoding="utf-8", errors="surrogateescape") as f:
                old = groups(f.read())
            now = h.text(rel)
            text = join(split(now or "", spec)[1], [x for x in old if x[1]])
            if text.strip() or now is not None:
                write(h.p(rel), text)
        for rel in note["whole"]:
            src = os.path.join(self.before, "whole", rel)
            remove(h.p(rel))
            if os.path.lexists(src):
                copy(src, h.p(rel))
        for rel, existed in note["tops"]:
            src = os.path.join(self.before, "tops", rel)
            if os.path.lexists(src):
                remove(h.p(rel))
                os.makedirs(os.path.dirname(h.p(rel)), exist_ok=True)
                os.rename(src, h.p(rel))
            elif not existed:
                remove(h.p(rel))
        remove(self.trying)
        remove(self.before)

    def put_on(self, new, name):
        h = self.h
        tops = sorted({t for base, dirs, names in os.walk(new) for n in names + [d for d in dirs if os.path.islink(os.path.join(base, d))]
                       for t in [top_of(os.path.relpath(os.path.join(base, n), new))] if t})
        tops = [t for t in tops if not same(os.path.join(new, t), h.p(t))]
        others = [x for x in OTHERS if os.path.lexists(os.path.join(new, x))]
        self.backup(tops, others, name)
        for t in tops:
            if os.path.lexists(h.p(t)):
                keep = os.path.join(self.before, "tops", t)
                os.makedirs(os.path.dirname(keep), exist_ok=True)
                os.rename(h.p(t), keep)
            os.makedirs(os.path.dirname(h.p(t)), exist_ok=True)
            os.rename(os.path.join(new, t), h.p(t))

        def load(rel):
            try:
                with open(os.path.join(new, rel), encoding="utf-8", errors="surrogateescape", newline="") as f:
                    return f.read().replace("@HOME@", h.home)
            except FileNotFoundError:
                return ""
        for rel, spec in PARTIAL.items():
            look = split(load(rel), spec)[0]    # only the look, whatever a file from outside says
            now = h.text(rel)
            text = join(split(now or "", spec)[1], look)
            if text.strip() or now is not None:
                write(h.p(rel), text)
        write(h.p(LAYOUT), layout_in(h, load(LAYOUT), h.text(LAYOUT)))
        for rel in (*KDE_WHOLE, *others):
            remove(h.p(rel))
            src = os.path.join(new, rel)
            if os.path.isdir(src):
                for base, _, names in os.walk(src):
                    for n in names:
                        self.settle(os.path.join(base, n), h.p(os.path.relpath(os.path.join(base, n), new)))
            elif os.path.isfile(src):
                self.settle(src, h.p(rel))

    def settle(self, src, dst):
        with open(src, "rb") as f:
            data = f.read()
        name = os.path.basename(src)
        if "/.config/kdedefaults/" in dst and name != "package":
            data = ungroup(split(data.decode("utf-8", "replace"), PARTIAL[".config/" + name])[0]).encode()
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data if b"\0" in data else data.replace(b"@HOME@", self.h.home.encode()))

    def missing(self, meta):
        out = []
        for n in meta["needs"]:
            root = n["path"].split("/")[0]
            homes = [r for r in ROOTS if r.endswith(os.path.dirname(n["path"]))]
            if ".." in n["path"].split("/")[1:] or not root:
                continue
            if not os.path.exists(os.path.join(self.h.system, n["path"])) and not any(os.path.exists(self.h.p(r + "/" + n["name"])) for r in homes):
                out.append(n)
        return out

    # -- commands
    def list(self):
        note, trying = self.note(), os.path.exists(self.trying)
        names = sorted(x[:-5] for x in (os.listdir(self.h.rices) if os.path.isdir(self.h.rices) else []) if x.endswith(".rice") and NAME.fullmatch(x[:-5]))
        if note and trying:
            say("You are trying '%s'. Keep it: puzzle rice keep. Go back: puzzle rice undo, or log out and in.\n" % note["rice"])
        elif note:
            say("You wear '%s' since %s. Go back to the look before: puzzle rice undo\n" % (note["rice"], note["when"]))
        for n in names:
            say("  %-24s %6.1f MB" % (n, os.path.getsize(self.file(n)) / 1e6))
        say("  %-24s %9s" % ("puzzleos", "built in"))
        if not names:
            say("\nSave the look you have now: puzzle rice save NAME")

    def save(self, name, replace):
        path = self.file(name)
        if name == "puzzleos":
            raise RiceError("'puzzleos' is the built-in one, take another name")
        if os.path.exists(path) and not replace:
            raise RiceError("there is a rice '%s' already. To write over it: puzzle rice save %s --replace" % (name, name))
        c = Collector(self.h, name).collect()
        os.makedirs(self.h.rices, exist_ok=True)
        version = re.search(r"[0-9.]+", self.h.run("plasmashell", "--version") or "")
        pack(path, {"format": FORMAT, "desktop": "plasma", "name": name, "needs": c.needs, "plasma": version.group(0) if version else ""}, c.files)
        self.own(path, add=True)
        tops = sorted({t for t in map(top_of, c.files) if t})
        say("Saved '%s' (%.1f MB): the panel, the widgets, the colours, the wallpaper%s." % (name, os.path.getsize(path) / 1e6,
            " and %d theme%s of your own" % (len(tops), "" if len(tops) == 1 else "s") if tops else ""))
        for x in c.notes:
            say("Note: " + x)

    def try_(self, name):
        h = self.h
        if "KDE" not in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"):
            raise RiceError("this needs a running KDE Plasma desktop. Other desktops come later")
        if name == "puzzleos":
            return self.stock()
        path = self.existing(name)
        os.makedirs(h.state, mode=0o700, exist_ok=True)
        new = tempfile.mkdtemp(dir=h.state, prefix="new-")
        try:
            meta = unpack(path, new)
            if not self.own(path):
                self.warn(new)
                if not ask("Try it?"):
                    raise RiceError("nothing was changed")
                self.own(path, add=True)
            for n in self.missing(meta):
                say("Missing here: %s '%s'%s" % (n["kind"], n["name"], ". It is in the package %s" % n["package"] if n["package"] else ""))
            self.change(lambda: self.put_on(new, name))
        finally:
            remove(new)
        self.told(name)

    def told(self, name):
        say("This is '%s'. Your old look comes back at the next login.\nYou like it?  puzzle rice keep\nYou do not?  puzzle rice undo" % name)

    def change(self, what):
        """Stop the panel, change the files, start it again. If it goes wrong, the old look comes back."""
        ran = self.h.stop_shell()
        try:
            if os.path.exists(self.trying):
                self.back()
            what()
        except BaseException:
            if os.path.exists(self.trying):
                self.back()
            raise
        finally:
            self.h.refresh()
            if ran:
                self.h.start_shell()

    def stock(self):
        h = self.h
        def what():
            self.backup([], [], "puzzleos")
            for rel, spec in PARTIAL.items():
                now = h.text(rel)
                if now is not None:
                    write(h.p(rel), ungroup(split(now, spec)[1]))
            text = h.text(LAYOUT)
            if text and pins_of(groups(text)):
                write(os.path.join(h.state, "pins"), pins_of(groups(text)))
            for rel in KDE_WHOLE:
                remove(h.p(rel))
            remove(h.p(LAYOUT))
        self.change(what)
        h.run("plasma-apply-lookandfeel", "-a", "org.puzzleos.base", timeout=60)
        try:
            with open(os.path.join(h.state, "pins"), encoding="utf-8") as f:
                pins = f.read()
        except OSError:
            pins = ""
        if pins:
            h.pin(pins)
        self.told("puzzleos")

    def keep(self):
        if not os.path.exists(self.trying):
            raise RiceError("you are not trying a rice")
        remove(self.trying)
        say("Kept. The look before is still there: puzzle rice undo")

    def undo(self):
        note = self.note()
        if note is None:
            raise RiceError("there is no look to go back to")
        if not os.path.exists(self.trying) and not ask("Go back to the look from %s? What you changed on the look since then is lost." % note["when"]):
            raise RiceError("nothing was changed")
        write(self.trying, note["rice"] + "\n")
        self.change(lambda: None)
        say("Your look from before is back.")

    def login(self):
        if os.path.exists(self.trying) and self.note():
            self.back()
        elif os.path.exists(self.trying):
            remove(self.trying)

    def warn(self, folder):
        code, compiled, commands = risky(folder)
        if not code and not compiled and not commands:
            say("It contains no programs and no commands, only settings and pictures.")
            return
        say("CAREFUL: this rice can run things on your computer, with your rights. Only take it from someone you trust.")
        tops = {}
        for x in code:
            tops[top_of(x) or x] = tops.get(top_of(x) or x, 0) + 1
        if tops:
            say("\nPrograms (widgets, wallpapers and effects are small programs):")
            for t, n in sorted(tops.items()):
                say("  ~/%s  (%d file%s)" % (ascii(t)[1:-1], n, "" if n == 1 else "s"))
        if any("/look-and-feel/" in x and "/lockscreen/" in x for x in code):
            say("\nIt brings its own LOCK SCREEN. That is where you type your password.")
        if compiled:
            say("\nCompiled programs. Nobody can read what these do:")
            for x in compiled[:40]:
                say("  ~/" + ascii(x)[1:-1])
        if commands:
            say("\nSettings that can start a command:")
            for rel, line in commands[:40]:
                say("  ~/%s: %s" % (ascii(rel)[1:-1], line))
            if len(commands) > 40:
                say("  and %d more" % (len(commands) - 40))
        say()

    def show(self, name):
        with tempfile.TemporaryDirectory() as new:
            meta = unpack(self.existing(name), new)
            say("%s, made with Plasma %s" % (meta["name"], meta["plasma"] or "?"))
            seen = {}
            for base, _, names in os.walk(new):
                for n in names:
                    rel = os.path.relpath(os.path.join(base, n), new)
                    t = top_of(rel) or next((x for x in KDE_WHOLE + OTHERS if rel.startswith(x + "/")), rel)
                    seen[t] = seen.get(t, 0) + os.lstat(os.path.join(base, n)).st_size
            for t, size in sorted(seen.items()):
                say("  ~/%-64s %8.1f KB" % (ascii(t)[1:-1], size / 1e3))
            for n in self.missing(meta):
                say("Missing here: %s '%s'%s" % (n["kind"], n["name"], " (package %s)" % n["package"] if n["package"] else ""))
            self.warn(new)

    def rm(self, name):
        path = self.existing(name)
        if ask("Delete the rice '%s'? The look you wear now stays." % name):
            os.unlink(path)
            say("Deleted.")

    def share(self, name, out):
        path = self.existing(name)
        out = out or name + ".rice"
        if os.path.lexists(out):
            raise RiceError("%s exists already" % out)
        os.makedirs(self.h.state, mode=0o700, exist_ok=True)
        new = tempfile.mkdtemp(dir=self.h.state, prefix="share-")
        try:
            meta = unpack(path, new)
            lines, look = clean(new)
            files = {}
            for base, dirs, names in os.walk(new):
                for n in names + [d for d in dirs if os.path.islink(os.path.join(base, d))]:
                    files[os.path.relpath(os.path.join(base, n), new)] = os.path.join(base, n)
            say("In the file:")
            for t in sorted({top_of(x) or next((y for y in KDE_WHOLE + OTHERS if x.startswith(y + "/")), x) for x in files}):
                say("  ~/" + t)
            say("\nLeft out: your pinned apps, the icons on your desktop, the place and camera data in pictures%s." %
                (", and %d private setting%s" % (lines, "" if lines == 1 else "s") if lines else ""))
            if look:
                say("\nLOOK AT THIS, it may be about you:")
                for rel, i, x in look[:40]:
                    say("  ~/%s:%d: %s" % (rel, i, x))
                if len(look) > 40:
                    say("  and %d more" % (len(look) - 40))
            say("\nWallpapers, fonts and themes by other people: check whether you may pass them on.")
            if not ask("Write %s?" % out):
                raise RiceError("nothing was written")
            pack(out, meta, files)
        finally:
            remove(new)
        say("Written: %s (%.1f MB). Nothing was uploaded. The other person types: puzzle rice get FILE" % (out, os.path.getsize(out) / 1e6))

    def fetch(self, source, name):
        if name and name == "puzzleos":
            raise RiceError("'puzzleos' is the built-in one, take another name")
        os.makedirs(self.h.state, mode=0o700, exist_ok=True)
        new = tempfile.mkdtemp(dir=self.h.state, prefix="get-")
        try:
            path = source
            if re.match(r"[a-z]+://", source):
                path = os.path.join(new, "file")
                download(source, path)
            os.mkdir(os.path.join(new, "home"))
            meta = unpack(path, os.path.join(new, "home"))
            name = name or meta["name"]
            base, n = name, 2
            while name == "puzzleos" or os.path.exists(self.file(name)):
                name, n = "%s-%d" % (base[:21], n), n + 1
            say("'%s', made with Plasma %s, %.1f MB\n" % (meta["name"], meta["plasma"] or "?", os.path.getsize(path) / 1e6))
            for x in self.missing(meta):
                say("Missing here: %s '%s'%s" % (x["kind"], x["name"], ". It is in the package %s" % x["package"] if x["package"] else ""))
            self.warn(os.path.join(new, "home"))
            if not ask("Save it as '%s'? Nothing changes on your desktop yet." % name):
                raise RiceError("not saved")
            os.makedirs(self.h.rices, exist_ok=True)
            shutil.copyfile(path, self.file(name) + ".part")
            os.replace(self.file(name) + ".part", self.file(name))
            self.own(self.file(name), add=True)
        finally:
            remove(new)
        say("Saved. Now: puzzle rice try %s" % name)


class Https(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise RiceError("the link leads to an address without https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, path):
    if not url.startswith("https://"):
        raise RiceError("only links with https:// are taken")
    try:
        with urllib.request.build_opener(Https).open(urllib.request.Request(url, headers={"User-Agent": "puzzle-rice"}), timeout=30) as r, open(path, "wb") as f:
            size, start = 0, time.monotonic()
            while True:
                block = r.read(1 << 18)
                if not block:
                    break
                size += len(block)
                if size > MAX_PACKED:
                    raise RiceError("the file is over 300 MB")
                if time.monotonic() - start > 3600:
                    raise RiceError("the download takes over an hour")
                f.write(block)
    except (OSError, ValueError) as e:
        raise RiceError("the download failed: %s" % ascii(str(e))[1:-1][:160])


USAGE = """puzzle rice                       your rices, and the one you wear
puzzle rice save NAME [--replace] save the look you have now
puzzle rice try NAME              put it on; the old look comes back at the next login
puzzle rice keep                  you like it: it stays
puzzle rice undo                  back to the look before
puzzle rice show NAME             what is in it
puzzle rice rm NAME               delete it
puzzle rice share NAME [-o FILE]  write a cleaned file for other people
puzzle rice get LINK-or-FILE [--as NAME]

'puzzle rice try puzzleos' is the look PuzzleOS comes with. KDE Plasma only"""


def main(argv, home=None):
    if os.geteuid() == 0:
        print("puzzle rice: run it as yourself, without sudo", file=sys.stderr)
        return 1
    if argv and argv[0] in ("help", "-h", "--help"):
        say(USAGE)
        return 0
    p = argparse.ArgumentParser(prog="puzzle rice", add_help=False, usage="\n" + USAGE)
    if argv[:1] != ["--login"]:
        s = p.add_subparsers(dest="cmd")
        for c in ("save", "try", "show", "rm", "share"):
            s.add_parser(c, add_help=False, usage="puzzle rice %s NAME" % c).add_argument("name")
        s.choices["save"].add_argument("--replace", action="store_true")
        s.choices["share"].add_argument("-o", dest="out")
        s.add_parser("get", add_help=False, usage="puzzle rice get LINK-or-FILE [--as NAME]").add_argument("source")
        s.choices["get"].add_argument("--as", dest="name")
        s.add_parser("keep", add_help=False)
        s.add_parser("undo", add_help=False)
        o = p.parse_args(argv)
    h = Home(home)
    r = Rice(h)
    try:
        os.makedirs(h.state, mode=0o700, exist_ok=True)
        with open(os.path.join(h.state, "lock"), "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RiceError("puzzle rice is running already")
            if argv[:1] == ["--login"]:
                r.login()
            else:
                {None: r.list, "save": lambda: r.save(o.name, o.replace), "try": lambda: r.try_(o.name), "keep": r.keep, "undo": r.undo,
                 "show": lambda: r.show(o.name), "rm": lambda: r.rm(o.name), "share": lambda: r.share(o.name, o.out),
                 "get": lambda: r.fetch(o.source, o.name)}[o.cmd]()
        return 0
    except RiceError as e:
        print("puzzle rice: %s" % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("puzzle rice: stopped", file=sys.stderr)
        return 130
