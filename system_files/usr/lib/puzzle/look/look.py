#!/usr/bin/python3
"""puzzle-look: the PuzzleOS look for Cinnamon, Xfce and GNOME, and bar and wallpaper on these and on Plasma.
For the person who runs it only, never as root. Every setting's old value is written down before it is changed
(~/.local/state/puzzleos/look-DESKTOP.json), so 'undo' can put it back. SPDX-License-Identifier: Apache-2.0"""
import argparse
import fcntl
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from pzl10n import tr
except ImportError:  # no catalog tool: English
    def tr(text):
        return text

ROOT = os.environ.get("PUZZLE_ROOT", "")                 # tests: a fake /
DESKTOPS = ("cinnamon", "xfce", "gnome", "plasma")
BARS = ("bottom", "top", "left", "right")
USUAL_BAR = {"cinnamon": "bottom", "xfce": "top", "gnome": "top", "plasma": "left"}
THEME = {"dark": "PuzzleOS", "light": "PuzzleOS-Light"}
LOGO = {"dark": "/usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg", "light": "/usr/share/puzzle-welcome/logo-dark.svg"}
FACETS = "/usr/share/wallpapers/PuzzleOS-Facets/contents/images/3840x2160.png"
PLAIN = "/usr/share/puzzle-welcome/plain-dark.png"
DTP = "dash-to-panel@jderose9.github.com"
DTP_PATH = "/org/gnome/shell/extensions/dash-to-panel/"
SPICES = "cinnamon/spices/"


class LookError(Exception):
    pass


def p(path):
    return ROOT + path


def config_home():
    return os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")


def state_home():
    return os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local/state")


def run(*argv):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def must(*argv):
    rc, out, err = run(*argv)
    if rc:
        raise LookError("%s: %s" % (" ".join(argv[:4]), err.splitlines()[-1] if err else "exit %d" % rc))
    return out


def q(text):
    """A string as GVariant text."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"


def unq(value):
    if value is None or len(value) < 2 or value[0] not in "'\"":
        return value
    return value[1:-1].replace("\\n", "\n").replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def atomic(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".puzzle-new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if mode is not None:
        os.chmod(tmp, mode)
    elif os.path.exists(path):
        os.chmod(tmp, os.stat(path).st_mode & 0o777)
    os.replace(tmp, path)


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


# ---- where settings live: every backend reads, writes and resets one value as text; None = not set ----------------
class Backend:
    def same(self, key, a, b):
        return a == b


class GSettings(Backend):
    """key: "schema name". The person's own value is in dconf; without one the schema's default counts."""

    def path(self, key):
        schema, name = key.split()
        return "/%s/%s" % (schema.replace(".", "/"), name)

    def available(self, key):
        rc, out, _ = run("gsettings", "writable", *key.split())
        return rc == 0 and out == "true"

    def read(self, key):
        return must("dconf", "read", self.path(key)) or None

    def effective(self, key):
        return must("gsettings", "get", *key.split())

    def write(self, key, value):
        must("gsettings", "set", *key.split(), value)

    def reset(self, key):
        must("gsettings", "reset", *key.split())


class DConf(Backend):
    def same(self, key, a, b):
        """Dash to Panel keys its per-screen settings "0" and renames that to the screen's name when it starts."""
        if a is None or b is None or not key.startswith(DTP_PATH + "panel-"):
            return a == b
        try:
            x, y = [sorted({json.dumps(v, sort_keys=True) for v in json.loads(unq(t)).values()}) for t in (a, b)]
        except (ValueError, AttributeError):
            return a == b
        return x == y

    def available(self, key):
        return True

    def read(self, key):
        return must("dconf", "read", key) or None

    effective = read

    def write(self, key, value):
        must("dconf", "write", key, value)

    def reset(self, key):
        must("dconf", "reset", key)


class XfConf(Backend):
    """key: "channel /property". Over D-Bus, because gdbus keeps the type of a value and xfconf-query does not show it."""

    def call(self, method, *args):
        return run("gdbus", "call", "--session", "--dest", "org.xfce.Xfconf", "--object-path", "/org/xfce/Xfconf",
                   "--method", "org.xfce.Xfconf." + method, "--", *args)

    def same(self, key, a, b):
        """xfce4-panel writes where a snapped panel ended up (x and y) back into its position."""
        if a is None or b is None or not key.endswith("/position"):
            return a == b
        return a.split(";")[0] == b.split(";")[0]

    def available(self, key):
        return True

    def read(self, key):
        rc, out, err = self.call("GetProperty", *key.split(" ", 1))
        if rc:
            if "PropertyNotFound" in err or "ChannelNotFound" in err or "does not exist" in err:
                return None
            raise LookError("xfconf %s: %s" % (key, err.splitlines()[-1] if err else "exit %d" % rc))
        m = re.fullmatch(r"\(<(.*)>,\)", out, re.S)
        if not m:
            raise LookError("xfconf %s: unexpected answer %r" % (key, out[:80]))
        return m.group(1)

    effective = read

    def write(self, key, value):
        rc, _, err = self.call("SetProperty", *key.split(" ", 1), "<%s>" % value)
        if rc:
            raise LookError("xfconf %s: %s" % (key, err.splitlines()[-1] if err else "exit %d" % rc))

    def reset(self, key):
        rc, _, err = self.call("ResetProperty", *key.split(" ", 1), "false")
        if rc and "NotFound" not in err and "does not exist" not in err:
            raise LookError("xfconf %s: %s" % (key, err.splitlines()[-1] if err else "exit %d" % rc))


