"""The commands. Each takes (host, argv) and returns an exit code; errors are PzError. Output is plain words."""
import argparse
import contextlib
import fcntl
import functools
import glob
import json
import os
import re
import shutil
import stat
import sys
import time

from . import accounts as A
from . import live as L
from . import build as B
from . import consts as C
from . import hand as H
from . import pieces as P
from . import recipe as R
from . import resolve
from . import puzzles as Z
from . import store
from .errors import PzError, RecipeError
from .wrap import fit
from .l10n import N_


class Args(argparse.ArgumentParser):
    def __init__(self, prog, **kw):
        super().__init__(prog=prog, add_help=True, **kw)

    def error(self, message):
        raise PzError("%s (try --help)" % message, 2)


def printable(s):
    """Text from a file that is shown to the person: control characters are made visible, never sent to the terminal."""
    return re.sub(r"[^\n -~]", lambda m: "\\x%02x" % ord(m.group()) if ord(m.group()) < 256 else "\\u%04x" % ord(m.group()), s)


def emit(host, obj):
    host.say(json.dumps(obj, indent=2, sort_keys=True))


def memory_text(p):
    return "%d MB (%s)" % (p.memory["mb"], p.memory["date"]) if p.memory else "-"


def table(host, rows, head):
    rows = [head] + rows
    w = [max(len(r[i]) for r in rows) for i in range(len(head))]
    for r in rows:
        host.say("  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip())


# ---------------------------------------------------------------- pzls, pzcat, pzdump (read only)
def pzls(host, argv):
    a = Args("pzls", description="List the pieces.")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    pieces, errors = P.load_all(host)
    rec = store.load_recipe(host, required=False)
    chosen, needed = set(), set()
    if rec:
        chosen = set(rec.pieces) | {x for x in (rec.desktop, rec.shell) if x}
        try:
            plan = resolve.resolve(rec, pieces, errors)
            needed = set(plan.names) - chosen
        except PzError:
            pass
    if o.json:
        emit(host, {"pieces": [dict(pieces[n].to_data(), in_recipe=n in chosen, needed=n in needed) for n in sorted(pieces)],
                    "broken": errors, "by_hand": H.present(host)})
        return 0
    if H.present(host):
        host.say("this system: by hand (%s)\n" % H.FILE)
    rows = []
    for n in sorted(pieces):
        p = pieces[n]
        mark = "yes" if n in chosen else ("needed" if n in needed else "")
        rows.append([n, p.kind, memory_text(p), mark, "yours" if p.yours else "", p.summary])
    for n in sorted(errors):
        rows.append([n, "?", "", "", "BROKEN", errors[n][:80]])
    table(host, rows, ["NAME", "KIND", "MEMORY", "IN RECIPE", "FROM", "SUMMARY"])
    return 0


def pzcat(host, argv):
    a = Args("pzcat", description="Show everything a piece contains.")
    a.add_argument("name")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    if not C.RE_NAME.fullmatch(o.name):
        raise PzError("pzcat: '%s' is not a piece name" % o.name[:40], 2)
    pieces, errors = P.load_all(host)
    if o.name in errors:
        raise PzError(errors[o.name])
    p = pieces.get(o.name)
    if not p:
        raise PzError("there is no piece '%s' (pzls lists them)" % o.name)
    files = P.scan_tree(os.path.join(p.path, "files"), 0 if host.is_root else None) if p.has_files else []
    build = ""
    if p.has_build:
        with open(os.path.join(p.path, "build.sh"), encoding="utf-8", errors="replace") as f:
            build = f.read(C.MAX_BUILD_SH_BYTES)
    base = (p.base or (C.OFFICIAL if p.name == "plasma" else C.UBLUE_BASE)) if p.kind == "desktop" else None
    if o.json:
        d = p.to_data()
        d["base_image"] = base
        d["directory"] = p.path
        d["files"] = [{"path": r, "dir": isdir} for r, isdir in files]
        d["build_sh"] = build
        emit(host, d)
        return 0
    host.say("%s (%s, %s)" % (p.name, p.kind, "yours: it can run code as root while the image is built" if p.yours else "from the image"))
    host.say(p.summary)
    host.say("memory after login: " + memory_text(p))
    if base:
        host.say("base image: " + base)
    if p.session:
        host.say("login session: " + p.session)
    for label, v in (("needs", p.needs), ("conflicts", p.conflicts), ("packages", p.packages), ("removes", p.remove),
                     ("Flatpak apps", p.flatpaks), ("services", p.services)):
        host.say("%s: %s" % (label, ", ".join(v) if v else "-"))
    for k, pk in sorted((p.desktops or {}).items()):
        host.say("with %s: %s" % (k, ", ".join(pk) or "nothing more"))
    for k, ov in sorted(p.options.items()):
        host.say("option %s: %s (default %s)" % (k, ", ".join(sorted(ov["packages"])), ov["default"]))
    host.say("files:" + (" (here: %s/files, copied to / of the image)" % p.path if files else " -"))
    for r, isdir in files:
        if not isdir:
            host.say("  /" + r)
    if p.has_build:
        host.say("build.sh (runs as root while the image is built; here: %s/build.sh):" % p.path)
        for line in printable(build).splitlines():
            host.say("  | " + line)
    return 0


def pzdump(host, argv):
    a = Args("pzdump", description="Show the recipe and what it leads to.")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    raw = store.read_recipe_bytes(host)
    if raw is None:
        found = [host.path(H.FILE)] if H.present(host) else []
        if not found and L.is_live(host):
            found = sorted(glob.glob(host.path("/mnt/ostree/deploy/default/deploy/*") + H.FILE))
        if found:
            with open(found[0], encoding="utf-8", errors="replace") as f:
                text = f.read(H.MAX_CONTAINERFILE)
            if o.json:
                emit(host, {"by_hand": True, "containerfile": text, "path": found[0]})
            else:
                host.say("by hand: %s" % found[0])
                for line in printable(text).splitlines():
                    host.say("  | " + line)
            return 0
        if L.is_live(host) and os.path.exists(host.path(L.MODE_FILE)):
            raise PzError("there is no recipe")
        raise PzError("there is no recipe (%s); this system is plain Base. Start one with: sudo pzinit" % C.RECIPE_PATH)
    rec, plan = B.make_plan(host)
    state = store.load_json(host, Z.state_file(host)) or {}
    if o.json:
        emit(host, {"recipe": rec.to_data(), "recipe_text": R.dump(rec), "plan": plan.to_data(),
                    "built": bool(state.get("built")), "switched": bool(state.get("switched"))})
        return 0
    host.say("recipe:")
    for line in R.dump(rec).splitlines():
        host.say("  " + line)
    host.say("base: " + ("the PuzzleOS image (%s)" % plan.base_ref if plan.base == C.BASE_PUZZLEOS
                         else "Universal Blue %s, plus the PuzzleOS tools" % plan.base_ref.rsplit("/", 1)[1].split(":")[0]))
    host.say("pieces: " + ", ".join("%s%s" % (p.name, " (yours)" if p.yours else "") +
                                    ("" if plan.reasons[p.name] == "recipe" else " [%s]" % plan.reasons[p.name]) for p in plan.order))
    host.say("your own packages: " + (" ".join(rec.packages) or "-"))
    host.say("your own Flatpak apps: " + (" ".join(rec.flatpaks) or "-"))
    host.say("packages (%d): %s" % (len(plan.packages), " ".join(plan.packages) or "-"))
    host.say("removed packages: " + (" ".join(plan.remove) or "-"))
    host.say("Flatpak apps: " + (" ".join(plan.flatpaks) or "-"))
    host.say("services: " + (" ".join(plan.services) or "-"))
    if plan.build_scripts:
        host.say("build.sh runs for: " + ", ".join(plan.build_scripts))
    b = state.get("built")
    host.say("last build: " + (("%s, recipe %s" % (b["image"], "unchanged" if b["recipe_sha256"] == R.digest(rec) else "CHANGED since"))
                               if b else "none yet"))
    return 0


# ---------------------------------------------------------------- recipe editing (root)
def _menu(host, title, names, multi=False, neutral=False):
    host.say(title)
    for i, n in enumerate(names, 1):
        host.say("  %d. %s%s" % (i, n[0], "  (recommended)" if i == 1 and not multi and not neutral else ""))
        host.say("       " + n[1])
    while True:
        ans = host.ask("choice%s: " % (" (numbers separated by spaces, Enter for none)" if multi else "" if neutral else " [1]")).strip()
        try:
            if multi:
                sel = [int(x) for x in ans.split()]
                if all(1 <= x <= len(names) for x in sel) and len(set(sel)) == len(sel):
                    return [names[x - 1][0] for x in sel]
            else:
                x = int(ans) if ans or neutral else 1
                if 1 <= x <= len(names):
                    return names[x - 1][0]
        except ValueError:
            pass
        host.say("please type a number from the list")


LOOKS = [(N_("PuzzleOS look"), "Purple and dark, with the Welcome app and the Help Center. About 250 MB more. You can switch it off later."),
         (N_("as it comes"), "The desktop as its makers ship it, nothing extra. 'pzadd look' adds the look later.")]

LOOKS_SHORT = [(LOOKS[0][0], N_("purple and dark, like Base")), (LOOKS[1][0], N_("as its makers ship it, nothing extra"))]


def _choose(host, pieces):
    """Desktop, the look if there is one for it, shell, extras. Returns a Recipe."""
    by = lambda kind: [(n, p.summary) for n, p in pieces.items() if p.kind == kind]
    host.say("Answer with a number. Where one choice is recommended, it is the first.\n")
    desktop = _menu(host, "desktop:", _first(by("desktop"), "plasma"))
    look = []
    if has_look(pieces, desktop) and _menu(host, "\nhow should %s look?" % desktop, LOOKS, neutral=True) == LOOKS[0][0]:
        look = ["look"]
    shell = _menu(host, "\nshell:", _first(by("shell"), "bash"))
    extras = _menu(host, "\nextra pieces:", sorted((n, s) for n, s in by("extra") if n != "look" and n not in P.internal(pieces)
                                                   and P.fits(pieces[n], desktop)), multi=True)
    return R.Recipe(desktop, shell, look + extras)


def has_look(pieces, desktop):
    return "look" in pieces and P.fits(pieces["look"], desktop)


def _first(names, want):
    return sorted(names, key=lambda n: (n[0] != want, n[0]))


def pzinit(host, argv):
    host.need_root("pzinit")
    a = Args("pzinit", description="Ask for the choices and write the recipe.")
    a.add_argument("--desktop")
    a.add_argument("--shell")
    a.add_argument("--piece", action="append", default=[])
    a.add_argument("--force", action="store_true", help="replace an existing recipe")
    o = a.parse_args(argv)
    if store.read_recipe_bytes(host) is not None and not o.force:
        raise PzError("there is already a recipe (%s). 'pzdump' shows it, 'pzadd' and 'pzrm' change it, 'pzinit --force' starts over."
                      % C.RECIPE_PATH)
    pieces, errors = P.load_all(host)
    if o.desktop or o.shell or o.piece:
        rec = R.Recipe(o.desktop or "plasma", o.shell or "bash", sorted(set(o.piece)))
    elif host.interactive():
        rec = _choose(host, pieces)
    else:
        raise PzError("pzinit asks questions and there is no terminal; give --desktop NAME, --shell NAME and --piece NAME instead", 2)
    resolve.resolve(rec, pieces, errors)           # refuse a recipe that cannot work before writing it
    store.save_recipe(host, rec)
    host.say("wrote %s:" % C.RECIPE_PATH)
    for line in R.dump(rec).splitlines():
        host.say("  " + line)
    host.say("next: 'pzdump' shows what it leads to, 'sudo pzmk' builds it.")
    return 0


def _edit_names(host, cmd, add, o):
    kind, rx, val = ("package", C.RE_PACKAGE, o.package) if o.package else ("flatpak", C.RE_FLATPAK, o.flatpak)
    if not rx.fullmatch(val):
        raise PzError("%s: '%s' is not a valid %s name (names only, no options, paths, URLs or *)" % (cmd, val[:40], kind), 2)
    rec = store.load_recipe(host)
    new = R.Recipe(rec.desktop, rec.shell, rec.pieces, rec.options, rec.header, rec.packages, rec.flatpaks)
    new.line_of = rec.line_of
    lst = list(getattr(new, kind + "s"))
    if add == (val in lst):
        raise PzError("%s '%s' is %s the recipe" % (kind, val, "already in" if add else "not in"))
    lst = sorted(lst + [val]) if add else [x for x in lst if x != val]
    setattr(new, kind + "s", lst)
    pieces, errors = P.load_all(host)
    if len(R.dump(new).splitlines()) > C.MAX_RECIPE_LINES:
        raise PzError("the recipe would have more than %d lines" % C.MAX_RECIPE_LINES)
    resolve.resolve(new, pieces, errors)
    store.save_recipe(host, new)
    host.say("%s %s %s; 'sudo pzmk' checks that it exists and builds it." % ("added" if add else "removed", kind, val))
    return 0


def _edit(host, name, argv, add):
    cmd = "pzadd" if add else "pzrm"
    host.need_root(cmd)
    a = Args(cmd, description="Add a piece to the recipe." if add else "Remove a piece from the recipe.")
    a.add_argument("name", nargs="?")
    a.add_argument("--package", metavar="NAME", help="a Fedora package")
    a.add_argument("--flatpak", metavar="ID", help="a Flathub application")
    o = a.parse_args(argv)
    _pick(host, None)
    if o.package or o.flatpak:
        if o.name or (o.package and o.flatpak):
            raise PzError("%s: give a piece name, or one --package, or one --flatpak" % cmd, 2)
        return _edit_names(host, cmd, add, o)
    if not o.name:
        raise PzError("%s: give a piece name, --package NAME or --flatpak ID" % cmd, 2)
    if not C.RE_NAME.fullmatch(o.name):
        raise PzError("%s: '%s' is not a piece name" % (cmd, o.name[:40]), 2)
    rec = store.load_recipe(host)
    pieces, errors = P.load_all(host)
    if o.name in errors:
        raise PzError(errors[o.name])
    p = pieces.get(o.name)
    if add and not p:
        raise PzError("there is no piece '%s' (pzls lists them)" % o.name)
    new = R.Recipe(rec.desktop, rec.shell, rec.pieces, rec.options, rec.header, rec.packages, rec.flatpaks)
    new.line_of = rec.line_of
    msgs = []
    if add:
        if p.kind in ("desktop", "shell"):
            old = getattr(new, p.kind)
            setattr(new, p.kind, o.name)
            msgs.append("%s %s%s" % (p.kind, o.name, "" if old == o.name else " (replaces %s)" % old))
            if p.kind == "desktop" and has_look(pieces, o.name) and "look" not in new.pieces:
                msgs.append("the PuzzleOS look for it is a piece of its own, if you want it: sudo pzadd look")
        else:
            if o.name in new.pieces:
                raise PzError("'%s' is already in the recipe" % o.name)
            new.pieces = sorted(new.pieces + [o.name])
            msgs.append("piece " + o.name)
    else:
        if o.name in (rec.desktop, rec.shell):
            raise PzError("'%s' is the %s of this system, and a system needs one. Choose another with 'pzadd NAME'."
                          % (o.name, "desktop" if o.name == rec.desktop else "shell"))
        if o.name not in new.pieces:
            raise PzError("'%s' is not in the recipe" % o.name)
        new.pieces = [x for x in new.pieces if x != o.name]
        new.options = {k: v for k, v in new.options.items() if k[0] != o.name}
        msgs.append("removed piece " + o.name)
    plan = resolve.resolve(new, pieces, errors)    # refuses before anything is written
    store.save_recipe(host, new)
    host.say(("added: " if add else "") + "; ".join(msgs))
    if add:
        if p.needs:
            host.say("%s needs: %s" % (o.name, ", ".join(p.needs)) + " (pulled in by itself)")
        if p.conflicts:
            host.say("%s cannot be used together with: %s" % (o.name, ", ".join(p.conflicts)))
        if p.yours:
            host.say("this is one of your own pieces: it can run code as root while the image is built.")
    else:
        still = [n for n in plan.names if n == o.name]
        if still:
            host.say("%s stays in the system because %s" % (o.name, plan.reasons[o.name]))
    host.say("the system itself did not change; 'sudo pzmk' builds the new recipe.")
    return 0


def pzadd(host, argv):
    return _edit(host, "pzadd", argv, True)


def pzrm(host, argv):
    return _edit(host, "pzrm", argv, False)


# ---------------------------------------------------------------- pzmk, pzsw, pzup, pzback (root)
def _say(host, quiet):
    return (lambda s: None) if quiet else host.say


def _pick(host, name):
    """Which puzzle the build files belong to: the one named, else the running one, else the old single set of files."""
    host.puzzle = Z.check_name(name) if name else Z.running(host)
    host.recipe_path = Z.own_recipe(host, host.puzzle)


def _ensure_info(host):
    if not Z.load_info(host, host.puzzle):
        Z.save_info(host, {"name": host.puzzle, "ref": Z.image_repo(host) + ":" + C.TAG_CURRENT, "transport": "containers-storage",
                           "kept": False, "legacy": False, "time": int(time.time())})


def _after_switch(host):
    """True if the running system stays in the boot menu. A named target is kept too, once it has started."""
    if host.puzzle:
        info = Z.load_info(host, host.puzzle)
        if info and not info.get("kept"):
            info["kept"] = True
            Z.save_info(host, info)
    boot = [d for d in Z.deployments(host) if d["role"] == "booted"]
    if boot and not boot[0]["pinned"]:
        host.say("\nWARNING: the running system is not kept as a puzzle, so it will disappear from the boot menu the next time\n"
                 "a system is staged after this one. To keep it: sudo pzkeep NAME (before you restart).")
        return False
    return True


@contextlib.contextmanager
def _lock(host):
    path = host.path(C.STATE_DIR + "/lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise PzError("another pzmk, pzsw, pzup, pzback or pzdrop is working right now, so this one did nothing. "
                          "Run it again when that one is done.")
        yield
    finally:
        os.close(fd)


def one_at_a_time(command):
    """They share the image tags and the boot menu."""
    @functools.wraps(command)
    def run(host, argv):
        if not (host.is_root or host.rootless) or {"--plan", "-h", "--help"} & set(argv):
            return command(host, argv)
        with _lock(host):
            return command(host, argv)
    return run


@one_at_a_time
def pzmk(host, argv):
    a = Args("pzmk", description="Show the plan, ask, build the image from the recipe.")
    a.add_argument("--yes", action="store_true", help="do not ask")
    a.add_argument("--plan", action="store_true", help="only show the plan")
    a.add_argument("--json", action="store_true")
    a.add_argument("--tools-image", help="testing only: where the PuzzleOS tools are copied from (default: the official image)")
    a.add_argument("--puzzle", metavar="NAME", help="build it as the puzzle NAME (default: the puzzle that is running)")
    o = a.parse_args(argv)
    if not o.plan:
        host.need_root("pzmk")
    if L.is_live(host) and not o.plan:
        L.check_storage(host)
    _pick(host, o.puzzle)
    rec, plan = B.make_plan(host)
    state = store.load_json(host, Z.state_file(host)) or {}
    refs = B.pull_refs(plan, o.tools_image or B.own_ref(host), B.follow(host, (state.get("built") or {}).get("lock")))
    old = (state.get("built") or {}).get("plan")
    changes = resolve.diff_summary(old, plan.to_data())
    need = B.space_needed(host, plan, refs)
    free = host.free_bytes(B.storage_dir(host))
    if o.json:
        if not o.yes and not o.plan:
            raise PzError("pzmk --json cannot ask; add --yes (or --plan to only see the plan)", 2)
        out = {"plan": plan.to_data(), "changes": changes, "space": {"needed": need, "free": free}, "images": refs}
        if o.plan:
            emit(host, out)
            return 0
    else:
        host.say("recipe:")
        for line in R.dump(rec).splitlines():
            host.say("  " + line)
        host.say("\nplan:")
        host.say("  base:      " + refs["base"] + ((" (the signed PuzzleOS image)" if refs["base"] == C.OFFICIAL else " (the PuzzleOS channel this system follows)") if plan.base == C.BASE_PUZZLEOS
                                                    else " (signed by Universal Blue), tools from " + refs["tools"]))
        host.say("  pieces:    " + ", ".join(p.name + (" (yours)" if p.yours else "") for p in plan.order))
        host.say("  packages:  %d to install, %d to remove" % (len(plan.packages), len(plan.remove)))
        host.say("  Flatpaks:  " + (" ".join(plan.flatpaks) or "none") + "   services: " + (" ".join(plan.services) or "none"))
        if plan.build_scripts:
            host.say("  build.sh of these pieces will run as root during the build: " + ", ".join(plan.build_scripts))
        if plan.yours:
            host.say("  YOUR OWN pieces (not from the signed image): " + ", ".join(plan.yours) + ". Read them with 'pzcat NAME'.")
        host.say("  disk:      about %.1f GiB needed, %.1f GiB free" % (need / B.GiB, free / B.GiB))
        host.say("\nchanged since the last build:")
        for c in changes:
            host.say("  - " + c)
        if o.plan:
            return 0
    miss = B.missing_names(host, rec)
    if miss:
        raise PzError("not found in the repositories: %s. Nothing was built. Fix the name ('pzrm --package NAME' / '--flatpak ID') "
                      "or check the spelling." % ", ".join(miss), 1)
    B.check_space(host, plan, refs)
    if host.puzzle:
        _ensure_info(host)
    if not o.yes:
        if not host.interactive():
            raise PzError("pzmk asks before it builds and there is no terminal; add --yes to build without asking", 2)
        if host.ask("\nBuild this now? The running system is not changed. [y/N] ").strip().lower() not in ("y", "yes"):
            raise PzError("not built (you answered no)", 1)
    built = B.build(host, plan, rec, refs, _say(host, o.json), stream=not o.json)
    state["built"] = built
    state["checked"] = True
    store.save_json(host, Z.state_file(host), state)
    if o.json:
        emit(host, {"ok": True, "image": built["image"], "plan": plan.to_data(), "changes": changes, "checks": built["checks"]})
    else:
        host.say("\nbuilt %s and it passed its checks. The running system was not changed.\nnext: %s"
                 % (built["image"], "pzdd /mnt" if L.is_live(host) else "sudo pzsw"))
    return 0


def _bootc_status(host):
    r = host.run([C.BOOTC, "status", "--json"])
    try:
        return json.loads(r.out) if r.rc == 0 else {}
    except ValueError:
        return {}


def _deployed_digest(status):
    st = status.get("status") or {}
    entry = st.get("staged") or st.get("booted") or {}
    return (entry.get("image") or {}).get("imageDigest")


def _switch(host, state, say, stream=True):
    built = state.get("built")
    if not built or not state.get("checked"):
        raise PzError("there is no built image that passed its checks; run 'sudo pzmk' first")
    if not B.image_exists(host, B.tag(host, C.TAG_CURRENT)):
        raise PzError("the built image %s is not in the image storage any more (was it removed?). Run 'sudo pzmk' again." % built["image"])
    deps = [d for d in Z.deployments(host) if d["role"] != "staged"]
    if len(deps) >= C.MAX_PUZZLES + 1:
        raise PzError("there are already %d systems on this computer (the most is %d). Remove one with 'sudo pzdrop NAME' first. "
                      "Nothing was changed." % (len(deps), C.MAX_PUZZLES))
    if host.free_bytes(C.BOOT) < C.BOOT_NEED:
        raise PzError("not enough space in %s for another system: %d MB free, %d MB needed. Remove one with 'sudo pzdrop NAME'. "
                      "Nothing was changed." % (C.BOOT, host.free_bytes(C.BOOT) >> 20, C.BOOT_NEED >> 20))
    size = B.image_size(host, B.tag(host, C.TAG_CURRENT)) or (6 * B.GiB)
    free = host.free_bytes(C.SYSROOT)
    if free < size + B.SYSROOT_EXTRA:
        raise PzError("not enough space on the system disk to stage the new system: %.1f GiB free, about %.1f GiB needed. "
                      "Nothing was changed." % (free / B.GiB, (size + B.SYSROOT_EXTRA) / B.GiB))
    say("staging %s (the running system stays in the boot menu)" % built["image"])
    spec = ((_bootc_status(host).get("spec") or {}).get("image")) or {}
    # `bootc switch` to the name already in use does nothing ("unchanged"); a new build then needs `bootc upgrade`
    if spec.get("image") == built["image"] and spec.get("transport") == "containers-storage":
        argv = [C.BOOTC, "upgrade"]
    else:
        argv = [C.BOOTC, "switch", "--enforce-container-sigpolicy", "--transport", "containers-storage", built["image"]]
    r = host.run(argv, stream=stream)
    if r.rc != 0:
        raise PzError("bootc switch failed (exit %d); nothing was changed" % r.rc, 4)
    want = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Digest}}", B.tag(host, C.TAG_CURRENT)]).out.strip()
    got = _deployed_digest(_bootc_status(host))
    if not want or got != want:
        raise PzError("the new system was not queued: bootc has %s, the build is %s" % (got or "nothing", want or "unknown"), 4)


