"""`puzzle changes`: what is different between two systems on this disk, from the files that are on it. No root, offline."""
import concurrent.futures
import datetime
import json
import os
import re
import shutil
import textwrap

from . import consts as C
from . import host as H
from . import puzzles as Z
from . import store
from .cmds import Args
from .errors import PzError

T = {
    "description": "Show what is different between two systems on this disk. Changes nothing.",
    "help_which": "two numbers from 'puzzle changes list' (from, to); one number compares it with the running system",
    "help_next": "compare the running system with the one waiting for the next start",
    "help_all": "also list every package by its name",
    "help_json": "output for scripts",
    "no_ostree": "cannot read the systems on this disk (this works on an installed PuzzleOS)",
    "one_system": "There is only one version of the system on this computer: nothing to compare it with.",
    "same_next": "The system that starts next is the same version as the running one (%s): nothing changes then.",
    "same_version": "Systems %s and %s are the same version (%s): there is nothing different.",
    "no_next": "Nothing is waiting for the next start.",
    "no_number": "there is no system %s; see: puzzle changes list",
    "same": "That is the same system twice; see: puzzle changes list",
    "too_many": "give at most two numbers, or --next (try --help)",
    "no_running": "cannot tell which system is running",
    "unreadable": "cannot read the package list of %s, so nothing can be said about it",
    "head_update": "since the update of %s (%s -> %s)",
    "head_next": "the update of %s waiting for the next start (%s -> %s)",
    "head_plain": "from %s to %s",
    "head_start": "the next start, compared with the running system (%s -> %s)",
    "same_label": "note: both have the same version number, but they are two different builds",
    "other_next": "the next start uses a different system: puzzle changes --next",
    "other_puzzle": "note: these are two different systems (puzzles), not two versions of one",
    "today": "today",
    "yesterday": "yesterday",
    "kernel": "kernel",
    "browser": "browser",
    "graphics": "graphics",
    "sound": "sound",
    "network": "network",
    "desktop": "desktop",
    "ours": "our programs",
    "security": "security",
    "added": "added",
    "removed": "removed",
    "no_change": "no change",
    "none": "none",
    "new": "%s %s (new)",
    "gone": "%s removed",
    "moved": "%s %s -> %s",
    "moved_older": "%s %s -> %s (older)",
    "parts": "%s %s (parts changed)",
    "ours_new": "%s (new)",
    "ours_gone": "%s (removed)",
    "ours_changed": "%s changed",
    "cve_one": "the change notes name 1 security hole (CVE): --all",
    "cve_many": "the change notes name %d security holes (CVE): --all",
    "cve_one_all": "the change notes name 1 security hole (CVE), listed below",
    "cve_many_all": "the change notes name %d security holes (CVE), listed below",
    "program_one": "1 program: %s",
    "program_many": "%d programs: %s",
    "and_more": "%s and %d more",
    "rest_one": "and 1 smaller part",
    "rest_many": "and %d smaller parts",
    "rest_none": "no other packages changed",
    "show_all": ": --all",
    "bad_lines": "note: %d entries of the package lists could not be read",
    "flatpak": "not in this list: apps from Flathub, such as Firefox (see: flatpak history)",
    "weird": "acting weird? unstick",
    "waiting": "an update is waiting for the next start: puzzle changes --next",
    "packages": "packages:",
    "cves": "security holes named in the change notes:",
    "running": "running",
    "next": "next start",
    "kept": "kept",
    "puzzle": "puzzle %s",
    "notice_is_on": "The notice after an update is on. Turn it off: puzzle changes notice off",
    "notice_is_off": "The notice after an update is off. Turn it on: puzzle changes notice on",
    "notice_no_root": "the notice is a setting of your account: run this without sudo",
    "notice_title": "PuzzleOS was updated",
    "notice_body": "Changed: %s. To see what: puzzle changes",
}

