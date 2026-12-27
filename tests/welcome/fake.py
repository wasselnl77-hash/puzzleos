#!/usr/bin/python3 -IS
"""Plays gsettings, dconf, gdbus (xfconf, plasmashell, Cinnamon), xfce4-panel and xrandr for test_welcome.py; the name it
is started by says which. Everything lives in the JSON file $FAKE_STATE. With $FAKE_DIE_AFTER=N, the program that called
it is killed right after its N-th change, like a power cut. SPDX-License-Identifier: Apache-2.0"""
import json
import os
import re
import signal
import sys

STATE = os.environ.get("FAKE_STATE", "")


def die_hook():
    os.kill(os.getppid(), signal.SIGKILL)
    sys.exit(1)

# what the schemas of the installed packages say when the person has set nothing
DEFAULTS = {
    "org.cinnamon.desktop.interface": {"gtk-theme": "'Mint-Y-Dark-Aqua'", "icon-theme": "'Mint-Y-Aqua'",
                                       "font-name": "'Noto Sans 9'"},
    "org.cinnamon.theme": {"name": "'Mint-Y-Dark-Aqua'"},
    "org.x.apps.portal": {"color-scheme": "'prefer-dark'"},
    "org.gnome.desktop.interface": {"color-scheme": "'default'", "gtk-theme": "'Adwaita'", "icon-theme": "'Adwaita'",
                                    "accent-color": "'blue'", "font-name": "'Adwaita Sans 11'"},
    "org.nemo.window-state": {"start-with-menu-bar": "true"},
    "org.nemo.preferences": {"disable-menu-warning": "false"},
    "org.nemo.desktop": {"desktop-layout": "'true::false'"},
    "org.cinnamon": {"panels-enabled": "['1:0:bottom']", "panels-height": "['1:32']",
                     "enabled-applets": "['panel1:left:0:menu@cinnamon.org:0', 'panel1:left:2:grouped-window-list@cinnamon.org:2', "
                                        "'panel1:right:9:calendar@cinnamon.org:13']"},
    "org.cinnamon.desktop.background": {"picture-uri": "'file:///usr/share/backgrounds/default.png'",
                                        "picture-options": "'zoom'"},
    "org.gnome.desktop.background": {"picture-uri": "'file:///usr/share/backgrounds/gnome/a.jxl'",
                                     "picture-uri-dark": "'file:///usr/share/backgrounds/gnome/b.jxl'",
                                     "picture-options": "'zoom'"},
    "org.gnome.shell": {"enabled-extensions": "@as []", "disabled-extensions": "@as []",
                        "disable-user-extensions": "false",
                        "favorite-apps": "['org.gnome.Calendar.desktop', 'org.gnome.Nautilus.desktop']"},
}


def load():
    with open(STATE) as f:
        return json.load(f)


def save(s):
    with open(STATE + ".new", "w") as f:
        json.dump(s, f, sort_keys=True)
    os.replace(STATE + ".new", STATE)


def changed(s):
    s["writes"] = s.get("writes", 0) + 1
    save(s)
    if s["writes"] == int(os.environ.get("FAKE_DIE_AFTER") or 0):
        die_hook()


def die(text):
    sys.stderr.write(text + "\n")
    sys.exit(1)


def gpath(schema, key):
    return "/%s/%s" % (schema.replace(".", "/"), key)


def gsettings(s, argv):
    verb, schema, key = argv[0], argv[1], argv[2]
    if schema not in DEFAULTS or key not in DEFAULTS[schema]:
        die('No such schema or key: %s %s' % (schema, key))
    path = gpath(schema, key)
    if verb == "writable":
        print("true")
    elif verb == "get":
        print(s["dconf"].get(path, DEFAULTS[schema][key]))
    elif verb == "set":
        s["dconf"][path] = argv[3]
        changed(s)
    elif verb == "reset":
        s["dconf"].pop(path, None)
        changed(s)