def _grub_tidy(host):
    try:
        Z.sync_grub(host)
    except PzError as e:
        sys.stderr.write(fit("note: the boot menu entries were not updated: %s\n" % e, sys.stderr))


def _settle(host, name, before):
    """Puts the staged system into the boot menu now, behind the one that starts by default. False if that did not work."""
    if host.run([C.OSTREE, "admin", "finalize-staged"]).rc != 0:
        return False
    infos = Z.load_all(host)
    new = _find(Z.deployments(host), infos, name)
    if not new or new[0]["index"] is None:
        return False
    if not new[0]["pinned"]:
        _ostree(host, "pin", str(new[0]["index"]))
    cur = [d for d in Z.deployments(host) if before and d["checksum"] == before]
    if cur and cur[0]["index"] not in (0, None):
        _ostree(host, "set-default", str(cur[0]["index"]))
    Z.retitle(host, Z.deployments(host), infos)
    _grub_tidy(host)
    return True


@one_at_a_time
def pzsw(host, argv):
    host.need_root("pzsw")
    a = Args("pzsw", description="Make the built image the next system.")
    a.add_argument("--puzzle", metavar="NAME", help="the puzzle to switch to (default: the puzzle that is running)")
    a.add_argument("--keep-default", action="store_true", help="put it in the boot menu now, without making it the one that starts first")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    say = _say(host, o.json)
    if not o.puzzle and H.active(host):
        raise PzError("this system is built by hand from %s; pzup rebuilds it. A recipe cannot take its place while that "
                      "file exists. Nothing was changed." % H.FILE)
    _pick(host, o.puzzle)
    state = store.load_json(host, Z.state_file(host)) or {}
    rec = store.load_recipe(host)
    if state.get("built") and state["built"]["recipe_sha256"] != R.digest(rec):
        raise PzError("the recipe changed since the last build. Run 'sudo pzmk' first, so the system matches what you wrote.")
    first = [d for d in Z.deployments(host) if d["role"] != "staged"][:1]
    if o.keep_default and (not o.puzzle or any(d["role"] == "staged" for d in Z.deployments(host))):
        raise PzError("--keep-default needs --puzzle NAME and no update waiting for a restart", 2)
    _switch(host, state, say, stream=not o.json)
    state.pop("unstaged", None)
    state["switched"] = {"image": state["built"]["image"], "recipe_sha256": state["built"]["recipe_sha256"]}
    store.save_json(host, Z.state_file(host), state)
    inmenu = False
    if o.keep_default:
        info = Z.load_info(host, host.puzzle)
        if info and not info.get("kept"):
            info["kept"] = True
            Z.save_info(host, info)
        inmenu = _settle(host, host.puzzle, first[0]["checksum"] if first and Z.name_of(first[0], Z.load_all(host)) != host.puzzle else None)
        kept = True
        say("\n" + ("'%s' is in the boot menu now. The one that started before still starts first." % host.puzzle if inmenu else
                    "'%s' starts after the next restart (it could not be put in the boot menu earlier)." % host.puzzle))
        if not o.json:
            _after_switch(host)
    else:
        kept = _after_switch(host) if not o.json else True
        say("\nThe new system starts after the next reboot." + (" The old one stays in the boot menu." if kept else ""))
    say("It does not update by itself: 'puzzle updates' (or the app Updates) shows when there is something newer, security "
        "fixes too, and 'sudo pzup' builds it. To let it happen every week: puzzle updates auto on")
    if state["built"]["plan"]["flatpaks"]:
        say("After the reboot, run 'flatpak preinstall -y --system' once to get the Flatpak apps of your pieces.")
    say("Going back: 'sudo pzback'.")
    if o.json:
        emit(host, {"ok": True, "image": state["built"]["image"], "in_boot_menu": inmenu, "puzzle": host.puzzle})
    return 0


