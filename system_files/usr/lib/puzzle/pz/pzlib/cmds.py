"""The commands. Each takes (host, argv) and returns an exit code; errors are PzError. Output is plain words."""
import argparse
import json
import os
import re
import shutil
import sys
import time

from . import accounts as A
from . import build as B
from . import consts as C
from . import pieces as P
from . import recipe as R
from . import resolve
from . import puzzles as Z
from . import store
from .errors import PzError, RecipeError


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
                    "broken": errors})
        return 0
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
    if o.json:
        d = p.to_data()
        d["files"] = [{"path": r, "dir": isdir} for r, isdir in files]
        d["build_sh"] = build
        emit(host, d)
        return 0
    host.say("%s (%s, %s)" % (p.name, p.kind, "yours: it can run code as root while the image is built" if p.yours else "from the image"))
    host.say(p.summary)
    host.say("memory after login: " + memory_text(p))
    for label, v in (("needs", p.needs), ("conflicts", p.conflicts), ("packages", p.packages), ("removes", p.remove),
                     ("Flatpak apps", p.flatpaks), ("services", p.services)):
        host.say("%s: %s" % (label, ", ".join(v) if v else "-"))
    for k, ov in sorted(p.options.items()):
        host.say("option %s: %s (default %s)" % (k, ", ".join(sorted(ov["packages"])), ov["default"]))
    host.say("files:" + ("" if files else " -"))
    for r, isdir in files:
        if not isdir:
            host.say("  /" + r)
    if p.has_build:
        host.say("build.sh (runs as root while the image is built):")
        for line in printable(build).splitlines():
            host.say("  | " + line)
    return 0


def pzdump(host, argv):
    a = Args("pzdump", description="Show the recipe and what it leads to.")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
    raw = store.read_recipe_bytes(host)
    if raw is None:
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
    host.say("base: " + ("the PuzzleOS image (ghcr.io/wasselnl77-hash/puzzleos:latest)" if plan.base == C.BASE_PUZZLEOS
                         else "Universal Blue base-main, plus the PuzzleOS tools"))
    host.say("pieces: " + ", ".join("%s%s" % (p.name, " (yours)" if p.yours else "") +
                                    ("" if plan.reasons[p.name] == "recipe" else " [%s]" % plan.reasons[p.name]) for p in plan.order))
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
def _menu(host, title, names, multi=False):
    host.say(title)
    for i, n in enumerate(names, 1):
        host.say("  %d. %s%s" % (i, n[0], "  (recommended)" if i == 1 and not multi else ""))
        host.say("       " + n[1])
    while True:
        ans = host.ask("choice%s: " % (" (numbers separated by spaces, Enter for none)" if multi else " [1]")).strip()
        try:
            if multi:
                sel = [int(x) for x in ans.split()]
                if all(1 <= x <= len(names) for x in sel) and len(set(sel)) == len(sel):
                    return [names[x - 1][0] for x in sel]
            else:
                x = int(ans) if ans else 1
                if 1 <= x <= len(names):
                    return names[x - 1][0]
        except ValueError:
            pass
        host.say("please type a number from the list")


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
    by = lambda kind: [(n, p.summary) for n, p in pieces.items() if p.kind == kind]
    if o.desktop or o.shell or o.piece:
        desktop, shell, extras = o.desktop or "plasma", o.shell or "bash", sorted(set(o.piece))
    elif host.interactive():
        host.say("Answer with a number. The first choice is the recommended one.\n")
        desktop = _menu(host, "desktop:", _first(by("desktop"), "plasma"))
        shell = _menu(host, "\nshell:", _first(by("shell"), "bash"))
        extras = _menu(host, "\nextra pieces:", sorted(by("extra")), multi=True)
    else:
        raise PzError("pzinit asks questions and there is no terminal; give --desktop NAME, --shell NAME and --piece NAME instead", 2)
    rec = R.Recipe(desktop, shell, extras)
    resolve.resolve(rec, pieces, errors)           # refuse a recipe that cannot work before writing it
    store.save_recipe(host, rec)
    host.say("wrote %s:" % C.RECIPE_PATH)
    for line in R.dump(rec).splitlines():
        host.say("  " + line)
    host.say("next: 'pzdump' shows what it leads to, 'sudo pzmk' builds it.")
    return 0


