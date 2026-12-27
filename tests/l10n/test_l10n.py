#!/usr/bin/env python3
"""Translations: every text has every language, placeholders match, nothing too long for its place, English when a
catalog is missing or broken, and a negative control. SPDX-License-Identifier: Apache-2.0"""
import ast
import gettext
import glob
import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import types

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "system_files/usr/lib/puzzle"), os.path.join(ROOT, "console_files/usr/lib/puzzle"),
                os.path.join(ROOT, "tests/install")]
import test_beside  # noqa: E402
import texts  # noqa: E402
import pzl10n  # noqa: E402
from puzzlelib import beside, data, engine, tui, validate, wifi  # noqa: E402

PO = os.path.join(ROOT, "system_files/usr/share/puzzleos/po")
HELP = os.path.join(ROOT, "system_files/usr/share/puzzle-help/content")
DATES = {"%d %b", "%a %d %b %H:%M", "ddd d MMM yyyy, HH:mm", "yyyy-MM-dd HH:mm"}  # their % letters may differ
# short places: buttons, switches, tiles. characters that fit (seen in the offscreen pictures)
SHORT = {"Put back": 14, "Ghost files": 18, "What changed?": 16, "Pin": 12, "Unpin": 12, "Rename…": 14, "Home": 20,
         "Now": 8, "Night Light": 14, "Do Not Disturb": 14, "Airplane mode": 14, "Keep awake": 14, "Set up": 12,
         "Saver": 12, "Balanced": 12, "Performance": 12, "All settings": 20, "Clear all": 14, "Dismiss": 12,
         "Power profile": 16, "Brightness": 14, "Volume": 12, "All outputs": 16}
passed, failed = 0, []


def ok(name, cond, why=""):
    global passed
    if cond:
        passed += 1
    else:
        failed.append(name)
        print("FAIL %s %s" % (name, why))


def places(text):
    return sorted(pzl10n.PLACEHOLDER.findall(text))


def in_turn(text):
    """The unnamed ones are filled from left to right: a translation may not swap them."""
    return [x for x in pzl10n.PLACEHOLDER.findall(text) if not re.match(r"%(\(|[0-9])|%%", x)]


def edges(text):
    return (len(text) - len(text.lstrip()), len(text) - len(text.rstrip()), text[:1] == "\n", text[-1:] == "\n")


def check(catalog, found):
    """[problem] of one catalog against the texts in the code."""
    out = ["missing: %r" % k for k in found if k not in catalog]
    out += ["not in the code any more: %r" % k for k in catalog if k and k not in found]
    for key, value in catalog.items():
        if key not in found:
            continue
        sources, forms = key.split("\0"), value.split("\0")
        for i, form in enumerate(forms):
            source = sources[min(i, len(sources) - 1)]
            if source not in DATES and places(source) != places(form):
                out.append("placeholders: %r -> %r" % (source, form))
            elif source not in DATES and in_turn(source) != in_turn(form):
                out.append("placeholders in another order: %r -> %r" % (source, form))
            if edges(source) != edges(form):
                out.append("spaces or line breaks at the ends: %r -> %r" % (source, form))
            if any(f in texts.CONSOLE for f in found[key]):
                try:
                    form.encode("cp437")
                except UnicodeEncodeError:
                    out.append("the text console cannot show: %r" % form)
                if any("unstick" in f or f.endswith("menu-login") for f in found[key]):
                    widest = max(80, max(map(len, source.split("\n"))))
                    out += ["wider than the console: %r" % x for x in form.split("\n") if len(x) > widest]
        if key in SHORT and len(value) > SHORT[key]:
            out.append("too long for its place (%d): %r" % (SHORT[key], value))
    return out


