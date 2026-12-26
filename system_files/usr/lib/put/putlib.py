"""Put: snapshots of your files ("put it back"). Shared logic for the `put` command, `put-helper` and `put-gui`.

Python 3 standard library only. Two halves:
  * the user half (list, status, back, undo, changed, deleted ...) runs as the user and never writes into snapshots;
  * the root half (snapshot, pin, rename, delete, prune) runs only inside /usr/libexec/put/put-helper.

Test mode: PUT_MOCK=DIR makes DIR/home play the home subvolume and plain directories play the snapshots.
It is ignored when running as root or under pkexec (see mock_dir()).
SPDX-License-Identifier: Apache-2.0
"""
import datetime
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

try:
    sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../puzzle"))
    from pzl10n import N_, lang, num, tr, trd
except ImportError:  # the spare piece carries no translations: English
    N_ = tr = trd = lambda text: text

    def lang():
        return "en"

    def num(x):
        return "%.1f" % x

# ---- compiled-in constants (the helper never takes a path from its caller) --------------------------------------
SUBVOL = "/var/home"                      # the home subvolume (Fedora atomic keeps homes in /var/home)
BTRFS = "/usr/bin/btrfs"
BOOTC = "/usr/bin/bootc"
PKEXEC = "/usr/bin/pkexec"
HELPER = "/usr/libexec/put/put-helper"
KEEP_HOURLY, KEEP_DAILY, KEEP_WEEKLY = 24, 7, 4
LOW_FREE_PERCENT = 10
UPDATE_KEEP_DAYS = 14
AUTO_KINDS = ("hourly", "daily", "weekly")
KINDS = ("hourly", "daily", "weekly", "manual", "update")
MAX_TEXT = 80
# Folders full of churn that would drown "changed" and "deleted" (paths relative to the home folder).
NOISE = (".cache", ".local/share/Trash", ".put")


N_("hourly"), N_("daily"), N_("weekly"), N_("manual"), N_("update"), N_("a new version")  # shown with tr()


class PutError(Exception):
    pass


# ---- mock mode and clock ----------------------------------------------------------------------------------------
def mock_dir():
    """PUT_MOCK, but never for root and never under pkexec: the privileged helper must not be redirectable."""
    d = os.environ.get("PUT_MOCK")
    if d and os.geteuid() != 0 and "PKEXEC_UID" not in os.environ:
        return d
    return None


def now():
    if mock_dir() and os.environ.get("PUT_NOW"):
        return float(os.environ["PUT_NOW"])
    return time.time()


def real_fs():
    """Test knob: PUT_MOCK with PUT_MOCK_REAL=1 moves the paths but does real btrfs work."""
    return not mock_dir() or os.environ.get("PUT_MOCK_REAL") == "1"


def _mock_list():
    try:
        with open(os.path.join(mock_dir(), "mock-subvols"), encoding="utf-8") as f:
            return f.read().split()
    except OSError:
        return []


def mock_mark(_, path):
    with open(os.path.join(mock_dir(), "mock-subvols"), "a", encoding="utf-8") as f:
        f.write("%d\n" % os.lstat(path).st_ino)


def mock_forget(ino):
    if real_fs() or str(ino) not in _mock_list():
        return
    keep = [x for x in _mock_list() if x != str(ino)]
    with open(os.path.join(mock_dir(), "mock-subvols"), "w", encoding="utf-8") as f:
        f.write("".join(x + "\n" for x in keep))


def left_out_dir(st):
    """A folder that snapshots stop at: a subvolume (inode 256), or in a snapshot the empty folder in its place (2)."""
    if not stat.S_ISDIR(st.st_mode):
        return False
    if not real_fs():
        return str(st.st_ino) in _mock_list()
    return st.st_ino in (256, 2)


def subvol():
    m = mock_dir()
    return os.path.join(m, "home") if m else SUBVOL


def put_dir():
    return os.path.join(subvol(), ".put")


def snap_path(n):
    return os.path.join(put_dir(), str(int(n)))


def home_dir():
    return os.path.realpath(os.path.expanduser("~"))


