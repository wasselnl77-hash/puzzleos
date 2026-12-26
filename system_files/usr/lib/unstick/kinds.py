"""Which files count as settings, what a change in one of them is called, and how one change is put into a file.
Only values of the known keys named here are ever shown; file contents never are. SPDX-License-Identifier: Apache-2.0"""
import json
import os
import re
import sys

try:
    sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../puzzle"))
    from pzl10n import N_, tr, trd, trn
except ImportError:  # the spare piece carries no translations: English
    N_ = tr = trd = lambda text: text

    def trn(one, many, n):
        return one if n == 1 else many

TOP_FILES = (".bashrc", ".bash_profile", ".profile", ".zshrc", ".zprofile", ".zshenv", ".xprofile", ".xinitrc",
             ".Xresources", ".gtkrc-2.0")
# folder below home -> how many levels are read. Nothing outside these folders is ever looked at.
DIRS = {".config": 1, ".config/autostart": 1, ".config/environment.d": 1, ".config/fontconfig": 2,
        ".config/gtk-3.0": 1, ".config/gtk-4.0": 1, ".config/systemd/user": 2, ".config/plasma-workspace/env": 1,
        ".config/fish": 2, ".config/sway": 2, ".config/niri": 2, ".config/hypr": 2, ".config/kitty": 1,
        ".config/xfce4/xfconf/xfce-perchannel-xml": 1, ".config/cosmic": 4, ".config/pipewire": 2,
        ".config/wireplumber": 3, ".config/xdg-desktop-portal": 1, ".local/share/kscreen": 2,
        ".local/share/color-schemes": 1, ".local/state/wireplumber": 1}
SECRET = re.compile(r"(?i)(keyring|wallet|token|secret|credential|passw|cookie|\.pem$|\.key$|\.kdbx$|\.gpg$|"
                    r"^id_(rsa|ed25519|ecdsa))")
JUNK = re.compile(r"(?i)(~$|\.(bak|lock|swp|tmp|new|old)$|^\.|^#|staterc$|^kactivitymanagerd|^ktimezonedrc$|"
                  r"^kconf_updaterc$|^qtproject\.conf$|^trolltech\.conf$|^user-dirs\.locale$|^recently-used|^session$|"
                  r"^bookmarks$|^stream-properties$|^restore-stream$|^discoverrc$|^plasma-welcomerc$|statsrc$|^khelpcenterrc$|"
                  r"^baloofileinformationrc$)")
NOISE_KEY = re.compile(r"(?i)(width|height|geometry|mainwindow|recent|history|lastused|last ?(dir|folder|path|url|screen)|"
                       r"preloadweight|itemgeometries|^immutability$|^activityid$|^update_info$|timestamp|^state$|"
                       r"^position$|screenposition|dialogsize|splitter|sortorder|sortcolumn)")
NOISE_GROUP = re.compile(r"\[\$|FileDialog|DirSelect|MainWindow|\[State\]|ScreenMapping|Recent|History", re.I)
INI_PATHS = re.compile(r"(\.config/[^/]*(rc|\.conf|\.ini|globals|mimeapps\.list)|\.config/gtk-[34]\.0/settings\.ini|"
                       r"\.local/state/wireplumber/[^/]+)$")
APPLETS = ".config/plasma-org.kde.plasma.desktop-appletsrc"
DISPLAY = ".config/kwinoutputconfig.json"
EDGE = {"3": N_("top"), "4": N_("bottom"), "5": N_("left"), "6": N_("right")}


def clean(s, n=40):
    s = "".join(c if c.isprintable() else "?" for c in str(s))
    return s if len(s) <= n else s[:n - 2] + ".."


def watched(name):
    return not (SECRET.search(name) or JUNK.search(name))


def secret_path(rel):
    return any(SECRET.search(p) for p in rel.split("/"))


# ---- INI files (KConfig and friends) ----
def _lines(data):
    return data.decode("utf-8", "surrogateescape").split("\n")


