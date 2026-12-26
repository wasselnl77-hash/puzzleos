#!/usr/bin/python3
"""Makes the PuzzleOS themes from the installed ones, at the build of a puzzle with Cinnamon, Xfce or GNOME.
themes.py [ROOT]: icons from breeze-icon-theme, GTK on top of adw-gtk3, Cinnamon from mint-y-theme, xfwm4 frames drawn
here. Parts whose source is not installed are left out. SPDX-License-Identifier: Apache-2.0"""
import os
import re
import shutil
import sys

ACCENT = "#9a4fcf"
NAMES = {"dark": "PuzzleOS", "light": "PuzzleOS-Light"}
COLOURS = {
    "dark": {"window_bg": "#202326", "window_fg": "#f2f3f4", "view_bg": "#202326", "view_fg": "#f2f3f4",
             "headerbar_bg": "#2a2e32", "headerbar_fg": "#f2f3f4", "sidebar_bg": "#2a2e32", "sidebar_fg": "#f2f3f4",
             "popover_bg": "#2a2e32", "popover_fg": "#f2f3f4", "dialog_bg": "#2a2e32", "dialog_fg": "#f2f3f4",
             "accent_text": "#c08ae6"},
    "light": {"window_bg": "#eff0f1", "window_fg": "#232629", "view_bg": "#ffffff", "view_fg": "#232629",
              "headerbar_bg": "#dee0e2", "headerbar_fg": "#232629", "sidebar_bg": "#e3e5e7", "sidebar_fg": "#232629",
              "popover_bg": "#f7f7f8", "popover_fg": "#232629", "dialog_bg": "#eff0f1", "dialog_fg": "#232629",
              "accent_text": "#7a35ab"},
}
# Mint-Y's colours (its purple variant) and ours
CINNAMON = {
    "dark": {"src": "Mint-Y-Dark-Purple", "map": {
        "#8c5dd9": ACCENT, "#a986e3": "#ab68da", "#9b72de": "#a45bd5", "#524968": "#713e93", "#c7b0ec": "#cfa6ea",
        "#e4d9f6": "#e8d6f5", "#222226": "#202326", "#303036": "#2a2e32", "#3c3c44": "#363b40", "#38383e": "#33383d",
        "#44444c": "#3b4045", "#29292e": "#25282c", "#2a2a2f": "#25282c", "#2e2e33": "#2a2e32", "#27272b": "#232629",
        "#1d1d21": "#1b1e20", "#161619": "#141618", "#303030": "#2a2e32", "#494951": "#454b52", "#55555f": "#50565d",
        "#5e5e69": "#596068"}, "panel": "#202326", "menu": "#202326", "side": "#2a2e32", "hover": "#363b40",
        "text": "#f2f3f4"},
    "light": {"src": "Mint-Y-Purple", "map": {
        "#8c5dd9": ACCENT, "#6f34cf": "#7a35ab", "#303030": "#232629"}, "panel": "#dee0e2", "menu": "#eff0f1",
        "side": "#e3e5e7", "hover": "#d3d6d9", "text": "#232629"},
}
RGB_ACCENT = (re.compile(r"rgba\(\s*140,\s*93,\s*217"), "rgba(154, 79, 207")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def recolour(text, table):
    text = re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: table.get(m.group(0).lower(), m.group(0)), text)
    return RGB_ACCENT[0].sub(RGB_ACCENT[1], text)


