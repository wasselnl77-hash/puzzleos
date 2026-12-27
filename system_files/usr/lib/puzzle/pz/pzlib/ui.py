"""pzui: the puzzle screens. Plain words, same look as the installer. Everything it changes goes through the pz commands."""
import curses
import io
import locale
import os
import pwd
import sys

from . import build as B
from . import cmds
from . import consts as C
from . import jobs
from . import pieces as P
from . import puzzles as Z
from . import recipe as R
from . import resolve
from . import share as S
from . import store
from .errors import PzError
from .l10n import N_, num, start, tr
from .tui import UI, Back
from .wrap import fit

WAITS = [(N_("Hidden: the first puzzle starts at once (hold F4 at startup to see the menu)"), None), (N_("5 seconds"), 5), (N_("10 seconds"), 10),
         (N_("30 seconds"), 30), (N_("1 minute"), 60)]
GiB = 1 << 30


def one_line(e, n=300):
    return " ".join(str(e).split())[:n]


def age_text(d):
    return "?" if d is None else tr("today") if d == 0 else tr("1 day") if d == 1 else tr("%d days") % d


class App:
    def __init__(self, ui, host, boot=False, spawn=None):
        self.ui, self.host, self.boot, self.spawn = ui, host, boot, spawn
        host._interactive = False
        self.user = os.environ.get("SUDO_USER", "")

    def call(self, name, args):
        old = self.host.out
        self.host.out = io.StringIO()
        self.host.puzzle = self.host.recipe_path = None
        try:
            cmds.COMMANDS[name](self.host, args)
            return True, self.host.out.getvalue()
        except PzError as e:
            return False, one_line(e)
        finally:
            self.host.out = old
            self.host.puzzle = self.host.recipe_path = None

    def tell(self, title, text, warn=False):
        self.ui.message(title, text, warn=warn)

    def data(self):
        rows, menu = cmds._menu_rows(self.host)
        return [r for r in rows if r["name"]], menu, Z.load_all(self.host)

    def home(self):
        try:
            return pwd.getpwnam(self.user).pw_dir if self.user else "/root"
        except KeyError:
            return "/root"

    # ------------------------------------------------------------ main list
    def main(self, first=None):
        ui = self.ui
        sel = 0
        if first == "new":
            self.new_puzzle()
        while True:
            rows, menu, infos = self.data()
            jb = jobs.all_jobs(self.host)
            ui.step_text = ""
            items = []
            for r in rows:
                st = [t for t, on in ((tr("running"), r["running"]), (tr("starts first"), r["default"]), (tr("starts next"), r["staged"]),
                                      (tr("update ready"), r["update_ready"])) if on]
                if r["name"] in jb and jb[r["name"]]["state"] == "running":
                    st = [tr("being built")]
                items.append("%-18.18s %-30.30s %s" % (r["title"], ", ".join(st), age_text(r["age_days"])))
            for n, d in sorted(jb.items()):
                if not any(r["name"] == n for r in rows) or d["state"] == "failed":
                    items.append("%-18.18s %-30.30s" % (Z.title_of(infos, n), tr("being built") if d["state"] == "running" else
                                                         tr("did not work: press Enter") if d["state"] == "failed" else tr("done: press Enter")))
            waiting = [(n, built) for n, built in cmds.unbuilt(self.host, Z.deployments(self.host), infos) if n not in jb]
            for n, built in waiting:
                items.append("%-18.18s %-30.30s" % (Z.title_of(infos, n), tr("built, not in the boot menu") if built else tr("not built yet")))
            nrows = len(items)
            items += [tr("New puzzle"), tr("Get a shared puzzle"),
                      tr("Boot menu: waits %d seconds") % menu["ask"] if menu["ask"] else tr("Boot menu: starts the first puzzle at once")]
            names = [r["name"] for r in rows] + [n for n in sorted(jb) if not any(r["name"] == n for r in rows) or jb[n]["state"] == "failed"]
            names += [n for n, _ in waiting]
            text = tr("These are the puzzles on this computer. Pick one to change it, or make a new one. The first puzzle starts by "
                    "itself when you turn the computer on.") if rows else tr("No puzzles are kept yet.")
            try:
                i = ui.menu(tr("Your puzzles"), items, text, selected=sel, hotkeys="n",
                            footer=N_("Enter: open   n: new puzzle   Esc: leave"))
            except Back:
                if self.boot and any(d["state"] == "running" for d in jobs.all_jobs(self.host).values()):
                    if ui.menu(tr("Work is going on"), [tr("Keep waiting"), tr("Restart anyway (this stops the work)")],
                               tr("A puzzle is still being built. Restarting now stops it and nothing is kept."), back=False) == 0:
                        continue
                return
            if i == -ord("n"):
                i = nrows
            sel = i
            try:
                if i < nrows:
                    n = names[i]
                    if n in jb:
                        self.watch(n)
                    elif any(n == w for w, _ in waiting):
                        self.build_saved(n)
                    else:
                        self.manage(next(r for r in rows if r["name"] == n), rows, infos)
                elif i == nrows:
                    self.new_puzzle()
                elif i == nrows + 1:
                    self.get_shared()
                else:
                    self.waiting_time(menu)
            except Back:
                pass
            except PzError as e:
                self.tell(tr("That did not work"), one_line(e), warn=True)

    # ------------------------------------------------------------ watch a job
    def watch(self, name):
        meter = jobs.Meter()
        ui, host = self.ui, self.host

        def poll():
            d = jobs.read(host, name) or {"state": "failed", "error": "The record of this work is gone."}
            try:
                text = open(host.path(jobs.log_path(name)), errors="replace").read()[-20000:]
            except OSError:
                text = ""
            stage, frac, line = jobs.progress_of(text)
            if stage.startswith("Downloading"):
                frac, line = meter.show(text, jobs.received())
            return tr(stage), frac, line, d["state"] != "running"
        title = tr("Working on '%s'") % name
        if not ui.progress(title, poll):
            return
        d = jobs.read(host, name) or {}
        if os.path.exists(host.path(jobs.status_path(name))):
            os.remove(host.path(jobs.status_path(name)))
        if d.get("state") == "done":
            if d.get("kind") in ("new", "change", "build") and d.get("in_menu"):
                self.tell(tr("Done"), tr("It is in the boot menu now. The puzzle that started before still starts first; change that under "
                          "Your puzzles > the puzzle > Start it by default."))
            elif d.get("kind") == "update":
                self.tell(tr("Done"), tr("The update is ready. It starts the next time you restart the computer."))
            else:
                self.tell(tr("Done"), tr("It is ready and starts after the next restart of the computer."))
        else:
            self.tell(tr("It did not work"), d.get("error") or tr("Something went wrong. Nothing was changed."), warn=True)

    # ------------------------------------------------------------ new puzzle
    def pick(self, rec, pieces, name=None):
        """Desktop, shell, extras, anything else. rec: what is chosen now (or None). Returns a Recipe."""
        ui = self.ui
        desk = cmds._first([(n, p) for n, p in pieces.items() if p.kind == "desktop"], (rec.desktop if rec else "plasma"))
        shell = cmds._first([(n, p.summary) for n, p in pieces.items() if p.kind == "shell"], (rec.shell if rec else "bash"))
        extras = sorted((n, p.summary) for n, p in pieces.items() if p.kind == "extra" and n != "look" and n not in P.internal(pieces))
        if not desk or not shell:
            raise PzError("this system has no desktop or shell pieces (%s is empty or damaged), so nothing can be chosen" % C.SYSTEM_PIECES)
        if rec:
            st = {"d": next((i for i, x in enumerate(desk) if x[0] == rec.desktop), 0), "s": 0,
                  "l": 0 if "look" in rec.pieces else 1, "e": {n for n, _ in extras if n in rec.pieces}, "x": " ".join(rec.packages + rec.flatpaks)}
        else:
            st = {"d": 0, "l": 0, "s": 0, "e": set(), "x": ""}
        total = 6 if name is not None else 5
        i = 0
        back = False
        while i < 5:
            desktop = desk[st["d"]][0]
            if i == 1 and not cmds.has_look(pieces, desktop):
                i = 0 if back else 2
            ui.step_text = tr("step %d of %d") % (max(i - 1, 0) + (2 if name is not None else 1), total)   # the look belongs to the desktop
            back = False
            extra = [x for x in extras if P.fits(pieces[x[0]], desktop)]
            try:
                if i == 0:
                    st["d"] = ui.menu(tr("Which desktop?"), [self.desktop_line(n, p) for n, p in desk],
                                      tr("The desktop is what you see after you log in. MB is what it uses 2 minutes after login (measured)."),
                                      selected=st["d"])
                elif i == 1:
                    st["l"] = ui.menu(tr("How should %s look?") % desktop, ["%-14s %s" % (tr(a), tr(b)) for a, b in cmds.LOOKS_SHORT],
                                      tr("The PuzzleOS look also brings the Welcome app and the Help Center. It needs about 250 MB more, "
                                      "and you can switch it off later."), selected=st["l"])
                elif i == 2:
                    st["s"] = ui.menu(tr("Which shell?"), ["%-10s %s" % (n, tr(s)) for n, s in shell],
                                      tr("The shell is the command line in the terminal."), selected=st["s"])
                elif i == 3:
                    ticked = ui.checks(tr("Extras"), ["%-10s %s" % (n, tr(s)) for n, s in extra], {k for k, x in enumerate(extra) if x[0] in st["e"]},
                                       tr("Tick what you want in this puzzle. You can skip all of them.") if extra else tr("There are no extras."))
                    st["e"] = {extra[k][0] for k in ticked}
                else:
                    st["x"] = self.anything_else(st["x"])
                i += 1
            except Back:
                if i == 0:
                    raise
                i -= 1
                back = True
        pk, fp = self.split_names(st["x"])
        look = {"look"} if st["l"] == 0 and cmds.has_look(pieces, desktop) else set()
        return R.Recipe(desk[st["d"]][0], shell[st["s"]][0], sorted(st["e"] | look), packages=pk, flatpaks=fp)

    @staticmethod
    def desktop_line(n, p):
        mb = ("%d MB" % p.memory["mb"]) if p.memory else tr("untested")
        return "%-9s %10s  %s" % (n, mb, tr(p.summary))

    @staticmethod
    def split_names(text):
        words = text.split()
        return ([w for w in words if not C.RE_FLATPAK.fullmatch(w)], [w for w in words if C.RE_FLATPAK.fullmatch(w)])

    def anything_else(self, text):
        """Package names (Fedora) and Flatpak ids, separated by spaces. Unknown ones are named and asked again."""
        ui, err = self.ui, ""
        prompt = tr("Type names of programs, separated by spaces: Fedora packages (htop) and Flathub apps "
                  "(org.gimp.GIMP). Start with ? to search (?gimp). Leave it empty for nothing.")
        while True:
            text = ui.text(tr("Anything else?"), prompt, text, err)
            err = ""
            if text.strip().startswith("?"):
                term = text.strip()[1:].strip()
                try:
                    found = B.search(self.host, term)
                    self.tell(tr("Search: %s") % term, "\n".join(found) if found else tr("Nothing found (or not online). Names are checked again when you build."))
                except PzError as e:
                    err = one_line(e, 70)
                text = ""
                continue
            pk, fp = self.split_names(text)
            bad = [w for w in text.split() if w in pk and not C.RE_PACKAGE.fullmatch(w)]
            if bad or len(set(pk)) != len(pk) or len(set(fp)) != len(fp) or len(pk) + len(fp) > 150:
                err = tr("Not a name: %s") % (", ".join(b[:20] for b in bad[:3]) or tr("a name twice or too many names"))
                continue
            try:
                miss = B.lookup(self.host, pk, fp)
            except PzError:
                return text.strip()
            if miss:
                err = tr("Not found: %s. Fix or delete them.") % ", ".join(m.split(" ", 1)[1] for m in miss[:4])
                continue
            return text.strip()

    def describe(self, rec, est=None):
        L = [tr("Desktop:  %s") % rec.desktop, tr("Shell:    %s") % rec.shell, tr("Extras:   %s") % (", ".join(rec.pieces) or tr("none")),
             tr("Programs: %s") % (" ".join(rec.packages + rec.flatpaks) or tr("none"))]
        if est:
            L += ["", tr("Download: about %s GiB    Disk space: about %s GiB") % (num(est["download"] / GiB), num(est["space"] / GiB)),
                  tr("It takes 15 to 40 minutes. You can leave this screen: the work goes on. If it fails, nothing is changed.")]
        return L

    def new_puzzle(self):
        ui, host = self.ui, self.host
        try:
            cmds.room_check(host)
        except PzError as e:
            return self.tell(tr("No room for another puzzle"), one_line(e), warn=True)
        pieces, errors = P.load_all(host)
        name, rec, err = "", None, ""
        i = 0
        while True:
            try:
                if i == 0:
                    ui.step_text = tr("step %d of %d") % (1, 6)
                    name = ui.text(tr("Name of the new puzzle"), tr("Pick a short name: small letters, digits and - (for example: games). "
                                   "You can give it a nicer title later."), name, err)
                    err = ""
                    if not C.RE_NAME.fullmatch(name):
                        err = tr("Small letters, digits and - only, starting with a letter, up to 24 characters.")
                        continue
                    if name in Z.load_all(host) or name in jobs.all_jobs(host):
                        err = tr("There is already a puzzle with that name.")
                        continue
                    i = 1
                elif i == 1:
                    rec = self.pick(rec, pieces, name)
                    i = 2
                else:
                    ui.step_text = tr("step %d of %d") % (6, 6)
                    try:
                        resolve.resolve(rec, pieces, errors)
                        plan, est, free = cmds.new_check(host, name, rec)
                    except PzError as e:
                        self.tell(tr("This cannot be made"), one_line(e), warn=True)
                        i = 1
                        continue
                    k = ui.menu(tr("Ready to make '%s'") % name, [tr("Build it now"), tr("Go back and change something")], "\n".join(self.describe(rec, est)))
                    if k == 1:
                        i = 1
                        continue
                    break
            except Back:
                if i == 0:
                    return
                i -= 1
        ui.step_text = ""
        try:
            cmds.make_puzzle(host, name, rec)
            jobs.start(host, name, "new", self.spawn)
        except PzError as e:
            return self.tell(tr("This cannot be made"), one_line(e), warn=True)
        self.watch(name)

    def build_saved(self, name):
        ui, host = self.ui, self.host
        k = ui.menu(name, [tr("Build it now"), tr("Remove it")], tr("The recipe is saved; it is not in the boot menu yet."))
        if k == 1:
            if ui.menu(tr("Remove '%s'?") % name, [tr("No, keep it"), tr("Yes, remove it")], tr("This throws the saved recipe away."), back=False) == 1:
                ok, out = self.call("pzdrop", [name, "--yes"])
                if not ok:
                    self.tell(tr("That did not work"), out, warn=True)
            return
        try:
            host.recipe_path = Z.own_recipe(host, name)
            rec = store.load_recipe(host)
        finally:
            host.recipe_path = None
        _, est, _ = cmds.new_check(host, name, rec)
        if ui.menu(tr("Ready to make '%s'") % name, [tr("Build it now"), tr("Cancel")], "\n".join(self.describe(rec, est)), back=False) != 0:
            return
        jobs.start(host, name, "build", self.spawn)
        self.watch(name)

    # ------------------------------------------------------------ manage one
    def manage(self, row, rows, infos):
        ui, host = self.ui, self.host
        name = row["name"]
        sel = 0
        while True:
            acts = [tr("Start it by default"), tr("Rename"), tr("Change pieces"), tr("Update"), tr("Export its recipe"), tr("Import a recipe"), tr("Share it"),
                    tr("Remove")]
            if row["default"] and not row["staged"]:
                acts[0] = tr("Start it by default (it already is)")
            try:
                i = ui.menu("%s" % row["title"], acts, tr("%s%s. Everything here changes only this puzzle; your files in the home folder "
                            "are shared by all puzzles.") % (name, tr(", running now") if row["running"] else ""), selected=sel)
            except Back:
                return
            sel = i
            ok, out = True, ""
            if i == 0:
                ok, out = self.call("pzmenu", ["--default", name])
            elif i == 1:
                try:
                    t = ui.validated(tr("Rename"), tr("A new title for the boot menu (the name %s stays inside). Letters, digits, spaces and . _ ( ) + - "
                                     "are fine, up to 24 characters.") % name, self.title_check, row["title"])
                except Back:
                    continue
                ok, out = self.call("pzmenu", ["--rename", name, t])
            elif i == 2:
                self.change(row, None)
                continue
            elif i == 3:
                if not row["running"]:
                    self.tell(tr("Update this puzzle while it runs"), tr("A puzzle is updated while it is running: start '%s' from the boot menu, "
                              "then open Puzzles there. (Updating it from here would give it the settings of the puzzle that is running.)") % name)
                    continue
                jobs.start(host, name, "update", self.spawn)
                self.watch(name)
                continue
            elif i == 4:
                self.export(name, row)
                continue
            elif i == 5:
                self.change(row, "import")
                continue
            elif i == 6:
                self.share(name, row)
                continue
            else:
                if row["running"]:
                    self.tell(tr("Cannot remove it"), tr("'%s' is running. Start another puzzle first, then remove this one.") % name)
                    continue
                if len([r for r in rows if not r["staged"]]) < 2:
                    self.tell(tr("Cannot remove it"), tr("'%s' is the only puzzle on this computer, so it cannot be removed.") % name)
                    continue
                if ui.menu(tr("Remove '%s'?") % row["title"], [tr("No, keep it"), tr("Yes, remove it")],
                           tr("This takes the system of '%s' off this computer. Your files in the home folder stay.") % name, back=False) != 1:
                    continue
                ok, out = self.call("pzdrop", [name, "--yes"])
                if ok:
                    self.tell(tr("Removed"), tr("'%s' is removed.") % name)
                    return
            if not ok:
                self.tell(tr("That did not work"), out, warn=True)
            else:
                rows2, _, _ = self.data()
                row = next((r for r in rows2 if r["name"] == name), row)

    @staticmethod
    def title_check(t):
        if not C.RE_TITLE.fullmatch(t):
            raise ValueError(tr("1 to 24 characters: letters, digits, spaces and . _ ( ) + -"))
        return t

    def recipe_source(self, row):
        """The recipe file of a puzzle, or None for /etc/puzzle/recipe. Raises PzError if the puzzle has none."""
        host, name = self.host, row["name"]
        own = Z.own_recipe(host, name)
        if own:
            return own
        if row["running"]:
            host.recipe_path = None
            if store.read_recipe_bytes(host) is None:
                raise PzError(tr("'%s' has no recipe: it is the plain PuzzleOS Base. To get a custom system, make a New puzzle.") % name)
            return None
        if os.path.isfile(host.path(Z.pdir(name) + "/recipe")):
            return Z.pdir(name) + "/recipe"
        raise PzError(tr("'%s' has no recipe on this computer, so its pieces cannot be changed. Make a New puzzle instead.") % name)

    def change(self, row, how):
        ui, host, name = self.ui, self.host, row["name"]
        try:
            src = self.recipe_source(row)
            host.recipe_path = src
            old = store.read_recipe_bytes(host).decode()
            cur = R.parse(old)
        except PzError as e:
            host.recipe_path = None
            return self.tell(tr("Cannot change it"), one_line(e), warn=True)
        host.recipe_path = None
        pieces, errors = P.load_all(host)
        try:
            if how == "import":
                path = ui.text(tr("Import a recipe"), tr("Where is the recipe file? It replaces the pieces of '%s'; the system is rebuilt.") % name,
                               self.home() + "/")
                rec = cmds.read_recipe_file(path.strip())
            else:
                rec = self.pick(cur, pieces)
            resolve.resolve(rec, pieces, errors)
            host.recipe_path = src
            _, plan = B.make_plan(host, rec)
            est = B.estimate(host, plan, B.pull_refs(plan, B.own_ref(host)))
        except Back:
            host.recipe_path = None
            return
        except PzError as e:
            host.recipe_path = None
            return self.tell(tr("This cannot be used"), one_line(e), warn=True)
        host.recipe_path = None
        if rec == cur:
            return self.tell(tr("Nothing to change"), tr("That is the same as the pieces '%s' has now.") % name)
        text = "\n".join(self.describe(rec, est)) + ("\n\n" + tr("It starts after the next restart of the computer.") if row["running"] else "")
        if ui.menu(tr("Rebuild '%s'?") % name, [tr("Rebuild it now"), tr("Cancel")], text, back=False) != 0:
            return
        try:
            host.recipe_path = src
            store.save_recipe(host, rec)
            info = Z.load_info(host, name)
            if src and info and not info.get("own_recipe"):
                info["own_recipe"] = True
                Z.save_info(host, info)
            host.recipe_path = None
            jobs.start(host, name, "change-running" if row["running"] else "change", self.spawn, old_recipe=old,
                       recipe_path=src or C.RECIPE_PATH)
        except PzError as e:
            host.recipe_path = None
            return self.tell(tr("This cannot be made"), one_line(e), warn=True)
        self.watch(name)

    def export(self, name, row):
        ui, host = self.ui, self.host
        try:
            src = self.recipe_source(row)
            host.recipe_path = src
            data = store.read_recipe_bytes(host).decode()
        except PzError as e:
            return self.tell(tr("Cannot export it"), one_line(e), warn=True)
        finally:
            host.recipe_path = None
        try:
            path = ui.text(tr("Export the recipe"), tr("Where should the recipe of '%s' be saved? You can take the file to another computer "
                           "and use 'Import a recipe' or 'New puzzle' there.") % name, "%s/%s.recipe" % (self.home(), name)).strip()
        except Back:
            return
        if not path.startswith("/") or os.path.exists(host.path(path)):
            return self.tell(tr("Not saved"), tr("Give a full path (starting with /) of a file that does not exist yet. Nothing was written."), warn=True)
        try:
            S.write_new(host.path(path), data, self.user)
        except PzError as e:
            return self.tell(tr("Not saved"), one_line(e), warn=True)
        self.tell(tr("Saved"), tr("The recipe is saved as %s") % path)

    def share(self, name, row):
        ui, host = self.ui, self.host
        try:
            host.recipe_path = self.recipe_source(row)
            rec = store.load_recipe(host)
            host.recipe_path = None
            public = ui.text(tr("Share '%s'") % name, tr("The name written into the file. Others will see it."), name)
            text, left = S.draft(host, rec, public, ui.text(tr("Share '%s'") % name, tr("One line about it, or nothing.")).strip(),
                                 lambda lines: ui.pager(tr("Your own piece"), lines) or ui.menu(
                                     tr("Carry its names?"), [tr("No"), tr("Yes, as plain package and app names")], back=False) == 1)
            ui.pager(tr("Read the file before you save it"), S.preview(text, left))
            path = ui.text(tr("Save the file"), tr("Where? Nothing is uploaded: you put the file where you like."),
                           "%s/%s.puzzle" % (self.home(), public)).strip()
            if not path.startswith("/"):
                return self.tell(tr("Not saved"), tr("Give a full path (starting with /). Nothing was written."), warn=True)
            S.write_new(host.path(path), text, self.user)
        except Back:
            return
        except PzError as e:
            return self.tell(tr("Not shared"), one_line(e), warn=True)
        finally:
            host.recipe_path = None
        self.tell(tr("Saved"), tr("Saved as %s. Nothing was uploaded.") % path)

    def get_shared(self):
        ui, host = self.ui, self.host
        try:
            where = ui.text(tr("Get a shared puzzle"), tr("The https:// link of the file, or its full path. It is shown to you first; "
                            "nothing is built.")).strip()
            shared = S.parse(S.load(where))
            ui.pager(tr("Read this before you save it"), S.report(shared, S.check(host, shared), where))
            name = S.free_name(host, shared.name)
            if ui.menu(tr("Save it as '%s'?") % name, [tr("No, do not save it"), tr("Yes, save the recipe")], tr(S.TRUST), back=False) != 1:
                return
            S.save(host, shared, name)
        except Back:
            return
        except PzError as e:
            return self.tell(tr("That did not work"), one_line(e), warn=True)
        self.tell(tr("Saved"), tr("'%s' is in your puzzles as 'not built yet'. Nothing was built. Press Enter on it there to build it.") % name)

    def waiting_time(self, menu):
        cur = next((i for i, w in enumerate(WAITS) if w[1] == menu["ask"]), 0)
        try:
            i = self.ui.menu(tr("Boot menu"), [tr(w[0]) for w in WAITS], tr("How long should the boot menu wait before the first puzzle starts?"), selected=cur)
        except Back:
            return
        ok, out = self.call("pzmenu", ["--no-ask"] if WAITS[i][1] is None else ["--ask", str(WAITS[i][1])])
        if not ok:
            self.tell(tr("That did not work"), out, warn=True)