def ini(data):
    """{(group line, key): value}"""
    out, group = {}, ""
    for ln in _lines(data):
        s = ln.strip()
        if s.startswith("["):
            group = s
        elif s and s[0] not in "#;" and "=" in s:
            k, v = s.split("=", 1)
            out[(group, k.strip())] = v.strip()
    return out


def ini_set(data, changes):
    """changes: [(group, key, value or None)]. Every other line stays byte for byte."""
    lines = _lines(data)
    for group, key, value in changes:
        cur, found, start, last = "", None, 0 if group == "" else None, None
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith("["):
                cur = s
                if cur == group:
                    start = i
            if cur != group:
                continue
            if s:
                last = i
            if s and s[0] not in "#;[" and "=" in s and s.split("=", 1)[0].strip() == key:
                found = i
        if found is not None:
            if value is None:
                del lines[found]
                if start is not None and group and not any(x.strip() for x in _body(lines, start)):
                    del lines[start]
                    if start and start <= len(lines) and not lines[start - 1].strip():
                        del lines[start - 1]
            else:
                lines[found] = "%s=%s" % (key, value)
        elif value is not None:
            if start is None:
                if lines and lines[-1] == "":
                    lines.pop()
                lines += ([""] if lines else []) + [group, "%s=%s" % (key, value), ""]
            else:
                lines.insert(start if last is None else last + 1, "%s=%s" % (key, value))
    return "\n".join(lines).encode("utf-8", "surrogateescape")


def _body(lines, start):
    for ln in lines[start + 1:]:
        if ln.strip().startswith("["):
            return
        yield ln


def _groups(group):
    return re.findall(r"\[([^\]]*)\]", group)


def _classify(rel, group, key, panels, one_sided):
    """The kind a changed key belongs to, or None if the change is noise."""
    g = _groups(group)
    first = g[0] if g else ""
    base = rel.rsplit("/", 1)[-1]
    if rel == APPLETS:
        if NOISE_GROUP.search(group) or NOISE_KEY.search(key) or key == "lastScreen":
            return None
        if first == "Containments" and len(g) > 1:
            c = g[1]
            if c in panels:
                if c in one_sided:
                    return "panel-there"
                if len(g) == 2 and key in ("location", "formfactor"):
                    return "panel-place"
                if "Applets" in g or key == "AppletOrder":
                    return "panel-widgets"
            if "Wallpaper" in g or key == "wallpaperplugin":
                return "wallpaper"
        return "desktop-layout"
    if base == "plasmashellrc":
        keys = ("thickness", "floating", "panelOpacity", "alignment", "panelLengthMode", "maxLength", "minLength",
                "panelVisibility", "offset")
        return "panel-size" if first == "PlasmaViews" and key in keys else None
    if base == "kwinrc" and first == "Tiling":
        return None
    if base == "kxkbrc":
        return "keyboard"
    if base == "kdeglobals":
        if (first == "General" and key in ("ColorScheme", "ColorSchemeHash", "AccentColor")) \
                or first.startswith(("Colors:", "ColorEffects:")) or (first == "WM" and key != "activeFont") \
                or (first, key) in (("KDE", "LookAndFeelPackage"), ("KDE", "widgetStyle"), ("Icons", "Theme")):
            return "theme"
        if key in ("font", "fixed", "smallestReadableFont", "toolBarFont", "menuFont", "activeFont"):
            return "fonts"
        if first == "KScreen":
            return "display"
    if base == "kcminputrc":
        return "theme" if key in ("cursorTheme", "cursorSize") else "mouse"
    if base == "plasmarc" and first == "Theme":
        return "theme"
    if base in ("settings.ini", ".gtkrc-2.0"):
        return "theme" if key in ("gtk-theme-name", "gtk-icon-theme-name", "gtk-cursor-theme-name",
                                  "gtk-application-prefer-dark-theme") else None
    if NOISE_GROUP.search(group) or NOISE_KEY.search(key):
        return None
    if base == "default-nodes":
        return "sound-device"
    if base == "default-routes":
        return "sound-volume"
    return {"kwinrc": "night-light" if first == "NightColor" else "windows", "kglobalshortcutsrc": "shortcuts",
            "mimeapps.list": "default-apps", "kscreenlockerrc": "lock-screen", "powerdevilrc": "power"}.get(base, "file")