@one_at_a_time
def pzup(host, argv):
    host.need_root("pzup")
    a = Args("pzup", description="Rebuild if a newer base exists and stage the result.")
    a.add_argument("--check", action="store_true", help="only say whether a rebuild is needed")
    a.add_argument("--tools-image", help="testing only")
    a.add_argument("--puzzle", metavar="NAME", help="must be the puzzle that is running")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    say = _say(host, o.json)
    run = Z.running(host)
    if o.puzzle and o.puzzle != run:
        raise PzError("a puzzle is updated while it is running: start %s from the boot menu, then run 'sudo pzup' there. "
                      "(Updating a puzzle that is not running would give it the settings of the running one.)" % o.puzzle)
    if H.active(host):
        before = (store.load_json(host, C.STATE_FILE) or {}).get("built")
        rc = H.update(host, o.check, say, _switch, not o.json)
        if o.json:
            updated = (store.load_json(host, C.STATE_FILE) or {}).get("built") != before
            emit(host, {"ok": True, "by_hand": True, "needed": rc == 10 or updated, "updated": updated})
        return rc
    _pick(host, None)
    state = store.load_json(host, Z.state_file(host)) or {}
    if not state.get("switched"):
        raise PzError("this system was not switched with pzsw, so there is nothing to update (pzmk, then pzsw first)")
    rec, plan = B.make_plan(host)
    lock = state["built"]["lock"]
    refs = B.pull_refs(plan, o.tools_image or B.own_ref(host), B.follow(host, lock))
    B.check_space(host, plan, refs)
    fresh = B.pull_and_lock(host, plan, refs, say)
    # no "tool_list": built by 0.7 or older, with its own list of files, so what is new since then is missing
    same = (not state.get("unstaged") and (not fresh["tools"] or lock.get("tool_list") == "image") and R.digest(rec) == lock["recipe_sha256"] and fresh["base"]["digest"] == lock["base"]["digest"] and
            (fresh["tools"] or {}).get("digest") == (lock["tools"] or {}).get("digest") and
            {p.name: p.sha256 for p in plan.order} == lock["pieces"])
    state["update_check"] = {"time": int(time.time()), "needed": not same}
    if same:
        store.save_json(host, Z.state_file(host), state)
        say("nothing to do: recipe, pieces and base are the same as in the last build")
        if o.json:
            emit(host, {"ok": True, "needed": False, "updated": False})
        return 0
    if o.check:
        store.save_json(host, Z.state_file(host), state)
        if o.json:
            emit(host, {"ok": True, "needed": True, "updated": False})
        else:
            host.say("a rebuild is needed (the recipe, a piece or the base changed)")
        return 10
    built = B.build(host, plan, rec, refs, say, stream=not o.json)
    state["built"], state["checked"], state["unstaged"] = built, True, True
    store.save_json(host, Z.state_file(host), state)
    _switch(host, state, say, stream=not o.json)
    state.pop("unstaged", None)
    state["switched"] = {"image": built["image"], "recipe_sha256": built["recipe_sha256"]}
    store.save_json(host, Z.state_file(host), state)
    say("the updated system is staged and starts after the next reboot")
    if o.json:
        emit(host, {"ok": True, "needed": True, "updated": True})
    return 0