# group: (name, packages that carry the version, all packages that belong to it)
GROUPS = (
    ("kernel", (
        ("Linux", ("kernel-core", "kernel"), r"kernel(-core|-modules[a-z-]*|-uki[a-z-]*)?"),
        ("boot loader", ("grub2-common", "shim-x64"), r"grub2-.*|shim-.*"),
        ("firmware", ("linux-firmware",), r"linux-firmware.*|amd-ucode-firmware|microcode_ctl"))),
    ("desktop", (
        ("login screen", ("plasma-login-manager", "sddm", "gdm", "lightdm", "greetd"),
         r"plasma-login.*|sddm.*|gdm|lightdm.*|greetd.*"),
        ("KDE Plasma", ("plasma-workspace", "plasma-desktop"), r"plasma-(?!login).*|kwin.*|kscreen.*|powerdevil.*"),
        ("KDE libraries", ("kf6-kcoreaddons",), r"kf6-.*"),
        ("Qt", ("qt6-qtbase",), r"qt6-.*"),
        ("GNOME", ("gnome-shell",), r"gnome-shell.*|mutter.*"),
        ("Cinnamon", ("cinnamon",), r"cinnamon.*|muffin.*"),
        ("Xfce", ("xfce4-session",), r"xfce4-.*|xfwm4.*"),
        ("COSMIC", ("cosmic-comp", "cosmic-session"), r"cosmic-.*"),
        ("Sway", ("sway",), r"sway.*"),
        ("niri", ("niri",), r"niri"))),
    ("browser", (
        ("Firefox", ("firefox",), r"firefox.*"),
        ("Chromium", ("chromium",), r"chromium.*"),
        ("Chrome", ("google-chrome-stable",), r"google-chrome-.*"),
        ("Brave", ("brave-browser",), r"brave-.*"),
        ("Vivaldi", ("vivaldi-stable",), r"vivaldi-.*"),
        ("LibreWolf", ("librewolf",), r"librewolf.*"),
        ("Falkon", ("falkon",), r"falkon.*"),
        ("GNOME Web", ("epiphany",), r"epiphany.*"))),
    ("graphics", (
        ("Mesa", ("mesa-dri-drivers",), r"mesa-.*"),
        ("NVIDIA driver", ("xorg-x11-drv-nvidia", "nvidia-driver"),
         r"xorg-x11-drv-nvidia.*|a?kmod-nvidia.*|nvidia-(driver.*|modprobe|settings|persistenced)"),
        ("graphics firmware", ("amd-gpu-firmware", "intel-gpu-firmware", "nvidia-gpu-firmware"),
         r"(amd|intel|nvidia)-gpu-firmware"),
        ("Xwayland", ("xorg-x11-server-Xwayland",), r"xorg-x11-server-Xwayland.*"))),
    ("sound", (
        ("PipeWire", ("pipewire",), r"pipewire.*"),
        ("WirePlumber", ("wireplumber",), r"wireplumber.*"),
        ("ALSA", ("alsa-lib",), r"alsa-(lib|utils|ucm|plugins|firmware|tools).*"),
        ("sound firmware", ("alsa-sof-firmware",), r"(alsa-sof|intel-audio|cirrus-audio)-firmware"))),
    ("network", (
        ("NetworkManager", ("NetworkManager",), r"NetworkManager.*"),
        ("Wi-Fi", ("wpa_supplicant", "iwd"), r"wpa_supplicant|iwd"),
        ("network firmware", ("iwlwifi-mvm-firmware", "realtek-firmware", "atheros-firmware"),
         r"(iwl[a-z-]*|atheros|brcmfmac|realtek|mt7xxx|libertas|nxpwireless|tiwilink)-firmware"),
        ("Bluetooth", ("bluez",), r"bluez.*"),
        ("firewall", ("firewalld",), r"firewalld.*"))),
)