class File(Backend):
    """key: a file below ~/.config."""

    def available(self, key):
        return True

    def read(self, key):
        return read_text(os.path.join(config_home(), key))

    effective = read

    def write(self, key, value):
        atomic(os.path.join(config_home(), key), value)

    def reset(self, key):
        try:
            os.unlink(os.path.join(config_home(), key))
        except FileNotFoundError:
            pass


class Spice(Backend):
    """key: "uuid instance name": one setting of a Cinnamon applet, as JSON. Cinnamon is told about a change."""

    def files(self, key):
        uuid, instance, name = key.split()
        return (os.path.join(config_home(), SPICES, uuid, instance + ".json"),
                p("/usr/share/cinnamon/applets/%s/settings-schema.json" % uuid), name)

    def load(self, path):
        text = read_text(path)
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError as e:
            raise LookError("%s: %s" % (path, e))

    def available(self, key):
        path, schema, name = self.files(key)
        return name in (self.load(schema) or {})

    def read(self, key):
        path, schema, name = self.files(key)
        entry = (self.load(path) or {}).get(name)
        if not entry:
            return None
        return json.dumps(entry.get("value", entry.get("default")), sort_keys=True)

    def default(self, key):
        path, schema, name = self.files(key)
        return json.dumps((self.load(schema) or {}).get(name, {}).get("default"), sort_keys=True)

    def effective(self, key):
        v = self.read(key)
        return self.default(key) if v is None else v

    def write(self, key, value):
        path, schema, name = self.files(key)
        data = self.load(path)
        if data is None:                      # Cinnamon has not made it yet; it keeps the values of an unfinished file
            data = self.load(schema) or {}
            for entry in data.values():
                if isinstance(entry, dict) and "default" in entry:
                    entry["value"] = entry["default"]
        if name not in data:
            data[name] = dict((self.load(schema) or {}).get(name, {}))
        data[name]["value"] = json.loads(value)
        atomic(path, json.dumps(data, indent=4, ensure_ascii=False))
        uuid, instance, _ = key.split()
        run("gdbus", "call", "--session", "--dest", "org.Cinnamon", "--object-path", "/org/Cinnamon",
            "--method", "org.Cinnamon.updateSetting", "--", uuid, instance, name, q(value))

    def reset(self, key):
        self.write(key, self.default(key))


DAV = "org.puzzleos.dav"


class Plasma(Backend):
    """key: "wallpaper N" (desktop N), "location N" (panel N) or "dav 0" (music bars), through plasmashell's scripting."""

    def script(self, text):
        out = must("gdbus", "call", "--session", "--dest", "org.kde.plasmashell", "--object-path", "/PlasmaShell",
                   "--method", "org.kde.PlasmaShell.evaluateScript", "--", q(text))
        m = re.fullmatch(r"\((.*),\)", out, re.S)
        return unq(m.group(1)).rstrip("\n") if m else ""

    def count(self, what):
        out = self.script("print(%s().length)" % what)
        return int(out) if out.isdigit() else 0

    def available(self, key):
        what, n = key.split()
        if what == "dav":
            return os.path.isdir(p("/usr/share/plasma/plasmoids/" + DAV)) and self.count("panels") > 0
        return int(n) < self.count("desktops" if what == "wallpaper" else "panels")

    def read(self, key):
        what, n = key.split()
        if what == "location":
            return self.script("print(panels()[%d].location)" % int(n)) or None
        if what == "dav":
            return self.script('print(panels().some(p => p.widgets("%s").length) ? "on" : "off")' % DAV) or None
        out = self.script('var d = desktops()[%d]; d.currentConfigGroup = ["Wallpaper", d.wallpaperPlugin, "General"]; '
                          'print(d.wallpaperPlugin + "\\n" + d.readConfig("Image", ""))' % int(n))
        plugin, _, image = out.partition("\n")
        return json.dumps([plugin, image]) if plugin else None

    effective = read

    def write(self, key, value):
        what, n = key.split()
        if what == "location":
            if value not in BARS:
                raise LookError("panel position %r" % value)
            self.script("panels()[%d].location = %s" % (int(n), json.dumps(value)))
            return
        if what == "dav":       # next to the system tray, or at the end of a panel without one
            self.script('panels().forEach(p => p.widgets("%s").forEach(w => w.remove()))' % DAV)
            if value == "on":
                self.script('const p = panels().find(p => p.widgets("org.kde.plasma.systemtray").length) || panels()[0]; '
                            'const t = p.widgets("org.kde.plasma.systemtray")[0]; const w = p.addWidget("%s"); '
                            'if (t) w.index = t.index' % DAV)
            return
        plugin, image = json.loads(value)
        text = "var d = desktops()[%d]; d.wallpaperPlugin = %s; " % (int(n), json.dumps(plugin))
        if image:
            text += 'd.currentConfigGroup = ["Wallpaper", %s, "General"]; d.writeConfig("Image", %s)' % (
                json.dumps(plugin), json.dumps(image))
        self.script(text)

    def reset(self, key):
        raise LookError("nothing to reset for %s" % key)