class Screens:
    """In place of tui.UI on an 80x25 console: the same limits as its drawing code, and answers from a script."""

    def __init__(self, answers):
        self.answers, self.step_text, self.problems, self.seen = list(answers), "", [], []

    def fit(self, what, text, width, lines=1):
        got = tui.UI.wrap(text, width) if lines > 1 else text.split("\n")
        self.seen.append(text)
        if len(got) > lines or any(len(x) > width for x in got):
            self.problems.append("%s does not fit %dx%d: %r" % (what, width, lines, text))

    def head(self, title, footer):
        self.fit("header", " %s   %s " % (tui.tr("PuzzleOS installer"), self.step_text), 72)
        self.fit("title", title, 70)
        self.fit("footer", footer, 77)

    def answer(self):
        a = self.answers.pop(0)
        if a is tui.Back:
            raise tui.Back()
        return a

    def menu(self, title, items, text="", selected=0, footer=None, back=True):
        self.head(title, tui.tr(tui.FOOT_MENU) if footer is None else footer)
        if text:
            self.fit("menu text", text, 68, 8)
        for item in items:
            self.fit("menu entry", item, 66)
        return self.answer()

    def text(self, title, prompt, default="", secret=False, error="", footer=None):
        self.head(title, tui.tr(tui.FOOT_INPUT) if footer is None else footer)
        self.fit("prompt", prompt, 68, 11)
        if error:
            self.fit("error", error, 70)
        return self.answer()

    def validated(self, title, prompt, check, default="", secret=False):
        error = ""
        while True:
            value = self.text(title, prompt, default, secret, error)
            try:
                return check(value)
            except validate.InputError as e:
                error = str(e)

    def message(self, title, text, footer=None, back=False, warn=False):
        footer = tui.tr(tui.FOOT_NEXT) if footer is None else footer
        self.head(title, footer + ("   " + tui.tr("Esc: back") if back else ""))
        self.fit("message", text, 68, 15)

    def pager(self, title, lines, footer=None):
        self.head(title, "")
        for line in lines:
            self.fit("page", line, 70)

    wrap = staticmethod(tui.UI.wrap)

    def progress(self, shared, worker):
        worker.join()
        self.head(tui.tr("Installing PuzzleOS"), tui.tr("Please wait. This takes a while, do not turn the computer off."))


def dual(tmp, language):
    """Every screen of the free space question, on a disk with Windows."""
    from puzzlelib import beside, disks
    img = test_beside.Image(tmp)
    node = img.node()
    tui.use(language)
    d = dict(disks.describe(node), path="/dev/vda")
    good = beside.analyze(img.path, node, img.sector, uefi=True)
    entry = good.table.entries[0]
    ui = Screens([])

    def walk(a, answers):
        ui.answers = list(answers)
        w = tui.Wizard(ui, ("ref", False), lambda: None, lsblk=lambda: {"blockdevices": [node]}, analyze=lambda p, n: a)
        try:
            w.use_disk(d, node, {"blockdevices": [node]})
        except tui.Back:
            pass
        ui.problems += ["answers left"] if ui.answers else []
        return w
    w = walk(good, [0, 1])
    w.a.update(user="u" * 32, pw="longenough1", host="p" * 40, luks=False)
    ui.answers = [0]
    w.s_summary()
    two = beside.Analysis()
    two.table, two.regions = good.table, good.regions * 3
    walk(two, [0, 0])
    for bad in ("a.unfinished = [entry] * 3", "a.repair = True"):
        a = beside.Analysis()
        a.table = good.table
        exec(bad, {"a": a, "entry": entry})
        walk(a, [0])
    managed = [tui.tr("partition %d is %s") % (12, tui.tr(x)) for x in beside.MANAGED.values()]
    for reason in managed + [tui.tr("the two copies of the partition table differ, as after an interrupted write"),
                             tui.tr("not enough unallocated space: the largest piece has %s, needed are %s") % ("123.4 GB", "123.4 GB"),
                             tui.tr("the disk as a whole is marked as %s (RAID or another manager)") % "isw_raid_member"]:
        walk(beside.Analysis(reason), ["vda"])
    return ui


