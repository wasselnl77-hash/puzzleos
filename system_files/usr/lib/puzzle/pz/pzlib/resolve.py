"""The resolver: recipe + pieces -> plan. Pure function, no disk, no commands."""
import difflib

from . import consts as C
from .errors import PzError


class Plan:
    def __init__(self):
        self.base = None            # "puzzleos" or "ublue"
        self.base_ref = None        # the image the build starts from
        self.session = None         # what the built image must offer at login ("tty" = text login)
        self.desktop = None
        self.shell = None
        self.order = []             # Piece objects, build order
        self.reasons = {}           # piece name -> "recipe" or "needed by X"
        self.options = {}           # (piece, key) -> value (defaults filled in)
        self.packages = []
        self.remove = []
        self.flatpaks = []
        self.services = []

    @property
    def names(self):
        return [p.name for p in self.order]

    @property
    def yours(self):
        return [p.name for p in self.order if p.yours]

    @property
    def build_scripts(self):
        return [p.name for p in self.order if p.has_build]

    def to_data(self):
        return {"base": self.base, "base_ref": self.base_ref, "session": self.session, "desktop": self.desktop, "shell": self.shell,
                "pieces": [{"name": p.name, "kind": p.kind, "origin": p.origin, "why": self.reasons[p.name],
                            "runs_build_sh": p.has_build, "sha256": p.sha256} for p in self.order],
                "options": ["%s %s %s" % (p, k, v) for (p, k), v in sorted(self.options.items())],
                "packages": self.packages, "remove": self.remove, "flatpaks": self.flatpaks, "services": self.services}


def _get(pieces, errors, name, where):
    if name in errors:
        raise PzError(errors[name])
    p = pieces.get(name)
    if p is None:
        m = difflib.get_close_matches(name, list(pieces) + list(errors), n=1)
        raise PzError("%s: there is no piece '%s'%s" % (where, name, ("; did you mean '%s'?" % m[0]) if m else ""))
    return p


