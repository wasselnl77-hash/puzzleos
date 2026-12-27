"""The guided installer screen by screen (curses). Arrow keys + Enter, Esc = one step back.
Made for an 80x25 text console: only characters its font has (ASCII and Western European letters), borders are drawn
with curses' own line characters. Translations: keep to that, no typographic quotes or dashes."""
import curses
import json
import locale
import os
import re
import threading
import time

from . import beside, data, disks, engine, validate, wifi
from .l10n import N_, tr, use

FOOT_MENU = N_("Up/Down: choose   Enter: select   Esc: back")
FOOT_INPUT = N_("Enter: continue   Esc: back")
FOOT_NEXT = N_("Enter: continue")
# what check-image.sh says
N_("PuzzleOS could not be reached. Is the internet connection working? Nothing was changed on your disk.")
N_("The current PuzzleOS release is not signed, so it will not be installed. Nothing was changed on your disk.")
DISK_CHANGED = N_("The disk you chose is not as it was: a disk was plugged in or out, or its partitions changed.")
NO_UEFI = N_("This computer was not started in UEFI mode, which PuzzleOS needs. Change that in the firmware.")


class Back(Exception):
    pass


class UI:
    def __init__(self, scr):
        self.scr = scr
        curses.curs_set(0)
        self.color = False
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
                bg = -1
            except curses.error:
                bg = curses.COLOR_BLACK
            curses.init_pair(1, curses.COLOR_MAGENTA, bg)
            curses.init_pair(2, curses.COLOR_WHITE, curses.COLOR_MAGENTA)
            curses.init_pair(3, curses.COLOR_RED, bg)
            self.color = True
        self.scr.keypad(True)
        self.step_text = ""

    # ---- drawing helpers
    def attr(self, kind):
        if kind == "title":
            return curses.color_pair(1) | curses.A_BOLD if self.color else curses.A_BOLD
        if kind == "sel":
            return curses.color_pair(2) if self.color else curses.A_REVERSE
        if kind == "warn":
            return curses.color_pair(3) | curses.A_BOLD if self.color else curses.A_BOLD
        return curses.A_NORMAL

    def frame(self, title, footer):
        self.scr.erase()
        rows, cols = self.scr.getmaxyx()
        w = min(cols - 2, 76)
        h = min(rows - 2, 22)
        y0, x0 = max((rows - h) // 2 - 1, 0), (cols - w) // 2
        win = self.scr.derwin(h, w, y0, x0)
        win.border()
        head = " %s%s " % (tr("PuzzleOS installer"), ("   " + self.step_text) if self.step_text else "")
        self.scr.addstr(y0, x0 + 2, head[:w - 4], self.attr("title"))
        win.addstr(2, 3, title[:w - 6], self.attr("title"))
        foot = footer[:cols - 1]
        self.scr.addstr(min(y0 + h, rows - 1), max(x0, 0), foot[:cols - x0 - 1])
        return win, h, w

    def key(self):
        while True:
            k = self.scr.getch()
            if k == curses.KEY_RESIZE:
                return k
            if k != -1:
                return k

    @staticmethod
    def wrap(text, width):
        out = []
        for para in text.split("\n"):
            line = ""
            for word in (w[i:i + width] for w in para.split(" ") for i in range(0, max(1, len(w)), width)):  # cut long words
                if len(line) + len(word) + (1 if line else 0) > width:
                    out.append(line)
                    line = word
                else:
                    line = (line + " " + word) if line else word
            out.append(line)
        return out

    # ---- widgets
    def menu(self, title, items, text="", selected=0, footer=None, back=True):
        footer = tr(FOOT_MENU) if footer is None else footer
        top = 0
        while True:
            win, h, w = self.frame(title, footer)
            body = self.wrap(text, w - 8) if text else []
            for i, line in enumerate(body[:8]):
                win.addstr(4 + i, 3, line)
            y = 4 + min(len(body), 8) + (1 if body else 0)
            room = h - y - 2
            if selected < top:
                top = selected
            if selected >= top + room:
                top = selected - room + 1
            for i in range(top, min(len(items), top + room)):
                label = items[i][:w - 8]
                win.addstr(y + i - top, 3, ("> " if i == selected else "  ") + label.ljust(w - 8),
                           self.attr("sel") if i == selected else curses.A_NORMAL)
            if len(items) > room:
                win.addstr(h - 2, w - 12, "(%d/%d)" % (selected + 1, len(items)))
            self.scr.refresh()
            k = self.key()
            if k in (curses.KEY_UP, ord("k")) and selected > 0:
                selected -= 1
            elif k in (curses.KEY_DOWN, ord("j")) and selected < len(items) - 1:
                selected += 1
            elif k == curses.KEY_PPAGE:
                selected = max(0, selected - room)
            elif k == curses.KEY_NPAGE:
                selected = min(len(items) - 1, selected + room)
            elif k == curses.KEY_HOME:
                selected = 0
            elif k == curses.KEY_END:
                selected = len(items) - 1
            elif k in (10, 13, curses.KEY_ENTER):
                return selected
            elif k == 27:
                if back:
                    raise Back()
            elif 32 < k < 127:  # type-ahead: jump to the next entry starting with that letter
                c = chr(k).lower()
                for j in list(range(selected + 1, len(items))) + list(range(0, selected + 1)):
                    if items[j].lower().startswith(c):
                        selected = j
                        break

    def text(self, title, prompt, default="", secret=False, error="", footer=None):
        footer = tr(FOOT_INPUT) if footer is None else footer
        buf = default
        bad = False
        while True:
            win, h, w = self.frame(title, footer)
            for i, line in enumerate(self.wrap(prompt, w - 8)[:h - 11]):
                win.addstr(4 + i, 3, line)
            yy = h - 6
            shown = "*" * len(buf) if secret else buf
            field = shown[-(w - 10):]
            win.addstr(yy, 3, "> " + field + "_")
            if error:
                for i, line in enumerate(self.wrap(error, w - 8)[:2]):
                    win.addstr(yy + 2 + i, 3, line, self.attr("warn"))
            self.scr.refresh()
            k = self.key()
            if k in (10, 13, curses.KEY_ENTER):
                if not bad:
                    return buf
                buf, bad = "", False
                error = tr("A key did not work, so nothing was taken. Type it again without accents.")
                continue
            if k == 27:
                raise Back()
            if k in (curses.KEY_BACKSPACE, 127, 8):
                buf = buf[:-1]
            elif k == 21:  # ctrl-u
                buf, bad, error = "", False, ""
            elif 32 <= k < 127:
                buf += chr(k)
                error = error if bad else ""
            elif 160 <= k <= 255:  # a letter like a-umlaut arrives as bytes; never swallow it silently, least of all in a password
                bad = secret  # it cannot be seen in the stars: Enter must not take a password with a key missing
                error = tr("Only letters without accents, digits and signs work here. That key was not added.")

    def validated(self, title, prompt, check, default="", secret=False):
        err = ""
        val = default
        while True:
            val = self.text(title, prompt, val, secret, err)
            try:
                return check(val)
            except validate.InputError as e:
                err = str(e)

    def message(self, title, text, footer=None, back=False, warn=False):
        footer = tr(FOOT_NEXT) if footer is None else footer
        win, h, w = self.frame(title, footer + ("   " + tr("Esc: back") if back else ""))
        for i, line in enumerate(self.wrap(text, w - 8)[:h - 7]):
            win.addstr(4 + i, 3, line, self.attr("warn") if warn else curses.A_NORMAL)
        self.scr.refresh()
        while True:
            k = self.key()
            if k in (10, 13, curses.KEY_ENTER):
                return
            if k == 27 and back:
                raise Back()

    def pager(self, title, lines):
        """A long text; Enter pages down and continues only from the end, so that all of it was on the screen."""
        top = 0
        while True:
            win, h, w = self.frame(title, tr("Up/Down: scroll   Enter: next page, then continue   Esc: back"))
            room = h - 6
            end = max(0, len(lines) - room)
            for i, line in enumerate(lines[top:top + room]):
                win.addstr(4 + i, 3, line[:w - 6])
            if top < end:
                win.addstr(h - 2, w - 12, tr("(more)"))
            self.scr.refresh()
            k = self.key()
            if k in (10, 13, curses.KEY_ENTER):
                if top >= end:
                    return
                top = min(end, top + room)
            elif k in (curses.KEY_UP, ord("k")):
                top = max(0, top - 1)
            elif k in (curses.KEY_DOWN, ord("j")):
                top = min(end, top + 1)
            elif k == curses.KEY_PPAGE:
                top = max(0, top - room)
            elif k == curses.KEY_NPAGE:
                top = min(end, top + room)
            elif k == 27:
                raise Back()

    def progress(self, shared, worker):
        self.scr.timeout(200)
        spin = "|/-\\"
        copied = (0.0, "")
        n, dl, cp = 0, None, None
        while worker.is_alive() or shared.get("pending"):
            win, h, w = self.frame(tr("Installing PuzzleOS"), tr("Please wait. This takes a while, do not turn the computer off."))
            stage, frac, line = shared.get("stage", N_("Starting")), shared.get("frac", 0.0), shared.get("line", "")
            if stage.startswith("Downloading"):
                with open("/proc/net/dev") as f:
                    now = engine.received_bytes(f.read())
                dl = dl or engine.Download(shared.get("size", 0), now, time.monotonic())
                part, line = dl.state(now, time.monotonic())
                frac += part * shared.get("download_share", 0.0)
                line = shared.get("note", "") + line
            elif stage == "Installing PuzzleOS" and shared.get("layers"):
                now = time.monotonic()
                written = engine.written_bytes(shared["disk"])
                cp = cp or engine.Copying(shared["layers"], now, written)
                if n % 10 == 0 or not copied[1]:   # counting files 5 times a second would be a waste
                    copied = cp.state(now, written)
                frac += copied[0] * shared.get("copy_share", 0.0)
                line = copied[1] or line
            win.addstr(4, 3, tr(stage)[:w - 6])
            bar = w - 14
            frac = min(1.0, max(0.0, frac))
            filled = int(bar * frac)
            win.addstr(6, 3, "[" + "#" * filled + "." * (bar - filled) + "] %3d%%" % int(frac * 100))
            win.addstr(8, 3, (spin[n % 4] + " " + line)[:w - 6])
            self.scr.refresh()
            n += 1
            self.scr.getch()
            if not worker.is_alive():
                break
        self.scr.timeout(-1)


def cmd_loadkeys(keymap):
    import subprocess
    try:
        subprocess.run(["loadkeys", keymap], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except Exception:
        pass


SKIPPED = object()   # returned by a step that had nothing to ask


class Wizard:
    def __init__(self, ui, image_info, runner_factory, lsblk=None, reboot=None, analyze=None):
        self.ui = ui
        self.image = image_info          # (ref, custom)
        self.runner_factory = runner_factory
        self.lsblk = lsblk or disks.lsblk_json
        self.analyze = analyze or beside.analyze
        self.reboot = reboot
        self.a = {"luks": False, "kb": 0, "lang": 0, "tz": "Europe/Berlin", "host": "puzzleos"}
        self.zones = data.time_zones()

    # each step returns normally (forward) or raises Back
    def s_welcome(self):
        ref, custom = self.image
        text = tr("Welcome! This installs PuzzleOS Base: the ready-made desktop with the PuzzleOS look.\n\n"
                  "I will ask a few questions. It takes 15 to 40 minutes, most of it for the download (3.5 GB). "
                  "You need an internet connection (cable or Wi-Fi).\n\n"
                  "Use the arrow keys and Enter. Esc goes one step back.")
        if custom:
            text += tr("\n\nWARNING: test mode. Image %s is installed WITHOUT the signature check.") % ref
        self.ui.message(tr("Hello"), text, warn=custom)

    def s_network(self):
        ui = self.ui
        if wifi.is_online():
            return SKIPPED
        while True:
            i = ui.menu(tr("Network"), [tr("Connect to a Wi-Fi network"), tr("I connected a cable: check again"),
                                        tr("Skip (I know what I do)")],
                        tr("You are not online. PuzzleOS is downloaded during the installation."))
            if i == 2:
                return
            if i == 1:
                if wifi.is_online():
                    return
                ui.message(tr("Network"), tr("Still no connection. Is the cable plugged in?"))
                continue
            dev, nets = wifi.scan()
            if not dev:
                ui.message(tr("Network"), tr("No Wi-Fi card found. Plug in a network cable, then choose 'check again'."))
                continue
            if not nets:
                ui.message(tr("Network"), tr("No Wi-Fi networks found. Move closer to the router and try again."))
                continue
            labels = ["%-30s %3d%%  %s" % (n["ssid"][:30], n["signal"], tr("open") if n["security"] in ("", "--") else tr("locked")) for n in nets]
            try:
                j = ui.menu(tr("Wi-Fi networks"), labels, tr("Pick your network."))
            except Back:
                continue
            n = nets[j]
            pw = ""
            if n["security"] not in ("", "--"):
                try:
                    pw = ui.text(tr("Wi-Fi password"), tr("Password for %s:") % n["ssid"], secret=True)
                except Back:
                    continue
            ok, msg = wifi.connect(dev, n["ssid"], pw, n["security"])
            if ok and wifi.is_online():
                ui.message(tr("Network"), tr("Connected."))
                return
            ui.message(tr("Network"), msg if not ok else tr("Connected to Wi-Fi but no internet. Try another network."))

    def s_disk(self):
        ui = self.ui
        while True:
            lsblk = self.lsblk()
            ds = disks.installable_disks(lsblk)
            if not ds:
                ui.message(tr("Disk"), tr("I found no disk I may install to (needs at least %d GB, not the stick you booted from). "
                                          "Nothing was changed.") % disks.MIN_DISK_GIB, back=True, footer=tr("Esc: back"))
                raise Back()
            i = ui.menu(tr("Where should PuzzleOS go?"), [disks.disk_label(d) for d in ds],
                        tr("The stick you started from is not in this list. Next you see what happens to the disk you choose."),
                        selected=min(self.a.get("disk_i", 0), len(ds) - 1))
            self.a["disk_i"] = i
            d = ds[i]
            node = next(x for x in lsblk["blockdevices"] if x.get("path") == d["path"])
            try:
                self.use_disk(d, node, lsblk)
                return
            except Back:
                continue

    def use_disk(self, d, node, lsblk):
        """Free space or the whole disk. Raises Back to show the disk list again."""
        ui = self.ui
        a = self.analyze(d["path"], node)
        self.a["beside"] = None
        if a.unfinished or a.repair:
            self.unfinished(d, a)
        if a.can:
            i = ui.menu(tr("How should PuzzleOS go on this disk?"),
                        [tr("Use only the free space: everything else stays"), tr("Erase the whole disk")],
                        tr("%s has unallocated space. PuzzleOS can use only that, or the whole disk.") % d["name"])
            if i == 0:
                self.free_space(d, node, lsblk, a)
                self.a["disk"] = d
                return
        elif a.reason and node.get("children"):
            ui.message(tr("Only the whole disk"), tr("PuzzleOS cannot be put next to what is on this disk:\n%s.\n\n"
                       "To keep what is there, press Esc. Enter goes on to erasing the whole disk.") % a.reason,
                       back=True, warn=True)
        some = [("  " + c)[:68] for c in d["content"][:4]]
        if len(d["content"]) > 4:
            some[3] = tr("  ... and %d more") % (len(d["content"]) - 3)
        info = tr("%s  (%s, %s)\nOn this disk now:\n%s\n\nEVERYTHING on it will be erased and cannot be brought back.\n") % (
            d["path"], disks.human(d["size"]), d["model"][:30], "\n".join(some))
        while True:
            typed = ui.text(tr("Erase this disk?"), info + tr("To confirm, type its name: %s") % d["name"],
                            footer=tr("Enter: confirm   Esc: pick another disk"))
            if typed.strip() == d["name"]:
                self.a["disk"] = d
                return
            ui.message(tr("Not erased"), tr("That was not the name. Nothing was changed."), warn=True)

    def unfinished(self, d, a):
        ui = self.ui
        found = [tr("  partition %d  %s") % (e.slot + 1, disks.human((e.last - e.first + 1) * a.table.sector)) for e in a.unfinished]
        text = (tr("An installation of PuzzleOS on %s did not finish. ") % d["name"] +
                (tr("Its partitions:\n%s\nThey can be removed; only these entries are taken out of the table.")
                 % "\n".join(found) if found else tr("The two copies of the partition table differ; they can be made equal.")))
        options = [tr("Go back"), tr("Remove them") if found else tr("Repair the table")] + ([tr("Leave them and go on")] if found else [])
        i = ui.menu(tr("Unfinished installation"), options, text)
        if i == 2:
            return
        if i == 1:
            job = {"disk": d["path"], "sector": a.table.sector, "digest": beside.digest(a.table),
                   "guids": [e.guid for e in a.unfinished]}
            rc, out = self.runner_factory().run(engine.Step("Removing", [beside.HELPER, "remove"], stdin=json.dumps(job)))
            ui.message(tr("Unfinished installation"), tr("Done. Choose the disk again.") if rc == 0 else out[-600:], warn=rc != 0)
        raise Back()

    def free_space(self, d, node, lsblk, a):
        ui = self.ui
        t = a.table
        sizes = [disks.human((last - first + 1) * t.sector) for first, last in a.regions]
        if len(a.regions) > 1:
            if ui.menu(tr("Several pieces of free space"), [tr("Go back"), tr("Use the largest one (%s)") % sizes[0]],
                       tr("Large enough are pieces of %s. PuzzleOS uses one of them.") % ", ".join(sizes)) != 1:
                raise Back()
        plan = {"path": d["path"], "table": t, "region": a.regions[0], "size": sizes[0], "esps": beside.esps(lsblk),
                "guids": [beside.new_guid() for _ in beside.ROLES]}
        job = beside.make_job(plan["path"], t, plan["region"], plan["guids"], False, plan["esps"])
        ui.pager(tr("Before and after"), beside.preview(d["path"], t, node, job))
        if ui.menu(tr("Add PuzzleOS in the free space?"), [tr("No, go back"), tr("Yes: add PuzzleOS, keep everything else")],
                   tr("Is the BitLocker recovery key at hand, and was Windows shut down fully? "
                      "Nothing is written before the last step.")) != 1:
            raise Back()
        self.a["beside"] = plan

    def s_encrypt(self):
        ui = self.ui
        i = ui.menu(tr("Encrypt the disk?"), [tr("No (default)"), tr("Yes, lock the disk with a passphrase")],
                    tr("With encryption nobody can read your files if the computer is lost. You type the passphrase at every "
                       "start. If you forget it, the files are gone for good."), selected=1 if self.a["luks"] else 0)
        if i == 0:
            self.a["luks"] = False
            return
        while True:
            p1 = ui.validated(tr("Passphrase"), tr("Choose a passphrase for the disk."), validate.check_password, secret=True)
            p2 = ui.text(tr("Passphrase"), tr("Type it again to be sure."), secret=True)
            if p1 == p2:
                self.a["luks"], self.a["luks_pw"] = True, p1
                return
            ui.message(tr("Passphrase"), tr("The two did not match. Try again."), warn=True)

    def s_keyboard(self):
        i = self.ui.menu(tr("Keyboard"), [tr(k[0]) for k in data.KEYBOARDS],
                         tr("Which keyboard do you have? You can type the first letter to jump."), selected=self.a["kb"])
        self.a["kb"] = i
        self.a["chosen"] = True
        cmd_loadkeys(data.KEYBOARDS[i][1])

    def s_tz(self):
        ui = self.ui
        regions = sorted(self.zones)
        cur_r = self.a["tz"].partition("/")[0]
        while True:
            ri = ui.menu(tr("Time zone: region"), [tr(r) for r in regions], tr("Where are you?"),
                         selected=regions.index(cur_r) if cur_r in regions else 0)
            if regions[ri] == "UTC":
                self.a["tz"] = "UTC"
                return
            cities = self.zones[regions[ri]]
            try:
                cur_c = self.a["tz"].partition("/")[2]
                ci = ui.menu(tr("Time zone: %s") % tr(regions[ri]), cities, tr("Pick the city next to you."),
                             selected=cities.index(cur_c) if cur_c in cities else 0)
            except Back:
                continue
            self.a["tz"] = "%s/%s" % (regions[ri], cities[ci])
            return

    def s_lang(self):
        i = self.ui.menu("Language / Sprache", [l[0] for l in data.LANGUAGES],
                         "The language of the system and of this installer.\nDie Sprache des Systems und dieser Installation.",
                         selected=self.a["lang"], footer="Up/Down, Enter  -  Pfeiltasten, Enter")
        self.a["lang"] = i
        use(data.LANGUAGES[i][1])
        if not self.a.get("chosen"):  # only a suggestion, as long as the person has not chosen for themselves
            self.a["kb"], self.a["tz"] = data.LANGUAGES[i][2], data.LANGUAGES[i][3]

    def s_account(self):
        ui = self.ui
        a = self.a
        a["user"] = ui.validated(tr("Your account"), tr("Pick a user name. Small letters and digits only, for example: anna"),
                                 validate.check_user_name, default=a.get("user", ""))
        while True:
            p1 = ui.validated(tr("Your password"),
                              tr("Choose a password for %s. You use it to log in and for administrator tasks.") % a["user"],
                              validate.check_password, secret=True)
            p2 = ui.text(tr("Your password"), tr("Type the password again to be sure."), secret=True)
            if p1 == p2:
                a["pw"] = p1
                break
            ui.message(tr("Your password"), tr("The two did not match. Try again."), warn=True)
        a["host"] = ui.validated(tr("Computer name"), tr("How should this computer be called on the network? Small letters, digits and - only."),
                                 validate.check_host_name, default=a.get("host", "puzzleos"))

    def config(self):
        a = self.a
        kb = data.KEYBOARDS[a["kb"]]
        b = a.get("beside")
        job = beside.make_job(b["path"], b["table"], b["region"], b["guids"], a["luks"], b["esps"]) if b else None
        return engine.Config(beside=job, disk=a["disk"]["path"], user=a["user"], password=a["pw"], hostname=a["host"], keymap=kb[1],
                             x11_layout=kb[2], x11_variant=kb[3], timezone=a["tz"], locale=data.LANGUAGES[a["lang"]][1],
                             luks=a["luks"], luks_passphrase=a.get("luks_pw", ""), image=self.image[0], custom_image=self.image[1])

    def s_summary(self):
        a = self.a
        cfg = self.config()
        b = a.get("beside")
        lines = [tr("Disk:        %s, only %s of free space; the rest is kept") % (a["disk"]["name"], b["size"]) if b else
                 tr("Disk:        %s  (%s) will be erased") % (a["disk"]["name"], disks.human(a["disk"]["size"])),
                 tr("Encryption:  %s") % (tr("yes") if cfg.luks else tr("no")),
                 tr("Keyboard:    %s") % tr(data.KEYBOARDS[a["kb"]][0]),
                 tr("Time zone:   %s") % cfg.timezone,
                 tr("Language:    %s") % data.LANGUAGES[a["lang"]][0],
                 tr("User:        %s") % cfg.user,
                 tr("Computer:    %s") % cfg.hostname]
        i = self.ui.menu(tr("Ready to install"), [tr("Install PuzzleOS now"), tr("Go back and change something")],
                         "\n".join(lines))
        if i == 1:
            raise Back()

    def s_install(self):
        ui = self.ui
        cfg = self.config()
        plan = engine.build_plan(cfg)
        total = sum(s.weight for s in plan)
        share = sum(s.weight for s in plan if s.name.startswith("Downloading")) / total
        shared = {"stage": N_("Starting"), "frac": 0.0, "line": "", "err": None, "download_share": share,
                  "copy_share": engine.W_COPY / total, "disk": cfg.disk}

        def seen(line):
            if line.startswith("download-size "):   # from check-image.sh, not for people
                shared["size"] = int(line.split()[1])
            elif line.startswith("try-again "):
                shared["note"] = tr("Connection lost, try %s of %s: ") % tuple(line.split()[1:])
            else:
                m = re.search(r"layers needed: (\d+)", line)   # from bootc, the only number it gives
                if m:
                    shared["layers"] = int(m.group(1))
                shared["line"] = line[:200]

        def work():
            runner = self.runner_factory()
            try:
                engine.run_plan(plan, runner,
                                on_progress=lambda s, f: shared.update(stage=s, frac=f),
                                on_line=seen,
                                unchanged=lambda: self.a["disk"] in disks.installable_disks(self.lsblk()))
            except Exception as e:  # StepFailed or a bug: nothing may leave the user in the dark
                engine.cleanup(cfg, runner)
                shared["err"] = e
        t = threading.Thread(target=work, daemon=True)
        t.start()
        ui.progress(shared, t)
        t.join()
        if shared["err"] is not None:
            e = shared["err"]
            tail = getattr(e, "tail", "")
            step = getattr(e, "step", None)
            if isinstance(e, engine.DiskChanged) or step and step.argv == engine.CHECK_UEFI:
                why = DISK_CHANGED if isinstance(e, engine.DiskChanged) else NO_UEFI
                ui.message(tr("Nothing was installed"),
                           tr("%s Nothing was written.\n\nYou can try again with: puzzle install base") % tr(why),
                           warn=True, footer=tr("Enter: leave the installer"))
                raise SystemExit(1)
            if step and step.argv == [beside.HELPER, "entry"]:
                ui.message(tr("Installed, without a start entry"),
                           tr("PuzzleOS is installed, but there is a problem with its start entry in the firmware.\n\n"
                              "Type: reboot\nTake the USB stick out when the screen goes black.\nIf PuzzleOS does not start, "
                              "choose the disk in the firmware's boot menu, or 'boot from file': EFI/fedora/shimx64.efi\n\n%s")
                           % tail[-260:], warn=True, footer=tr("Enter: leave the installer"))
                raise SystemExit(0)
            if isinstance(e, engine.StepFailed) and e.step.argv[0] == engine.CHECK_IMAGE:  # plain words, disk untouched
                said = "\n".join(tr(x) for x in tail.strip().split("\n"))
                ui.message(tr("Nothing was installed"), tr("%s\n\nYou can try again with: puzzle install base") % said,
                           warn=True, footer=tr("Enter: leave the installer"))
                raise SystemExit(1)
            what = tr("%s failed (exit code %s)") % (tr(e.step.name), e.rc) if isinstance(e, engine.StepFailed) else e
            if cfg.beside:
                try:
                    ui.pager(tr("The installation stopped"), ui.wrap(
                        tr("%s\n\n%s\n\nYour other partitions were not moved or formatted. If PuzzleOS partitions were "
                           "already added, run puzzle install base again: it offers to remove them. The log is %s, the old "
                           "partition table is in %s. Both are in memory and gone after a restart.") %
                        (what, tail, engine.LOGFILE, beside.BACKUPS), 68))
                except Back:
                    pass
                raise SystemExit(1)
            ui.message(tr("The installation stopped"),
                       tr("%s\n\n%s\n\nThe full log is in %s. Nothing is lost on other disks. "
                          "You can try again with: puzzle install base") % (what, tail, engine.LOGFILE),
                       warn=True, footer=tr("Enter: leave the installer"))
            raise SystemExit(1)
        text = tr("All done!\n\nRemove the USB stick now, then press Enter. The computer restarts into PuzzleOS.")
        if cfg.beside:
            text += "\n\n" + tr("Windows: choose it in the menu at start, or in the firmware's boot menu. If it asks for the "
                                "BitLocker recovery key when started from our menu, use the firmware's boot menu.")
        ui.message(tr("PuzzleOS is installed"), text)
        if self.reboot:
            self.reboot()

    def run(self):
        # keyboard first: every password (Wi-Fi, disk, account) must be typed with the layout the system will use
        steps = [("language", self.s_lang), ("welcome", self.s_welcome), ("keyboard", self.s_keyboard), ("network", self.s_network),
                 ("disk", self.s_disk), ("encrypt", self.s_encrypt), ("time zone", self.s_tz),
                 ("account", self.s_account), ("summary", self.s_summary)]
        i, way = 0, 1
        while i < len(steps):
            self.ui.step_text = tr("step %d of %d") % (i + 1, len(steps) + 1)
            try:
                if steps[i][1]() is not SKIPPED:   # a step that asks nothing must not send Esc forward again
                    way = 1
            except Back:
                way = -1
            i = max(0, i + way)
        self.ui.step_text = tr("last step")
        self.s_install()


def run(image_info, runner_factory, lsblk=None, reboot=None, analyze=None):
    os.environ.setdefault("ESCDELAY", "25")

    def main(scr):
        Wizard(UI(scr), image_info, runner_factory, lsblk, reboot, analyze).run()
    try:
        locale.setlocale(locale.LC_CTYPE, "C.UTF-8")  # umlauts also when the console was started with LANG=C
    except locale.Error:
        pass
    curses.wrapper(main)