def wizard(language, fail):
    """One walk through every screen, with every wrong input once."""
    disk = {"name": "nvme0n1", "path": "/dev/nvme0n1", "size": 500 << 30, "model": "M" * 30, "content": ["ntfs  " + "x" * 80] * 6}
    index = [l[1] for l in data.LANGUAGES].index(language)
    answers = [index, 0,  # language, keyboard
               1, 0, 0, 0, 0, "pw", 2,  # network: still none, no card, no networks, wrong password, skip
               0, "no", "nvme0n1",  # disk
               1, "abc", "longenough1", "different", "longenough1", "longenough1",  # encryption
               0, 0,  # time zone
               "", "a" * 40, "\u00c4 b", "root", "anna", "abc", "longenough1", "nomatch", "longenough1", "longenough1",
               "-", "a" * 70, "pc", 0]
    ui = Screens(answers)
    nets = [(None, []), ("wlan0", []), ("wlan0", [{"ssid": "s" * 30, "signal": 100, "security": "WPA2"}])]
    saved = (wifi.is_online, wifi.scan, wifi.connect, tui.disks.installable_disks, tui.cmd_loadkeys, engine.run_plan,
             engine.cleanup)
    wifi.is_online = lambda: False
    wifi.scan = lambda: nets.pop(0)
    wifi.connect = lambda *a: (False, tui.tr("Could not connect. Is the password right?"))
    tui.disks.installable_disks = lambda x: [disk]
    tui.cmd_loadkeys = lambda k: None

    def run_plan(plan, runner, on_progress=None, on_line=None, unchanged=None):
        for step in plan:
            ui.fit("step name", tui.tr(step.name), 70)
        on_line("try-again 2 3")

        def at(found):
            return next(s for s in plan if found(s.argv))
        if fail == "check":
            raise engine.StepFailed(at(lambda a: a[0] == engine.CHECK_IMAGE), 1,
                                    "PuzzleOS could not be reached. Is the internet connection working? "
                                    "Nothing was changed on your disk.")
        if fail == "uefi":
            raise engine.StepFailed(at(lambda a: a == engine.CHECK_UEFI), 1, "")
        if fail == "disk":
            raise engine.DiskChanged()
        if fail == "entry":
            raise engine.StepFailed(at(lambda a: a == ["/usr/lib/puzzle/beside", "entry"]), 5,
                                    "Could not prepare boot variable: No space left on device\n" * 3)
        if fail == "step":
            raise engine.StepFailed(at(lambda a: a[0] == "wipefs"), 1, "wipefs: error: /dev/nvme0n1: probing failed: "
                                                                       "Device or resource busy")
    engine.run_plan, engine.cleanup = run_plan, lambda *a: None
    try:
        w = tui.Wizard(ui, ("ghcr.io/wasselnl77-hash/puzzleos:latest", True), lambda: None, lsblk=lambda: {"blockdevices": [{"path": disk["path"]}]},
                       analyze=lambda path, node: beside.Analysis("x"))
        try:
            w.run()
        except SystemExit:
            pass
    finally:
        (wifi.is_online, wifi.scan, wifi.connect, tui.disks.installable_disks, tui.cmd_loadkeys, engine.run_plan,
         engine.cleanup) = saved
    return ui


# the title of the screen each way of ending leads to
ENDS = {"": "PuzzleOS is installed", "check": "Nothing was installed", "uefi": "Nothing was installed",
        "disk": "Nothing was installed", "entry": "Installed, without a start entry", "step": "The installation stopped"}