@one_at_a_time
def pzback(host, argv):
    host.need_root("pzback")
    a = Args("pzback", description="Return to the official PuzzleOS image, with the signature check.")
    a.add_argument("--keep-images", action="store_true", help="do not free the disk space of the built images")
    a.add_argument("--image", help="testing only: another signed image to return to")
    o = a.parse_args(argv)
    _pick(host, None)
    target = o.image or C.OFFICIAL
    host.say("returning to %s (its signature is checked)" % target)
    r = host.run([C.BOOTC, "switch", "--enforce-container-sigpolicy", target], stream=True)
    if r.rc != 0:
        raise PzError("bootc switch failed (exit %d). Nothing was changed; if the message says a signature is missing, the "
                      "image is not signed and pz will not use it." % r.rc, 4)
    host.run([C.SYSTEMCTL, "disable", "--now", C.TIMER])
    state = store.load_json(host, Z.state_file(host)) or {}
    state.pop("switched", None)
    store.save_json(host, Z.state_file(host), state)
    if not o.keep_images:
        for t in (C.TAG_CURRENT, C.TAG_PREVIOUS, C.TAG_NEXT):
            host.run([C.PODMAN, "rmi", "--ignore", B.tag(host, t)])
        host.run([C.PODMAN, "image", "prune", "--force"])
        host.say("freed the disk space of the built images (the recipe is kept)")
    host.say("The official system starts after the next reboot. Your recipe %s stays; 'pzmk' and 'pzsw' can bring the custom system back." % C.RECIPE_PATH)
    return 0