# ---- icons: Breeze's folders in our purple, everything else is inherited ------------------------------------------
def icons(share, variant):
    src = os.path.join(share, "icons", "breeze-dark" if variant == "dark" else "breeze")
    places = os.path.join(src, "places")
    if not os.path.isdir(places):
        return False
    out = os.path.join(share, "icons", NAMES[variant])
    shutil.rmtree(out, ignore_errors=True)
    dirs = []
    for size in sorted(os.listdir(places)):
        there = os.path.join(places, size)
        for name in sorted(os.listdir(there)):
            # Breeze draws the Desktop folder as a small Plasma screen; a folder fits the other desktops
            path = os.path.join(there, "folder-desktop.svg" if name == "user-desktop.svg" else name)
            if not name.endswith(".svg") or not os.path.exists(path):
                continue
            with open(os.path.realpath(path), encoding="utf-8") as f:
                svg = f.read()
            new = re.sub("(?i)#3daee9", ACCENT, svg)
            if new == svg:
                continue
            write(os.path.join(out, "places", size, name), new)
            if "places/" + size not in dirs:
                dirs.append("places/" + size)
    lines = ["[Icon Theme]", "Name=" + NAMES[variant], "Comment=Breeze icons with PuzzleOS folders",
             "Inherits=" + ("breeze-dark,breeze,hicolor" if variant == "dark" else "breeze,hicolor"),
             "Directories=" + ",".join(dirs), ""]
    for d in dirs:
        m = re.fullmatch(r"places/(\d+)(?:@(\d)x)?", d)
        size, scale = int(m.group(1)) if m else 48, m.group(2) if m else None
        lines += ["[%s]" % d, "Context=Places", "Size=%d" % size]
        if scale:
            lines += ["Scale=" + scale, "Type=Fixed", ""]
        elif size >= 48:
            lines += ["Type=Scalable", "MinSize=48", "MaxSize=256", ""]
        else:
            lines += ["Type=Fixed", ""]
    write(os.path.join(out, "index.theme"), "\n".join(lines))
    return True


# ---- GTK: adw-gtk3 with our colours ------------------------------------------------------------------------------
def defines(variant):
    c = COLOURS[variant]
    out = ["@define-color accent_bg_color %s;" % ACCENT, "@define-color accent_fg_color #ffffff;",
           "@define-color accent_color %s;" % c["accent_text"]]
    for part in ("window", "view", "headerbar", "sidebar", "popover", "dialog"):
        for kind in ("bg", "fg"):
            out.append("@define-color %s_%s_color %s;" % (part, kind, c["%s_%s" % (part, kind)]))
    out += ["@define-color headerbar_backdrop_color %s;" % c["headerbar_bg"],
            "@define-color sidebar_backdrop_color %s;" % c["sidebar_bg"],
            "@define-color headerbar_shade_color transparent;", "@define-color sidebar_border_color transparent;",
            "@define-color panel_bg_color %s;" % CINNAMON[variant]["panel"], "@define-color panel_fg_color %s;" % c["window_fg"]]
    return "\n".join(out) + "\n"


def variables(variant):
    """The same for libadwaita (GNOME's newer programs), which reads CSS variables."""
    c = COLOURS[variant]
    out = ["--accent-bg-color: %s;" % ACCENT, "--accent-fg-color: #ffffff;", "--accent-color: %s;" % c["accent_text"]]
    for part in ("window", "view", "headerbar", "sidebar", "popover", "dialog"):
        for kind in ("bg", "fg"):
            out.append("--%s-%s-color: %s;" % (part, kind, c["%s_%s" % (part, kind)]))
    out += ["--headerbar-backdrop-color: %s;" % c["headerbar_bg"], "--sidebar-backdrop-color: %s;" % c["sidebar_bg"],
            "--secondary-sidebar-bg-color: %s;" % c["window_bg"]]
    return ":root {\n    " + "\n    ".join(out) + "\n  }"


def gtk(share, variant):
    base = "adw-gtk3-dark" if variant == "dark" else "adw-gtk3"
    if not os.path.isfile(os.path.join(share, "themes", base, "gtk-3.0", "gtk.css")):
        return False
    out = os.path.join(share, "themes", NAMES[variant])
    css = '@import url("../../%s/gtk-3.0/gtk.css");\n%s' % (base, defines(variant))
    css += "headerbar, .titlebar { border-bottom-width: 0; box-shadow: none; }\n"
    write(os.path.join(out, "gtk-3.0", "gtk.css"), css)
    write(os.path.join(out, "gtk-3.0", "gtk-dark.css"), '@import url("gtk.css");\n')
    write(os.path.join(out, "gtk-4.0", "gtk.css"),
          '@import url("../../%s/gtk-4.0/gtk.css");\n%s%s\n' % (base, defines(variant), variables(variant)))
    # what ~/.config/gtk-4.0/gtk.css imports on GNOME; only while the dark style is on
    scheme = "dark" if variant == "dark" else "light"
    write(os.path.join(out, "gtk-4.0", "puzzleos.css"),
          "@media (prefers-color-scheme: %s) {\n  %s\n}\n" % (scheme, variables(variant)))
    write(os.path.join(out, "index.theme"),
          "[Desktop Entry]\nType=X-GNOME-Metatheme\nName=%s\n\n[X-GNOME-Metatheme]\nGtkTheme=%s\nIconTheme=%s\n"
          % (NAMES[variant], NAMES[variant], NAMES[variant]))
    return True