def main(host, argv):
    boot, screen, job = False, None, None
    a = list(argv)
    while a:
        x = a.pop(0)
        if x == "--boot":
            boot = True
        elif x == "--screen" and a:
            screen = a.pop(0)
        elif x == "--job" and len(a) >= 2:
            job = (a.pop(0), a.pop(0))
        else:
            raise PzError("pzui takes no arguments (it opens the puzzle screens)", 2)
    if job:
        host.need_root("pzui")
        if job[1] not in jobs.STEPS:
            raise PzError("unknown work", 2)
        return jobs.work(host, Z.check_name(job[0]), job[1])
    if not host.is_root and not host.rootless:
        prog = "sudo" if sys.stdin.isatty() else "pkexec"
        full = [prog] + (["-p", "Password for %p to manage puzzles: "] if prog == "sudo" else []) + ["/usr/bin/pzui"] + list(argv)
        try:
            os.execvp(prog, full)
        except OSError:
            raise PzError("pzui changes the system, so it needs an administrator: run 'sudo pzui'", 3)
    os.environ.setdefault("ESCDELAY", "25")
    start()
    try:
        locale.setlocale(locale.LC_CTYPE, "C.UTF-8")  # umlauts also when started with LANG=C
    except locale.Error:
        pass

    def run(scr):
        App(UI(scr), host, boot).main(screen)
    try:
        curses.wrapper(run)
    except Exception as e:
        text = ("\nThe puzzle screens stopped because of a mistake in the program (%s: %s).\nNothing was changed by that.\n"
                % (type(e).__name__, one_line(e, 120)))
        sys.stderr.write(fit(text, sys.stderr))
        return 1
    return 0
