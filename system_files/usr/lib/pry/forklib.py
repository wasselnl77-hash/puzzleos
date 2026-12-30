"""pry fork: what was changed in /usr becomes a piece of the user's own system, so the next update keeps it.

The changes are read from the overlay and the two package databases (the image's and the running one). Packages go into
the piece by name and come fresh from the repositories; every other file needs a line in the notes and goes into a tar.
Everything after that is done by the pz commands: pzadd, pzmk, pzsw. SPDX-License-Identifier: Apache-2.0"""
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile

import prylib as pry

NOTES = pry.STATE_DIR + "/fork.notes"
PIECE = "forked"
PIECE_DIR = "/etc/puzzle/pieces/" + PIECE
OLD_DIR = pry.STATE_DIR + "/fork.old"
NEW_DIR = pry.STATE_DIR + "/fork.new"
RECIPE = "/etc/puzzle/recipe"
DATA = "files/usr/lib/pry-fork"
REPOS = "/etc/yum.repos.d"
CUSTOM = "localhost/puzzleos-custom"
RPM, DNF5 = "/usr/bin/rpm", "/usr/bin/dnf5"
PZINIT, PZADD, PZRM = "/usr/bin/pzinit", "/usr/bin/pzadd", "/usr/bin/pzrm"
PZDUMP, PZMK, PZSW = "/usr/bin/pzdump", "/usr/bin/pzmk", "/usr/bin/pzsw"
NATIVE = ("x86_64", "noarch")
MAX_PACKAGES = 400

# written by package scripts and made again during the build: nobody has to explain these
GENERATED = re.compile(
    r"/usr/share/rpm/|/usr/lib/sysimage/|/usr/lib/\.build-id/|.*/__pycache__/|/usr/share/icons/[^/]+/icon-theme\.cache$|"
    r"/usr/share/glib-2\.0/schemas/gschemas\.compiled$|/usr/share/applications/mimeinfo\.cache$|"
    r"/usr/share/mime/(?!packages/)|/usr/share/info/dir$|/usr/lib/locale/locale-archive|.*/gconv-modules\.cache$|"
    r"/usr/lib/fontconfig/cache/|/usr/share/fonts/.*/(\.uuid|fonts\.(dir|scale))$|/usr/lib/udev/hwdb\.bin$|"
    r"/usr/lib/modules/[^/]+/modules\.[^/]+$|.*/(loaders|immodules|giomodule)\.cache$")
NOTE_LINE = re.compile(r'(\?|keep|drop|force) ("(?:[^"\\]|\\.)*"|\S+)[ \t]*(.*)')
HEAD = """\
# pry fork: one line for every change that no package explains.
#   keep PATH REASON    it comes along
#   force PATH REASON   it comes along, even over a file that a newer image has changed too
#   drop PATH           it stays behind
# A PATH that ends in / speaks for everything below it; the longest one that fits wins.
"""

BUILD_SH = r'''#!/bin/bash
# Written by pry fork. Puts the changes that were made by hand into the image. See fork.json next to files.tar.
set -euo pipefail
exec /usr/bin/python3 -I - << 'PY'
import glob, hashlib, json, os, shutil, subprocess, sys, tarfile, time
D = "/usr/lib/pry-fork"
with open(D + "/fork.json") as f:
    fork = json.load(f)


def digest(p):
    if os.path.islink(p) or not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


bad = sorted(p for p, h in fork["base"].items() if digest(p) != h)
if bad:
    print("pry fork: the image has changed these files too, and yours would undo that:")
    print("\n".join("  " + p for p in bad))
    print("pry fork: in /var/lib/pry/fork.notes: 'force' keeps yours, 'drop' takes the new one. Then: sudo pry fork")
    sys.exit(1)


def clear(p):
    if os.path.isdir(p) and not os.path.islink(p):
        shutil.rmtree(p)
    elif os.path.lexists(p):
        os.unlink(p)


with tarfile.open(D + "/files.tar") as t:
    for m in t.getmembers():   # the repositories first: packages may come from them
        p = "/" + m.name
        if not os.path.isdir(p) or os.path.islink(p) or not m.isdir():
            clear(p)
        t.extract(m, "/", numeric_owner=True, filter="fully_trusted")
if fork["extra"]:
    for n in range(3):
        r = subprocess.run(["/usr/bin/dnf5", "install", "-y", "--setopt=install_weak_deps=False"] + fork["extra"])
        if r.returncode == 0:
            break
        time.sleep(20 * n)
    else:
        sys.exit("pry fork: these packages could not be installed: " + " ".join(fork["extra"]))
    with tarfile.open(D + "/files.tar") as t:   # and once more, in case a package brought its own version of a file
        for m in t.getmembers():
            if not m.isdir():
                clear("/" + m.name)
                t.extract(m, "/", numeric_owner=True, filter="fully_trusted")
for p in fork["deleted"]:
    clear(p)


def refresh(where, *argv):
    if os.path.isdir(where) and os.path.exists(argv[0]):
        subprocess.run(list(argv), check=False)


refresh("/usr/share/glib-2.0/schemas", "/usr/bin/glib-compile-schemas", "/usr/share/glib-2.0/schemas")
refresh("/usr/share/applications", "/usr/bin/update-desktop-database", "-q", "/usr/share/applications")
refresh("/usr/share/mime", "/usr/bin/update-mime-database", "/usr/share/mime")
for theme in glob.glob("/usr/share/icons/*/index.theme"):
    refresh(os.path.dirname(theme), "/usr/bin/gtk-update-icon-cache", "-q", "-f", os.path.dirname(theme))
refresh("/usr/lib64", "/usr/bin/ldconfig")
shutil.rmtree(D)
PY
'''