# ---- is this system supported? ----------------------------------------------------------------------------------
def _unescape(s):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def fstype_of(path):
    path = os.path.realpath(path)
    best_mp, best_fs = "", ""
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as f:
        for line in f:
            left, sep, right = line.partition(" - ")
            parts = left.split()
            if not sep or len(parts) < 5 or not right.split():
                continue
            mp = _unescape(parts[4])
            if (path == mp or path.startswith(mp.rstrip("/") + "/")) and len(mp) >= len(best_mp):
                best_mp, best_fs = mp, right.split()[0]
    return best_fs


def check_support(for_home=True):
    """Returns (ok, reason). reason is calm, plain English for the user."""
    sv = subvol()
    if mock_dir():
        if not os.path.isdir(sv):
            return False, tr("Test folder %s is missing.") % sv
    else:
        if not os.path.isdir(sv):
            return False, tr("This system has no %s folder, so Put cannot keep old versions of your files here.") % sv
        if fstype_of(sv) != "btrfs":
            return False, tr("Your home folders are not on a btrfs disk, so Put cannot keep old versions of your files. "
                            "Put needs a btrfs file system.")
        st = os.lstat(sv)
        if not stat.S_ISDIR(st.st_mode) or st.st_ino != 256:
            return False, tr("Your home folders (%s) are not a separate btrfs subvolume, so Put cannot take snapshots "
                            "of them yet.") % sv
        if not os.path.exists(BTRFS):
            return False, tr("The btrfs tools are missing from this system.")
    if for_home:
        h = home_dir()
        if not (h == sv or h.startswith(os.path.realpath(sv).rstrip("/") + "/")):
            return False, tr("Your home folder (%s) is not inside %s, so Put cannot see old versions of it.") % (h, sv)
    return True, ""


def require_support(for_home=True):
    ok, why = check_support(for_home)
    if not ok:
        raise PutError(why)


# ---- snapshot metadata ------------------------------------------------------------------------------------------
def iso(epoch):
    return datetime.datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def load_snaps():
    """All snapshots, oldest first. Metadata without a snapshot folder is ignored."""
    out = []
    try:
        names = os.listdir(put_dir())
    except OSError:
        return out
    for fn in names:
        m = re.fullmatch(r"([0-9]{1,9})\.json", fn)
        if not m:
            continue
        try:
            with open(os.path.join(put_dir(), fn), encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict) or meta.get("number") != int(m.group(1)):
            continue
        if not os.path.isdir(snap_path(meta["number"])):
            continue
        meta.setdefault("name", "")
        meta.setdefault("pinned", False)
        meta.setdefault("keep_until", None)
        meta.setdefault("reason", "")
        meta.setdefault("kind", "manual")
        out.append(meta)
    out.sort(key=lambda s: s["number"])
    return out


def find_snap(snaps, n):
    for s in snaps:
        if s["number"] == n:
            return s
    raise PutError(tr("There is no snapshot number %s.") % n)


def snap_home(n):
    """The user's home folder as it was in snapshot n."""
    rel = os.path.relpath(home_dir(), os.path.realpath(subvol()))
    return snap_path(n) if rel == "." else os.path.join(snap_path(n), rel)


def left_out(rel, snap=None):
    """The first folder on the way to HOME/rel (in snapshot snap, None = now) that Put leaves out, as a path below the
    home folder; "" is the home folder itself, None means nothing on the way is left out."""
    base = subvol() if snap is None else snap_path(snap["number"])
    inside = os.path.relpath(home_dir(), os.path.realpath(subvol()))
    home = [] if inside == "." else inside.split("/")
    parts = home + [p for p in rel.split("/") if p]
    for i, part in enumerate(parts):
        base = os.path.join(base, part)
        try:
            st = os.lstat(base)
        except OSError:
            return None
        if left_out_dir(st):
            return "/".join(parts[len(home):i + 1])
    return None


def under(path, folders):
    return any(f == "" or path == f or path.startswith(f + "/") for f in folders)