BACKENDS = {"gsettings": GSettings(), "dconf": DConf(), "xfconf": XfConf(), "file": File(), "spice": Spice(),
            "plasma": Plasma()}


class Setting:
    """group: which choice it belongs to ("look", "colours", "bar", "wallpaper"). default_only: only when the
    person has not chosen their own (pinned programs)."""

    def __init__(self, group, backend, key, value, default_only=False):
        self.group, self.b, self.k, self.value, self.default_only = group, backend, key, value, default_only


def installed(app):
    return any(os.path.isfile(os.path.join(d, app)) for d in
               (p("/usr/share/applications"), p("/var/lib/flatpak/exports/share/applications")))


def first_of(*apps):
    return next((a for a in apps if installed(a)), None)


def pinned(files):
    return [a for a in (first_of("org.mozilla.firefox.desktop", "firefox.desktop"),
                        first_of("kitty.desktop", "xfce4-terminal.desktop", "org.gnome.Terminal.desktop",
                                 "org.gnome.Ptyxis.desktop"),
                        first_of(*files)) if a]


# ---- Cinnamon ----------------------------------------------------------------------------------------------------
def spice_instances(uuid):
    """The settings files of one applet: those Cinnamon made, else the one it will make."""
    found = sorted(glob.glob(os.path.join(config_home(), SPICES, uuid, "*.json")))
    if found:
        return [os.path.basename(f)[:-5] for f in found]
    m = re.search(r"'panel\d+:\w+:\d+:%s:(\d+)'" % re.escape(uuid), BACKENDS["gsettings"].effective(
        "org.cinnamon enabled-applets"))
    meta = read_text(p("/usr/share/cinnamon/applets/%s/metadata.json" % uuid)) or "{}"
    single = str(json.loads(meta).get("max-instances", "1")) == "1"
    return [uuid if single or not m else m.group(1)]


def cinnamon_bar(bar):
    current = BACKENDS["gsettings"].effective("org.cinnamon panels-enabled")
    return re.sub(r":(top|bottom|left|right)'", ":%s'" % bar, current, count=1)


def cinnamon(colours, bar, groups):
    name = THEME[colours]
    s = [Setting("colours", "gsettings", "org.cinnamon.desktop.interface gtk-theme", q(name)),
         Setting("colours", "gsettings", "org.cinnamon.desktop.interface icon-theme", q(name)),
         Setting("colours", "gsettings", "org.cinnamon.theme name", q(name)),
         Setting("colours", "gsettings", "org.x.apps.portal color-scheme",
                 q("prefer-dark" if colours == "dark" else "prefer-light")),
         Setting("colours", "gsettings", "org.gnome.desktop.interface color-scheme",
                 q("prefer-dark" if colours == "dark" else "default")),
         Setting("look", "gsettings", "org.cinnamon.desktop.interface font-name", q("Noto Sans 10")),
         Setting("look", "gsettings", "org.nemo.preferences disable-menu-warning", "true"),
         Setting("look", "gsettings", "org.nemo.window-state start-with-menu-bar", "false"),
         Setting("look", "gsettings", "org.nemo.desktop desktop-layout", q("false::false"))]
    if "look" in groups:
        height = BACKENDS["gsettings"].effective("org.cinnamon panels-height")
        s.append(Setting("look", "gsettings", "org.cinnamon panels-height",
                         re.sub(r"'(\d+):\d+'", r"'\1:48'", height, count=1)))
    if "bar" in groups:
        s.append(Setting("bar", "gsettings", "org.cinnamon panels-enabled", cinnamon_bar(bar)))
    for i in spice_instances("menu@cinnamon.org") if groups & {"look", "colours"} else ():
        key = "menu@cinnamon.org %s " % i
        s += [Setting("look", "spice", key + "menu-custom", "true"),
              Setting("colours", "spice", key + "menu-icon", json.dumps(LOGO[colours])),
              Setting("look", "spice", key + "menu-label", json.dumps(""))]
    if "look" in groups:
        apps = pinned(("nemo.desktop",))
        for i in spice_instances("grouped-window-list@cinnamon.org") if apps else ():
            key = "grouped-window-list@cinnamon.org %s pinned-apps" % i
            spice = BACKENDS["spice"]
            if spice.available(key) and spice.effective(key) == spice.default(key):
                s.append(Setting("look", "spice", key, json.dumps(apps)))
        for i in spice_instances("calendar@cinnamon.org"):
            key = "calendar@cinnamon.org %s " % i
            s += [Setting("look", "spice", key + "use-custom-format", "true"),
                  Setting("look", "spice", key + "custom-format", json.dumps("%H:%M\n%-d %b"))]
    return s