class Item:
    """One change that needs a line in the notes."""

    def __init__(self, path, status, kind, group=None):
        self.path, self.status, self.kind, self.group = path, status, kind, group or path


def norm(p):
    """The rpm database still says /bin and /usr/sbin; on the disk everything is in /usr/bin."""
    p = re.sub(r"^/(bin|sbin|lib|lib64)/", r"/usr/\1/", p)
    return re.sub(r"^/usr/sbin/", "/usr/bin/", p)


def refused(argv, rc, err):
    return pry.Diag("P0801", "the system mechanism refused", loc=" ".join(argv)[:120],
                    snippet=[("exec { exit: %d }" % rc, "exit: %d" % rc, "expected `0`")],
                    notes=[pry._first_line(err), "state after failure: unchanged"])


def ask(h, argv, ok=(0,), **kw):
    rc, out, err = h.run(argv, **kw)
    if rc not in ok:
        raise refused(argv, rc, err)
    return out


# ---- packages ---------------------------------------------------------------------------------------------------
def rpmdb(h, path):
    """{(name, arch): {versions}}"""
    out = ask(h, [RPM, "--dbpath", path, "-qa", "--qf", "%{NAME}\\t%{ARCH}\\t%{EPOCHNUM}:%{VERSION}-%{RELEASE}\\n"])
    db = {}
    for line in out.splitlines():
        w = line.split("\t")
        if len(w) == 3 and w[0] != "gpg-pubkey":
            db.setdefault((w[0], w[1]), set()).add(w[2])
    return db


def token(key):
    return key[0] if key[1] in NATIVE else "%s.%s" % key


def tags(h, path, keys, tag):
    """{'name.arch': {values}} of one list tag"""
    if not keys:
        return {}
    out = ask(h, [RPM, "--dbpath", path, "-q", "--qf", "[%%{=NAME}.%%{=ARCH}\\t%%{%s}\\n]" % tag] + ["%s.%s" % k for k in sorted(keys)])
    res = {"%s.%s" % k: set() for k in keys}
    for line in out.splitlines():
        a, sep, b = line.partition("\t")
        if sep and a in res:
            res[a].add(b)
    return res


def wanted(keys, requires, provides, files):
    """The packages that nothing else in the set asks for: the rest comes with them. Circles give one name."""
    who = {}
    for n in requires:
        for cap in provides.get(n, set()) | files.get(n, set()):
            who.setdefault(cap, set()).add(n)
    needs = {n: set().union(*[who.get(c, set()) for c in requires[n]]) - {n} for n in requires}
    needed = set().union(*needs.values()) if needs else set()
    seen, out = set(), []

    def take(n):
        todo = [n]
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo += needs[x]
    for n in sorted(set(needs) - needed) + sorted(needed):
        if n not in seen:
            out.append(n)
            take(n)
    name = {"%s.%s" % k: token(k) for k in keys}
    return sorted(name[n] for n in out)