# ---------------------------------------------------------------- the puzzle menu
def _ostree(host, *args):
    r = host.run([C.OSTREE, "admin"] + list(args))
    if r.rc != 0:
        raise PzError("ostree %s failed: %s" % (" ".join(args), (r.err.strip() or r.out.strip())[:200]), 4)


def _find(deps, infos, name):
    return [d for d in deps if d["role"] != "staged" and Z.name_of(d, infos) == name]


def pzkeep(host, argv):
    host.need_root("pzkeep")
    a = Args("pzkeep", description="Keep the running system as a puzzle: it stays in the boot menu.")
    a.add_argument("name")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    name = Z.check_name(o.name)
    deps, infos = Z.deployments(host), Z.load_all(host)
    boot = [d for d in deps if d["role"] == "booted"]
    if not boot or not boot[0]["ref"]:
        raise PzError("the running system is not an image-based system (bootc), so it cannot be kept")
    b = boot[0]
    have = Z.name_of(b, infos)
    if have and have != name:
        raise PzError("the running system is already kept as '%s'" % have)
    if name in infos and not have:
        raise PzError("the name '%s' is used by another system; choose another name" % name)
    if not have and len(infos) >= C.MAX_PUZZLES:
        raise PzError("there are already %d puzzles (the most is %d); remove one with 'sudo pzdrop NAME'" % (len(infos), C.MAX_PUZZLES))
    if b["index"] is None:
        raise PzError("could not find the running system in the ostree list; nothing was changed", 4)
    if not b["pinned"]:
        _ostree(host, "pin", str(b["index"]))
    info = infos.get(name) or {"name": name, "time": int(time.time())}
    info.update({"ref": b["ref"], "transport": b["transport"], "kept": True,
                 "legacy": b["ref"] == C.IMAGE + ":" + C.TAG_CURRENT})
    Z.save_info(host, info)
    raw = store.read_recipe_bytes(host)
    if raw is not None:
        store.write_atomic(host.path(Z.pdir(name) + "/recipe"), raw.decode("utf-8", "replace"))
    infos[name] = info
    Z.retitle(host, deps, infos)
    _grub_tidy(host)
    if o.json:
        emit(host, {"ok": True, "name": name})
        return 0
    host.say("kept the running system as the puzzle '%s'. It stays in the boot menu as 'PuzzleOS %s'." % (name, Z.title_of(infos, name)))
    host.say("Accounts, hostname, language, keyboard and network settings are shared between all puzzles. See: pzmenu")
    return 0