def _edit(host, name, argv, add):
    cmd = "pzadd" if add else "pzrm"
    host.need_root(cmd)
    a = Args(cmd, description="Add a piece to the recipe." if add else "Remove a piece from the recipe.")
    a.add_argument("name")
    o = a.parse_args(argv)
    if not C.RE_NAME.fullmatch(o.name):
        raise PzError("%s: '%s' is not a piece name" % (cmd, o.name[:40]), 2)
    rec = store.load_recipe(host)
    pieces, errors = P.load_all(host)
    if o.name in errors:
        raise PzError(errors[o.name])
    p = pieces.get(o.name)
    if add and not p:
        raise PzError("there is no piece '%s' (pzls lists them)" % o.name)
    new = R.Recipe(rec.desktop, rec.shell, rec.pieces, rec.options, rec.header)
    new.line_of = rec.line_of
    msgs = []
    if add:
        if p.kind in ("desktop", "shell"):
            old = getattr(new, p.kind)
            setattr(new, p.kind, o.name)
            msgs.append("%s %s%s" % (p.kind, o.name, "" if old == o.name else " (replaces %s)" % old))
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
    _pick(host, o.puzzle)
    rec, plan = B.make_plan(host)
    refs = B.pull_refs(plan, o.tools_image)
    state = store.load_json(host, Z.state_file(host)) or {}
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
        host.say("  base:      " + refs["base"] + (" (the signed PuzzleOS image)" if plan.base == C.BASE_PUZZLEOS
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
    B.check_space(host, plan, refs)
    if host.puzzle:
        _ensure_info(host)
    if not o.yes:
        if not host.interactive():
            raise PzError("pzmk asks before it builds and there is no terminal; add --yes to build without asking", 2)
        if host.ask("\nBuild this now? The running system is not changed. [y/N] ").strip().lower() not in ("y", "yes"):
            raise PzError("not built (you answered no)", 1)
    built = B.build(host, plan, rec, refs, _say(host, o.json))
    state["built"] = built
    state["checked"] = True
    store.save_json(host, Z.state_file(host), state)
    if o.json:
        emit(host, {"ok": True, "image": built["image"], "plan": plan.to_data(), "changes": changes, "checks": built["checks"]})
    else:
        host.say("\nbuilt %s and it passed its checks. The running system was not changed.\nnext: sudo pzsw" % built["image"])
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


def _switch(host, state, say):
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
    r = host.run(argv, stream=True)
    if r.rc != 0:
        raise PzError("bootc switch failed (exit %d); nothing was changed" % r.rc, 4)
    want = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Digest}}", B.tag(host, C.TAG_CURRENT)]).out.strip()
    got = _deployed_digest(_bootc_status(host))
    if not want or got != want:
        raise PzError("the new system was not queued: bootc has %s, the build is %s" % (got or "nothing", want or "unknown"), 4)


def pzsw(host, argv):
    host.need_root("pzsw")
    a = Args("pzsw", description="Make the built image the next system.")
    a.add_argument("--puzzle", metavar="NAME", help="the puzzle to switch to (default: the puzzle that is running)")
    o = a.parse_args(argv)
    _pick(host, o.puzzle)
    state = store.load_json(host, Z.state_file(host)) or {}
    rec = store.load_recipe(host)
    if state.get("built") and state["built"]["recipe_sha256"] != R.digest(rec):
        raise PzError("the recipe changed since the last build. Run 'sudo pzmk' first, so the system matches what you wrote.")
    _switch(host, state, host.say)
    state["switched"] = {"image": state["built"]["image"], "recipe_sha256": state["built"]["recipe_sha256"]}
    store.save_json(host, Z.state_file(host), state)
    kept = _after_switch(host)
    host.say("\nThe new system starts after the next reboot." + (" The old one stays in the boot menu." if kept else ""))
    t = host.run([C.SYSTEMCTL, "enable", "--now", C.TIMER])
    if t.rc == 0:
        host.say("A weekly update timer (%s) is on: it rebuilds from your recipe so you keep getting security fixes." % C.TIMER)
        host.say("Without it a system built from a recipe gets no updates. 'systemctl disable --now %s' turns it off." % C.TIMER)
    else:
        host.say("WARNING: the update timer could not be turned on (%s). Run 'sudo pzup' now and then." % t.err.strip()[:120])
    if state["built"]["plan"]["flatpaks"]:
        host.say("After the reboot, run 'flatpak preinstall -y --system' once to get the Flatpak apps of your pieces.")
    host.say("Going back: 'sudo pzback'.")
    return 0