def verify(h, keys):
    """Files of new packages that were changed after the package came: [(path, status)]"""
    if not keys:
        return []
    rc, out, _ = h.run([RPM, "-V", "--nodeps", "--noscripts"] + ["%s.%s" % k for k in sorted(keys)])
    res = []
    for line in out.splitlines():
        m = re.fullmatch(r"(missing|[A-Za-z0-9.?]{9})\s+(?:[a-z] )?(/usr/.*)", line.rstrip())
        if m and m.group(1) == "missing":
            res.append((norm(m.group(2)), "D"))
        elif m and m.group(1)[2] == "5":
            res.append((norm(m.group(2)), "M"))
    return res


# ---- the changes ------------------------------------------------------------------------------------------------
class Delta:
    def __init__(self):
        self.packages, self.removed, self.other_version = [], [], []
        self.items = []
        self.arch = {}


def repo_files(h, lower):
    """Repository files (and the keys they name) that the image does not have like this."""
    out = []
    d = h.p(REPOS)
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        path = REPOS + "/" + name
        if not name.endswith(".repo") or same(h.p(path), h.p(lower + path)):
            continue
        out.append(Item(path, "M" if os.path.lexists(h.p(lower + path)) else "A", "file"))
        for key in re.findall(r"file://(/etc/pki/rpm-gpg/[A-Za-z0-9._+-]+)", h.read(path)):
            if os.path.isfile(h.p(key)) and not same(h.p(key), h.p(lower + key)) and key not in [i.path for i in out]:
                out.append(Item(key, "A", "file"))
    return out


def same(a, b):
    try:
        with open(a, "rb") as x, open(b, "rb") as y:
            return x.read() == y.read()
    except OSError:
        return False


def collect(h, dep):
    upper, lower, _ = pry.overlay_paths(h, dep)
    d = Delta()
    db_old, db_new = lower + "/share/rpm", "/usr/share/rpm"
    old, new = rpmdb(h, db_old), rpmdb(h, db_new)
    added, removed = set(new) - set(old), set(old) - set(new)
    changed = {k for k in set(new) & set(old) if new[k] != old[k]}
    files = tags(h, db_new, added | changed, "FILENAMES")
    d.packages = wanted(added, tags(h, db_new, added, "REQUIRENAME"), tags(h, db_new, added, "PROVIDENAME"),
                        {n: files[n] for n in files if n in {"%s.%s" % k for k in added}})
    d.arch = {token(k): k[1] for k in added}
    d.removed, d.other_version = sorted(token(k) for k in removed), sorted(token(k) for k in changed)
    gone = tags(h, db_old, removed | changed, "FILENAMES")
    owned = {norm(f) for s in list(files.values()) + list(gone.values()) for f in s}
    edited = dict(verify(h, added))
    entries = pry.diff_overlay(h, upper, lower)
    new_dirs = [p for s, p, t, _ in entries if s == "A" and t == "dir" and p not in owned]
    top = [p for p in new_dirs if not any(p.startswith(q + "/") for q in new_dirs)]
    for status, path, kind, _ in entries:
        if kind == "dir" and status != "R" or GENERATED.match(path + ("/" if kind == "dir" else "")):
            continue
        if path in edited:
            status = edited.pop(path)
        elif path in owned:
            continue
        d.items.append(Item(path, status, kind, next((t + "/" for t in top if path.startswith(t + "/")), None)))
    d.items += repo_files(h, lower)
    return d, upper, lower


# ---- the notes --------------------------------------------------------------------------------------------------
def quote(p):
    return json.dumps(p, ensure_ascii=False) if re.search(r'[\s"\\]', p) else p