def label(s):
    when = datetime.datetime.fromtimestamp(s["epoch"]).strftime(trd("%a %d %b %H:%M"))
    what = s.get("name") or reason_text(s) or kind_text(s.get("kind"))
    return "%s (%s)" % (when, what)


def kind_text(kind):
    return tr(kind or "")


def reason_text(s):
    """The stored reason in the person's language; what is stored stays English."""
    reason = s.get("reason") or ""
    if reason in ("hourly", "manual"):
        return tr(reason)
    if reason.startswith("before update to "):
        version = reason[len("before update to "):]
        return tr("before update to %s") % (tr(version) if version == "a new version" else version)
    return reason


# ---- time words -------------------------------------------------------------------------------------------------
def resolve_time(spec, snaps, now_t=None):
    """Turn TIME into a snapshot (dict). None means "now" (the live files)."""
    now_t = now() if now_t is None else now_t
    spec = (spec or "").strip()
    low = spec.lower()
    if low in ("", "now"):
        return None
    if not snaps:
        raise PutError(tr("There are no snapshots yet."))
    if re.fullmatch(r"[0-9]{1,9}", low):
        return find_snap(snaps, int(low))
    if low == "before update":
        ups = [s for s in snaps if s["kind"] == "update"]
        if not ups:
            raise PutError(tr("There is no snapshot from before an update."))
        return ups[-1]
    m = re.fullmatch(r"([0-9]+)\s*(m|min|h|d|w)\s*ago", low)
    if m:
        unit = {"m": 60, "min": 60, "h": 3600, "d": 86400, "w": 604800}[m.group(2)]
        t = now_t - int(m.group(1)) * unit
    elif low == "yesterday":
        today = datetime.datetime.fromtimestamp(now_t).replace(hour=0, minute=0, second=0, microsecond=0)
        t = today.timestamp() - 1  # the end of yesterday
    else:
        try:
            dt = datetime.datetime.fromisoformat(spec)
        except ValueError:
            raise PutError(tr("I do not understand the time \"%s\". Use a snapshot number, yesterday, 2h ago, 3d ago, "
                              "before update or a date like 2026-12-10.") % spec)
        if dt.tzinfo is None and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", spec):
            t = (dt + datetime.timedelta(days=1)).timestamp() - 1  # a date alone means the end of that day
        else:
            t = dt.timestamp()
    best = None
    for s in snaps:
        if s["epoch"] <= t:
            best = s
    if best is None:
        raise PutError(tr("There is no snapshot that old. The oldest is from %s.") % label(snaps[0]))
    return best


# ---- the root half: everything below here is used by put-helper -------------------------------------------------
def check_text(s, what):
    if not isinstance(s, str) or len(s) > MAX_TEXT:
        raise PutError(tr("%s must be one line of at most %d characters.") % (what, MAX_TEXT))
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        raise PutError(tr("%s is not valid text.") % what)
    if not s.isprintable():
        raise PutError(tr("%s must be one printable line.") % what)
    return s


def check_number(s):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{1,9}", s):
        raise PutError(tr("A snapshot number is digits only."))
    return int(s)


def _clean_env():
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}


