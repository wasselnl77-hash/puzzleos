"""A system installed by hand (`puzzle install manual`): the owner's Containerfile is the recipe and pzup builds from it.

The Containerfile is root-level input, like a recipe: it and everything beside it must belong to root and not be writable
by others. Also imported by pzck on the console, which judges the same files."""
import glob
import hashlib
import json
import os
import re
import shlex
import stat
import time

from . import build as B
from . import consts as C
from . import kernel as K
from . import puzzles as Z
from . import store
from .errors import PzError

DIR = "/etc/puzzle/hand"
FILE = DIR + "/Containerfile"
REF = C.IMAGE + ":" + C.TAG_CURRENT
MAX_CONTAINERFILE = 256 * 1024
RE_WORD = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|[^\s"'])+""")
RE_HEREDOC = re.compile(r"""\d*<<-?(["']?)([A-Za-z_][\w.-]*)\1(?=$|[<>|;&])""")
RE_VAR = re.compile(r"\$(?:\{([A-Za-z_]\w*)(?::([-+])([^{}$]*))?\}|([A-Za-z_]\w*))")


# ---------------------------------------------------------------- reading the Containerfile
def instructions(text):
    """[(NAME, rest)]: comments dropped, continued lines joined, heredoc bodies skipped."""
    out, buf, ends = [], "", []
    for line in text.splitlines():
        s = line.strip()
        if ends:
            if s == ends[0]:
                ends.pop(0)
            continue
        if s.startswith("#"):
            continue
        if s.endswith("\\"):
            buf += s[:-1] + " "
            continue
        buf += s
        if buf.strip():
            name, _, rest = buf.strip().partition(" ")
            out.append((name.upper(), rest.strip()))
            if name.upper() in ("RUN", "COPY"):
                ends = [m.group(2) for m in map(RE_HEREDOC.match, RE_WORD.findall(rest)) if m]
        buf = ""
    return out


def _words(rest):
    flags = []
    while rest.startswith("--"):
        f, _, rest = rest.partition(" ")
        flags.append(f)
        rest = rest.strip()
    if rest.startswith("["):
        try:
            return flags, [str(x) for x in json.loads(rest)]
        except ValueError:
            pass
    try:
        return flags, shlex.split(rest)
    except ValueError:
        return flags, rest.split()


def expand(s, args):
    def value(m):
        v, op, word = args.get(m.group(1) or m.group(4)), m.group(2), m.group(3)
        if op == "-":
            return v or word
        if op == "+":
            return word if v else ""
        return m.group(0) if v is None else v
    return RE_VAR.sub(value, s)


def read_uses(text):
    """(images that are pulled from somewhere, sources copied from the directory of the Containerfile)."""
    images, sources, stages, first, args = [], [], set(), {}, {}

    def image(ref, known=None):
        ref = expand(ref, args if known is None else known)
        ref = ref[len("docker://"):] if ref.startswith("docker://") else ref
        if ref and ref != "scratch" and ref.lower() not in stages and not ref.isdigit() and not ref.startswith("localhost/") \
                and ref not in images:
            images.append(ref)

    count = 0
    for name, rest in instructions(text):
        flags, words = _words(rest)
        if name == "ARG":
            for k, eq, v in (w.partition("=") for w in words):
                if eq:
                    args[k] = expand(v, args)
                    if not count:
                        first[k] = args[k]
        elif name == "FROM" and words:
            image(words[0], first)
            args = dict(first)
            stages.add(str(count))
            count += 1
            if len(words) >= 3 and words[1].lower() == "as":
                stages.add(words[2].lower())
        elif name in ("COPY", "ADD"):
            src = [f.split("=", 1)[1] for f in flags if f.startswith("--from=")]
            if src:
                image(src[0])
            elif not any(w.startswith("<<") for w in words):
                sources += [w for w in words[:-1] if "://" not in w]
        elif name == "RUN":
            for f in flags:
                if f.startswith("--mount="):
                    kv = dict(x.split("=", 1) for x in f[len("--mount="):].split(",") if "=" in x)
                    if kv.get("from"):
                        image(kv["from"])
    return images, sources