def read_notes(h):
    """{path: (word, reason)}"""
    notes = {}
    for n, line in enumerate(h.read(NOTES).splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = NOTE_LINE.fullmatch(line.strip())
        path = None
        if m:
            try:
                path = json.loads(m.group(2)) if m.group(2).startswith('"') else m.group(2)
            except ValueError:
                pass
        if not path or not path.startswith("/"):
            raise pry.Diag("P0712", "unexplained files in pry diff", loc="%s:%d" % (NOTES, n),
                           snippet=[(line.strip()[:100], line.strip()[:100], "expected `keep|force|drop PATH REASON`")],
                           notes=["required by 'level::fork' -> 'gate<10>' -> 'invariant<changes_explained>'"])
        notes[path] = (m.group(1), m.group(3).strip())
    return notes


def note_for(notes, path):
    best = None
    for p in notes:
        if (p == path or p.endswith("/") and path.startswith(p)) and (best is None or len(p) > len(best)):
            best = p
    return notes[best] if best else ("?", "")


def possible(item):
    """A renamed directory shows up without its content, and a kernel module fits one kernel only: these cannot come along."""
    return item.status != "R" and not item.path.startswith("/usr/lib/modules/") and not re.search(r"[\x00-\x1f\x7f]", item.path)


def explained(item, notes):
    word, reason = note_for(notes, item.path)
    return word == "drop" or word in ("keep", "force") and bool(reason) and possible(item)


def write_notes(h, notes, missing):
    lines = [HEAD.rstrip("\n")]
    lines += ["%s %s%s" % (w, quote(p), " " + r if r else "") for p, (w, r) in sorted(notes.items()) if w != "?"]
    known = {p for p, (w, _) in notes.items() if w != "?"}
    lines += ["? " + quote(g) for g in sorted({i.group for i in missing}) if g not in known]
    pry.write_state(h, NOTES, "\n".join(lines) + "\n", 0o644)


def gate10(ctx):
    h, d = ctx.h, ctx.delta
    notes = read_notes(h)
    missing = [i for i in d.items if not explained(i, notes)]
    ctx.notes = notes
    if not missing:
        return
    write_notes(h, notes, missing)
    n = len(d.items)
    stuck = next((i for i in missing if not possible(i)), None)
    extra = ["first: %s %s" % (missing[0].status, missing[0].path)]
    if stuck:
        extra.append("not portable: %s" % stuck.path)
    raise pry._fail(ctx, 10, "P0712", pry._inst(ctx, 10), loc=NOTES,
                    snippet=[("delta { files: %d, explained: %d, unexplained: %d }" % (n, n - len(missing), len(missing)),
                              "unexplained: %d" % len(missing), "expected `0`")], notes=extra)


# ---- the piece --------------------------------------------------------------------------------------------------
def repo_ids(h, items):
    ids = set()
    for i in items:
        if i.path.startswith(REPOS + "/"):
            ids |= set(re.findall(r"^\[([^\]]+)\]", h.read(i.path), re.M))
    return ids


def sources(ctx, packages, own_repos):
    """Which packages the image's own repositories have, and which only a repository of the user has."""
    if not packages:
        return [], []
    out = ask(ctx.h, [DNF5, "repoquery", "--available", "--qf", "%{name}\\t%{arch}\\t%{repoid}\\n"] + packages, timeout=600)
    where = {}
    for line in out.splitlines():
        w = line.split("\t")
        if len(w) == 3:
            where.setdefault(token((w[0], w[1])), set()).add(w[2])
    lost = [p for p in packages if p not in where]
    user = [p for p in packages if p in where and where[p] <= own_repos["all"]]
    lost += [p for p in user if not where[p] & own_repos["kept"]]
    if lost:
        raise pry._fail(ctx, 10, "P0713", pry._inst(ctx, 10), loc=" ".join([DNF5, "repoquery"]),
                        snippet=[("packages { requested: %d, unreachable: %d }" % (len(packages), len(lost)),
                                  "unreachable: %d" % len(lost), "expected `0`")], notes=["unreachable: " + " ".join(sorted(lost)[:12])])
    return [p for p in packages if p not in user], user


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def old_fork(h, recipe):
    if not recipe or PIECE not in recipe.get("pieces", []):
        return None
    return pry.read_json(h, "%s/%s/fork.json" % (PIECE_DIR, DATA), None)


def plan(ctx, before):
    """What the new piece holds: the piece the running system was built with, plus what changed since."""
    h, d, notes = ctx.h, ctx.delta, ctx.notes
    word = {i.path: note_for(notes, i.path)[0] for i in d.items}
    kept = [i for i in d.items if word[i.path] in ("keep", "force")]
    before = before or {"packages": [], "extra": [], "remove": [], "deleted": [], "base": {}, "repos": []}
    repos_now = repo_ids(h, d.items)
    own = {"all": repos_now | set(before["repos"]), "kept": repo_ids(h, kept) | set(before["repos"])}
    base_pk, extra = sources(ctx, d.packages, own)
    was = set(before["packages"]) | set(before["extra"])
    gone = set(d.removed)
    f = {"packages": sorted((set(before["packages"]) - gone) | set(base_pk)),
         "extra": sorted((set(before["extra"]) - gone) | set(extra)),
         "remove": sorted((set(before["remove"]) | (gone - was)) - set(d.packages)),
         "repos": sorted(own["kept"])}
    deleted = {i.path for i in kept if i.status == "D"}
    new = {i.path: i for i in kept if i.status != "D"}
    f["deleted"] = sorted((set(before["deleted"]) - set(new)) | deleted)
    # notes can change their mind about what an earlier fork took along
    base = {p: s for p, s in before["base"].items() if p not in deleted and note_for(notes, p)[0] not in ("drop", "force")}
    for p, i in new.items():
        low = h.p(ctx.lower + (p if p.startswith("/etc/") else p[len("/usr"):]))
        if p in base or p in before.get("files", []):
            continue   # the image under a fork is not the plain one: the first fingerprint stays
        if i.status == "M" and word[p] == "keep" and os.path.isfile(low) and not os.path.islink(low):
            base[p] = sha(low)
    f["base"] = base
    dropped = {p for p in before.get("files", []) if note_for(notes, p)[0] == "drop"}
    f["files"] = sorted(((set(before.get("files", [])) | set(new)) - deleted) - dropped)
    f["base"] = {p: s for p, s in base.items() if p in f["files"]}
    if len(f["packages"]) > MAX_PACKAGES or len(f["remove"]) > MAX_PACKAGES:
        raise pry.Diag("P0730", "test build failed", loc=PIECE_DIR,
                       snippet=[("piece { packages: %d }" % len(f["packages"]), "packages: %d" % len(f["packages"]), "expected `<= %d`" % MAX_PACKAGES)])
    return f, new


def write_piece(h, f, new, upper):
    """The new piece, in a directory of its own until it is complete."""
    dst = h.p(NEW_DIR)
    pry.secure_state_dir(h)
    if os.path.lexists(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, DATA), mode=0o755)
    old_tar = h.p("%s/%s/files.tar" % (PIECE_DIR, DATA))
    with tarfile.open(os.path.join(dst, DATA, "files.tar"), "w", format=tarfile.PAX_FORMAT) as t:
        old = tarfile.open(old_tar) if os.path.isfile(old_tar) and set(f["files"]) - set(new) else None
        try:
            # repositories first, then by name
            for p in sorted(f["files"], key=lambda x: (not x.startswith("/etc/"), x)):
                if p in new:
                    src = h.p(p if p.startswith("/etc/") or upper is None else upper + p[len("/usr"):])
                    st = os.lstat(src)
                    m = tarfile.TarInfo(p[1:])
                    m.mode, m.mtime = stat.S_IMODE(st.st_mode), int(st.st_mtime)
                    if stat.S_ISLNK(st.st_mode):
                        m.type, m.linkname = tarfile.SYMTYPE, os.readlink(src)
                        t.addfile(m)
                    elif stat.S_ISREG(st.st_mode):
                        with open(src, "rb") as fh:
                            data = fh.read()
                        m.size = len(data)
                        t.addfile(m, io.BytesIO(data))
                else:
                    m = old.getmember(p[1:])
                    t.addfile(m, old.extractfile(m) if m.isreg() else None)
        finally:
            if old:
                old.close()
    toml = ['name = "%s"' % PIECE, 'summary = "What pry fork took along."', 'kind = "extra"']
    toml += ["%s = %s" % (k, json.dumps(f[k])) for k in ("packages", "remove") if f[k]]
    for rel, text in (("piece.toml", "\n".join(toml) + "\n"), ("build.sh", BUILD_SH), (DATA + "/fork.json", json.dumps(f, indent=1, sort_keys=True) + "\n")):
        with open(os.path.join(dst, rel), "w", encoding="utf-8") as fh:
            fh.write(text)