def bare(source):
    """Texts handed to a screen of the installer without tr(): they would stay English."""
    out = []

    def look(node):
        if isinstance(node, ast.Call) and (getattr(node.func, "id", "") in ("tr", "trn")
                                           or getattr(node.func, "attr", "") == "get"):
            return
        if isinstance(node, ast.Subscript):  # a["user"] is a key, not a text
            return look(node.value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search("[A-Za-z]{3}", node.value):
            out.append(node.value)
        for child in ast.iter_child_nodes(node):
            look(child)
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("message", "menu", "text", "validated") \
                and getattr(n.func.value, "id", getattr(n.func.value, "attr", "")) == "ui":
            for arg in n.args + [k.value for k in n.keywords if k.arg != "default"]:
                look(arg)
    # the language question is asked in both languages at once
    return [x for x in out if "Sprache" not in x and "Pfeiltasten" not in x]


def load(locales, language):
    os.environ["PUZZLEOS_LOCALE_DIR"] = locales
    pzl10n.use(language)


def keep_awake():
    """The notifications of keep-awake, without gi and without switching anything."""
    gi, repo = types.ModuleType("gi"), types.ModuleType("gi.repository")
    repo.Gio, repo.GLib = None, types.SimpleNamespace(Error=OSError, Variant=lambda *a: a)
    gi.require_version, gi.repository = lambda *a: None, repo
    saved = {n: sys.modules.get(n) for n in ("gi", "gi.repository")}
    sys.modules.update({"gi": gi, "gi.repository": repo})
    try:
        path = os.path.join(ROOT, "system_files/usr/bin/keep-awake")
        loader = importlib.machinery.SourceFileLoader("keep_awake", path)
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader("keep_awake", loader))
        loader.exec_module(module)
    finally:
        for name, old in saved.items():
            sys.modules.pop(name) if old is None else sys.modules.update({name: old})
    said = []
    module.call = lambda conn, *a: said.append(a[4][3])
    module.notify(None, True)
    module.notify(None, False)
    return said


def spare_piece():
    """The spare piece carries Unstick without pzl10n.py: it must still start, in English."""
    tmp = tempfile.mkdtemp(prefix="l10n-spare-")
    try:
        for name in ("boot.py", "cli.py", "core.py", "fsafe.py", "kinds.py"):  # what mkspare.py takes
            os.makedirs(tmp + "/unstick", exist_ok=True)
            shutil.copy(os.path.join(ROOT, "system_files/usr/lib/unstick", name), tmp + "/unstick")
        code = "import sys; sys.path.insert(0, %r); import cli; sys.exit(cli.run(['--help']))" % (tmp + "/unstick")
        return subprocess.run([sys.executable, "-I", "-B", "-c", code], env={"LANG": "de_DE.UTF-8"}, text=True,
                              capture_output=True)
    finally:
        shutil.rmtree(tmp)