# ---- Xfce --------------------------------------------------------------------------------------------------------
# SnapPosition of xfce4-panel: the numbers in "p=N;x=0;y=0"
XFCE_PLACE = {"top": (6, 0), "bottom": (8, 0), "left": (6, 1), "right": (2, 1)}
XFCE_PLUGINS = ((101, "whiskermenu"), (102, "docklike"), (103, "separator"), (104, "systray"),
                (105, "pulseaudio"), (106, "power-manager-plugin"), (107, "notification-plugin"), (108, "clock"))


def rgba(colour):
    return "[%s, <1.0>]" % ", ".join("<%s>" % round(int(colour[i:i + 2], 16) / 255, 6) for i in (1, 3, 5))


def variant_array(values):
    return "[%s]" % ", ".join("<%s>" % v for v in values)


DOCKLIKE = ("forceIconSize=true\niconSize=28\nindicatorColorFromTheme=false\n"
            "indicatorColor=rgb(154,79,207)\ninactiveColor=rgb(154,79,207)\n")


def xfce(colours, bar, groups):
    name = THEME[colours]
    panel = "xfce4-panel /panels/panel-1/"
    s = [Setting("colours", "xfconf", "xsettings /Net/ThemeName", q(name)),
         Setting("colours", "xfconf", "xsettings /Net/IconThemeName", q(name)),
         Setting("colours", "xfconf", "xfwm4 /general/theme", q(name)),
         Setting("colours", "xfconf", panel + "background-rgba", rgba("#202326" if colours == "dark" else "#dee0e2")),
         Setting("colours", "xfconf", "xfce4-panel /panels/dark-mode", "true" if colours == "dark" else "false"),
         Setting("colours", "xfconf", "xfce4-panel /plugins/plugin-101/button-icon", q(LOGO[colours])),
         Setting("look", "xfconf", "xsettings /Gtk/FontName", q("Noto Sans 10")),
         Setting("look", "xfconf", "xfwm4 /general/title_font", q("Noto Sans Bold 10")),
         Setting("look", "xfconf", "thunar /last-menubar-visible", "false"),
         Setting("look", "xfconf", "xfce4-panel /configver", "2")]
    for i, plugin in XFCE_PLUGINS:
        s.append(Setting("look", "xfconf", "xfce4-panel /plugins/plugin-%d" % i, q(plugin)))
    s += [Setting("look", "xfconf", "xfce4-panel /plugins/plugin-101/show-button-title", "false"),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-103/expand", "true"),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-103/style", "uint32 0"),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-108/digital-layout", "uint32 3"),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-108/digital-time-format", q("%H:%M")),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-108/digital-date-format", q("%-d %b")),
          Setting("look", "xfconf", panel + "size", "uint32 48"),
          Setting("look", "xfconf", panel + "icon-size", "uint32 22"),
          Setting("look", "xfconf", "xfce4-panel /plugins/plugin-104/square-icons", "true"),
          Setting("look", "xfconf", panel + "length", "100.0"),
          Setting("look", "xfconf", panel + "position-locked", "true"),
          Setting("look", "xfconf", panel + "background-style", "uint32 1"),
          Setting("look", "xfconf", panel + "plugin-ids", variant_array(i for i, _ in XFCE_PLUGINS)),
          Setting("look", "xfconf", "xfce4-panel /panels", variant_array([1]))]
    place, mode = XFCE_PLACE[bar]
    s += [Setting("bar", "xfconf", panel + "position", q("p=%d;x=0;y=0" % place)),
          Setting("bar", "xfconf", panel + "mode", "uint32 %d" % mode)]
    if "look" in groups:
        apps = pinned(("thunar.desktop", "org.xfce.thunar.desktop"))
        s.append(Setting("look", "file", "xfce4/panel/docklike-102.rc",
                         "[user]\npinned=%s\n" % "".join(a[:-8] + ";" for a in apps) + DOCKLIKE, True))
    return s