WORDS = {"panel-there": N_("panel"), "panel-place": N_("panel"), "panel-widgets": N_("panel"), "panel-size": N_("panel"),
         "wallpaper": N_("desktop"), "desktop-layout": N_("desktop"), "keyboard": N_("keyboard"), "theme": N_("theme"),
         "fonts": N_("fonts"), "display": N_("display"), "mouse": N_("mouse"), "sound-device": N_("sound"), "sound-volume": N_("sound"),
         "night-light": N_("night light"), "windows": N_("windows"), "shortcuts": N_("shortcuts"), "default-apps": N_("apps"),
         "lock-screen": N_("lock screen"), "power": N_("power")}


def _same_shortcut(a, b):
    """kglobalshortcutsrc lines are "bound,default,description". A program that only registers its shortcuts, or a
    description in another language, changes no key."""
    def parts(v):
        p = re.split(r"(?<!\\),", v)
        return p[:2] if len(p) >= 3 else [v, None]
    if a is None or b is None:
        bound, default = parts(b if a is None else a)
        return bound == default
    return parts(a)[0] == parts(b)[0]


def _ini_items(rel, old, new):
    a, b = ini(old), ini(new)
    changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    if rel == ".config/kglobalshortcutsrc":
        changed = [k for k in changed if not _same_shortcut(a.get(k), b.get(k))]
    panels_a = {_groups(g)[1] for (g, k), v in a.items() if k == "plugin" and v == "org.kde.panel" and len(_groups(g)) == 2}
    panels_b = {_groups(g)[1] for (g, k), v in b.items() if k == "plugin" and v == "org.kde.panel" and len(_groups(g)) == 2}
    by = {}
    for g, k in changed:
        kind = _classify(rel, g, k, panels_a | panels_b, panels_a ^ panels_b)
        if kind:
            by.setdefault(kind, []).append([g, k, a.get((g, k)), b.get((g, k))])
    return [_describe(rel, kind, ch) for kind, ch in sorted(by.items())]


def _value(ch, key, group=None):
    for g, k, o, n in ch:
        if k == key and (group is None or g == group):
            return o, n
    return None


def _describe(rel, kind, ch):
    what, done, mine, v = tr("changed"), None, None, None
    if kind == "panel-place":
        v = _value(ch, "location")
        if v and v[0] in EDGE and v[1] in EDGE:
            what, done, mine = tr("moved to the %s") % tr(EDGE[v[1]]), tr("panel is at the %s") % tr(EDGE[v[0]]), tr("move")
    elif kind == "panel-there":
        v = _value(ch, "plugin")
        what = tr("added") if v and v[0] is None else tr("removed") if v else tr("changed")
    elif kind == "panel-widgets":
        what = tr("widgets changed")
    elif kind == "panel-size":
        v = _value(ch, "thickness")
        if v and v[0] and v[1]:
            what, done, mine = tr("thickness %s -> %s") % (clean(v[0]), clean(v[1])), tr("panel thickness is %s") % clean(v[0]), clean(v[1])
        else:
            what = tr("shape changed")
    elif kind == "wallpaper":
        what = tr("wallpaper changed")
    elif kind == "desktop-layout":
        what = tr("layout changed")
    elif kind == "keyboard":
        v = _value(ch, "LayoutList")
        if v:
            what = "%s -> %s" % (clean(v[0] or tr("default")), clean(v[1] or tr("default")))
            done, mine = tr("keyboard is %s") % clean(v[0] or tr("the default")), clean(v[1] or tr("default"))
        else:
            what = tr("keyboard settings changed")
    elif kind == "theme":
        for key, label in (("LookAndFeelPackage", ""), ("ColorScheme", N_("colours ")), ("Theme", N_("icons ")),
                           ("gtk-theme-name", "GTK "), ("cursorTheme", N_("cursor ")), ("name", N_("style ")),
                           ("AccentColor", N_("accent "))):
            v = _value(ch, key)
            if v:
                label = tr(label) if label else ""
                what = "%s%s -> %s" % (label, clean(v[0] or tr("default")), clean(v[1] or tr("default")))
                done = tr("theme %sis %s") % (label, clean(v[0] or tr("the default")))
                mine = clean(v[1] or tr("default"))
                break
        else:
            what = tr("colours changed") if any(c[0].startswith("[Colors:") for c in ch) else tr("changed")
    elif kind == "sound-device":
        what = tr("default device changed")
    elif kind == "sound-volume":
        what = tr("volume or port changed")
    elif kind == "file":
        return {"kind": "file", "name": clean(rel, 60), "what": tr("changed"), "done": None, "ini": ch}
    return {"kind": kind, "name": tr(WORDS.get(kind, kind)), "what": what, "done": done, "mine": mine, "ini": ch}