def pzup(host, argv):
    host.need_root("pzup")
    a = Args("pzup", description="Rebuild if a newer base exists and stage the result.")
    a.add_argument("--check", action="store_true", help="only say whether a rebuild is needed")
    a.add_argument("--tools-image", help="testing only")
    a.add_argument("--puzzle", metavar="NAME", help="must be the puzzle that is running")
    o = a.parse_args(argv)
    run = Z.running(host)
    if o.puzzle and o.puzzle != run:
        raise PzError("a puzzle is updated while it is running: start %s from the boot menu, then run 'sudo pzup' there. "
                      "(Updating a puzzle that is not running would give it the settings of the running one.)" % o.puzzle)
    _pick(host, None)
    state = store.load_json(host, Z.state_file(host)) or {}
    if not state.get("switched"):
        raise PzError("this system was not switched with pzsw, so there is nothing to update (pzmk, then pzsw first)")
    rec, plan = B.make_plan(host)
    refs = B.pull_refs(plan, o.tools_image)
    B.check_space(host, plan, refs)
    lock = state["built"]["lock"]
    fresh = B.pull_and_lock(host, plan, refs, host.say)
    same = (R.digest(rec) == lock["recipe_sha256"] and fresh["base"]["digest"] == lock["base"]["digest"] and
            (fresh["tools"] or {}).get("digest") == (lock["tools"] or {}).get("digest") and
            {p.name: p.sha256 for p in plan.order} == lock["pieces"])
    if same:
        host.say("nothing to do: recipe, pieces and base are the same as in the last build")
        return 0
    if o.check:
        host.say("a rebuild is needed (the recipe, a piece or the base changed)")
        return 10
    built = B.build(host, plan, rec, refs, host.say)
    state["built"], state["checked"] = built, True
    store.save_json(host, Z.state_file(host), state)
    _switch(host, state, host.say)
    state["switched"] = {"image": built["image"], "recipe_sha256": built["recipe_sha256"]}
    store.save_json(host, Z.state_file(host), state)
    host.say("the updated system is staged and starts after the next reboot")
    return 0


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
    host.say("kept the running system as the puzzle '%s'. It stays in the boot menu as 'PuzzleOS %s'." % (name, name))
    host.say("Accounts, hostname, language, keyboard and network settings are shared between all puzzles. See: pzmenu")
    return 0


def _menu_rows(host):
    deps, infos, menu = Z.deployments(host), Z.load_all(host), Z.read_menu(host)
    first = [d for d in deps if d["role"] != "staged"][:1]
    staged = [d for d in deps if d["role"] == "staged"]
    rows = []
    for d in deps:
        n = Z.name_of(d, infos)
        age = Z.age_days(d["time"])
        rows.append({"name": n, "ref": d["ref"], "role": d["role"], "running": d["role"] == "booted",
                     "staged": d["role"] == "staged", "kept": d["pinned"], "age_days": age,
                     "update_due": bool(n and age is not None and age > C.STALE_DAYS and d["role"] != "staged"),
                     "default": bool(first and d is first[0]) if not staged else d is staged[0], "index": d["index"]})
    return rows, menu


def pzmenu(host, argv):
    a = Args("pzmenu", description="List the puzzles and set what the boot menu does.")
    a.add_argument("--default", metavar="NAME", help="the puzzle that starts when nobody chooses")
    a.add_argument("--ask", type=int, metavar="SECONDS", help="show the menu for SECONDS before the default starts")
    a.add_argument("--no-ask", action="store_true", help="start the default at once (hold Esc at startup to see the menu)")
    a.add_argument("--json", action="store_true")
    o = a.parse_args(argv)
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
    if o.json:
        emit(host, {"puzzles": rows, "default": menu["default"], "ask_seconds": menu["ask"]})
        return 0
    if not rows:
        host.say("no systems found (is this a bootc system?)")
        return 0
    out = []
    for r in rows:
        st = [s for s, on in (("default", r["default"]), ("running", r["running"]), ("starts next", r["staged"]),
                              ("not kept", not r["kept"] and not r["staged"])) if on]
        note = ""
        if r["update_due"]:
            note = "older than %d days: start it, then run 'sudo pzup'" % C.STALE_DAYS
        out.append([r["name"] or "(no name)", ", ".join(st) or "-", "%d days" % r["age_days"] if r["age_days"] is not None else "?", note])
    table(host, out, ["puzzle", "state", "age", "note"])
    host.say("")
    host.say("menu: " + ("shown for %d seconds, then the default starts" % menu["ask"] if menu["ask"] else
                         "hidden, the default starts at once (hold Esc at startup to see it)"))
    return 0


def pzdrop(host, argv):
    host.need_root("pzdrop")
    a = Args("pzdrop", description="Remove a puzzle from this computer.")
    a.add_argument("name")
    a.add_argument("--yes", action="store_true", help="do not ask")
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
    host.say("removed the puzzle '%s'." % name)
    return 0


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
    if o.json:
        emit(host, {"accounts": rep, "notes": notes})
    elif any(rep.values()) or notes:
        host.say("pzsync: " + "; ".join("%s: %s" % (k, ", ".join(v)) for k, v in rep.items() if v) + (" " + ", ".join(notes) if notes else ""))
    return 0


COMMANDS = {"pzls": pzls, "pzcat": pzcat, "pzdump": pzdump, "pzinit": pzinit, "pzadd": pzadd, "pzrm": pzrm, "pzmk": pzmk,
            "pzsw": pzsw, "pzup": pzup, "pzback": pzback, "pzkeep": pzkeep, "pzmenu": pzmenu, "pzdrop": pzdrop,
            "pzsync": pzsync}