def missing_sources(ctx, sources):
    out = []
    for s in sources:
        if "$" in s:
            continue
        rel = os.path.normpath("/" + s).lstrip("/")
        if not (glob.glob(os.path.join(ctx, rel)) if rel else os.path.isdir(ctx)):
            out.append(s)
    return out


# ---------------------------------------------------------------- who may write it
def tree(root):
    """Every path below /etc/puzzle/hand (of the system whose files start at root), links not followed."""
    base = root + DIR
    out = [base]
    for d, dirs, files in os.walk(base):
        dirs.sort()
        out += [os.path.join(d, n) for n in sorted(dirs + files)]
        if len(out) > C.MAX_FILES:
            raise PzError("%s: more than %d files" % (DIR, C.MAX_FILES))
    return out


def untrusted(root, uid):
    """Paths that another account could have written: wrong owner, or writable by group or others."""
    bad = []
    for p in [root + os.path.dirname(DIR)] + tree(root):
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            continue
        link = stat.S_ISLNK(st.st_mode)
        if st.st_uid != uid or (not link and st.st_mode & 0o022) or \
                (link and (p in (root + os.path.dirname(DIR), root + DIR, root + FILE))):
            bad.append(p[len(root):])
    return bad


def context_hash(root):
    h, total = hashlib.sha256(), 0
    for p in tree(root)[1:]:
        st = os.lstat(p)
        h.update(("%s\0%o\0" % (p[len(root + DIR):], stat.S_IMODE(st.st_mode))).encode())
        if stat.S_ISLNK(st.st_mode):
            h.update(os.readlink(p).encode())
        elif stat.S_ISREG(st.st_mode):
            total += st.st_size
            if total > C.MAX_FILE_TREE_BYTES:
                raise PzError("%s: more than %d MiB" % (DIR, C.MAX_FILE_TREE_BYTES >> 20))
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        h.update(b"\0")
    return h.hexdigest()


# ---------------------------------------------------------------- the installed system
def present(host):
    return os.path.lexists(host.path(FILE))


def active(host):
    """True when the system that is followed is the one built from the owner's Containerfile."""
    if not present(host):
        return False
    r = host.run([C.BOOTC, "status", "--json"])
    try:
        d = json.loads(r.out) if r.rc == 0 else {}
        ref = (((d.get("spec") or {}).get("image")) or {}).get("image")
    except (ValueError, AttributeError):
        ref = None
    return ref in (None, REF)


def load(host):
    uid = 0 if host.is_root else os.getuid()
    p = host.path(FILE)
    bad = untrusted(host.root, uid)
    if bad:
        raise PzError("%s must belong to root and not be writable by others (%s). Nothing was built."
                      % (FILE, ", ".join(bad[:3])))
    if not stat.S_ISREG(os.lstat(p).st_mode) or os.lstat(p).st_size > MAX_CONTAINERFILE:
        raise PzError("%s is not a plain file of at most %d KiB" % (FILE, MAX_CONTAINERFILE >> 10))
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


CHECKS = [
    B.CHECK_SCRIPTS[0], B.CHECK_SCRIPTS[1],
    ("the signature policy rejects unsigned images",
     "python3 -I -c \"import json;d=json.load(open('/etc/containers/policy.json'));assert d['default'][0]['type']=='reject'\""),
    ("the system can rebuild itself again",
     "test -x /usr/bin/pzup && test -f /usr/lib/puzzle/pz/pzlib/hand.py && systemctl is-enabled puzzle-up.timer"),
    ("bootc container lint passes", "bootc container lint"),
]


def lock_of(host, text, say):
    images, _ = read_uses(text)
    lock = {"context": context_hash(host.root), "images": {}}
    unnamed = [ref for ref in images if "$" in ref]
    if unnamed:
        raise PzError("cannot tell which image %s is, so nothing was built: give its ARG a default in %s, or write the "
                      "name out" % (", ".join(unnamed[:3]), FILE), 4)
    for ref in images:
        say("pulling %s (the signature policy of this system decides whether it is accepted)" % ref)
        r = host.run([C.PODMAN, "pull", "--quiet", ref])
        if r.rc != 0:
            raise PzError("could not pull %s, so nothing was built. %s" % (ref, r.err.strip()[-400:]), 4)
        d = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Digest}}", ref]).out.strip()
        if not C.RE_DIGEST.fullmatch(d):
            raise PzError("could not read the digest of %s" % ref, 4)
        lock["images"][ref] = d
    return lock


