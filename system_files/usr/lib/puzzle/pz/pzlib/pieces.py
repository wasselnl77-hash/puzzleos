"""Pieces: a directory with piece.toml (strict schema), files/ and optionally build.sh. Loading never executes anything."""
import hashlib
import os
import stat
import tomllib

from . import consts as C
from .errors import PzError

FIELDS = {"name": str, "summary": str, "kind": str, "needs": list, "conflicts": list, "packages": list, "remove": list,
          "flatpaks": list, "services": list, "memory": dict, "options": dict, "base": str, "session": str, "desktops": dict}
REQUIRED = ("name", "summary", "kind")


class Piece:
    def __init__(self, d, path, origin):
        self.name = d["name"]
        self.summary = d["summary"]
        self.kind = d["kind"]
        self.needs = d.get("needs", [])
        self.conflicts = d.get("conflicts", [])
        self.packages = d.get("packages", [])
        self.remove = d.get("remove", [])
        self.flatpaks = d.get("flatpaks", [])
        self.services = d.get("services", [])
        self.memory = d.get("memory")                 # {"mb": int, "date": "YYYY-MM-DD"} or None
        self.options = d.get("options", {})           # key -> {"default": v, "packages": {v: [pkg]}}
        self.base = d.get("base")                     # a signed Universal Blue image other than base-main, or None
        self.session = d.get("session")               # login session this desktop must have ("tty" = text login)
        self.desktops = d.get("desktops")             # an extra for these desktops only: name -> its packages there
        self.path = path
        self.origin = origin                          # "image" or "yours"
        self.has_files = False
        self.has_build = False
        self.sha256 = ""

    @property
    def yours(self):
        return self.origin == "yours"

    def to_data(self):
        return {"name": self.name, "summary": self.summary, "kind": self.kind, "origin": self.origin,
                "needs": self.needs, "conflicts": self.conflicts, "packages": self.packages, "remove": self.remove,
                "flatpaks": self.flatpaks, "services": self.services, "memory": self.memory, "base": self.base, "session": self.session,
                "desktops": self.desktops,
                "options": {k: {"default": v["default"], "values": sorted(v["packages"])} for k, v in self.options.items()},
                "has_files": self.has_files, "has_build_sh": self.has_build, "sha256": self.sha256}


def _fail(piece, msg):
    raise PzError("piece %s: %s" % (piece, msg))


def _strlist(piece, d, key, rx, what):
    v = d.get(key, [])
    if not isinstance(v, list):
        _fail(piece, "'%s' must be a list" % key)
    if len(v) > C.MAX_LIST:
        _fail(piece, "'%s' has more than %d entries" % (key, C.MAX_LIST))
    for x in v:
        if not isinstance(x, str) or not rx.fullmatch(x):
            _fail(piece, "'%s' is not a valid %s: %r" % (key, what, str(x)[:60]))
    if len(set(v)) != len(v):
        _fail(piece, "'%s' lists something twice" % key)
    return v