def resolve(recipe, pieces, errors=None):
    errors = errors or {}
    if not recipe.desktop:
        raise PzError("the recipe has no 'desktop' line; every system has exactly one (try: desktop plasma)")
    if not recipe.shell:
        raise PzError("the recipe has no 'shell' line; every system has exactly one (try: shell bash)")
    sel, why = {}, {}

    def add(name, reason, where):
        p = _get(pieces, errors, name, where)
        if name in sel:
            return
        sel[name] = p
        why[name] = reason
        for n in p.needs:
            add(n, "needed by " + name, "piece %s needs" % name)

    d = _get(pieces, errors, recipe.desktop, "recipe line %s" % recipe.line_of.get(recipe.desktop, "?"))
    if d.kind != "desktop":
        raise PzError("'%s' is a %s, not a desktop; use it with 'piece' or 'shell'" % (d.name, d.kind))
    s = _get(pieces, errors, recipe.shell, "recipe line %s" % recipe.line_of.get(recipe.shell, "?"))
    if s.kind != "shell":
        raise PzError("'%s' is a %s, not a shell" % (s.name, s.kind))
    add(recipe.desktop, "recipe", "recipe")
    add(recipe.shell, "recipe", "recipe")
    for n in recipe.pieces:
        p = _get(pieces, errors, n, "recipe line %s" % recipe.line_of.get(n, "?"))
        if p.kind != "extra":
            raise PzError("'%s' is a %s; write it as '%s %s', not as 'piece'" % (n, p.kind, p.kind, n))
        add(n, "recipe", "recipe")
    for kind in ("desktop", "shell"):
        have = sorted(p.name for p in sel.values() if p.kind == kind)
        if len(have) != 1:
            raise PzError("a system has exactly one %s, this recipe leads to %d: %s" % (kind, len(have), ", ".join(have)))
    for p in sel.values():
        if p.desktops is not None and d.name not in p.desktops:
            raise PzError("%s works only with %s, and the desktop of this system is %s (take it out: sudo pzrm %s)"
                          % (p.name, ", ".join(sorted(p.desktops)), d.name, p.name))
        for c in p.conflicts:
            if c in sel:
                raise PzError("%s and %s cannot be in the same system (%s fights with %s)" % (p.name, c, p.name, c))
    # options
    opts = {}
    for (pn, key), val in recipe.options.items():
        p = sel.get(pn)
        if p is None:
            raise PzError("recipe line %s: option for '%s', which is not part of this system"
                          % (recipe.line_of.get("option:%s:%s" % (pn, key), "?"), pn))
        o = p.options.get(key)
        if o is None:
            raise PzError("piece %s has no option '%s' (it has: %s)" % (pn, key, ", ".join(sorted(p.options)) or "none"))
        if val not in o["packages"]:
            raise PzError("option %s %s: '%s' is not one of: %s" % (pn, key, val, ", ".join(sorted(o["packages"]))))
        opts[(pn, key)] = val
    for p in sel.values():
        for key, o in p.options.items():
            opts.setdefault((p.name, key), o["default"])
    # order: desktop, shell, then extras; needs always before the piece that needs them
    out, done = [], set()

    def emit(name):
        if name in done:
            return
        done.add(name)
        for n in sorted(sel[name].needs):
            emit(n)
        out.append(sel[name])

    emit(recipe.desktop)
    emit(recipe.shell)
    for n in sorted(sel):
        emit(n)
    plan = Plan()
    plan.base = C.BASE_PUZZLEOS if recipe.desktop == "plasma" else C.BASE_UBLUE
    plan.base_ref = d.base or (C.OFFICIAL if plan.base == C.BASE_PUZZLEOS else C.UBLUE_BASE)
    plan.session = d.session
    plan.desktop, plan.shell, plan.order, plan.reasons, plan.options = recipe.desktop, recipe.shell, out, why, opts
    pk, rm = set(), set()
    for p in out:
        pk.update(p.packages)
        pk.update((p.desktops or {}).get(d.name, []))
        rm.update(p.remove)
        for key, o in p.options.items():
            pk.update(o["packages"][opts[(p.name, key)]])
        for f in p.flatpaks:
            if f not in plan.flatpaks:
                plan.flatpaks.append(f)
        for sv in p.services:
            if sv not in plan.services:
                plan.services.append(sv)
    pk.update(recipe.packages)
    for f in recipe.flatpaks:
        if f not in plan.flatpaks:
            plan.flatpaks.append(f)
    both = pk & rm
    if both:
        raise PzError("one piece installs and another removes: %s" % ", ".join(sorted(both)))
    plan.packages, plan.remove = sorted(pk), sorted(rm)
    return plan


def diff_summary(old, new):
    """old, new: plan.to_data() dicts (old may be None). Returns a list of plain sentences."""
    if not old:
        return ["first build from this recipe"]
    out = []
    if old.get("base") != new["base"] or (old.get("base_ref") or new["base_ref"]) != new["base_ref"]:
        out.append("base changes: %s -> %s" % (old.get("base"), new["base"]))
    on, nn = {p["name"] for p in old["pieces"]}, {p["name"] for p in new["pieces"]}
    for label, a, b in (("pieces added", nn - on, None), ("pieces removed", on - nn, None)):
        if a:
            out.append("%s: %s" % (label, ", ".join(sorted(a))))
    oh = {p["name"]: p["sha256"] for p in old["pieces"]}
    ch = sorted(n for n in on & nn if oh[n] != next(p["sha256"] for p in new["pieces"] if p["name"] == n))
    if ch:
        out.append("pieces whose files changed: " + ", ".join(ch))
    for key, word in (("packages", "packages"), ("remove", "packages removed"), ("flatpaks", "Flatpak apps"),
                      ("services", "services")):
        o, n = set(old.get(key, [])), set(new[key])
        if n - o:
            out.append("%s added: %s" % (word, ", ".join(sorted(n - o))))
        if o - n:
            out.append("%s dropped: %s" % (word, ", ".join(sorted(o - n))))
    if old.get("options") != new["options"]:
        out.append("options changed")
    return out