def _menu_rows(host):
    deps, infos, menu = Z.deployments(host), Z.load_all(host), Z.read_menu(host)
    first = [d for d in deps if d["role"] != "staged"][:1]
    staged = [d for d in deps if d["role"] == "staged"]
    by_hand = H.present(host)
    rows = []
    for d in deps:
        n = Z.name_of(d, infos)
        age = Z.age_days(d["time"])
        rows.append({"name": n, "ref": d["ref"], "role": d["role"], "running": d["role"] == "booted",
                     "staged": d["role"] == "staged", "kept": d["pinned"], "age_days": age,
                     "update_due": bool(n and age is not None and age > C.STALE_DAYS and d["role"] != "staged"),
                     "title": Z.title_of(infos, n) if n else None,
                     "by_hand": by_hand and d["ref"] == H.REF,
                     "update_ready": bool(n and d["role"] == "booted" and Z.update_ready(Z.state_of(host, n, infos[n]))),
                     "default": bool(first and d is first[0]) if not staged else d is staged[0], "index": d["index"]})
    return rows, menu


def unbuilt(host, deps, infos):
    """Puzzles with a recipe of their own and no system yet, as (name, built already)."""
    return [(n, bool(Z.state_of(host, n, i).get("built"))) for n, i in sorted(infos.items())
            if i.get("own_recipe") and not i.get("kept") and not any(Z.name_of(d, infos) == n for d in deps)]