def move(h, a, b):
    if os.path.lexists(h.p(b)):
        shutil.rmtree(h.p(b))
    if os.path.lexists(h.p(a)):
        os.makedirs(os.path.dirname(h.p(b)), exist_ok=True)
        shutil.move(h.p(a), h.p(b))


# ---- the command ------------------------------------------------------------------------------------------------
def the_recipe(h, booted):
    """The recipe the new system is made from, or None: plain Base."""
    rc, out, err = h.run([PZDUMP, "--json"])
    try:
        doc = json.loads(out)
    except ValueError:
        doc = {}
    custom = CUSTOM in str(booted.get("container-image-reference", ""))

    def no(line, mark, want):
        return pry.Diag("P0802", "state precondition of the command not met", loc=RECIPE, snippet=[(line, mark, want)],
                        notes=["required by 'command::fork'"])
    if doc.get("by_hand"):
        raise no("system { origin: containerfile }", "origin: containerfile", "expected `recipe`")
    if doc.get("recipe"):
        if not custom and doc["recipe"].get("desktop") != "plasma":
            raise no("recipe { desktop: %s, running: false }" % doc["recipe"].get("desktop"), "running: false", "expected `true`")
        return doc["recipe"]
    if os.path.lexists(h.p(RECIPE)) or custom:
        raise refused([PZDUMP, "--json"], rc or 1, str(doc.get("error") or err))
    return None