# our own programs are not packages: their files are compared (below /usr)
OURS = (
    ("Put", ("bin/put", "bin/put-gui", "lib/put", "libexec/put", "share/put")),
    ("Unstick", ("bin/unstick", "lib/unstick", "libexec/unstick")),
    ("flpkg", ("bin/flpkg",)),
    ("pry", ("bin/pry", "lib/pry")),
    ("Keep awake", ("bin/keep-awake",)),
    ("puzzle tools", ("bin/puzzle", "lib/puzzle", "share/puzzle") + tuple("bin/pz" + n for n in (
        "init ls cat add rm dump mk sw up back keep menu drop sync new ui").split())),
    ("Help Center", ("bin/puzzle-help", "share/puzzle-help")),
    ("Updates", ("bin/puzzle-updates", "share/puzzle-updates")),
    ("Quick Settings", ("share/plasma/plasmoids/org.puzzleos.quicksettings",)),
    ("DAV", ("share/plasma/plasmoids/org.puzzleos.dav", "libexec/puzzle-dav")),
    ("spare piece", ("lib/flshbos",)),    # not its payload: that is built anew for every version
    ("wallpaper and theme", ("share/plasma/look-and-feel/org.puzzleos.base", "share/plasma/desktoptheme/puzzleos",
              "share/plasma/wallpapers/org.puzzleos.facets.animated", "share/wallpapers/PuzzleOS-Facets")),
)

NOTIFY_GROUPS = ("kernel", "graphics", "desktop")
STATE = "/.local/state/puzzleos/changes.json"
OFF = "/.config/puzzleos/changes-notice-off"
QF = "%{NAME}\t%{EPOCHNUM}\t%{VERSION}\t%{RELEASE}\t%{ARCH}\t%{BUILDTIME}\n"
RE_PKG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]*")


def clean(s, n=60):
    s = "".join(c if c.isprintable() else "?" for c in str(s))
    return s if len(s) <= n else s[:n - 2] + ".."