# ---- Cinnamon's panel and menu -----------------------------------------------------------------------------------
def cinnamon_css(spec):
    return """
/* PuzzleOS: one solid bar, no lines; a running program is shown by its background */
.panel-top, .panel-bottom, .panel-left, .panel-right { background-color: %(panel)s; box-shadow: none; border: none; color: %(text)s; }
#panel { color: %(text)s; font-weight: normal; }
.grouped-window-list-item-box, .grouped-window-list-item-box:hover, .grouped-window-list-item-box:focus,
.grouped-window-list-item-box:active, .grouped-window-list-item-box:checked { border-width: 0; border-radius: 6px; }
.grouped-window-list-item-box:hover, .grouped-window-list-item-box:focus,
.grouped-window-list-item-box:active, .grouped-window-list-item-box:checked { background-color: %(hover)s; color: %(text)s; }
.menu { background-color: %(menu)s; border-radius: 10px; }
.appmenu-sidebar { background-color: %(side)s; }
.appmenu-category-button-selected { background-color: %(accent)s; color: #ffffff; }
.appmenu-application-button-selected { background-color: %(hover)s; color: %(text)s; }
""" % dict(spec, accent=ACCENT)


def cinnamon(share, variant):
    spec = CINNAMON[variant]
    src = os.path.join(share, "themes", spec["src"], "cinnamon")
    if not os.path.isfile(os.path.join(src, "cinnamon.css")):
        return False
    out = os.path.join(share, "themes", NAMES[variant], "cinnamon")
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("thumbnail.png"))
    for folder, _, files in os.walk(out):
        for name in files:
            if name.endswith((".css", ".svg")):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                text = recolour(text, spec["map"])
                if name == "cinnamon.css":
                    text += cinnamon_css(spec)
                write(path, text)
    return True


# ---- xfwm4 frames: flat title bar in the bar's grey, drawn here ----------------------------------------------------
TITLE_H, BUTTON_W, RADIUS = 30, 30, 7


def xpm(name, rows, colours):
    """rows: lists of keys of colours; None is transparent."""
    keys = sorted({c for r in rows for c in r}, key=str)
    chars = {k: " .+@#$%&*=-;"[i] for i, k in enumerate(keys)}
    out = ["/* XPM */", "static char * %s[] = {" % name.replace("-", "_"),
           '"%d %d %d 1",' % (len(rows[0]), len(rows), len(keys))]
    out += ['"%s c %s",' % (chars[k], colours[k] if k is not None else "None") for k in keys]
    out += ['"%s",' % "".join(chars[c] for c in r) for r in rows]
    return "\n".join(out)[:-1] + "};\n"


def line(rows, a, b, key):
    (x0, y0), (x1, y1) = a, b
    n = max(abs(x1 - x0), abs(y1 - y0))
    for i in range(n + 1):
        x, y = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
        rows[y][x] = key
        rows[y][x + 1] = key


def button(kind, back):
    rows = [["bg"] * BUTTON_W for _ in range(TITLE_H)]
    if back:
        for y in range(4, 26):
            for x in range(4, 26):
                if (x - 14.5) ** 2 + (y - 14.5) ** 2 <= 121:
                    rows[y][x] = "back"
    if kind == "close":
        line(rows, (10, 11), (18, 19), "fg"), line(rows, (18, 11), (10, 19), "fg")
    elif kind == "hide":
        line(rows, (9, 13), (14, 18), "fg"), line(rows, (14, 18), (19, 13), "fg")
    elif kind == "maximize":
        line(rows, (9, 17), (14, 12), "fg"), line(rows, (14, 12), (19, 17), "fg")
    elif kind == "maximize-toggled":
        for a, b in (((9, 15), (14, 10)), ((14, 10), (19, 15)), ((19, 15), (14, 20)), ((14, 20), (9, 15))):
            line(rows, a, b, "fg")
    elif kind == "menu":
        for y in (11, 15, 19):
            line(rows, (9, y), (19, y), "fg")
    elif kind == "shade":
        line(rows, (9, 11), (19, 11), "fg"), line(rows, (9, 19), (14, 14), "fg"), line(rows, (14, 14), (19, 19), "fg")
    else:                                                      # stick
        for y in range(13, 18):
            for x in range(12, 18):
                rows[y][x] = "fg"
    return rows