# ---- KWin's display file ----
def _section(doc, name):
    for e in doc:
        if e.get("name") == name:
            return e.get("data") or []
    return []


def _key(o):
    return [o.get("edidHash") or o.get("edidIdentifier") or "", o.get("connectorName") or ""]


def mode_of(o):
    m = o.get("mode") or {}
    if "cvt" in m:
        c = m["cvt"]
        total = (c.get("htotal") or 0) * (c.get("vtotal") or 0)
        return (c.get("hdisplay"), c.get("vdisplay"), c.get("clock", 0) * 1000000 // total if total else 0)
    m = m.get("basic", m)
    return (m.get("width"), m.get("height"), m.get("refreshRate") or 0)


def _setups(doc):
    out, outputs = {}, _section(doc, "outputs")
    for s in _section(doc, "setups"):
        rows = {}
        for e in s.get("outputs") or []:
            i = e.get("outputIndex")
            if isinstance(i, int) and 0 <= i < len(outputs):
                rows[json.dumps(_key(outputs[i]))] = e
        out[json.dumps([bool(s.get("lidClosed")), sorted(rows)])] = rows
    return out


PROPS = {"mode": "", "scale": N_("scale "), "transform": N_("rotation "), "vrrPolicy": N_("adaptive sync "),
         "highDynamicRange": "HDR ", "rgbRange": N_("colour range "), "overscan": N_("overscan "),
         "wideColorGamut": N_("wide colour ")}
ARRANGE = ("enabled", "position", "priority", "replicationSource")


def _hz(m):
    return "%d Hz" % round(m[2] / 1000)


def _show(prop, v):
    if v is None:
        return tr("default")
    if prop == "scale":
        return "%d%%" % round(float(v) * 100)
    if isinstance(v, bool):
        return tr("on") if v else tr("off")
    return clean(v)


def display_items(old, new):
    a, b = json.loads(old), json.loads(new)
    was = {json.dumps(_key(o)): o for o in _section(a, "outputs")}
    now = _section(b, "outputs")
    out = []
    for o in now:
        k = json.dumps(_key(o))
        p = was.get(k)
        if p is None:
            continue
        pre = "%s: " % clean(o.get("connectorName")) if len(now) > 1 else ""
        for prop, label in PROPS.items():
            x, y = p.get(prop), o.get(prop)
            if x == y or (prop == "mode" and mode_of(p) == mode_of(o)):
                continue
            if prop == "mode":
                m, n = mode_of(p), mode_of(o)
                if m[:2] == n[:2]:
                    what, done = "%s -> %s" % (_hz(m), _hz(n)), tr("display is at %s") % _hz(m)
                    mine = _hz(n)
                else:
                    what, done = "%sx%s -> %sx%s" % (m[0], m[1], n[0], n[1]), tr("display is at %sx%s %s") % (m[0], m[1], _hz(m))
                    mine = "%sx%s" % n[:2]
            else:
                label = tr(label) if label else ""
                what = "%s%s -> %s" % (label, _show(prop, x), _show(prop, y))
                done, mine = tr("display %sis %s") % (label, _show(prop, x)), _show(prop, y)
            out.append({"kind": "display-" + prop, "name": tr("display"), "what": pre + what, "done": done, "mine": mine,
                        "disp": [["out", k, prop, x, y]]})
    sa, sb = _setups(a), _setups(b)
    for sk, rows in sb.items():
        ch = []
        for k, e in rows.items():
            p = (sa.get(sk) or {}).get(k)
            if p is not None:
                # one screen has nothing to be arranged against: KWin renumbers it on its own
                fields = ARRANGE if len(rows) > 1 else ("enabled",)
                ch += [["setup", [sk, k], f, p.get(f), e.get(f)] for f in fields if p.get(f) != e.get(f)]
        if ch:
            off = any(c[2] == "enabled" for c in ch)
            out.append({"kind": "display-arrange", "name": tr("display"),
                        "what": tr("screens on/off changed") if off else tr("screen arrangement changed"), "done": None,
                        "disp": ch})
    return out


def display_set(data, changes, side):
    """side 3 writes the old values back, side 4 the newer ones."""
    doc = json.loads(data)
    outputs = {json.dumps(_key(o)): o for o in _section(doc, "outputs")}
    setups = _setups(doc)
    for c in changes:
        if c[0] == "out":
            o, field = outputs.get(c[1]), c[2]
        else:
            o, field = (setups.get(c[1][0]) or {}).get(c[1][1]), c[2]
        if o is None:
            raise ValueError(tr("that screen is not in the file any more"))
        if c[side] is None:
            o.pop(field, None)
        else:
            o[field] = c[side]
    return (json.dumps(doc, indent=4) + "\n").encode()


ROTATION = {"Normal": "none", "Rotated90": "left", "Rotated180": "inverted", "Rotated270": "right"}


def kscreen_args(changes, side):
    """kscreen-doctor arguments that do the same as display_set in a running desktop, or None if it cannot."""
    out = []
    for c in changes:
        v = c[side]
        key = json.loads(c[1] if c[0] == "out" else c[1][1])
        name, field = key[1], c[2]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,30}", name):
            return None
        if field == "mode" and v:
            w, h, mhz = mode_of({"mode": v})
            if not all(isinstance(x, int) and 0 < x < 10**7 for x in (w, h, mhz)):
                return None
            out.append("output.%s.mode.%dx%d@%d" % (name, w, h, round(mhz / 1000)))
        elif field == "scale" and isinstance(v, (int, float)) and 0.25 <= v <= 5:
            out.append("output.%s.scale.%g" % (name, v))
        elif field == "transform" and v in ROTATION:
            out.append("output.%s.rotation.%s" % (name, ROTATION[v]))
        elif field == "enabled" and isinstance(v, bool):
            out.append("output.%s.%s" % (name, "enable" if v else "disable"))
        elif field == "position" and isinstance(v, dict) and all(isinstance(v.get(x), int) for x in "xy"):
            out.append("output.%s.position.%d,%d" % (name, v["x"], v["y"]))
        elif field == "priority" and isinstance(v, int):
            out.append("output.%s.priority.%d" % (name, v))
        else:
            return None
    return out