def pzmenu(host, argv):
    a = Args("pzmenu", description="List the puzzles and set what the boot menu does.")
    a.add_argument("--default", metavar="NAME", help="the puzzle that starts when nobody chooses")
    a.add_argument("--ask", type=int, metavar="SECONDS", help="show the menu for SECONDS before the default starts")
    a.add_argument("--no-ask", action="store_true", help="start the default at once (hold F4 at startup to see the menu)")
    a.add_argument("--rename", nargs=2, metavar=("OLD", "NEW"), help="change the title shown in the boot menu (the internal name stays)")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    if o.rename:
        host.need_root("pzmenu")
        old = Z.check_name(o.rename[0])
        new = o.rename[1]
        if not C.RE_TITLE.fullmatch(new):
            raise PzError("a title has 1 to 24 characters: letters, digits, spaces and . _ ( ) + -", 2)
        infos = Z.load_all(host)
        if old not in infos:
            raise PzError("there is no puzzle '%s' (see pzmenu)" % old)
        if any(Z.title_of(infos, n).lower() == new.lower() for n in infos if n != old):
            raise PzError("another puzzle already has the title '%s'" % new)
        infos[old]["title"] = new
        Z.save_info(host, infos[old])
        Z.retitle(host, Z.deployments(host), infos)
    if o.ask is not None and (o.no_ask or not 1 <= o.ask <= C.ASK_MAX):
        raise PzError("--ask takes 1 to %d seconds and cannot be combined with --no-ask" % C.ASK_MAX, 2)
    if o.default is not None or o.ask is not None or o.no_ask:
        host.need_root("pzmenu")
        menu = Z.read_menu(host)
        if o.default is not None:
            name = Z.check_name(o.default)
            deps, infos = Z.deployments(host), Z.load_all(host)
            here = _find(deps, infos, name)
            if not here:
                raise PzError("there is no puzzle '%s' on this computer (see pzmenu)" % name)
            if here[0]["index"] is None:
                raise PzError("could not find '%s' in the ostree list" % name, 4)
            if any(d["role"] == "staged" for d in deps):
                raise PzError("an update is staged and starts at the next restart; restart first, then set the default")
            if here[0]["index"] != 0:
                _ostree(host, "set-default", str(here[0]["index"]))
            menu["default"] = name
            Z.retitle(host, Z.deployments(host), infos)
        if o.ask is not None:
            Z.write_grub(host, o.ask)
            menu["ask"] = o.ask
        if o.no_ask:
            Z.write_grub(host, None)
            menu["ask"] = None
        store.save_json(host, C.MENU_FILE, menu)
    rows, menu = _menu_rows(host)
    infos = Z.load_all(host)
    waiting = unbuilt(host, Z.deployments(host), infos) if rows else []
    if o.json:
        emit(host, {"puzzles": rows, "not_built": [n for n, _ in waiting], "default": menu["default"], "ask_seconds": menu["ask"]})
        return 0
    if not rows:
        host.say("no systems found" if host.is_root else "Only an administrator can see the list: sudo pzmenu")
        return 0
    out = []
    for r in rows:
        st = [s for s, on in (("default", r["default"]), ("running", r["running"]), ("starts next", r["staged"]),
                              ("not kept", not r["kept"] and not r["staged"])) if on]
        note = ""
        if r["by_hand"] and r["name"]:
            st.append("by hand")
        if r["update_due"]:
            note = "older than %d days: start it, then run 'sudo pzup'" % C.STALE_DAYS
        if r["update_ready"]:
            st.append("update ready")
        shown = r["title"] if r["name"] and r["title"] == r["name"] else "%s (%s)" % (r["title"], r["name"]) if r["name"] else "by hand" if r["by_hand"] else "(no name)"
        out.append([shown, ", ".join(st) or "-", "%d days" % r["age_days"] if r["age_days"] is not None else "?", note])
    for n, built in waiting:
        out.append([Z.title_of(infos, n), "built, not in the boot menu" if built else "not built yet", "-",
                    ("sudo pzsw --puzzle %s --keep-default" if built else "sudo pzmk --puzzle %s") % n])
    table(host, out, ["puzzle", "state", "age", "note"])
    host.say("")
    host.say("menu: " + ("shown for %d seconds, then the default starts" % menu["ask"] if menu["ask"] else
                         "hidden, the default starts at once (hold F4 at startup to see it)"))
    return 0


@one_at_a_time
def pzdrop(host, argv):
    host.need_root("pzdrop")
    a = Args("pzdrop", description="Remove a puzzle from this computer.")
    a.add_argument("name")
    a.add_argument("--yes", action="store_true", help="do not ask")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    name = Z.check_name(o.name)
    deps, infos = Z.deployments(host), Z.load_all(host)
    if name not in infos:
        raise PzError("there is no puzzle '%s' (see pzmenu)" % name)
    here = _find(deps, infos, name)
    if any(d["role"] == "booted" for d in here):
        raise PzError("'%s' is running; start another puzzle first" % name)
    if any(d["role"] == "staged" and Z.name_of(d, infos) == name for d in deps):
        raise PzError("an update of '%s' is staged; restart first" % name)
    others = {Z.name_of(d, infos) or d["checksum"] for d in deps if d["role"] != "staged"} - {name}
    if not others:
        raise PzError("'%s' is the only system on this computer, so it cannot be removed" % name)
    if not o.yes:
        if not host.interactive():
            raise PzError("pzdrop asks before it removes and there is no terminal; add --yes", 2)
        if host.ask("Remove the puzzle '%s' and its system files? Your home folder is not touched. [y/N] " % name).strip().lower() not in ("y", "yes"):
            raise PzError("not removed (you answered no)", 1)
    for _ in range(C.MAX_PUZZLES + 2):
        here = [d for d in _find(Z.deployments(host), infos, name) if d["index"] is not None]
        if not here:
            break
        d = here[-1]
        if d["pinned"]:
            _ostree(host, "pin", "--unpin", str(d["index"]))
        _ostree(host, "undeploy", str(d["index"]))
    menu = Z.read_menu(host)
    if menu["default"] == name:
        menu["default"] = None
        store.save_json(host, C.MENU_FILE, menu)
    repo = C.IMAGE if infos[name].get("legacy") else "%s-%s" % (C.IMAGE, name)
    for t in (C.TAG_CURRENT, C.TAG_PREVIOUS, C.TAG_NEXT):
        host.run([C.PODMAN, "rmi", "--ignore", "%s:%s" % (repo, t)])
    host.run([C.PODMAN, "image", "prune", "--force"])
    shutil.rmtree(host.path(Z.pdir(name)), ignore_errors=True)
    infos.pop(name, None)
    Z.retitle(host, Z.deployments(host), infos)
    _grub_tidy(host)
    if o.json:
        emit(host, {"ok": True, "removed": name})
    else:
        host.say("removed the puzzle '%s'." % name)
    return 0


def read_recipe_file(path):
    try:
        st = os.lstat(path)
    except OSError:
        raise PzError("could not read %s (is the name right?)" % printable(path)[:80])
    if not stat.S_ISREG(st.st_mode):
        raise PzError("%s is not a plain file" % printable(path)[:80])
    if st.st_size > C.MAX_RECIPE_BYTES:
        raise PzError("recipe: the file is larger than %d bytes" % C.MAX_RECIPE_BYTES)
    with open(path, "rb") as f:
        return R.parse(f.read(C.MAX_RECIPE_BYTES + 1))