def summary(f, d):
    def some(names):
        return " ".join(names[:8]) + (" (+%d)" % (len(names) - 8) if len(names) > 8 else "")
    lines = ["pry: fork: packages %d, removed %d, files %d, deleted %d" % (
        len(f["packages"]) + len(f["extra"]), len(f["remove"]), len(f["files"]), len(f["deleted"]))]
    for what, names in (("packages", f["packages"]), ("from your repositories", f["extra"]), ("removed", f["remove"]),
                        ("not taken along, the image has its own version", d.other_version)):
        if names:
            lines.append("pry: fork: %s: %s" % (what, some(names)))
    return lines


def cmd_fork(h, args):
    ctx = pry.Ctx(h, "fork", args)
    dep = ctx.dep
    booted = dep.booted
    state = pry.current_open(h, dep)
    recipe = the_recipe(h, booted) if booted else None
    before = old_fork(h, recipe)
    if booted is None or state == "transient" or state is None and before is None:
        raise pry.Diag("P0802", "state precondition of the command not met", loc=dep.path(booted) if booted else pry.SYSROOT,
                       snippet=[("deployment[%d] { booted: true, unlocked: %s }" % (dep.booted_index or 0, state or "none"),
                                 "unlocked: %s" % (state or "none"), "expected `development` or `hotfix`")],
                       notes=["required by 'level::fork'"])
    ctx.delta, ctx.lower, upper = Delta(), None, None
    if state:
        ctx.delta, upper, ctx.lower = collect(h, dep)
    d = ctx.delta
    box = {}

    def explain(c):
        gate10(c)
        f, new = plan(c, before)
        if not state and f == {**before, "files": before.get("files", [])} or not (
                f["packages"] or f["extra"] or f["remove"] or f["files"] or f["deleted"]):
            raise pry.Diag("P0802", "state precondition of the command not met", loc=NOTES,
                           snippet=[("delta { changes: 0 }", "changes: 0", "expected `>= 1`")], notes=["required by 'level::fork'"])
        box["f"], box["new"] = f, new
        box["lines"] = summary(f, d)
        if not args.get("json"):
            sys.stderr.write("\n".join(box["lines"]) + "\n")
    pry.run_gates(ctx, {10: explain, 11: lambda c: build(c, box, recipe, upper)})
    return ({"level": "fork", "piece": PIECE, "packages": box["f"]["packages"] + box["f"]["extra"], "removed": box["f"]["remove"],
             "files": box["f"]["files"], "deleted": box["f"]["deleted"], "not_taken": d.other_version, "lasts": "until you remove it"},
            ["pry: fork: the next restart starts a system of your own, with your changes in it",
             "pry: fork: an update builds it again; pzback goes back to the plain one"])


def build(ctx, box, recipe, upper):
    h = ctx.h
    write_piece(h, box["f"], box["new"], upper)
    had = os.path.lexists(h.p(PIECE_DIR))
    move(h, PIECE_DIR, OLD_DIR)
    move(h, NEW_DIR, PIECE_DIR)
    listed = bool(recipe) and PIECE in recipe.get("pieces", [])
    made = False
    quiet = bool(ctx.args.get("json"))

    def step(argv):
        rc, out, err = h.run(argv, stream=not quiet, timeout=None)
        if rc != 0:
            raise pry._fail(ctx, 11, "P0730", "test build failed", loc=" ".join(argv),
                            snippet=[("exec { exit: %d }" % rc, "exit: %d" % rc, "expected `0`")],
                            notes=[pry._first_line(err)] * bool(err.strip()) + ["log: /var/lib/puzzle/last-build.log", "state after failure: unchanged"])
    try:
        if not recipe:
            step([PZINIT, "--desktop", "plasma", "--shell", "bash"])
            made = True
        if not listed:
            step([PZADD, PIECE])
        step([PZMK, "--yes"])
        step([PZSW])
    except BaseException:   # also Ctrl+C: the recipe must never name a piece that did not build
        if not listed:
            h.run([PZRM, PIECE])
        if made:
            try:
                os.unlink(h.p(RECIPE))
            except OSError:
                pass
        move(h, PIECE_DIR, NEW_DIR)
        if had:
            move(h, OLD_DIR, PIECE_DIR)
        raise