def validate(d, dirname):
    """d: parsed TOML. Returns the cleaned dict or raises PzError. Unknown keys are errors."""
    if not isinstance(d, dict):
        raise PzError("piece %s: piece.toml is not a table" % dirname)
    for k in d:
        if k not in FIELDS:
            _fail(dirname, "unknown field '%s'" % str(k)[:40])
        if not isinstance(d[k], FIELDS[k]) or (FIELDS[k] is str and not isinstance(d[k], str)):
            _fail(dirname, "'%s' must be a %s" % (k, FIELDS[k].__name__))
    for k in REQUIRED:
        if k not in d:
            _fail(dirname, "missing field '%s'" % k)
    if d["name"] != dirname:
        _fail(dirname, "name '%s' does not match its directory" % str(d["name"])[:40])
    if not C.RE_NAME.fullmatch(d["name"]):
        _fail(dirname, "invalid name")
    if not C.RE_SUMMARY.fullmatch(d["summary"]):
        _fail(dirname, "'summary' must be one line of plain ASCII text, at most 120 characters")
    if d["kind"] not in C.KINDS:
        _fail(dirname, "'kind' must be one of %s" % ", ".join(C.KINDS))
    _strlist(dirname, d, "needs", C.RE_NAME, "piece name")
    _strlist(dirname, d, "conflicts", C.RE_NAME, "piece name")
    _strlist(dirname, d, "packages", C.RE_PACKAGE, "package name")
    _strlist(dirname, d, "remove", C.RE_PACKAGE, "package name")
    _strlist(dirname, d, "services", C.RE_SERVICE, "service unit name")
    _strlist(dirname, d, "flatpaks", C.RE_FLATPAK, "Flatpak application id")
    if d["name"] in d.get("needs", []) or d["name"] in d.get("conflicts", []):
        _fail(dirname, "a piece cannot need or fight with itself")
    if set(d.get("packages", [])) & set(d.get("remove", [])):
        _fail(dirname, "a package is both installed and removed")
    if "base" in d and (d["kind"] != "desktop" or d["base"] not in C.UBLUE_BASES):
        _fail(dirname, "'base' is only for desktops and must be one of: %s" % ", ".join(C.UBLUE_BASES))
    if "session" in d and (d["kind"] != "desktop" or not C.RE_NAME.fullmatch(d["session"])):
        _fail(dirname, "'session' is only for desktops and must be a short name")
    if "desktops" in d:
        if d["kind"] != "extra" or not d["desktops"] or len(d["desktops"]) > C.MAX_LIST:
            _fail(dirname, "'desktops' is only for extras and must be a table of desktop = [packages]")
        for k, pk in d["desktops"].items():
            if not C.RE_NAME.fullmatch(k):
                _fail(dirname, "'desktops': invalid desktop name")
            _strlist(dirname, {"desktops": pk}, "desktops", C.RE_PACKAGE, "package name")
    m = d.get("memory")
    if m is not None:
        if set(m) != {"mb", "date"} or not isinstance(m["mb"], int) or isinstance(m["mb"], bool) or not 1 <= m["mb"] <= 65536 \
                or not isinstance(m["date"], str) or not C.RE_DATE.fullmatch(m["date"]):
            _fail(dirname, "'memory' must be { mb = NUMBER, date = \"YYYY-MM-DD\" }")
    opts = {}
    for k, o in d.get("options", {}).items():
        if not C.RE_OPT_KEY.fullmatch(k) or not isinstance(o, dict) or set(o) != {"default", "packages"}:
            _fail(dirname, "option '%s' must have exactly 'default' and 'packages'" % str(k)[:40])
        if not isinstance(o["packages"], dict) or not o["packages"] or len(o["packages"]) > 20:
            _fail(dirname, "option '%s': 'packages' must be a table of value = [packages]" % k)
        for v, pk in o["packages"].items():
            if not C.RE_OPT_VALUE.fullmatch(v):
                _fail(dirname, "option '%s': invalid value name" % k)
            _strlist(dirname, {"x": pk}, "x", C.RE_PACKAGE, "package name")
        if o["default"] not in o["packages"]:
            _fail(dirname, "option '%s': the default is not one of the values" % k)
        opts[k] = o
    d = dict(d)
    d["options"] = opts
    return d


def scan_tree(base, trusted_uid=None):
    """Walk a piece's files/ (or any tree): only directories and plain files, sane names, no setuid, bounded size.
    Returns [(relative path, is_dir)] sorted. trusted_uid: when not None, owner must match and nobody else may write."""
    out, total = [], 0
    root_st = os.lstat(base)
    if not stat.S_ISDIR(root_st.st_mode):
        raise PzError("%s is not a directory" % base)

    def check_owner(p, st):
        if trusted_uid is not None and (st.st_uid != trusted_uid or st.st_mode & 0o022):
            raise PzError("%s must belong to root and not be writable by others" % p)

    check_owner(base, root_st)

    def walk(d, rel, depth):
        nonlocal total
        if depth > C.MAX_PATH_DEPTH:
            raise PzError("%s: directories nested deeper than %d" % (base, C.MAX_PATH_DEPTH))
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            r = rel + name
            if not C.RE_FILENAME.fullmatch(name) or name in (".", "..") or name.startswith("-"):
                raise PzError("%s: file name not allowed: %r" % (base, name[:60]))
            st = os.lstat(p)
            check_owner(p, st)
            if stat.S_ISLNK(st.st_mode):
                raise PzError("%s: symbolic links are not allowed in a piece (%s)" % (base, r))
            if stat.S_ISDIR(st.st_mode):
                out.append((r, True))
                walk(p, r + "/", depth + 1)
            elif stat.S_ISREG(st.st_mode):
                if st.st_mode & 0o6000:
                    raise PzError("%s: setuid or setgid file: %s" % (base, r))
                total += st.st_size
                out.append((r, False))
            else:
                raise PzError("%s: not a plain file or directory: %s" % (base, r))
            if len(out) > C.MAX_FILES or total > C.MAX_FILE_TREE_BYTES:
                raise PzError("%s: more than %d files or %d MiB" % (base, C.MAX_FILES, C.MAX_FILE_TREE_BYTES >> 20))

    walk(base, "", 1)
    return sorted(out)