def xfwm4(share, variant):
    c = COLOURS[variant]
    out = os.path.join(share, "themes", NAMES[variant], "xfwm4")
    bar = c["headerbar_bg"]
    states = {"active": c["headerbar_fg"], "inactive": "#a1a9b1" if variant == "dark" else "#7f8c8d"}

    def save(name, rows, colours):
        write(os.path.join(out, name + ".xpm"), xpm(name, rows, colours))

    for state, fg in states.items():
        colours = {"bg": bar, "fg": fg}
        for i in range(1, 6):
            save("title-%d-%s" % (i, state), [["bg"] * 4 for _ in range(TITLE_H)], colours)
        corner = [["bg" if x >= RADIUS or y >= RADIUS or (x - RADIUS + .5) ** 2 + (y - RADIUS + .5) ** 2 <= RADIUS ** 2
                   else None for x in range(RADIUS)] for y in range(TITLE_H)]
        save("top-left-" + state, corner, colours)
        save("top-right-" + state, [r[::-1] for r in corner], colours)
        for name, w, h in (("left", 2, 4), ("right", 2, 4), ("bottom", 4, 2), ("bottom-left", 2, 2), ("bottom-right", 2, 2)):
            save("%s-%s" % (name, state), [["bg"] * w for _ in range(h)], colours)
    for kind in ("close", "hide", "maximize", "maximize-toggled", "menu", "shade", "shade-toggled", "stick",
                 "stick-toggled"):
        for state in ("active", "inactive", "prelight", "pressed"):
            fg = states["inactive" if state == "inactive" else "active"]
            back = None
            if state in ("prelight", "pressed"):
                back = "#da4453" if kind == "close" else ("#454b52" if variant == "dark" else "#c4c8cc")
                if kind == "close":
                    fg = "#ffffff"
            save("%s-%s" % (kind, state), button(kind.replace("-toggled", "") if kind != "maximize-toggled" else kind,
                                                 back), {"bg": bar, "fg": fg, "back": back})
    write(os.path.join(out, "themerc"), "\n".join((
        "active_text_color=" + states["active"], "inactive_text_color=" + states["inactive"],
        "title_alignment=center", "full_width_title=true", "title_shadow_active=false", "title_shadow_inactive=false",
        "button_offset=4", "button_spacing=2", "maximized_offset=0", "title_horizontal_offset=0",
        "title_vertical_offset_active=0", "title_vertical_offset_inactive=0", "")))
    return True


SOURCES = {
    "icons": "The folder icons are Breeze Icons (KDE) in another colour: LGPL-2.1-or-later and LGPL-3.0-or-later,\n"
             "some artwork CC-BY-SA-4.0. Licence texts: /usr/share/licenses/breeze-icon-theme/.\n",
    "themes": "cinnamon/ is Mint-Y (Linux Mint) in other colours: GPL-3.0-or-later, /usr/share/licenses/mint-y-theme/.\n"
              "gtk-3.0/ and gtk-4.0/ import adw-gtk3 (LGPL-2.1-only). xfwm4/ is PuzzleOS's own, Apache-2.0.\n",
}


def main(root="/"):
    share = os.path.join(root, "usr/share")
    made = []
    for variant in ("dark", "light"):
        for part, fn in (("icons", icons), ("gtk", gtk), ("cinnamon", cinnamon), ("xfwm4", xfwm4)):
            if fn(share, variant):
                made.append("%s %s" % (part, variant))
        for kind, text in SOURCES.items():
            if os.path.isdir(os.path.join(share, kind, NAMES[variant])):
                write(os.path.join(share, kind, NAMES[variant], "SOURCES"), "Made by PuzzleOS (themes.py).\n" + text)
    print("puzzleos themes: " + (", ".join(made) or "nothing"))


if __name__ == "__main__":
    main(*sys.argv[1:2])