def main():
    r = spare_piece()
    ok("Unstick without the translation module runs in English",
       r.returncode == 0 and r.stdout.startswith("usage: unstick"), r.stdout + r.stderr)
    found = texts.all_texts()
    languages = sorted(n for n in os.listdir(PO) if n.endswith(".po"))
    ok("German is there", "de.po" in languages)
    for name in languages:
        problems = check(pzl10n.read_po(os.path.join(PO, name)), found)
        ok(name + " has every text and fits", not problems, "\n  " + "\n  ".join(problems[:20]))

    tmp = tempfile.mkdtemp(prefix="l10n-")
    try:
        shutil.copytree(os.path.join(ROOT, "system_files"), tmp, symlinks=True, dirs_exist_ok=True)
        ok("build finds the languages", pzl10n.build(tmp) == [n[:-3] for n in languages])
        locales = os.path.join(tmp, pzl10n.CATALOGS)
        desktop = open(os.path.join(tmp, "usr/share/applications/put.desktop"), encoding="utf-8").read()
        ok("menu entry in German", "Comment[de]=Geh in der Zeit" in desktop and "\nName=Put\n" in desktop)
        policy = open(os.path.join(tmp, "usr/share/polkit-1/actions/org.puzzleos.put.policy"), encoding="utf-8").read()
        ok("permission question in German", '<message xml:lang="de">Zum ' in policy)
        pzl10n.build(tmp)
        ok("build twice changes nothing", desktop == open(os.path.join(tmp, "usr/share/applications/put.desktop"), encoding="utf-8").read())
        own = {"plasma_applet_" + n for n in os.listdir(os.path.join(ROOT, "system_files/usr/share/plasma/plasmoids"))}
        ok("every widget of ours has its catalog", own <= set(pzl10n.KDE_DOMAINS))
        widget = os.path.join(tmp, "usr/share/locale/de/LC_MESSAGES/plasma_applet_org.puzzleos.quicksettings.mo")
        ok("the widget's catalog is one gettext reads", gettext.GNUTranslations(open(widget, "rb")).gettext("Wi-Fi") == "WLAN")

        load(locales, "de_DE.UTF-8")
        ok("German", pzl10n.lang() == "de" and pzl10n.tr("Cancel me") == "Cancel me" and pzl10n.tr("Done") == "Fertig")
        ok("plural", pzl10n.trn("and %d older one", "and %d older ones", 2) % 2 == "und 2 ältere")
        ok("date format", pzl10n.trd("%d %b") == "%d.%m.")
        ok("Keep awake notifications", keep_awake() == ["Wach bleiben ist an", "Wach bleiben ist aus"])
        for language in ("de_DE.UTF-8", "en_US.UTF-8"):
            for fail, end in ENDS.items():
                load(locales, "en_US.UTF-8")
                ui = wizard(language, fail)
                ok("installer screens fit, %s %s" % (language, fail), not ui.problems and not ui.answers,
                   "\n  " + "\n  ".join(ui.problems[:10] + ["answers left: %r" % ui.answers]))
                ok("installer ends on the right screen, %s %s" % (language, fail), tui.tr(end) in ui.seen,
                   ui.seen[-4:])
                if language.startswith("de"):
                    said = "\n".join(ui.seen)
                    ok("installer is German after the language question %s" % fail,
                       "Willkommen!" in said and "Bitte warten" in said and "nvme0n1" in said
                       and "Welcome!" not in said and "Please" not in said)

        for language in ("de_DE.UTF-8", "en_US.UTF-8"):
            load(locales, "en_US.UTF-8")
            ui = dual(tmp, language)
            ok("dual boot screens fit, " + language, not ui.problems, "\n  " + "\n  ".join(ui.problems[:12]))
            said = "\n".join(ui.seen)
            if language.startswith("de"):
                ok("dual boot is German", "unber\u00fchrt" in said and "NACHHER" in said and "not touched" not in said
                   and "Go back" not in said and "partition " not in said, said[:900])

        for language in ("de_DE.UTF-8", "en_US.UTF-8"):    # one line each in the puzzle screens
            load(locales, language)
            for path in glob.glob(os.path.join(ROOT, "system_files/usr/share/puzzle/pieces/*/piece.toml")):
                piece = tomllib.load(open(path, "rb"))
                line, room = pzl10n.tr(piece["summary"]), 44 if piece["kind"] == "desktop" else 51
                if piece["kind"] != "extra" or "internal" not in piece["summary"] and not path.endswith("look/piece.toml"):
                    ok("%s piece line fits" % language, len(line) <= room, "%d %s" % (len(line), line))

        load(locales, "de_DE.UTF-8")
        # the longest line under the progress bar: 76 - 6 columns, two of them the spinner
        download = engine.Download(int(13.5e9), 0, 0)
        for got, now in ((int(1.2e9), 1000), (int(13.49e9), 1000), (int(12e9), 11)):
            line = pzl10n.tr("Connection lost, try %s of %s: ") % (2, 3) + download.state(got, now)[1]
            ok("download line fits", len(line) <= 68, "%d %s" % (len(line), line))
        zones = data.time_zones()
        ok("time zone regions are German", [pzl10n.tr(r) for r in ("Europe", "Asia")] == ["Europa", "Asien"]
           and all(r in data.REGIONS or r == "UTC" for r in zones), sorted(zones))

        for language in ("fr_FR.UTF-8", "C", "POSIX", "en_GB.UTF-8"):
            load(locales, language)
            ok("English for " + language, pzl10n.lang() == "en" and pzl10n.tr("Done") == "Done")
        os.environ.pop("LANGUAGE", None)
        mo = os.path.join(locales, "de/LC_MESSAGES/puzzleos.mo")
        for label, junk in (("garbage", b"not a catalog"), ("cut off", open(mo, "rb").read()[:200]), ("empty", b"")):
            open(mo, "wb").write(junk)
            gettext._translations.clear()
            load(locales, "de_DE.UTF-8")
            ok("English when the catalog is " + label, pzl10n.tr("Done") == "Done" and pzl10n.trd("%d %b") == "%d %b")
        os.unlink(mo)
        load(locales, "de_DE.UTF-8")
        ok("English when the catalog is missing", pzl10n.tr("Done") == "Done")
        open(mo, "wb").write(pzl10n.mo_bytes({"%s is not installed": "nicht installiert"}))
        gettext._translations.clear()
        load(locales, "de_DE.UTF-8")
        ok("English when a placeholder is lost", pzl10n.tr("%s is not installed") == "%s is not installed")
        open(mo, "wb").write(pzl10n.mo_bytes({"Done": "Fertig"}))
        gettext._translations.clear()
        load(locales, "de_DE.UTF-8")
        ok("a text the catalog lacks stays English, the others do not",
           (pzl10n.tr("Done"), pzl10n.tr("Keyboard"), pzl10n.trn("and %d older one", "and %d older ones", 2) % 2)
           == ("Fertig", "Keyboard", "and 2 older ones"))
        ui = wizard("de_DE.UTF-8", "")
        ok("the installer runs through with an almost empty catalog", tui.tr("PuzzleOS is installed") in ui.seen
           and not ui.answers)
    finally:
        os.environ.pop("PUZZLEOS_LOCALE_DIR", None)
        shutil.rmtree(tmp)

    screens = texts.read("console_files/usr/lib/puzzle/puzzlelib/tui.py")
    ok("every text on the installer's screens goes through tr()", not bare(screens), bare(screens))
    ok("control: finds a screen text without tr()",
       bare(screens + '\nui.message("Nothing was written", tr("x") + " Try again.")\n') ==
       ["Nothing was written", " Try again."])

    english = [l.split("|")[0] for l in open(os.path.join(HELP, "en/pages.txt"), encoding="utf-8") if "|" in l and l[0] != "#"]
    for language in os.listdir(HELP):
        pages = [l.split("|")[0] for l in open(os.path.join(HELP, language, "pages.txt"), encoding="utf-8") if "|" in l and l[0] != "#"]
        ok("Help Center %s has the same pages" % language, pages == english)
        for page in english:
            here, there = [open(os.path.join(HELP, l, page), encoding="utf-8").read() for l in ("en", language)]
            for pattern in (r"\]\(([^)]+)\)", r"`(sudo [^`]+|rpm-ostree [^`]+|put undo|flpkg [a-z]+)`"):
                ok("%s/%s keeps links and commands" % (language, page),
                   sorted(re.findall(pattern, here)) == sorted(re.findall(pattern, there)))

    # negative control: the checks must notice broken catalogs
    good = pzl10n.read_po(os.path.join(PO, "de.po"))
    for label, key, value in (("a missing text", "Done", None), ("a text nobody uses", "Gone", "Weg"),
                              ("a lost placeholder", "%s is not installed", "nicht installiert"),
                              ("swapped placeholders", "Snapshot %d is now called \"%s\".", "%s heißt jetzt %d."),
                              ("a lost line break", "\nNewest: ", "Neuester: "),
                              ("a quote the console lacks", "Done", "„Fertig“"),
                              ("a long button", "Put back", "Wieder zurückholen"),
                              ("a wide console line", "Enter: restart", "Neustart " * 12)):
        bad = dict(good)
        if value is None:
            del bad[key]
        else:
            bad[key] = value
        ok("control: finds " + label, check(bad, found))
    ui = Screens([0])
    ui.menu("x" * 90, ["y"])
    ok("control: finds a title too wide for the console", ui.problems)
    print("%d passed, %d failed" % (passed, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
