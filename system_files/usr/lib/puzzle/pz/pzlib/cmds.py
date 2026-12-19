"""The commands. Each takes (host, argv) and returns an exit code; errors are PzError. Output is plain words."""
import argparse
import json
import os
import re
import sys

from . import build as B
from . import consts as C
from . import pieces as P
from . import recipe as R
from . import resolve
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
    state = store.load_json(host, C.STATE_FILE) or {}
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


def pzmk(host, argv):
    a = Args("pzmk", description="Show the plan, ask, build the image from the recipe.")
    a.add_argument("--yes", action="store_true", help="do not ask")
    a.add_argument("--plan", action="store_true", help="only show the plan")
    a.add_argument("--json", action="store_true")
    a.add_argument("--tools-image", help="testing only: where the PuzzleOS tools are copied from (default: the official image)")
    o = a.parse_args(argv)
    if not o.plan:
        host.need_root("pzmk")
    rec, plan = B.make_plan(host)
    refs = B.pull_refs(plan, o.tools_image)
    state = store.load_json(host, C.STATE_FILE) or {}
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
    if not o.yes:
        if not host.interactive():
            raise PzError("pzmk asks before it builds and there is no terminal; add --yes to build without asking", 2)
        if host.ask("\nBuild this now? The running system is not changed. [y/N] ").strip().lower() not in ("y", "yes"):
            raise PzError("not built (you answered no)", 1)
    built = B.build(host, plan, rec, refs, _say(host, o.json))
    state["built"] = built
    state["checked"] = True
    store.save_json(host, C.STATE_FILE, state)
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
    if not B.image_exists(host, B.tag(C.TAG_CURRENT)):
        raise PzError("the built image %s is not in the image storage any more (was it removed?). Run 'sudo pzmk' again." % built["image"])
    size = B.image_size(host, B.tag(C.TAG_CURRENT)) or (6 * B.GiB)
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
    want = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Digest}}", B.tag(C.TAG_CURRENT)]).out.strip()
    got = _deployed_digest(_bootc_status(host))
    if not want or got != want:
        raise PzError("the new system was not queued: bootc has %s, the build is %s" % (got or "nothing", want or "unknown"), 4)


def pzsw(host, argv):
    host.need_root("pzsw")
    a = Args("pzsw", description="Make the built image the next system.")
    o = a.parse_args(argv)
    state = store.load_json(host, C.STATE_FILE) or {}
    rec = store.load_recipe(host)
    if state.get("built") and state["built"]["recipe_sha256"] != R.digest(rec):
        raise PzError("the recipe changed since the last build. Run 'sudo pzmk' first, so the system matches what you wrote.")
    _switch(host, state, host.say)
    state["switched"] = {"image": state["built"]["image"], "recipe_sha256": state["built"]["recipe_sha256"]}
    store.save_json(host, C.STATE_FILE, state)
    host.say("\nThe new system starts after the next reboot. The old one stays in the boot menu.")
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
    o = a.parse_args(argv)
    state = store.load_json(host, C.STATE_FILE) or {}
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
    store.save_json(host, C.STATE_FILE, state)
    _switch(host, state, host.say)
    state["switched"] = {"image": built["image"], "recipe_sha256": built["recipe_sha256"]}
    store.save_json(host, C.STATE_FILE, state)
    host.say("the updated system is staged and starts after the next reboot")
    return 0


def pzback(host, argv):
    host.need_root("pzback")
    a = Args("pzback", description="Return to the official PuzzleOS image, with the signature check.")
    a.add_argument("--keep-images", action="store_true", help="do not free the disk space of the built images")
    a.add_argument("--image", help="testing only: another signed image to return to")
    o = a.parse_args(argv)
    target = o.image or C.OFFICIAL
    host.say("returning to %s (its signature is checked)" % target)
    r = host.run([C.BOOTC, "switch", "--enforce-container-sigpolicy", target], stream=True)
    if r.rc != 0:
        raise PzError("bootc switch failed (exit %d). Nothing was changed; if the message says a signature is missing, the "
                      "image is not signed and pz will not use it." % r.rc, 4)
    host.run([C.SYSTEMCTL, "disable", "--now", C.TIMER])
    state = store.load_json(host, C.STATE_FILE) or {}
    state.pop("switched", None)
    store.save_json(host, C.STATE_FILE, state)
    if not o.keep_images:
        for t in (C.TAG_CURRENT, C.TAG_PREVIOUS, C.TAG_NEXT):
            host.run([C.PODMAN, "rmi", "--ignore", B.tag(t)])
        host.run([C.PODMAN, "image", "prune", "--force"])
        host.say("freed the disk space of the built images (the recipe is kept)")
    host.say("The official system starts after the next reboot. Your recipe %s stays; 'pzmk' and 'pzsw' can bring the custom system back." % C.RECIPE_PATH)
    return 0


COMMANDS = {"pzls": pzls, "pzcat": pzcat, "pzdump": pzdump, "pzinit": pzinit, "pzadd": pzadd, "pzrm": pzrm, "pzmk": pzmk,
            "pzsw": pzsw, "pzup": pzup, "pzback": pzback}