def build(host, say, stream):
    """Builds :next from the Containerfile, checks it, and only then names it :current. A failure changes nothing."""
    nxt, cur, prev = (B.tag(host, t) for t in (C.TAG_NEXT, C.TAG_CURRENT, C.TAG_PREVIOUS))
    free = host.free_bytes(B.storage_dir(host))
    if free < 2 * B.WORK_SPACE:
        raise PzError("not enough disk space to build: %.1f GiB free in %s" % (free / B.GiB, C.STORAGE))
    logp = host.path(C.LOG_FILE)
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    say("building %s from %s (the log is %s)" % (nxt, FILE, C.LOG_FILE))
    iidf = B.new_iid_file(logp)
    with open(logp, "w") as log:
        r = host.run([C.PODMAN, "build", "--pull=missing", "--layers=false", "--iidfile", iidf, "--tag", nxt,
                      "--file", host.path(FILE), host.path(DIR)], stream=stream, log=log)
    if r.rc != 0:
        host.run([C.PODMAN, "rmi", "--ignore", nxt])
        raise PzError("the build failed (podman exit %d). The running system is unchanged. Log: %s" % (r.rc, C.LOG_FILE), 4)
    iid = B.built_id(iidf)
    say("checking the built image")
    results = []
    for name, script in CHECKS:
        r = host.run([C.PODMAN, "run", "--rm", "--network=none", iid, "/bin/bash", "-c", script])
        results.append((name, r.rc == 0))
        say("  [%s] %s" % ("ok" if r.rc == 0 else "FAILED", name))
    bad = [n for n, ok in results if not ok]
    codes = K.judge(host, iid, say)
    if codes:
        bad.append("the kernel: %s, see the handbook page %s" % (", ".join(codes), K.PAGE))
    if bad:
        host.run([C.PODMAN, "rmi", "--ignore", nxt])
        raise PzError("the built image did not pass its checks (%s). It was thrown away; the running system is unchanged."
                      % "; ".join(bad), 4)
    if B.image_exists(host, cur):
        host.run([C.PODMAN, "tag", cur, prev])
    t = host.run([C.PODMAN, "tag", iid, cur])
    if t.rc != 0:
        raise PzError("could not name the built image: " + t.err.strip(), 4)
    host.run([C.PODMAN, "rmi", nxt])
    host.run([C.PODMAN, "rmi", "--ignore", prev])
    host.run([C.PODMAN, "image", "prune", "--force"])
    return {"time": int(time.time()), "image": cur, "recipe_sha256": "",
            "checks": [{"name": n, "ok": ok} for n, ok in results]}


def update(host, check_only, say, switch, stream):
    """pzup for a system built by hand. Returns 0, or 10 (--check and a rebuild is due)."""
    text = load(host)
    state = store.load_json(host, C.STATE_FILE) or {}
    lock = lock_of(host, text, say)
    same = (state.get("hand") or {}).get("lock") == lock
    state["update_check"] = {"time": int(time.time()), "needed": not same}
    if same or check_only:
        store.save_json(host, C.STATE_FILE, state)
        say("nothing to do: the Containerfile, its files and the images it starts from are the same as in the last build"
            if same else "a rebuild is needed (by hand: the Containerfile, a file beside it or a base image changed)")
        return 0 if same else 10
    state["built"], state["checked"] = build(host, say, stream), True
    store.save_json(host, C.STATE_FILE, state)
    switch(host, state, say, stream=stream)
    state["switched"] = {"image": state["built"]["image"], "recipe_sha256": ""}
    state["hand"] = {"lock": lock}
    state["update_check"]["needed"] = False
    store.save_json(host, C.STATE_FILE, state)
    say("the updated system is staged and starts after the next reboot")
    return 0