# ---- one file ----
GTK_MADE = re.compile(r"\.gtkrc-2\.0$|\.config/gtk-[34]\.0/(gtk|colors)\.css$")
NAMES = {".gtkrc-2.0": "gtk", ".Xresources": "x11", ".xinitrc": "x11", ".xprofile": "x11"}
N_("shell"), N_("added"), N_("removed"), N_("changed")


def _made_by_desktop(rel, f):
    """The GTK files Plasma writes by itself. One a person wrote by hand has other lines in it."""
    if f["t"] != "file":
        return f["t"] == "none"
    lines = [x.strip() for x in f.get("data", b"").decode("utf-8", "replace").split("\n") if x.strip()]
    if rel == ".gtkrc-2.0":
        return all(x.startswith(("#", "gtk-")) for x in lines)
    if rel.endswith("/gtk.css"):
        return lines == ["@import 'colors.css';"]
    return all(re.match(r"@define-color \w+_breeze ", x) for x in lines)


def rank(item):
    """0: something a person set. 1: a file Unstick has no name for, mostly what programs note down for themselves."""
    return int(item["kind"] == "file" or item["name"].startswith("/etc/"))


def describe(rel, old, new):
    """Changes between two states of one home file: [{kind, name, what, done, ini|disp|(neither)}]."""
    od = old.get("data", b"") if old["t"] == "file" else b""
    nd = new.get("data", b"") if new["t"] == "file" else b""
    base = rel.rsplit("/", 1)[-1]
    gone = tr("removed") if new["t"] == "none" else tr("added") if old["t"] == "none" else tr("changed")
    links = "link" in (old["t"], new["t"])
    made = bool(GTK_MADE.match(rel)) and _made_by_desktop(rel, old) and _made_by_desktop(rel, new)
    # the desktop writes these itself the first time it starts: there is nothing to go back to
    if old["t"] == "none" and (made or rel == APPLETS):
        return []
    if made and rel != ".gtkrc-2.0":
        return []
    if rel == DISPLAY and old["t"] == new["t"] == "file":
        try:
            return display_items(od, nd)
        except (ValueError, AttributeError, TypeError, KeyError):
            pass
    if (INI_PATHS.match(rel) or made) and not links and new["t"] == "file" and (old["t"] == "file" or rel.endswith(("rc", "globals"))):
        return _ini_items(rel, od, nd)
    if rel.startswith(".config/autostart/"):
        name, what = tr("autostart"), "%s %s" % (clean(base.rsplit(".", 1)[0]), gone)
    elif rel.startswith(".config/systemd/user/"):
        name, what = tr("service"), "%s %s" % (clean(base), gone)
    elif rel in TOP_FILES or rel.startswith(".config/fish/"):
        name, what = tr(NAMES.get(rel, "shell")), "%s %s" % (clean(base), gone)
    elif rel.startswith(".local/share/kscreen/") or rel == DISPLAY:
        name, what = tr("display"), tr("settings %s") % gone
    else:
        name, what = clean(rel, 60), gone
    return [{"kind": "whole", "name": name, "what": what, "done": None}]