def _run(cmd, timeout=600):
    try:
        p = subprocess.run(cmd, env=_clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PutError(tr("Could not run %s: %s") % (cmd[0], e))
    if p.returncode != 0:
        raise PutError(tr("%s failed: %s") % (os.path.basename(cmd[0]), p.stderr.decode("utf-8", "replace").strip()))
    return p.stdout.decode("utf-8", "replace")


class Lock:
    def __enter__(self):
        self.fd = os.open(os.path.join(put_dir(), ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        os.close(self.fd)


def ensure_put_dir():
    p = put_dir()
    if not os.path.lexists(p):
        os.mkdir(p, 0o755)
    st = os.lstat(p)
    if not stat.S_ISDIR(st.st_mode):
        raise PutError(tr("%s is not a folder.") % p)
    if not mock_dir():
        if st.st_uid != 0 or st.st_mode & 0o022:
            raise PutError(tr("%s is not owned by root or is writable by others; refusing to use it.") % p)


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _meta_path(n):
    return os.path.join(put_dir(), "%d.json" % n)


def _next_number():
    last_file = os.path.join(put_dir(), ".last")
    last = 0
    try:
        with open(last_file, encoding="utf-8") as f:
            last = int(f.read().strip() or 0)
    except (OSError, ValueError):
        pass
    for s in load_snaps():  # never go below an existing number even if .last was lost
        last = max(last, s["number"])
    n = last + 1
    tmp = last_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("%d\n" % n)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, last_file)  # written BEFORE the snapshot: a number is never reused, even after a crash
    return n


def _make_snapshot_dir(n):
    dst = snap_path(n)
    if mock_dir():
        empty = []   # like btrfs: a subvolume inside is an empty folder in the snapshot

        def ignore(d, names):
            if os.path.realpath(d) != os.path.realpath(subvol()) and left_out_dir(os.lstat(d)):
                empty.append(os.path.relpath(d, subvol()))
                return names
            return [n for n in names if n == ".put"]
        shutil.copytree(subvol(), dst, symlinks=True, ignore=ignore)
        for r in empty:
            mock_mark("mock-subvols", os.path.join(dst, r))
    else:
        _run([BTRFS, "subvolume", "snapshot", "-r", subvol(), dst])


def _delete_snapshot_dir(n):
    dst = snap_path(n)
    if mock_dir():
        for root, dirs, files in os.walk(dst):
            os.chmod(root, 0o755)
        shutil.rmtree(dst)
    else:
        _run([BTRFS, "subvolume", "delete", dst])


def free_percent():
    m = mock_dir()
    if m:  # test knob: DIR/mockfree-per-snap = K means free = 100 - K * (number of snapshots)
        try:
            with open(os.path.join(m, "mockfree-per-snap"), encoding="utf-8") as f:
                return max(0.0, 100.0 - float(f.read().strip()) * len(load_snaps()))
        except (OSError, ValueError):
            pass
    st = os.statvfs(subvol())
    return 100.0 * st.f_bavail / st.f_blocks if st.f_blocks else 100.0


def create_snapshot(kind, reason, name="", keep_until=None):
    if kind not in KINDS:
        raise PutError(tr("Unknown snapshot kind."))
    check_text(reason, tr("The reason"))
    check_text(name, tr("The name"))
    ensure_put_dir()
    with Lock():
        n = _next_number()
        t = int(now())
        _make_snapshot_dir(n)
        meta = {"number": n, "epoch": t, "date": iso(t), "reason": reason, "kind": kind,
                "pinned": False, "name": name, "keep_until": keep_until}
        _write_json(_meta_path(n), meta)
    return meta


def _update_meta(n, **changes):
    ensure_put_dir()
    with Lock():
        s = find_snap(load_snaps(), n)
        s.update(changes)
        _write_json(_meta_path(n), s)
    return s


def pin(n, name=None):
    ch = {"pinned": True}
    if name is not None:
        ch["name"] = check_text(name, tr("The name"))
    return _update_meta(n, **ch)


def unpin(n):
    return _update_meta(n, pinned=False)


def rename(n, name):
    return _update_meta(n, name=check_text(name, tr("The name")))


def delete_snapshot(n):
    ensure_put_dir()
    with Lock():
        find_snap(load_snaps(), n)
        _delete_snapshot_dir(n)
        try:
            os.unlink(_meta_path(n))
        except FileNotFoundError:
            pass
        if not mock_dir():  # let btrfs finish freeing space before anyone measures it again
            _run([BTRFS, "subvolume", "sync", subvol()])


def protected(s, newest, now_t):
    return bool(s["pinned"]) or s["number"] == newest or bool(s.get("keep_until") and s["keep_until"] > now_t)


def plan_prune(snaps, now_t):
    """Pure function. Returns (numbers_to_delete, {number: new_kind}). See docs: 24 hourly, 7 daily, 4 weekly."""
    if not snaps:
        return [], {}
    newest = max(s["number"] for s in snaps)
    auto = sorted((s for s in snaps if s["kind"] in AUTO_KINDS), key=lambda s: s["number"])
    keep_hourly = {s["number"] for s in auto[-KEEP_HOURLY:]}
    today = datetime.datetime.fromtimestamp(now_t).date()
    first_day, first_week = {}, {}
    for s in auto:
        d = datetime.datetime.fromtimestamp(s["epoch"]).date()
        first_day.setdefault(d, s["number"])
        first_week.setdefault(d - datetime.timedelta(days=d.weekday()), s["number"])
    keep_daily = {n for d, n in first_day.items() if (today - d).days < KEEP_DAILY}
    week0 = today - datetime.timedelta(days=today.weekday())
    keep_weekly = {n for w, n in first_week.items() if (week0 - w).days < 7 * KEEP_WEEKLY}
    delete, relabel = [], {}
    for s in snaps:
        if protected(s, newest, now_t):
            continue
        n = s["number"]
        if s["kind"] in AUTO_KINDS:
            if n in keep_hourly:
                continue
            if n in keep_daily:
                if s["kind"] != "daily":
                    relabel[n] = "daily"
            elif n in keep_weekly:
                if s["kind"] != "weekly":
                    relabel[n] = "weekly"
            else:
                delete.append(n)
        elif s["kind"] == "update" and s.get("keep_until") and s["keep_until"] <= now_t:
            delete.append(n)
        # manual snapshots are only ever removed by the low-space rule below
    return delete, relabel


def prune():
    """Apply the rules; returns {"deleted": [...], "low_space_deleted": [...]}."""
    ensure_put_dir()
    now_t = now()
    snaps = load_snaps()
    delete, relabel = plan_prune(snaps, now_t)
    for n, kind in relabel.items():
        _update_meta(n, kind=kind)
    for n in delete:
        delete_snapshot(n)
    low = []
    while free_percent() < LOW_FREE_PERCENT:
        snaps = load_snaps()
        if not snaps:
            break
        newest = max(s["number"] for s in snaps)
        cand = [s for s in snaps if not protected(s, newest, now_t)]
        if not cand:
            break
        cand.sort(key=lambda s: (s["kind"] == "manual", s["number"]))  # automatic ones first, oldest first
        delete_snapshot(cand[0]["number"])
        low.append(cand[0]["number"])
    return {"deleted": delete, "low_space_deleted": low}


def auto():
    """The hourly job: snapshot, then prune (also when the snapshot failed, so a full disk can recover)."""
    err = None
    meta = None
    try:
        meta = create_snapshot("hourly", "hourly")
    except PutError as e:
        err = e
    pr = prune()
    if err:
        raise err
    return {"snapshot": meta, "pruned": pr}


def staged_version():
    m = mock_dir()
    if m:
        return os.environ.get("PUT_MOCK_VERSION", "")
    try:
        data = json.loads(_run([BOOTC, "status", "--json"], timeout=30))
        v = (((data.get("status") or {}).get("staged") or {}).get("image") or {}).get("version")
        return v if isinstance(v, str) else ""
    except (PutError, ValueError, AttributeError):
        return ""


def before_update():
    ver = re.sub(r"[^A-Za-z0-9._+~-]", "", staged_version())[:40]
    reason = "before update to %s" % (ver or "a new version")
    ensure_put_dir()
    snaps = load_snaps()
    # the path unit can fire more than once for one update (seen on the HP, with an hourly snapshot in between)
    for s in reversed(snaps):
        if s["kind"] == "update" and s["reason"] == reason and now() - s["epoch"] < 86400:
            return {"snapshot": s, "skipped": "already taken"}
    meta = create_snapshot("update", reason, keep_until=int(now()) + UPDATE_KEEP_DAYS * 86400)
    return {"snapshot": meta}


def helper_main(argv):
    """put-helper. argv excludes the program name. Prints one JSON object on stdout."""
    via_pkexec = "PKEXEC_UID" in os.environ
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    usage = {"snap": (1, 1), "pin": (1, 2), "unpin": (1, 1), "rename": (2, 2), "delete": (1, 1),
             "auto": (0, 0), "update": (0, 0)}
    if cmd not in usage or not usage[cmd][0] <= len(args) <= usage[cmd][1]:
        raise PutError("usage: put-helper snap REASON | pin N [NAME] | unpin N | rename N NAME | delete N | auto | update")
    if cmd in ("auto", "update") and via_pkexec:
        raise PutError(tr("%s is only run by the system timer.") % cmd)
    if os.geteuid() == 0:
        os.umask(0o022)  # pkexec keeps the caller's umask; metadata must stay readable for the user
        os.environ.clear()  # nothing from the caller's environment is used past this point
        os.environ.update(_clean_env())
    require_support(for_home=False)
    if cmd == "snap":
        out = create_snapshot("manual", check_text(args[0], tr("The note")) or "manual")
    elif cmd == "pin":
        out = pin(check_number(args[0]), args[1] if len(args) > 1 else None)
    elif cmd == "unpin":
        out = unpin(check_number(args[0]))
    elif cmd == "rename":
        out = rename(check_number(args[0]), args[1])
    elif cmd == "delete":
        n = check_number(args[0])
        delete_snapshot(n)
        out = {"deleted": n}
    elif cmd == "auto":
        out = auto()
    else:
        out = before_update()
    return out


# ---- the user half: runs as the user, only reads snapshots ------------------------------------------------------
def helper_cmd():
    m = mock_dir()
    if m:
        return [sys.executable, "-I", os.path.join(os.environ.get("PUT_LIBEXEC", "/usr/libexec/put"), "put-helper")]
    return [PKEXEC, HELPER]


def call_helper(args):
    """Run the privileged helper (through pkexec on a real system) and return its JSON answer."""
    env = os.environ.copy()
    p = subprocess.run(helper_cmd() + list(args), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False)
    out, err = p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()
    if p.returncode in (126, 127) and not out:
        raise PutError(tr("Permission was not given."))
    if p.returncode != 0:
        raise PutError(err or out or tr("The helper failed (exit %d).") % p.returncode)
    try:
        return json.loads(out)
    except ValueError:
        raise PutError(tr("The helper gave an answer I cannot read."))


def _noise(home_rel):
    return any(home_rel == n or home_rel.startswith(n + "/") for n in NOISE)


def home_rel_of(path):
    """Path of FILE relative to the home folder; refuses anything outside it."""
    home = home_dir()
    ap = os.path.abspath(os.path.expanduser(path))
    ap = os.path.join(os.path.realpath(os.path.dirname(ap)), os.path.basename(ap))  # resolve the folder, keep the name
    rel = os.path.relpath(ap, home)
    if rel == ".":
        return ""
    if rel == ".." or rel.startswith("../") or os.path.isabs(rel):
        raise PutError(tr("%s is not inside your home folder.") % path)
    return rel


def scan(root, base_rel="", skipped=None):
    """{relative path: (size, mtime_ns)} for every file and symlink below root; no symlink is followed. Folders that
    are left out are not entered; their paths below the home folder are added to skipped."""
    out = {}
    stack = [""]
    while stack:
        rel = stack.pop()
        try:
            it = list(os.scandir(os.path.join(root, rel) if rel else root))
        except OSError:
            continue
        for e in it:
            r = os.path.join(rel, e.name) if rel else e.name
            if _noise(os.path.join(base_rel, r) if base_rel else r):
                continue
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                if left_out_dir(os.lstat(e.path)):
                    if skipped is not None:
                        skipped.add(os.path.join(base_rel, r) if base_rel else r)
                else:
                    stack.append(r)
            else:
                out[r] = (st.st_size, st.st_mtime_ns)
    return out


def side_root(snap, rel_folder):
    """Folder to look at: live (snap None) or inside a snapshot."""
    base = home_dir() if snap is None else snap_home(snap["number"])
    return os.path.join(base, rel_folder) if rel_folder else base


def changed(a, b, rel_folder=""):
    """Compare time point a with b (snapshot dicts, None = now) below a folder of the home. What one of the two does not
    hold because it is left out is not compared: "left_out" names it."""
    skipped = {o for o in (left_out(rel_folder, a), left_out(rel_folder, b)) if o is not None}
    ra = scan(side_root(a, rel_folder), rel_folder, skipped)
    rb = scan(side_root(b, rel_folder), rel_folder, skipped)

    def kept(keys):
        return sorted(k for k in keys if not under(os.path.join(rel_folder, k) if rel_folder else k, skipped))
    new = kept(k for k in rb if k not in ra)
    gone = kept(k for k in ra if k not in rb)
    mod = kept(k for k in ra if k in rb and ra[k] != rb[k])
    return {"folder": rel_folder, "new": new, "changed": mod, "deleted": gone,
            "left_out": sorted(x or "." for x in skipped)}


def deleted(rel_folder=""):
    """Ghost files: present in some snapshot below the folder, missing now. Newest snapshot wins."""
    out_now = left_out(rel_folder)
    if out_now is not None:
        return {"folder": rel_folder, "files": [], "left_out": [out_now or "."]}
    skipped = set()
    live = scan(side_root(None, rel_folder), rel_folder, skipped)
    seen = {}
    for s in reversed(load_snaps()):
        for k, (size, mt) in scan(side_root(s, rel_folder), rel_folder).items():
            if k not in live and k not in seen and not under(os.path.join(rel_folder, k) if rel_folder else k, skipped):
                seen[k] = {"path": k, "snapshot": s["number"], "size": size, "mtime": mt // 10**9}
    return {"folder": rel_folder, "files": [seen[k] for k in sorted(seen)], "left_out": sorted(skipped)}


def browse(snap_n, rel_folder="", ghosts=False):
    """One folder of the home as it was in snapshot snap_n (0 = now). With ghosts, now-view also lists deleted files."""
    snaps = load_snaps()
    snap = None if not snap_n else find_snap(snaps, snap_n)
    base = side_root(snap, rel_folder)
    entries = {}
    try:
        for e in os.scandir(base):
            r = os.path.join(rel_folder, e.name) if rel_folder else e.name
            if _noise(r):
                continue
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            entries[e.name] = {"name": e.name, "is_dir": stat.S_ISDIR(st.st_mode), "size": st.st_size,
                               "mtime": int(st.st_mtime), "ghost": False, "snapshot": snap_n or 0}
    except OSError:
        pass
    if snap is None and ghosts:
        for s in reversed(snaps):
            try:
                it = list(os.scandir(side_root(s, rel_folder)))
            except OSError:
                continue
            for e in it:
                r = os.path.join(rel_folder, e.name) if rel_folder else e.name
                if e.name in entries or _noise(r):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                entries[e.name] = {"name": e.name, "is_dir": stat.S_ISDIR(st.st_mode), "size": st.st_size,
                                   "mtime": int(st.st_mtime), "ghost": True, "snapshot": s["number"]}
    return sorted(entries.values(), key=lambda x: (not x["is_dir"], x["name"].lower()))


def _same(a, b):
    return a.st_size == b.st_size and a.st_mtime_ns == b.st_mtime_ns


def default_snapshot_for(rel):
    """Newest snapshot in which the file exists and differs from the live one (or the live one is gone)."""
    live = os.path.join(home_dir(), rel)
    try:
        lst = os.lstat(live)
    except OSError:
        lst = None
    for s in reversed(load_snaps()):
        try:
            st = os.lstat(os.path.join(snap_home(s["number"]), rel))
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        if lst is None or not _same(st, lst):
            return s
    return None


def restore_name(basename, epoch, n):
    stem, ext = os.path.splitext(basename)
    if stem.endswith(".tar"):
        stem, ext = stem[:-4], ".tar" + ext
    stamp = datetime.datetime.fromtimestamp(epoch).strftime("%a %H:%M")
    return "%s (%s)%s" % (stem, stamp, ext) if n == 1 else "%s (%s) %d%s" % (stem, stamp, n, ext)


def state_dir():
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state"),
                        "put")


def put_back(path, snap=None):
    """Copy the old version of PATH next to the current one. Never overwrites, never deletes. Returns a dict."""
    require_support()
    rel = home_rel_of(path)
    if not rel or _noise(rel):
        raise PutError(tr("That is not a file Put keeps old versions of."))
    snaps = load_snaps()
    out_now = left_out(rel)
    if snap is None:
        snap = default_snapshot_for(rel)
        if snap is None and out_now is not None:
            raise PutError(tr("%s is left out of Put (put skip): there is no older version of this file.")
                           % (out_now or tr("Your home folder")))
        if snap is None:
            raise PutError(tr("I found no older version of this file."))
    snap_root = os.path.realpath(snap_path(snap["number"]))
    src = os.path.join(snap_home(snap["number"]), rel)
    try:
        st = os.lstat(src)
    except OSError:
        out_then = left_out(rel, snap)
        if out_then is not None:
            raise PutError(tr("%s was left out of Put (put skip) when that snapshot was taken (%s): it does not hold the "
                              "file.") % (out_then or tr("Your home folder"), label(snap)))
        raise PutError(tr("This file did not exist in that snapshot (%s).") % label(snap))
    if not stat.S_ISREG(st.st_mode):
        raise PutError(tr("Put can only put back regular files, not folders or links."))
    if not os.path.realpath(src).startswith(snap_root + "/"):
        raise PutError(tr("That path leaves the snapshot; refusing."))
    dest_dir = os.path.dirname(os.path.join(home_dir(), rel))
    os.makedirs(dest_dir, exist_ok=True)
    base = os.path.basename(rel)
    n = 1
    while True:
        dest = os.path.join(dest_dir, restore_name(base, snap["epoch"], n))
        try:
            fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            break
        except FileExistsError:
            n += 1
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as inp:
            shutil.copyfileobj(inp, out, 1 << 20)
        shutil.copystat(src, dest)
    except BaseException:
        try:
            os.unlink(dest)  # our own half-written copy, created a moment ago
        except OSError:
            pass
        raise
    rec = {"time": int(now()), "snapshot": snap["number"], "source": rel, "dest": os.path.relpath(dest, home_dir())}
    os.makedirs(state_dir(), exist_ok=True)
    with open(os.path.join(state_dir(), "restores.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return {"restored": dest, "from_snapshot": snap["number"], "snapshot_label": label(snap), "source": rel,
            "left_out": out_now}


def _trash_cmd(path):
    from shutil import which
    if which("gio"):
        return ["gio", "trash", "--", path]
    for k in ("kioclient6", "kioclient5", "kioclient"):
        if which(k):
            return [k, "move", path, "trash:/"]
    return None


def undo():
    """Move the last restored copy to the trash (never deletes). Returns a dict."""
    log = os.path.join(state_dir(), "restores.jsonl")
    recs = []
    try:
        with open(log, encoding="utf-8") as f:
            for line in f:
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    undone = {r["undo"] for r in recs if "undo" in r}
    todo = [r for r in recs if "dest" in r and r["dest"] not in undone]
    if not todo:
        raise PutError(tr("There is nothing to undo."))
    rec = todo[-1]
    dest = os.path.join(home_dir(), rec["dest"])
    if not os.path.lexists(dest):
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": int(now()), "undo": rec["dest"], "note": "already gone"}) + "\n")
        raise PutError(tr("That restored copy is already gone."))
    cmd = _trash_cmd(dest)
    if not cmd:
        raise PutError(tr("I need gio or kioclient to move it to the trash; I never delete files."))
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode != 0:
        raise PutError(tr("Could not move it to the trash: %s") % p.stderr.decode("utf-8", "replace").strip())
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": int(now()), "undo": rec["dest"]}) + "\n")
    return {"trashed": dest}


def status():
    ok, why = check_support()
    out = {"supported": ok, "reason": why, "subvolume": subvol(), "snapshots": 0, "newest": None, "free_percent": None}
    if ok:
        snaps = load_snaps()
        out["snapshots"] = len(snaps)
        out["newest"] = snaps[-1] if snaps else None
        try:
            out["free_percent"] = round(free_percent(), 1)
        except OSError:
            pass
    return out