def room_check(host):
    deps, infos = Z.deployments(host), Z.load_all(host)
    have = {Z.name_of(d, infos) or d["checksum"] for d in deps if d["role"] != "staged"}
    if len(have) >= C.MAX_PUZZLES:
        raise PzError("there are already %d systems on this computer (the most is %d). Remove one first. Nothing was changed."
                      % (len(have), C.MAX_PUZZLES))
    if any(d["role"] == "staged" for d in deps):
        raise PzError("an update is waiting for a restart. Restart first, then make the puzzle. Nothing was changed.")
    if host.free_bytes(C.BOOT) < C.BOOT_NEED:
        raise PzError("not enough space in %s for another system: %d MB free, %d MB needed. Remove a puzzle first. Nothing was changed."
                      % (C.BOOT, host.free_bytes(C.BOOT) >> 20, C.BOOT_NEED >> 20))
    return deps, infos


def new_check(host, name, rec):
    """Everything that can be refused before a puzzle is made. Returns the plan and what it will cost."""
    deps, infos = room_check(host)
    if name in infos and (infos[name].get("kept") or _find(deps, infos, name)):
        raise PzError("there is already a puzzle called '%s'; choose another name" % name)
    _, plan = B.make_plan(host, rec)
    refs = B.pull_refs(plan, B.own_ref(host))
    est = B.estimate(host, plan, refs)
    free = host.free_bytes(B.storage_dir(host))
    if free < est["space"] - B.SYSROOT_EXTRA:
        raise PzError("not enough disk space: %.1f GiB free, about %.1f GiB needed. Free space first or choose fewer pieces. "
                      "Nothing was changed." % (free / B.GiB, (est["space"] - B.SYSROOT_EXTRA) / B.GiB))
    return plan, est, free


def make_puzzle(host, name, rec, confirm=None):
    host.recipe_path = None
    plan, est, free = new_check(host, name, rec)
    if confirm and not confirm(est):
        raise PzError("not made (you answered no)", 1)
    store.write_atomic(host.path(Z.pdir(name) + "/recipe"), R.dump(rec))
    Z.save_info(host, {"name": name, "ref": "%s-%s:%s" % (C.IMAGE, name, C.TAG_CURRENT), "transport": "containers-storage",
                       "kept": False, "legacy": False, "own_recipe": True, "time": int(time.time())})
    return est


def pznew(host, argv):
    host.need_root("pznew")
    a = Args("pznew", description="Make the recipe of a new puzzle (a system that is not running). 'pzmk --puzzle NAME' builds it.")
    a.add_argument("name")
    a.add_argument("--recipe", metavar="FILE", help="take the recipe from this file")
    a.add_argument("--desktop")
    a.add_argument("--shell")
    a.add_argument("--piece", action="append", default=[])
    a.add_argument("--yes", action="store_true", help="do not ask to confirm")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    name = Z.check_name(o.name)
    pieces, errors = P.load_all(host)
    if o.recipe:
        rec = read_recipe_file(o.recipe)
    elif o.desktop or o.shell or o.piece:
        rec = R.Recipe(o.desktop or "plasma", o.shell or "bash", sorted(set(o.piece)))
    elif host.interactive() and not o.json:
        rec = _choose(host, pieces)
    else:
        raise PzError("pznew needs a recipe: give --recipe FILE, or --desktop NAME, --shell NAME and --piece NAME", 2)
    resolve.resolve(rec, pieces, errors)
    est = make_puzzle(host, name, rec, confirm=(lambda est: host.ask(
        "Make the puzzle '%s'? About %.1f GiB to download, %.1f GiB of disk. [y/N] " % (name, est["download"] / B.GiB, est["space"] / B.GiB)
    ).strip().lower() in ("y", "yes")) if not o.yes and host.interactive() and not o.json else None)
    if o.json:
        emit(host, {"ok": True, "name": name, "recipe": rec.to_data(), "download": est["download"], "space": est["space"]})
        return 0
    host.say("made the recipe of '%s':" % name)
    for line in R.dump(rec).splitlines():
        host.say("  " + line)
    host.say("next: 'sudo pzmk --puzzle %s' builds it, then 'sudo pzsw --puzzle %s --keep-default' puts it in the boot menu." % (name, name))
    return 0


def pzui(host, argv):
    from . import ui
    return ui.main(host, argv)


def puzzle(host, argv):
    from . import share
    return share.main(host, argv)


def pzsync(host, argv):
    host.need_root("pzsync")
    a = Args("pzsync", description="Carry accounts and settings between puzzles and tidy the boot menu (runs by itself).")
    a.add_argument("--save", action="store_true", help="this puzzle's changes win a tie (after a change, at shutdown)")
    a.add_argument("--quick", action="store_true", help="accounts and settings only")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    if not Z.load_all(host):
        return 0
    rep = A.sync(host, prefer_store=not o.save)
    if o.quick:
        return 0
    deps, infos = Z.deployments(host), Z.load_all(host)
    boot = [d for d in deps if d["role"] == "booted"]
    notes = []
    if boot and boot[0]["index"] is not None and not o.save:
        b = boot[0]
        n = Z.name_of(b, infos)
        if n and not b["pinned"] and infos[n].get("kept"):
            _ostree(host, "pin", str(b["index"]))
            notes.append("kept " + n)
        if n:
            for d in deps:
                if d is not b and d["role"] in ("other", "rollback") and d["pinned"] and Z.name_of(d, infos) == n and \
                        d["index"] is not None and (d["time"] or "") <= (b["time"] or ""):
                    _ostree(host, "pin", "--unpin", str(d["index"]))
                    notes.append("released the older %s" % n)
                    break
        menu = Z.read_menu(host)
        if menu["default"] and not any(d["role"] == "staged" for d in deps):
            want = _find(deps, infos, menu["default"])
            if want and want[0]["index"] not in (0, None):
                _ostree(host, "set-default", str(want[0]["index"]))
                notes.append("default is " + menu["default"])
    if Z.retitle(host, Z.deployments(host), infos):
        notes.append("titles")
    if not o.save:
        _grub_tidy(host)
    if o.json:
        emit(host, {"accounts": rep, "notes": notes})
    elif any(rep.values()) or notes:
        host.say("pzsync: " + "; ".join("%s: %s" % (k, ", ".join(v)) for k, v in rep.items() if v) + (" " + ", ".join(notes) if notes else ""))
    return 0


COMMANDS = {"pzls": pzls, "pzcat": pzcat, "pzdump": pzdump, "pzinit": pzinit, "pzadd": pzadd, "pzrm": pzrm, "pzmk": pzmk,
            "pzsw": pzsw, "pzup": pzup, "pzback": pzback, "pzkeep": pzkeep, "pzmenu": pzmenu, "pzdrop": pzdrop,
            "pzsync": pzsync, "pznew": pznew, "pzui": pzui, "puzzle": puzzle}