# ---- /etc ----
ETC_NEVER = re.compile(r"(foomatic/hashes\.d/.*|passwd-?|shadow-?|group-?|gshadow-?|sub[ug]id-?|machine-id|adjtime|\.pwd\.lock|\.updated|"
                       r"ld\.so\.cache|resolv\.conf|mtab|printcap|cups/(printers|classes|subscriptions)\.conf(\.O)?|"
                       r"aliases\.db|udev/hwdb\.bin|puzzle/synced\.json|(ostree|selinux|pki|lvm)/.*|ssh/ssh_host_.*|.*\.(rpmnew|rpmsave|O)|"
                       r"(.*/)?\.unstick-.*)$")
ETC_NEVER_REMOVE = ("fstab", "crypttab")
NM = "NetworkManager/system-connections/"


def etc_item(rel, gone):
    """gone: "added", "removed" or "changed", in English."""
    base = clean(rel.rsplit("/", 1)[-1])
    gone = tr(gone)
    if rel.startswith(NM):
        return tr("network"), tr("connection %s %s") % (base.rsplit(".nmconnection", 1)[0], gone)
    if rel in ("vconsole.conf", "X11/xorg.conf.d/00-keyboard.conf"):
        return tr("keyboard"), tr("system keyboard %s") % gone
    for prefix, name in (("locale.conf", N_("language")), ("localtime", N_("time zone")), ("hostname", N_("computer name")),
                         ("fstab", N_("disks")), ("crypttab", N_("disks"))):
        if rel == prefix:
            return tr(name), gone
    if rel.startswith("systemd/system/"):
        return tr("service"), "%s %s" % (base, gone)
    return clean("/etc/" + rel, 60), gone