# ---- GNOME -------------------------------------------------------------------------------------------------------
def with_import(colours):
    """gtk.css for GNOME's own programs: what the person had, with our colours imported first."""
    old = BACKENDS["file"].read("gtk-4.0/gtk.css") or ""
    rest = "".join(x for x in old.splitlines(True) if "/usr/share/themes/PuzzleOS" not in x)
    return '@import url("file:///usr/share/themes/%s/gtk-4.0/puzzleos.css");\n%s' % (THEME[colours], rest)


def string_list(current):
    return re.findall(r"'((?:[^'\\]|\\.)*)'", current)


def as_list(items):
    return "[%s]" % ", ".join(q(i) for i in items) if items else "@as []"


def dtp_version():
    """Dash to Panel announces an update when this number is not the one it has seen last."""
    try:
        with open(p("/usr/share/gnome-shell/extensions/%s/metadata.json" % DTP), encoding="utf-8") as f:
            return int(json.load(f)["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def gnome(colours, bar, groups):
    name = THEME[colours]
    iface = "org.gnome.desktop.interface "
    s = [Setting("colours", "gsettings", iface + "color-scheme", q("prefer-dark" if colours == "dark" else "prefer-light")),
         Setting("colours", "gsettings", iface + "gtk-theme", q(name)),
         Setting("colours", "gsettings", iface + "icon-theme", q(name)),
         Setting("look", "gsettings", iface + "accent-color", q("purple")),
         Setting("look", "gsettings", iface + "font-name", q("Noto Sans 11")),
         Setting("colours", "dconf", DTP_PATH + "trans-bg-color", q("#202326" if colours == "dark" else "#dee0e2")),
         Setting("colours", "dconf", DTP_PATH + "trans-use-custom-bg", "true" if colours == "dark" else "false"),
         Setting("colours", "dconf", DTP_PATH + "show-apps-icon-file", q(LOGO[colours]))]
    if groups & {"look", "colours"}:
        s.append(Setting("colours", "file", "gtk-4.0/gtk.css", with_import(colours)))
    if "look" in groups:
        gs = BACKENDS["gsettings"]
        on = [x for x in string_list(gs.effective("org.gnome.shell enabled-extensions")) if x != DTP]
        off = [x for x in string_list(gs.effective("org.gnome.shell disabled-extensions")) if x != DTP]
        version = dtp_version()
        if version:
            s.append(Setting("look", "dconf", DTP_PATH + "extension-version", str(version)))
        s += [Setting("look", "gsettings", "org.gnome.shell disabled-extensions", as_list(off)),
              Setting("look", "gsettings", "org.gnome.shell disable-user-extensions", "false"),
              Setting("look", "dconf", DTP_PATH + "trans-use-custom-opacity", "true"),
              Setting("look", "dconf", DTP_PATH + "trans-panel-opacity", "1.0"),
              Setting("look", "dconf", DTP_PATH + "trans-use-custom-gradient", "false"),
              Setting("look", "dconf", DTP_PATH + "trans-use-border", "false"),
              Setting("look", "dconf", DTP_PATH + "panel-sizes", q('{"0":48}')),
              Setting("look", "dconf", DTP_PATH + "panel-element-positions", q(json.dumps({"0": [
                  {"element": e, "visible": v, "position": pos} for e, v, pos in (
                      ("showAppsButton", True, "stackedTL"), ("activitiesButton", False, "stackedTL"),
                      ("leftBox", False, "stackedTL"), ("taskbar", True, "stackedTL"),
                      ("centerBox", False, "stackedBR"), ("dateMenu", True, "centerMonitor"),
                      ("rightBox", True, "stackedBR"), ("systemMenu", True, "stackedBR"),
                      ("desktopButton", False, "stackedBR"))]}, separators=(",", ":")))),
              Setting("look", "gsettings", "org.gnome.shell enabled-extensions", as_list(on + [DTP]))]
        apps = pinned(("org.gnome.Nautilus.desktop",))
        if apps:
            s.append(Setting("look", "gsettings", "org.gnome.shell favorite-apps", as_list(apps), True))
    s.append(Setting("bar", "dconf", DTP_PATH + "panel-positions", q(json.dumps({"0": bar.upper()},
                                                                                separators=(",", ":")))))
    return s


# ---- wallpaper ---------------------------------------------------------------------------------------------------
def picture(choice):
    path = {"facets": FACETS, "plain": PLAIN}.get(choice, choice)
    if not os.path.isabs(path) or not os.path.isfile(p(path) if path in (FACETS, PLAIN) else path):
        raise LookError(tr("There is no picture %s.") % path)
    return path


def uri(path):
    import urllib.parse
    return "file://" + urllib.parse.quote(path)


def xfce_backdrops():
    """The wallpaper properties of every screen and workspace Xfce knows, plus the connected screens."""
    rc, out, _ = BACKENDS["xfconf"].call("GetAllProperties", "xfce4-desktop", "/backdrop")
    found = set(re.findall(r"'(/backdrop/[^']+)/last-image'", out)) if rc == 0 else set()
    rc, out, _ = run("xrandr", "--query")
    for m in re.finditer(r"(?m)^(\S+) connected", out if rc == 0 else ""):
        found.add("/backdrop/screen0/monitor%s/workspace0" % m.group(1))
    return sorted(found)


def wallpaper(desktop, choice):
    path = picture(choice)
    s = []
    if desktop in ("cinnamon", "gnome"):
        base = "org.%s.desktop.background " % desktop
        s.append(Setting("wallpaper", "gsettings", base + "picture-uri", q(uri(path))))
        if desktop == "gnome":
            s.append(Setting("wallpaper", "gsettings", base + "picture-uri-dark", q(uri(path))))
        s.append(Setting("wallpaper", "gsettings", base + "picture-options", q("zoom")))
    elif desktop == "xfce":
        for place in xfce_backdrops():
            s += [Setting("wallpaper", "xfconf", "xfce4-desktop %s/last-image" % place, q(path)),
                  Setting("wallpaper", "xfconf", "xfce4-desktop %s/image-style" % place, "5")]
    else:
        image = "file:///usr/share/wallpapers/PuzzleOS-Facets/" if path == FACETS else uri(path)
        for n in range(BACKENDS["plasma"].count("desktops")):
            s.append(Setting("wallpaper", "plasma", "wallpaper %d" % n, json.dumps(["org.kde.image", image])))
    return s


def settings(desktop, colours, bar, groups):
    """The settings of the chosen groups."""
    if desktop == "plasma":
        out = [Setting("bar", "plasma", "location 0", bar)] if "bar" in groups else []
    else:
        out = {"cinnamon": cinnamon, "xfce": xfce, "gnome": gnome}[desktop](colours, bar, groups)
    return [s for s in out if s.group in groups]


# ---- the record --------------------------------------------------------------------------------------------------
class Journal:
    def __init__(self, desktop):
        self.path = os.path.join(state_home(), "puzzleos", "look-%s.json" % desktop)
        text = read_text(self.path)
        data = {}
        if text is not None:
            try:
                data = json.loads(text)
                assert isinstance(data["changes"], list)
            except (ValueError, KeyError, TypeError, AssertionError):
                raise LookError(tr("%s is damaged. Nothing was changed.") % self.path)
        self.look = data.get("look", False)
        self.options = data.get("options", {})
        self.changes = data.get("changes", [])

    def find(self, b, k):
        return next((c for c in self.changes if c["b"] == b and c["k"] == k), None)

    def save(self):
        if not self.changes and not self.look and not self.options:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            return
        atomic(self.path, json.dumps({"version": 1, "look": self.look, "options": self.options,
                                      "changes": self.changes}, indent=1), 0o600)


class Panel:
    """xfce4-panel writes its settings back when it quits, so it is stopped before they change."""

    def __init__(self, keys):
        self.needed = any(k.startswith("xfce4-panel ") for k in keys)
        self.running = False

    def __enter__(self):
        if self.needed:
            self.running = run("xfce4-panel", "--quit")[0] == 0

    def __exit__(self, *exc):
        if self.needed and self.running:
            try:
                subprocess.Popen(["xfce4-panel"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError:
                pass


def one_of(backend, key, value, values):
    return any(backend.same(key, value, v) for v in values)


def change(journal, wanted):
    """Writes down the old values first, then sets the new ones."""
    todo, overwritten, errors = [], [], []
    for s in wanted:
        backend = BACKENDS[s.b]
        try:
            if not backend.available(s.k):
                continue
            current = backend.read(s.k)
        except LookError as e:
            errors.append(str(e))
            continue
        entry = journal.find(s.b, s.k)
        if s.default_only and current is not None and not (entry and one_of(backend, s.k, current, entry["ours"])):
            continue
        if not entry:
            entry = {"b": s.b, "k": s.k, "old": current, "ours": []}
            journal.changes.append(entry)
        elif entry.pop("kept", False) and not one_of(backend, s.k, current, entry["ours"]):
            entry["old"], entry["ours"] = current, []      # an undo left it: it is the person's own value now
        elif not one_of(backend, s.k, current, entry["ours"] + [entry["old"]]):
            overwritten.append(s.k)
        if s.value not in entry["ours"]:
            entry["ours"] = entry["ours"][-5:] + [s.value]
        todo.append((s, entry))
    journal.save()
    with Panel([s.k for s, _ in todo if s.b == "xfconf"]):
        for s, entry in todo:
            backend = BACKENDS[s.b]
            try:
                backend.write(s.k, s.value)
                back = backend.read(s.k)
            except LookError as e:
                errors.append(str(e))
                continue
            if back is not None and back not in entry["ours"]:      # the same value, written another way
                entry["ours"].append(back)
                journal.save()
    return {"changed": len(todo) - len(errors), "overwritten": overwritten, "errors": errors}


def undo(journal, force=False):
    """Puts the old values back. What the person changed since is left alone and reported, unless force."""
    restored, kept, errors = 0, [], []
    with Panel([c["k"] for c in journal.changes if c["b"] == "xfconf"]):
        for entry in reversed(list(journal.changes)):
            backend = BACKENDS[entry["b"]]
            try:
                current = backend.read(entry["k"])
                if current != entry["old"]:
                    if not one_of(backend, entry["k"], current, entry["ours"]) and not force:
                        entry["kept"] = True
                        kept.append(entry["k"])
                        continue
                    if entry["old"] is None:
                        backend.reset(entry["k"])
                    else:
                        backend.write(entry["k"], entry["old"])
                    restored += 1
            except LookError as e:
                errors.append(str(e))
                continue
            journal.changes.remove(entry)
            journal.save()
    if not errors:
        journal.look, journal.options = False, {}
    journal.save()
    return {"restored": restored, "kept": kept[::-1], "errors": errors}


# ---- commands ----------------------------------------------------------------------------------------------------
def detect(env=None):
    names = (env or os.environ).get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    for word, desktop in (("x-cinnamon", "cinnamon"), ("cinnamon", "cinnamon"), ("xfce", "xfce"), ("gnome", "gnome"),
                          ("kde", "plasma")):
        if word in names:
            return desktop
    return None


def look_possible(desktop):
    """The themes are made when a puzzle with this desktop is built."""
    need = {"cinnamon": ["/usr/share/themes/PuzzleOS/cinnamon/cinnamon.css", "/usr/share/themes/PuzzleOS/gtk-3.0/gtk.css"],
            "xfce": ["/usr/share/themes/PuzzleOS/xfwm4/themerc", "/usr/share/themes/PuzzleOS/gtk-3.0/gtk.css",
                     "/usr/share/xfce4/panel/plugins/whiskermenu.desktop",
                     "/usr/share/xfce4/panel/plugins/docklike.desktop"],
            "gnome": ["/usr/share/themes/PuzzleOS/gtk-4.0/puzzleos.css",
                      "/usr/share/gnome-shell/extensions/%s/metadata.json" % DTP]}.get(desktop)
    return bool(need) and all(os.path.isfile(p(x)) for x in need)


def current_bar(desktop):
    try:
        if desktop == "cinnamon":
            m = re.search(r":(top|bottom|left|right)'", BACKENDS["gsettings"].effective("org.cinnamon panels-enabled"))
            return m.group(1) if m else None
        if desktop == "xfce":
            x = BACKENDS["xfconf"]
            position = x.read("xfce4-panel /panels/panel-1/position") or ""
            vertical = (x.read("xfce4-panel /panels/panel-1/mode") or "uint32 0").split()[-1] != "0"
            m = re.search(r"p=(\d+);x=(-?\d+);y=(-?\d+)", position)
            n = int(m.group(1)) if m else 0
            if vertical:
                return "right" if n in (1, 2, 3, 4) else "left"
            return "bottom" if n in (4, 8, 10, 12) else "top"
        if desktop == "gnome":
            v = BACKENDS["dconf"].read(DTP_PATH + "panel-positions")
            m = re.search(r'"(TOP|BOTTOM|LEFT|RIGHT)"', v or "")
            return m.group(1).lower() if m else "top"
        return BACKENDS["plasma"].read("location 0")
    except LookError:
        return None


def status(desktop, journal):
    look = bool(journal.look)
    own = desktop != "plasma"
    dav = None
    try:
        dav = BACKENDS["plasma"].read("dav 0") if not own and BACKENDS["plasma"].available("dav 0") else None
    except LookError:
        pass
    rows = {"colours": ["dark", "light"] if own and look else None, "dav": ["off", "on"] if dav else None,
            "wallpaper": ["facets", "plain", "file"],
            "bar": list(BARS) if desktop != "gnome" or look else None}
    bar = current_bar(desktop) if rows["bar"] else None
    if rows["bar"] and bar is None:
        rows["bar"] = None
    return {"desktop": desktop, "look": look, "possible": look_possible(desktop), "changes": len(journal.changes),
            "colours": journal.options.get("colours", "dark"), "bar": bar, "dav": dav,
            "wallpaper": journal.options.get("wallpaper"), "rows": rows}


def do(desktop, command, option=None, value=None, colours=None, bar=None, force=False):
    journal = Journal(desktop)
    if command == "status":
        return status(desktop, journal)
    if command == "undo":
        return undo(journal, force)
    if command == "apply":
        if not look_possible(desktop):
            raise LookError(tr("The PuzzleOS look is not installed for this desktop. Nothing was changed."))
        colours = colours or journal.options.get("colours", "dark")
        bar = bar or USUAL_BAR[desktop]
        journal.look = True
        journal.options.update(colours=colours, bar=bar)
        return change(journal, settings(desktop, colours, bar, {"look", "colours", "bar"}))
    if option == "colours":
        if value not in THEME or desktop == "plasma" or not journal.look:
            raise LookError(tr("Dark and light can be chosen with the PuzzleOS look on Cinnamon, Xfce and GNOME."))
        groups, colours = {"colours"}, value
        wanted = settings(desktop, colours, journal.options.get("bar", USUAL_BAR[desktop]), groups)
    elif option == "bar":
        if value not in BARS or (desktop == "gnome" and not journal.look):
            raise LookError(tr("The bar cannot be moved there."))
        wanted = settings(desktop, journal.options.get("colours", "dark"), value, {"bar"})
    elif option == "wallpaper":
        wanted = wallpaper(desktop, value)
    elif option == "dav":
        if value not in ("on", "off") or desktop != "plasma" or not BACKENDS["plasma"].available("dav 0"):
            raise LookError(tr("The music bars are only for the PuzzleOS Plasma desktop, on or off."))
        wanted = [Setting("dav", "plasma", "dav 0", value)]
    else:
        raise LookError("unknown option")
    journal.options[option] = value
    return change(journal, wanted)


def locked(fn):
    folder = os.path.join(state_home(), "puzzleos")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "look.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        return fn()


def report(command, r):
    if command == "status":
        print(tr("Desktop: %s") % r["desktop"])
        print(tr("PuzzleOS look: %s") % (tr("on") if r["look"] else tr("off") if r["possible"] else tr("not installed")))
        print(tr("Settings changed: %d") % r["changes"])
        return
    if command == "undo":
        print(tr("Put back: %d settings.") % r["restored"])
        if r["kept"]:
            print(tr("Left as they are, because you changed them yourself since:"))
            for k in r["kept"]:
                print("  " + k)
            print(tr("'puzzle-look undo --force' puts these back too."))
    else:
        print(tr("Changed: %d settings.") % r["changed"])
        if r["overwritten"]:
            print(tr("These had been changed by hand and were set again:"))
            for k in r["overwritten"]:
                print("  " + k)
    for e in r["errors"]:
        print(tr("Failed: %s") % e, file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="puzzle-look", description=tr("The PuzzleOS look, for your account only."))
    ap.add_argument("--desktop", choices=DESKTOPS, help=tr("default: the desktop you are using"))
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help=tr("what is on"))
    a = sub.add_parser("apply", help=tr("switch the PuzzleOS look on"))
    a.add_argument("--colours", choices=sorted(THEME))
    a.add_argument("--bar", choices=BARS)
    a = sub.add_parser("set", help=tr("change one thing"))
    a.add_argument("option", choices=("colours", "bar", "wallpaper", "dav"))
    a.add_argument("value", help=tr("dark or light; bottom, top, left or right; facets, plain or a picture file; on or off"))
    a = sub.add_parser("undo", help=tr("put your old settings back"))
    a.add_argument("--force", action="store_true", help=tr("also what you changed yourself since"))
    o = ap.parse_args(argv)
    try:
        if os.geteuid() == 0 and not ROOT:
            raise LookError(tr("Run puzzle-look as yourself, not as root: it changes your own settings only."))
        desktop = o.desktop or detect()
        if not desktop:
            raise LookError(tr("This works on Cinnamon, Xfce, GNOME and Plasma."))
        r = locked(lambda: do(desktop, o.command, getattr(o, "option", None), getattr(o, "value", None),
                              getattr(o, "colours", None), getattr(o, "bar", None), getattr(o, "force", False)))
    except (LookError, OSError) as e:
        if o.json:
            print(json.dumps({"ok": False, "error": str(e)}))
        else:
            print("puzzle-look: %s" % e, file=sys.stderr)
        return 1
    if o.json:
        print(json.dumps(dict(r, ok=not r.get("errors"))))
    else:
        report(o.command, r)
    return 1 if r.get("errors") else 0


if __name__ == "__main__":
    sys.exit(main())