# ---- the systems on the disk ---------------------------------------------------------------------------------------
def _read(host, path, limit=1 << 16):
    try:
        with open(host.path(path), encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""


def family(ref):
    """The image without transport, tag and digest: two versions of one system have the same."""
    ref = re.sub(r"^ostree-(unverified-registry|unverified-image|image-signed|remote-image:[^:]*):", "", ref)
    ref = re.sub(r"^(docker://|registry:)", "", ref).split("@")[0]
    return re.sub(r":[A-Za-z0-9_.-]+$", "", ref)


def _label(host, d):
    r = host.run([C.OSTREE, "show", "--repo=" + host.path(C.SYSROOT + "/ostree/repo"),
                  "--print-metadata-key=ostree.container.image-config", d["checksum"]])
    m = re.search(r'"org\.opencontainers\.image\.version":"([^"\\]{1,60})"', r.out.replace('\\"', '"')) if r.rc == 0 else None
    if m:
        return clean(m.group(1))
    m = re.search(r"^OSTREE_VERSION=['\"]?([^'\"\n]{1,60})", _read(host, d["dir"] + "/usr/lib/os-release"), re.M)
    return clean(m.group(1)) if m else d["checksum"][:8]


def systems(host):
    """In boot order, numbered from 1."""
    r = host.run([C.OSTREE, "admin", "status", "--json"])
    try:
        raw = json.loads(r.out)["deployments"] if r.rc == 0 else None
        raw = [d for d in raw if re.fullmatch(r"[0-9a-f]{64}", d["checksum"])
               and re.fullmatch(r"[A-Za-z0-9_.-]+", d["stateroot"])]
    except (ValueError, KeyError, TypeError):
        raw = []
    if not raw:
        raise PzError(T["no_ostree"], 4)
    infos = Z.load_all(host)
    out = []
    for n, d in enumerate(raw, 1):
        path = "%s/ostree/deploy/%s/deploy/%s.%d" % (C.SYSROOT, d["stateroot"], d["checksum"], int(d.get("serial") or 0))
        m = re.search(r"^(?:container-image-reference|refspec|baserefspec)=(.*)$", _read(host, path + ".origin"), re.M)
        fam = family(m.group(1).strip()) if m else ""
        try:
            arrived = os.stat(host.path(path)).st_mtime
        except OSError:
            arrived = 0
        puzzle = next((k for k, i in infos.items() if family("containers-storage:" + i["ref"]) == fam), None)
        e = {"number": n, "checksum": d["checksum"], "booted": bool(d.get("booted")), "staged": bool(d.get("staged")),
             "pinned": bool(d.get("pinned")), "dir": path, "family": fam, "arrived": arrived, "puzzle": puzzle}
        e["version"] = _label(host, e)
        out.append(e)
    return out


def booted_of(deps):
    return next((d for d in deps if d["booted"]), None)


def next_of(deps):
    return deps[0] if deps and not deps[0]["booted"] else None


def before(deps, b):
    """The system that was there before the running one: same puzzle, arrived last before it; else the next in line."""
    rest = [d for d in deps if not d["staged"] and d["checksum"] != b["checksum"]]
    same = [d for d in rest if d["family"] == b["family"]]
    older = [d for d in same if d["arrived"] < b["arrived"]]
    if older:
        return max(older, key=lambda d: d["arrived"])
    pool = same or rest
    after = [d for d in pool if d["number"] > b["number"]]
    return after[0] if after else pool[-1] if pool else None


# ---- package data ---------------------------------------------------------------------------------------------------
def _segments(a, b):
    x, y = re.findall(r"~|\^|[0-9]+|[A-Za-z]+", a), re.findall(r"~|\^|[0-9]+|[A-Za-z]+", b)
    while x or y:
        s, t = x.pop(0) if x else "", y.pop(0) if y else ""
        if s == t:
            continue
        if "~" in (s, t):
            return -1 if s == "~" else 1
        if "^" in (s, t):
            return -1 if not s or (t and s == "^") else 1
        if not s or not t:
            return 1 if s else -1
        if s.isdigit() != t.isdigit():
            return 1 if s.isdigit() else -1
        if s.isdigit():
            s, t = int(s), int(t)
        if s != t:
            return 1 if s > t else -1
    return 0


def evr_cmp(a, b):
    return (a[0] > b[0]) - (a[0] < b[0]) or _segments(a[1], b[1]) or _segments(a[2], b[2])


def newest(versions):
    best = None
    for v in versions:
        if best is None or evr_cmp(v, best) > 0:
            best = v
    return best


def _dbpath(host, d):
    for sub in ("/usr/share/rpm", "/usr/lib/sysimage/rpm"):
        p = host.path(d["dir"] + sub)
        if os.path.isdir(p):
            return p
    return None


def _rpm(host, d, args):
    p = _dbpath(host, d)
    if not p:
        return None
    r = host.run([C.RPM, "--dbpath", p, "--nosignature", "--nodigest"] + args, timeout=60)
    return r.out if r.rc == 0 else None


def packages(host, d):
    """({name: {(epoch, version, release, arch)}}, {name: build time}, unreadable lines). Raises without a usable list."""
    out, built, bad = {}, {}, 0
    text = _rpm(host, d, ["-qa", "--qf", QF])
    for line in (text or "").split("\n"):
        if not line:
            continue
        f = line.split("\t")
        if len(f) != 6 or not f[0] or not f[1].isdigit() or not f[2]:
            bad += 1
        elif f[0] != "gpg-pubkey":
            out.setdefault(f[0], set()).add((int(f[1]), f[2], f[3], f[4]))
            if f[5].isdigit():
                built[f[0]] = max(built.get(f[0], 0), int(f[5]))
    if not out:
        raise PzError(T["unreadable"] % d["version"], 4)
    return out, built, bad


def _short(v, other=None):
    ver, rel = v[1], re.sub(r"\.fc[0-9]+", "", v[2])
    if other is not None and v[0] != other[0]:
        ver = "%d:%s" % (v[0], ver)
    elif other is not None and ver == other[1]:
        ver = "%s-%s" % (ver, v[2] if rel == re.sub(r"\.fc[0-9]+", "", other[2]) else rel)
    return clean(ver)


def thing(name, heads, pattern, old, new):
    """None: not installed. Else ({change or None}, its package names)."""
    head = next((h for h in heads if h in old or h in new), None)
    if not head:
        return None
    members = {n for n in set(old) | set(new) if re.fullmatch(pattern, n)}
    a, b = newest(old.get(head, ())), newest(new.get(head, ()))
    if a is None:
        c = {"name": name, "old": None, "new": _short(b)}
    elif b is None:
        c = {"name": name, "old": _short(a), "new": None}
    elif evr_cmp(a, b):
        c = {"name": name, "old": _short(a, b), "new": _short(b, a), "older": evr_cmp(a, b) > 0}
    elif any(old.get(n) != new.get(n) for n in members):
        c = {"name": name, "old": _short(b), "new": _short(b), "parts": True}
    else:
        c = None
    return c, members


def cves(host, b, old, new, built):
    """CVE numbers in change notes written after the replaced package was built (its own notes are often trimmed)."""
    names = sorted(n for n in set(old) & set(new) if old[n] != new[n] and n in built and RE_PKG.fullmatch(n)
                   and evr_cmp(newest(new[n]), newest(old[n])) > 0)
    text = _rpm(host, b, ["-q", "--qf", "\x02%{NAME}\n[%{CHANGELOGTIME}\x01%{CHANGELOGTEXT}\x03]"] + names) if names else None
    out = {}
    for block in (text or "").split("\x02")[1:]:
        n, _, body = block.partition("\n")
        for entry in body.split("\x03"):
            stamp, _, note = entry.partition("\x01")
            if n in names and stamp.isdigit() and int(stamp) > built[n] + 86400:
                for c in re.findall(r"\bCVE-[0-9]{4}-[0-9]{4,7}\b", note):
                    if n not in out.setdefault(c, []):
                        out[c].append(n)
    return out


# ---- files ----------------------------------------------------------------------------------------------------------
def _files(host, d, rels):
    out = {}
    for rel in rels:
        top = host.path("%s/usr/%s" % (d["dir"], rel))
        if os.path.isdir(top):
            walk = [os.path.join(r, f) for r, dirs, fs in os.walk(top)
                    if os.path.basename(r) not in ("__pycache__", "payload") for f in fs]
        else:
            walk = [top] if os.path.lexists(top) else []
        for p in walk:
            key = rel + p[len(top):]
            if os.path.islink(p):
                out[key] = os.readlink(p)
            elif not p.endswith(".pyc"):
                with open(p, "rb") as f:
                    out[key] = f.read(8 << 20)
    return out


def ours(host, a, b):
    out, known = [], False
    for name, rels in OURS:
        try:
            x, y = _files(host, a, rels), _files(host, b, rels)
        except OSError:
            continue
        known = known or bool(x or y)
        if x != y:
            out.append({"name": name, "state": "new" if not x else "removed" if not y else "changed"})
    return out if known else None


def programs(host, d):
    """{file: name} of the programs in the menu, None if that cannot be read."""
    top = host.path(d["dir"] + "/usr/share/applications")
    try:
        names = os.listdir(top)
    except OSError:
        return None
    out = {}
    for n in names:
        if not n.endswith(".desktop"):
            continue
        entry, inside = {}, False
        for line in _read(host, "%s/usr/share/applications/%s" % (d["dir"], n)).split("\n"):
            if line.startswith("["):
                inside = line.strip() == "[Desktop Entry]"
            elif inside and "=" in line:
                k, v = line.split("=", 1)
                entry.setdefault(k.strip(), v.strip())
        if entry.get("Type") == "Application" and entry.get("Name") and \
                "true" not in (entry.get("NoDisplay"), entry.get("Hidden")):
            out[n] = clean(entry["Name"], 40)
    return out


# ---- the comparison ---------------------------------------------------------------------------------------------------
def compare(host, a, b):
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        (old, built, bad1), (new, _, bad2) = pool.map(lambda d: packages(host, d), (a, b))
    differs = {n for n in set(old) | set(new) if old.get(n) != new.get(n)}
    groups, claimed = {}, set()
    for group, things in GROUPS:
        for name, heads, pattern in things:
            t = thing(name, heads, pattern, old, new)
            if t:
                changes = groups.setdefault(group, [])
                claimed |= t[1]
                if t[0]:
                    changes.append(t[0])
    res = {"groups": groups, "other_parts": len(differs - claimed), "unreadable": bad1 + bad2,
           "flatpak": "flatpak" in new, "our_programs": ours(host, a, b), "security": cves(host, b, old, new, built),
           "programs": None, "packages": []}
    x, y = programs(host, a), programs(host, b)
    if x is not None and y is not None:
        # by name, so a program whose menu file was only renamed is neither
        res["programs"] = {"added": sorted({y[k] for k in set(y) - set(x)} - set(x.values())),
                           "removed": sorted({x[k] for k in set(x) - set(y)} - set(y.values()))}
    for n in sorted(differs):
        was, now = _full(old.get(n)), _full(new.get(n))
        if was == now:    # only the architectures differ
            was, now = _full(old.get(n), True), _full(new.get(n), True)
        res["packages"].append({"name": clean(n), "old": was, "new": now})
    return res


def _full(versions, arch=False):
    if not versions:
        return None
    return ", ".join(sorted({clean("%s%s-%s%s" % ("%d:" % e if e else "", v, r, "." + a if arch else ""))
                             for e, v, r, a in versions}))


# ---- text -------------------------------------------------------------------------------------------------------------
def when(t, now=None):
    d, now = datetime.datetime.fromtimestamp(t), now or datetime.datetime.now()
    days = (now.date() - d.date()).days
    day = T["today"] if days == 0 else T["yesterday"] if days == 1 else d.strftime("%Y-%m-%d")
    return "%s %s" % (day, d.strftime("%H:%M"))


def _change(c, group):
    name = "" if group == "kernel" and c["name"] == "Linux" else c["name"]
    if c["old"] is None:
        s = T["new"] % (name, c["new"])
    elif c["new"] is None:
        s = T["gone"] % (name or "Linux")
    elif c.get("parts"):
        s = T["parts"] % (name, c["new"])
    else:
        s = T["moved_older" if c.get("older") else "moved"] % (name, c["old"], c["new"])
    return s.strip()


def columns(host):
    """The width to wrap at: the terminal's, up to 96. Into a pipe or a file always 96."""
    try:
        if host.out.isatty():
            return max(24, min(shutil.get_terminal_size().columns, 96))
    except (AttributeError, ValueError, OSError):
        pass
    return 96


def _wrap(text, width, first="", later="  "):
    return textwrap.wrap(text, width, initial_indent=first, subsequent_indent=later, break_long_words=False,
                         break_on_hyphens=False) or [first]


def _line(label, items, width):
    """One group: the items behind the label (under it on a narrow terminal)."""
    pad = 16 if width >= 50 else 4
    lines, cur = [], ""
    for i in items:
        if cur and len(cur) + len(i) + 2 > width - pad - 2:
            lines.append(cur + ",")
            cur = i
        else:
            cur = cur + ", " + i if cur else i
    lines.append(cur)
    lines = [part for s in lines for part in _wrap(s, width - pad, later="")]
    if pad == 4:
        return ["  " + label] + ["    " + s for s in lines]
    return ["  %-14s%s" % (label if n == 0 else "", s) for n, s in enumerate(lines)]


def _programs(names, everything):
    """The items of an added or removed line."""
    if not names:
        return [T["none"]]
    shown = names if everything else names[:4]
    items = [T["program_one"] % shown[0] if len(names) == 1 else T["program_many"] % (len(names), shown[0])] + shown[1:]
    if len(names) > len(shown):
        items = [T["and_more"] % (", ".join(items), len(names) - len(shown))]
    return items


def render(res, head, everything, width=96, notes=(), tail=None):
    out = _wrap(head, width)
    for note in notes:
        out += _wrap(note, width, "  ", "    ")
    for group, _ in GROUPS:
        if group in res["groups"]:
            out += _line(T[group], [_change(c, group) for c in res["groups"][group]] or [T["no_change"]], width)
    if res["our_programs"] is not None:
        out += _line(T["ours"], [T["ours_" + {"new": "new", "removed": "gone", "changed": "changed"}[o["state"]]] % o["name"]
                                 for o in res["our_programs"]] or [T["no_change"]], width)
    n = len(res["security"])
    if n:
        key = ("cve_one" if n == 1 else "cve_many") + ("_all" if everything else "")
        out += _line(T["security"], [T[key] % n if n > 1 else T[key]], width)
    if res["programs"] is not None:
        for k in ("added", "removed"):
            out += _line(T[k], _programs(res["programs"][k], everything), width)
    n = res["other_parts"]
    rest = T["rest_none"] if not n else T["rest_one"] if n == 1 else T["rest_many"] % n
    foot = [rest + (T["show_all"] if n and not everything else "")]
    if res["unreadable"]:
        foot.append(T["bad_lines"] % res["unreadable"])
    if res["flatpak"]:
        foot.append(T["flatpak"])
    foot.append(T["weird"])
    for f in foot:
        out += _wrap(f, width, "  ", "    ")
    if everything:    # one entry per line, never wrapped: for searching
        if res["security"]:
            out.append(T["cves"])
            out += ["  %s  %s" % (c, clean(", ".join(p), 90)) for c, p in sorted(res["security"].items())]
        out.append(T["packages"])
        for p in res["packages"]:
            if p["old"] is None:
                out.append("  + %s %s" % (p["name"], p["new"]))
            elif p["new"] is None:
                out.append("  - %s %s" % (p["name"], p["old"]))
            else:
                out.append("  %s %s -> %s" % (p["name"], p["old"], p["new"]))
    if tail:
        out += _wrap(tail, width)
    return out


def public(d):
    return {k: d[k] for k in ("number", "version", "booted", "staged", "pinned", "puzzle", "checksum")} \
        | {"arrived": int(d["arrived"])}


# ---- the notice -------------------------------------------------------------------------------------------------------
def _home(host):
    h = os.environ.get("HOME", "")
    return h if h.startswith("/") and h != "/" else None


def _write(host, path, text):
    os.makedirs(os.path.dirname(host.path(path)), exist_ok=True)
    store.write_atomic(host.path(path), text)


def notice(host):
    """At login: says once per system version that an update changed something big. Quiet about every problem."""
    home = _home(host)
    if not home or host.is_root and not host.rootless or os.path.exists(host.path(home + OFF)):
        return 0
    try:
        deps = systems(host)
        b = booted_of(deps)
        state = store.load_json(host, home + STATE) or {}
        told = [c for c in state.get("told", []) if isinstance(c, str)] if isinstance(state.get("told"), list) else []
        if not b or b["checksum"] in told:
            return 0
        a = before(deps, b)
        changed = []
        updated = a and a["family"] == b["family"] and a["arrived"] < b["arrived"] and not any(
            d["arrived"] > b["arrived"] for d in deps if d["family"] == b["family"] and not d["staged"])
        if updated:
            groups = compare(host, a, b)["groups"]
            changed = [T[g] for g in NOTIFY_GROUPS
                       if any(not c.get("older") and (g != "kernel" or c["name"] == "Linux") for c in groups.get(g, []))]
        if changed:
            _write(host, home + STATE, json.dumps({"told": told[-30:]}) + "\n")    # or it would be told at every login
            r = host.run([C.NOTIFY, "-a", "PuzzleOS", "-i", "puzzle-help", T["notice_title"],
                          T["notice_body"] % ", ".join(changed)])
            if r.rc != 0:
                return 0
        _write(host, home + STATE, json.dumps({"told": (told + [b["checksum"]])[-30:]}) + "\n")
    except (PzError, OSError):
        pass
    return 0


def switch(host, argv):
    if host.is_root and not host.rootless:
        raise PzError(T["notice_no_root"], 2)
    home = _home(host)
    if not home or argv not in ([], ["on"], ["off"]):
        raise PzError("puzzle changes notice [on|off]", 2)
    if argv == ["off"]:
        _write(host, home + OFF, "")
    elif argv == ["on"] and os.path.exists(host.path(home + OFF)):
        os.unlink(host.path(home + OFF))
    host.say(T["notice_is_off" if os.path.exists(host.path(home + OFF)) else "notice_is_on"])
    return 0


# ---- the command ------------------------------------------------------------------------------------------------------
def runner(rootless):
    """rpm and notify-send are for this command only; the other pz commands may not run them."""
    return H.RealRunner(rootless, allowed=(C.OSTREE, C.RPM, C.NOTIFY))


def is_update(d, b):
    """d starts next and is newer: an update, not a rollback or another system."""
    return d["family"] == b["family"] and (d["staged"] or d["arrived"] > b["arrived"])


def waiting(deps, b):
    n = next_of(deps)
    if not n or not b or n["checksum"] == b["checksum"]:
        return None
    return T["waiting" if is_update(n, b) else "other_next"]


def main(host, argv):
    try:
        code = command(host, argv)
        host.out.flush()
        return code
    except BrokenPipeError:    # the reader is gone (| head): say nothing more, also not at exit
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, host.out.fileno())
        os.close(null)
        return 0