def dconf(s, argv):
    if argv[0] == "read":
        print(s["dconf"].get(argv[1], ""))
    elif argv[0] == "write":
        s["dconf"][argv[1]] = argv[2]
        changed(s)
    elif argv[0] == "reset":
        s["dconf"].pop(argv[1], None)
        changed(s)


def unstring(text):
    assert text[0] == "'" and text[-1] == "'", text
    return text[1:-1].replace("\\n", "\n").replace("\\'", "'").replace("\\\\", "\\")


def plasma(s, script):
    plasma = s["plasma"]
    m = re.fullmatch(r"print\((desktops|panels)\(\)\.length\)", script)
    if m:
        return str(len(plasma[m.group(1)]))
    m = re.fullmatch(r"print\(panels\(\)\[(\d+)\]\.location\)", script)
    if m:
        return plasma["panels"][int(m.group(1))]
    m = re.fullmatch(r'panels\(\)\[(\d+)\]\.location = "(\w+)"', script)
    if m:
        plasma["panels"][int(m.group(1))] = m.group(2)
        changed(s)
        return ""
    if "org.puzzleos.dav" in script:
        if script.startswith("print("):
            return "on" if plasma.get("dav") else "off"
        plasma.pop("dav", None)
        if "addWidget" in script:
            plasma["dav"] = True
        changed(s)
        return ""
    m = re.match(r"var d = desktops\(\)\[(\d+)\]; (.*)", script, re.S)
    d = plasma["desktops"][int(m.group(1))]
    if "readConfig" in m.group(2):
        return d[0] + "\n" + d[1]
    plugin = re.match(r'd\.wallpaperPlugin = ("[^"]*")', m.group(2))
    image = re.search(r'd\.writeConfig\("Image", (".*")\)$', m.group(2))
    d[0] = json.loads(plugin.group(1))
    if image:
        d[1] = json.loads(image.group(1))
    changed(s)
    return ""


def gdbus(s, argv):
    dest = argv[argv.index("--dest") + 1]
    method = argv[argv.index("--method") + 1].rsplit(".", 1)[1]
    args = argv[argv.index("--") + 1:]
    if dest == "org.Cinnamon":
        s.setdefault("told", []).append(args)
        save(s)
        print("()")
    elif dest == "org.kde.plasmashell":
        out = plasma(s, unstring(args[0]))
        print("('%s\\n',)" % out.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n"))
    else:
        channel = args[0]
        props = s["xfconf"].setdefault(channel, {})
        if method == "GetProperty":
            if args[1] not in props:
                die("Error: GDBus.Error:org.xfce.Xfconf.Error.PropertyNotFound: Property \"%s\" does not exist" % args[1])
            print("(<%s>,)" % props[args[1]])
        elif method == "SetProperty":
            assert args[2].startswith("<") and args[2].endswith(">"), args
            props[args[1]] = args[2][1:-1]
            changed(s)
            print("()")
        elif method == "ResetProperty":
            if args[1] not in props:
                die("Error: GDBus.Error:org.xfce.Xfconf.Error.PropertyNotFound: no property")
            del props[args[1]]
            changed(s)
            print("()")
        elif method == "GetAllProperties":
            found = ", ".join("'%s': <%s>" % (k, v) for k, v in sorted(props.items()) if k.startswith(args[1]))
            print("({%s},)" % found)


def main(name, argv):
    if name == "xfce4-panel":        # in a file of its own: the panel is started again without being waited for
        with open(STATE + ".panel", "a") as f:
            f.write((argv[0] if argv else "start") + "\n")
        return
    s = load()
    if name == "xrandr":
        print("Screen 0\nVirtual-1 connected 1280x800+0+0\nHDMI-1 disconnected")
    else:
        {"gsettings": gsettings, "dconf": dconf, "gdbus": gdbus}[name](s, argv)


if __name__ == "__main__":
    main(os.path.basename(sys.argv[0]), sys.argv[1:])
