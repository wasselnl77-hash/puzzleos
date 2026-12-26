"""What this computer lacks, and the commands that add it. It only looks; nothing is run. SPDX-License-Identifier: Apache-2.0"""
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../lib/puzzle"))
try:
    from pzl10n import N_, tr
except ImportError:  # no catalog tool: English
    def N_(text):
        return text

    def tr(text):
        return text

ROOT = os.environ.get("PUZZLE_ROOT", "")                 # tests: a fake /
NAME = re.compile(r"[a-z]([a-z0-9-]{0,22}[a-z0-9])?")


def p(path):
    return ROOT + path


def any_of(*paths):
    return any(os.path.exists(p(x)) for x in paths)


def puzzle_name():
    """The running puzzle, if it has a recipe of its own (made with pznew): its commands need --puzzle."""
    try:
        with open(p("/usr/lib/os-release"), encoding="utf-8") as f:
            m = re.search(r'(?m)^PRETTY_NAME="PuzzleOS ([^"]+)"', f.read())
    except OSError:
        return None
    if m and NAME.fullmatch(m.group(1)) and os.path.isfile(p("/var/lib/puzzle/puzzles/%s/recipe" % m.group(1))):
        return m.group(1)
    return None


def add_commands(piece):
    """The lines that add a piece to this system."""
    if os.path.lexists(p("/etc/puzzle/hand/Containerfile")):
        return None
    name = puzzle_name()
    flag = " --puzzle " + name if name else ""
    first = [] if name or os.path.isfile(p("/etc/puzzle/recipe")) else ["sudo pzinit"]
    return first + ["sudo pzadd " + piece, "sudo pzmk" + flag, "sudo pzsw" + flag]


def piece_item(ident, title, text, note=""):
    commands = add_commands(ident)
    item = {"id": ident, "title": title, "text": text, "note": note, "commands": commands or []}
    if commands:
        item["intro"] = tr("Type these lines in a terminal, one at a time:")
        item["after"] = tr("Then restart. You need the internet, about 20 GB of free space and some time.")
    else:
        item["intro"] = tr("This system is built by hand: add the packages to /etc/puzzle/hand/Containerfile, then run sudo pzup.")
        item["after"] = ""
    return item


def check():
    """{"missing": [item], "present": [name]}"""
    missing, present = [], []
    if any_of("/usr/sbin/NetworkManager", "/usr/bin/NetworkManager"):
        present.append(tr("network"))
    if any_of("/usr/bin/pipewire-pulse", "/usr/bin/pulseaudio"):
        present.append(tr("sound"))
    if any_of("/usr/libexec/bluetooth/bluetoothd"):
        present.append(tr("Bluetooth"))
    else:
        try:
            adapter = bool(os.listdir(p("/sys/class/bluetooth")))
        except OSError:
            adapter = False
        missing.append(piece_item("bluetooth", tr("Bluetooth"), tr("Wireless headphones, mice and keyboards."),
                                  "" if adapter else tr("No Bluetooth adapter was found in this computer.")))
    if any_of("/usr/sbin/cupsd", "/usr/bin/cupsd"):
        present.append(tr("printing"))
    else:
        missing.append(piece_item("printing", tr("Printing and scanning"), tr("Printers and scanners.")))
    if any_of("/usr/bin/gnome-keyring-daemon", "/usr/libexec/oo7-daemon", "/usr/bin/oo7-daemon", "/usr/bin/ksecretd",
              "/usr/bin/kwalletd6"):
        present.append(tr("password storage"))
    else:
        missing.append({"id": "passwords", "title": tr("Password storage"),
                        "text": tr("Programs cannot keep your passwords."), "note": "", "commands": [],
                        "intro": tr("Adding it is done by hand, for example with oo7. The handbook says how, on the page about pieces."),
                        "after": ""})
    if not any_of("/usr/bin/gnome-software", "/usr/bin/plasma-discover", "/usr/bin/mintinstall"):
        item = {"id": "store", "title": tr("App store"), "note": "",
                "text": tr("For now, install apps with flpkg in a terminal.")}
        if any_of("/usr/bin/flatpak"):
            item.update(commands=["flpkg search NAME", "flpkg install NAME"],
                        intro=tr("Type these lines in a terminal, with the app's name for NAME:"), after="")
        else:
            flpkg = piece_item("flpkg", "", "")
            item.update(commands=flpkg["commands"], intro=flpkg["intro"],
                        after=tr("After the restart: flpkg install NAME"))
        missing.append(item)
    return {"missing": missing, "present": present}


def sentence(present):
    if not present:
        return ""
    if len(present) == 1:
        return tr("Already here: %s.") % present[0]
    return tr("Already here: %s and %s.") % (", ".join(present[:-1]), present[-1])