def command(host, argv):
    if type(host.runner) is H.RealRunner:
        host.runner = runner(host.rootless)
    if argv[:1] == ["_notice"]:
        return notice(host)
    if argv[:1] == ["notice"]:
        return switch(host, argv[1:])
    p = Args("puzzle changes", description=T["description"],
             usage="puzzle changes [--next | FROM [TO]] [--all] [--json]\n       puzzle changes list\n"
                   "       puzzle changes notice [on|off]")
    p.add_argument("which", nargs="*", metavar="NUMBER", help=T["help_which"])
    p.add_argument("--next", action="store_true", help=T["help_next"])
    p.add_argument("--all", action="store_true", help=T["help_all"])
    p.add_argument("--json", action="store_true", help=T["help_json"])
    o = p.parse_args(argv)
    deps = systems(host)
    if o.which == ["list"]:
        return listing(host, deps, o.json)

    def pick(text):
        d = next((d for d in deps if str(d["number"]) == text), None)
        if not d:
            raise PzError(T["no_number"] % clean(text, 20), 2)
        return d

    def nothing(text, more=None):
        if o.json:
            host.say(json.dumps({"ok": True, "nothing": text}))
        else:
            for t in (text, more):
                if t:
                    for line in _wrap(t, columns(host)):
                        host.say(line)
        return 0

    if len(o.which) > 2 or o.which and o.next:
        raise PzError(T["too_many"], 2)
    b = booted_of(deps)
    if len(o.which) < 2 and not b:
        raise PzError(T["no_running"], 4)
    if o.which:
        x, y = pick(o.which[0]), pick(o.which[1]) if len(o.which) == 2 else b
        if x is y:
            raise PzError(T["same"], 2)
        if x["checksum"] == y["checksum"]:
            return nothing(T["same_version"] % (x["number"], y["number"], x["version"]))
        head = T["head_plain"] % (x["version"], y["version"])
    elif o.next:
        x, y = b, next_of(deps)
        if not y:
            return nothing(T["no_next"])
        if x["checksum"] == y["checksum"]:
            return nothing(T["same_next"] % x["version"])
        if is_update(y, x):
            head = T["head_next"] % (when(y["arrived"]), x["version"], y["version"])
        else:
            head = T["head_start"] % (x["version"], y["version"])
    else:
        x, y = before(deps, b), b
        if not x:
            return nothing(T["one_system"], waiting(deps, b))
        if x["arrived"] < y["arrived"] and x["family"] == y["family"]:
            head = T["head_update"] % (when(y["arrived"]), x["version"], y["version"])
        else:
            head = T["head_plain"] % (x["version"], y["version"])
    res = compare(host, x, y)
    if o.json:
        if not o.all:
            del res["packages"]
        res.update({"ok": True, "from": public(x), "to": public(y)})
        host.say(json.dumps(res, indent=2, sort_keys=True))
        return 0
    notes = []
    if x["family"] != y["family"]:
        notes.append(T["other_puzzle"])
    elif x["version"] == y["version"]:
        notes.append(T["same_label"])
    tail = waiting(deps, b) if not o.which and not o.next else None
    for line in render(res, head, o.all, columns(host), notes, tail):
        host.say(line)
    return 0


def listing(host, deps, as_json):
    if as_json:
        host.say(json.dumps({"ok": True, "systems": [public(d) for d in deps]}, indent=2, sort_keys=True))
        return 0
    w = max(len(d["version"]) for d in deps)
    for d in deps:
        marks = [T["running"]] if d["booted"] else []
        if d is next_of(deps):
            marks.append(T["next"])
        if d["puzzle"]:
            marks.append(T["puzzle"] % d["puzzle"])
        if d["pinned"]:
            marks.append(T["kept"])
        host.say(("%3d  %-*s  %-16s  %s" % (d["number"], w, d["version"], when(d["arrived"]), ", ".join(marks))).rstrip())
    return 0