def tree_hash(path, entries):
    h = hashlib.sha256()
    for rel, is_dir in entries:
        h.update((rel + ("/" if is_dir else "")).encode() + b"\0")
        if not is_dir:
            full = os.path.join(path, rel)
            h.update(oct(os.lstat(full).st_mode & 0o777).encode() + b"\0")
            with open(full, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            h.update(b"\0")
    return h.hexdigest()


def load_piece(host, base, name, origin):
    pdir = os.path.join(host.path(base), name)
    try:
        st = os.lstat(pdir)
    except OSError as e:
        raise PzError("piece %s: %s" % (name, e.strerror))
    if not stat.S_ISDIR(st.st_mode):
        _fail(name, "is not a directory (symbolic links are not followed)")
    uid = 0 if host.is_root else None
    if uid is not None and (st.st_uid != 0 or st.st_mode & 0o022):
        _fail(name, "must belong to root and not be writable by others")
    tpath = os.path.join(pdir, "piece.toml")
    try:
        tst = os.lstat(tpath)
        if not stat.S_ISREG(tst.st_mode):
            _fail(name, "piece.toml is not a plain file")
        if uid is not None and (tst.st_uid != 0 or tst.st_mode & 0o022):
            _fail(name, "piece.toml must belong to root and not be writable by others")
        if tst.st_size > C.MAX_TOML_BYTES:
            _fail(name, "piece.toml is larger than %d bytes" % C.MAX_TOML_BYTES)
        with open(tpath, "rb") as f:
            raw = f.read(C.MAX_TOML_BYTES + 1)
    except FileNotFoundError:
        _fail(name, "piece.toml is missing")
    try:
        d = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        _fail(name, "piece.toml is not valid: %s" % str(e)[:120])
    p = Piece(validate(d, name), pdir, origin)
    entries = []
    fdir = os.path.join(pdir, "files")
    if os.path.lexists(fdir):
        entries = scan_tree(fdir, uid)
        p.has_files = bool(entries)
    bpath = os.path.join(pdir, "build.sh")
    if os.path.lexists(bpath):
        bst = os.lstat(bpath)
        if not stat.S_ISREG(bst.st_mode) or bst.st_size > C.MAX_BUILD_SH_BYTES:
            _fail(name, "build.sh must be a plain file of at most %d KiB" % (C.MAX_BUILD_SH_BYTES >> 10))
        if uid is not None and (bst.st_uid != 0 or bst.st_mode & 0o022):
            _fail(name, "build.sh must belong to root and not be writable by others")
        p.has_build = True
    for extra in sorted(os.listdir(pdir)):
        if extra not in ("piece.toml", "files", "build.sh"):
            _fail(name, "unexpected entry '%s' (a piece holds piece.toml, files/ and build.sh)" % extra[:60])
    h = hashlib.sha256(raw)
    h.update(tree_hash(fdir, entries).encode() if entries else b"")
    if p.has_build:
        with open(bpath, "rb") as f:
            h.update(f.read())
    p.sha256 = h.hexdigest()
    return p


def load_all(host):
    """All pieces of the image and of /etc/puzzle/pieces. Returns (pieces, errors): a broken piece is listed in errors
    (name -> message) and only matters if the recipe needs it. A name may exist only once."""
    found = {}
    for base, origin in ((C.SYSTEM_PIECES, "image"), (C.USER_PIECES, "yours")):
        try:
            names = sorted(os.listdir(host.path(base)))
        except FileNotFoundError:
            continue
        for name in names:
            if not C.RE_NAME.fullmatch(name):
                raise PzError("%s/%s: not a valid piece name; remove or rename it" % (base, name[:60]))
            if name in found:
                raise PzError("piece '%s' exists in %s and in %s; your own pieces may not replace the ones from the image"
                              % (name, C.SYSTEM_PIECES, C.USER_PIECES))
            found[name] = (base, origin)
    pieces, errors = {}, {}
    for name, (base, origin) in sorted(found.items()):
        try:
            pieces[name] = load_piece(host, base, name, origin)
        except PzError as e:
            errors[name] = str(e)
    return pieces, errors


def fits(piece, desktop):
    return piece.desktops is None or desktop in piece.desktops


def internal(pieces):
    """Extras that exist only because a desktop needs them."""
    return {n for p in pieces.values() if p.kind == "desktop" for n in p.needs}
