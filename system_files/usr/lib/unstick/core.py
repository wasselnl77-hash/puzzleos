"""What changed since things last worked, putting one change back, and taking that back again.
Test mode: UNSTICK_ROOT=DIR plays the file system; it is ignored for root and under pkexec. SPDX-License-Identifier: Apache-2.0"""
import contextlib
import datetime
import json
import os
import pwd
import grp
import re
import stat
import subprocess
import sys
import time

import fsafe as F
import kinds as K
from kinds import N_, tr, trd

OSTREE = "/usr/bin/ostree"
RPM_OSTREE = "/usr/bin/rpm-ostree"
SYSTEMCTL = "/usr/bin/systemctl"
NMCLI = "/usr/bin/nmcli"
KSCREEN = "/usr/bin/kscreen-doctor"
DBUS_SEND = "/usr/bin/dbus-send"
QDBUS = "/usr/bin/qdbus-qt6"
PKEXEC = "/usr/bin/pkexec"
HELPER = "/usr/libexec/unstick/unstick-helper"
STATE = "/var/lib/unstick"
USER_STATE = ".local/state/unstick"
WORKED_SECONDS = 300
KEEP = 20
N_("since before this start"), N_("in the last 7 days")  # asked for by span()


class Error(Exception):
    pass


def mock_root():
    d = os.environ.get("UNSTICK_ROOT")
    if d and os.geteuid() != 0 and "PKEXEC_UID" not in os.environ:
        return os.path.realpath(d)
    return ""


class Sys:
    outside = False  # True in the spare piece, which works on a system that is not running
    since = N_("before this start")

    def writable(self, what, rel=None, who=None):
        return contextlib.nullcontext()

    def __init__(self, root=None):
        self.root = mock_root() if root is None else root
        put = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "put")
        sys.path.append(put)
        if self.root and os.geteuid() != 0:
            os.environ["PUT_MOCK"] = self.p("/var")
        import putlib
        self.put = putlib

    def p(self, path):
        return self.root + path

    def run(self, argv, env=None, timeout=60):
        """(exit code, output). argv[0] is an absolute path; in test mode the program of that name below the root runs."""
        argv = [self.p(argv[0])] + list(argv[1:])
        e = {"PATH": "/usr/sbin:/usr/bin", "LC_ALL": "C.UTF-8"}
        e.update(env or {})
        if self.root:
            e["UNSTICK_ROOT"] = self.root
        try:
            r = subprocess.run(argv, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError) as ex:
            return 127, str(ex)
        return r.returncode, r.stdout.decode("utf-8", "replace") or r.stderr.decode("utf-8", "replace")

    def text(self, path, default=""):
        try:
            with open(self.p(path), encoding="utf-8", errors="replace") as f:
                return f.read(1 << 16)
        except OSError:
            return default

    def uptime(self):
        try:
            return float(self.text("/proc/uptime").split()[0])
        except (IndexError, ValueError):
            return 0.0

    def boot_id(self):
        return self.text("/proc/sys/kernel/random/boot_id").strip()

    # ---- state that belongs to the system (root writes, everybody may read what is not secret)
    def load(self, name, default):
        return F.load_json(self.p(STATE), name, default)

    def save(self, name, obj, mode=0o644):
        os.makedirs(self.p(STATE), mode=0o755, exist_ok=True)
        F.save_json(self.p(STATE), name, obj, mode)


class Person:
    def __init__(self, name, uid, gid, home, admin):
        self.name, self.uid, self.gid, self.home, self.admin = name, uid, gid, home, admin


def person(s):
    """Whose home this is about: the one who asks, also under sudo, pkexec or the Unstick screen."""
    if s.root:
        return Person("anna", os.getuid(), os.getgid(), s.p("/var/home/anna"), True)
    pw = pwd.getpwuid(os.getuid())
    if os.geteuid() == 0:
        if os.environ.get("PKEXEC_UID", "").isdigit():
            pw = pwd.getpwuid(int(os.environ["PKEXEC_UID"]))
        elif os.environ.get("SUDO_USER"):
            pw = pwd.getpwnam(os.environ["SUDO_USER"])
    try:
        wheel = grp.getgrnam("wheel")
        admin = pw.pw_uid == 0 or pw.pw_name in wheel.gr_mem or pw.pw_gid == wheel.gr_gid
    except KeyError:
        admin = pw.pw_uid == 0
    return Person(pw.pw_name, pw.pw_uid, pw.pw_gid, os.path.realpath(pw.pw_dir), admin)


def as_user(who, fn):
    """fn() with the person's own rights: root never reads or writes a home folder with root's."""
    if os.geteuid() != 0 or who.uid == 0:
        return fn()
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            os.initgroups(who.name, who.gid)
            os.setgid(who.gid)
            os.setuid(who.uid)
            os.environ["HOME"] = who.home
            os.umask(0o022)
            out = {"ok": fn()}
        except BaseException as ex:  # noqa: reported to the parent; also Ctrl+C: the child never goes on
            out = {"err": str(ex)}
        with os.fdopen(w, "w") as f:
            json.dump(out, f)
        os._exit(0)
    os.close(w)
    with os.fdopen(r) as f:
        raw = f.read()
    os.waitpid(pid, 0)
    out = json.loads(raw) if raw else {"err": "could not read the home folder"}
    if "err" in out:
        raise Error(out["err"])
    return out["ok"]


# ---- the system versions -----------------------------------------------------------------------------------------------
def deployments(s):
    """In boot order, the staged one (if any) marked. Reads ostree only, so it also works while shutting down."""
    rc, out = s.run([OSTREE, "admin", "status", "--json"])
    try:
        raw = json.loads(out)["deployments"] if rc == 0 else []
    except (ValueError, KeyError, TypeError):
        return []
    out_list = []
    repo = "--repo=" + s.p("/sysroot/ostree/repo")
    for d in raw:
        c = d.get("checksum") or ""
        if not re.fullmatch(r"[0-9a-f]{64}", c) or not re.fullmatch(r"[A-Za-z0-9_.-]+", d.get("stateroot") or ""):
            continue
        rc, show = s.run([OSTREE, "show", repo, c])
        m = re.search(r"^Date:\s+(\S+ \S+ [+-]\d{4})", show, re.M) if rc == 0 else None
        when = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S %z").timestamp() if m else 0
        rc, dig = s.run([OSTREE, "show", repo, "--print-metadata-key=ostree.manifest-digest", c])
        dig = dig.strip().strip("'")
        rc2, conf = s.run([OSTREE, "show", repo, "--print-metadata-key=ostree.container.image-config", c])
        # a build history with an apostrophe in it makes ostree print every quote as \"
        label = re.search(r'"org\.opencontainers\.image\.version":"([A-Za-z0-9._+~ -]{1,60})"',
                          conf.replace('\\"', '"')) if rc2 == 0 else None
        out_list.append({"checksum": c, "index": d.get("index"), "booted": bool(d.get("booted")),
                         "staged": bool(d.get("staged")), "pinned": bool(d.get("pinned")), "time": when,
                         "digest": dig if rc == 0 and dig.startswith("sha256:") else c,
                         "version": label.group(1) if label else time.strftime("%Y-%m-%d", time.localtime(when)) if when else c[:8],
                         "dir": "/sysroot/ostree/deploy/%s/deploy/%s.%d" % (d["stateroot"], c, int(d.get("serial") or 0))})
    out_list.sort(key=lambda d: d["index"] if d["index"] is not None else 99)
    if s.outside and out_list and not booted_of(out_list):
        out_list[0]["booted"] = True  # from outside, "the running system" is the one that would start
    return out_list


def running(s):
    rc, out = s.run([OSTREE, "admin", "status", "--json"])
    try:
        return next(d["checksum"] for d in json.loads(out)["deployments"] if d.get("booted")) if rc == 0 else None
    except (ValueError, KeyError, TypeError, StopIteration):
        return None


def booted_of(deps):
    return next((d for d in deps if d["booted"]), None)


def default_of(deps):
    return next((d for d in deps if not d["staged"]), None)


def previous_of(deps):
    rest = [d for d in deps if not d["staged"]]
    b = booted_of(rest)
    if not b:
        return None
    i = rest.index(b)
    return rest[i + 1] if i + 1 < len(rest) else rest[i - 1] if i else None


# ---- what worked -------------------------------------------------------------------------------------------------------
def points(who):
    p = F.load_json(who.home, USER_STATE + "/good.json", [])
    return [x for x in p if isinstance(x, dict) and isinstance(x.get("start"), (int, float)) and 0 < x["start"] < 1e11] \
        if isinstance(p, list) else []


def save_user(who, name, obj):
    F.save_json(who.home, USER_STATE + "/" + name, obj)


def session(s, who, what):
    if what == "start":
        save_user(who, "session.json", {"boot": s.boot_id(), "up": s.uptime(), "start": time.time(),
                                        "system": running(s)})
        return
    cur = F.load_json(who.home, USER_STATE + "/session.json", {})
    if cur.get("boot") == s.boot_id() and s.uptime() - cur.get("up", 1e18) >= WORKED_SECONDS:
        new = {k: cur.get(k) for k in ("start", "system")}
        save_user(who, "good.json", (points(who) + [new])[-5:])


def baseline(s, who, back):
    pts = points(who)
    if pts:
        back = max(0, min(back, len(pts) - 1))
        pt = pts[-1 - back]
        return pt, pt["start"], tr("changed since it last worked (%s):") % when(pt["start"]), back + 1 < len(pts)
    cut = time.time() - s.uptime()
    return None, cut, tr("no session that worked is recorded yet. changed %s:") % span(s), False


def span(s):
    return tr(s.since) if s.outside else tr("since " + s.since)


def when(t):
    d, now = datetime.datetime.fromtimestamp(t), datetime.datetime.now()
    days = (now.date() - d.date()).days
    day = tr("today") if days == 0 else tr("yesterday") if days == 1 else d.strftime(trd("%d %b"))
    return "%s %s" % (day, d.strftime("%H:%M"))


# ---- the home folder ---------------------------------------------------------------------------------------------------
def walk(base):
    """Watched files below a home folder (or a snapshot of one), without following links."""
    out = set()
    for name in K.TOP_FILES:
        try:
            d, n = F.open_parent(base, name)
        except (OSError, F.Unsafe):
            return out
        try:
            os.stat(n, dir_fd=d, follow_symlinks=False)
            out.add(name)
        except OSError:
            pass
        os.close(d)

    def down(rel, depth):
        try:
            d, _ = F.open_parent(base, rel + "/x")
            if d is None:
                return
        except (OSError, F.Unsafe):
            return
        try:
            with os.scandir(d) as it:
                entries = [(e.name, e.is_dir(follow_symlinks=False)) for e in it]
        except OSError:
            entries = []
        os.close(d)
        for name, is_dir in sorted(entries)[:2000]:
            r = rel + "/" + name
            if not K.watched(name):
                continue
            if not is_dir:
                out.add(r)
            elif depth > 1:
                down(r, depth - 1)

    for top, depth in K.DIRS.items():
        down(top, depth)
    return out


def snapshot_home(s, who, cut):
    """(snapshot number, the home folder in it) of the newest Put snapshot that is not newer than cut."""
    ok, why = s.put.check_support(for_home=False)
    if not ok:
        raise Error(why)
    best = None
    for snap in s.put.load_snaps():
        if snap["epoch"] <= cut:
            best = snap
    if best is None:
        raise Error(tr("Put has no snapshot that old, so home settings cannot be compared."))
    rel = os.path.relpath(who.home, os.path.realpath(s.put.subvol()))
    if rel.startswith(".."):
        raise Error(tr("Your home folder is not one that Put keeps."))
    return best["number"], os.path.normpath(os.path.join(s.put.snap_path(best["number"]), rel))


def _read(base, rel):
    try:
        return F.read(base, rel)
    except (OSError, F.Unsafe):
        return None


def home_items(s, who, cut):
    number, snap = snapshot_home(s, who, cut)
    if not os.path.isdir(snap):
        raise Error(tr("Your home folder is not in that snapshot."))
    items = []
    for rel in sorted(walk(who.home) | walk(snap)):
        if K.secret_path(rel):
            continue
        cur, old = _read(who.home, rel), _read(snap, rel)
        if cur is None or old is None or F.same(cur, old):
            continue
        found = K.describe(rel, old, cur)
        if cur["t"] == "none":
            try:
                t = os.lstat(os.path.dirname(os.path.join(who.home, rel))).st_mtime
            except OSError:
                t = cut + 1  # its folder is gone too: when is not known, so it stays listed
        else:
            t = cur["mtime"] / 1e9
        # the snapshot can be older than the session: what was already so when it began is part of what worked
        if t <= cut:
            continue
        for it in found:
            whole = rel != K.APPLETS and ("ini" not in it and "disp" not in it or old["t"] == "none" and len(found) == 1)
            items.append(dict(it, scope="home", rel=rel, snap=number, time=t, whole=whole))
    return items


def session_env(s, who):
    run = "/run/user/%d" % who.uid
    for n in ("wayland-0", "wayland-1"):
        if os.path.exists(s.p(run + "/" + n)):
            return {"XDG_RUNTIME_DIR": run, "WAYLAND_DISPLAY": n, "QT_QPA_PLATFORM": "wayland", "HOME": who.home,
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=%s/bus" % run}
    return None


@contextlib.contextmanager
def owner_stopped(s, env, rel):
    """plasmashell and wireplumber write their settings when they stop: stop, change the file, start."""
    unit = "plasma-plasmashell.service" if rel in (K.APPLETS, ".config/plasmashellrc") else \
           "wireplumber.service" if rel.startswith(".local/state/wireplumber/") else None
    if not (unit and env and s.run([SYSTEMCTL, "--user", "is-active", "--quiet", unit], env)[0] == 0):
        yield
        return
    if s.run([SYSTEMCTL, "--user", "stop", unit], env)[0] != 0:
        raise Error(tr("The desktop is holding this setting. Nothing was changed. Restart and choose Unstick."))
    try:
        yield
    finally:
        s.run([SYSTEMCTL, "--user", "start", unit], env)


def poke(s, env, rel):
    if not env:
        return ""
    if rel == ".config/kxkbrc":
        s.run([DBUS_SEND, "--session", "--type=signal", "/Layouts", "org.kde.keyboard.reloadConfig"], env)
    elif rel == ".config/kwinrc":
        s.run([QDBUS, "org.kde.KWin", "/KWin", "reconfigure"], env)
    elif rel in (K.APPLETS, ".config/plasmashellrc") or rel.startswith(".local/state/wireplumber/"):
        return ""
    else:
        return tr("\nlog out and in to see it everywhere.")
    return ""


def kscreen(s, env, args):
    if args is None or s.run([KSCREEN] + args, env, timeout=30)[0] != 0:
        raise Error(tr("The running desktop did not take this display setting. Nothing was changed. "
                       "Restart and choose Unstick."))


def _file(s_old, cur, data, who, mtime=None):
    src = cur if cur["t"] == "file" else s_old
    return {"t": "file", "data": data, "uid": who.uid, "gid": src.get("gid", who.gid), "mode": src.get("mode", 0o600),
            "x": src.get("x", {}), "mtime": mtime or time.time_ns()}


def done_text(it):
    name = it["name"]
    head = it.get("done") or tr("%s is back as it was") % name
    mine = tr("your %s") % it["mine"] if it.get("mine") else tr("the newer setting")
    return tr("%s. %s is kept: unstick undo") % (head, mine)


def home_put(s, who, it):
    rel = it["rel"]
    snap = os.path.join(s.put.snap_path(it["snap"]), os.path.relpath(who.home, os.path.realpath(s.put.subvol())))
    env = session_env(s, who)
    entry = {"time": time.time(), "scope": "home", "rel": rel, "name": it["name"], "what": it["what"],
             "ini": it.get("ini"), "disp": it.get("disp"), "live": None}
    old = F.read(snap, rel)
    extra = ""
    if it.get("disp") and env:
        back = K.kscreen_args(it["disp"], 4)
        if back is None:
            raise Error(tr("This display setting cannot be changed while the desktop runs. Restart and choose Unstick."))
        entry["before"], entry["after"] = F.pack(F.read(who.home, rel)), None
        kscreen(s, env, K.kscreen_args(it["disp"], 3))
        entry["live"] = back
    else:
        with owner_stopped(s, env, rel):
            cur = F.read(who.home, rel)
            if it.get("disp"):
                new = _file(old, cur, K.display_set(cur["data"], it["disp"], 3), who)
            elif it.get("ini") and not it["whole"]:
                data = K.ini_set(cur.get("data", b""), [(g, k, o) for g, k, o, _ in it["ini"]])
                new = dict(F.NONE) if old["t"] == "none" and not K.ini(data) else _file(old, cur, data, who)
            elif old["t"] == "file":
                new = _file(old, cur, old["data"], who, old["mtime"])
            elif old["t"] == "link":
                new = dict(old, uid=who.uid, gid=who.gid)
            else:
                new = dict(F.NONE)
            entry["before"], entry["after"] = F.pack(cur), F.digest(new)
            _log_home(who, entry)  # written first: what is about to be replaced is never only in memory
            F.write(who.home, rel, new)
        extra = poke(s, env, rel)
        return done_text(it) + extra
    _log_home(who, entry)
    return done_text(it)


def _log_home(who, entry):
    log = F.load_json(who.home, USER_STATE + "/log.json", [])
    save_user(who, "log.json", (log + [entry])[-KEEP:])


def home_log(who):
    return F.load_json(who.home, USER_STATE + "/log.json", [])


def home_undo(s, who, force=False):
    """Returns the message, or None if the file changed again and force is needed."""
    log = home_log(who)
    if not log:
        raise Error(tr("There is nothing to undo."))
    e = log[-1]
    rel = e["rel"]
    F.parts(rel)
    before = F.unpack(e["before"])
    env = session_env(s, who)
    extra = ""
    if e.get("live") and env:
        kscreen(s, env, e["live"])
    else:
        with owner_stopped(s, env, rel):
            cur = F.read(who.home, rel)
            if F.digest(cur) == e.get("after"):
                new = before
            elif e.get("disp") and cur["t"] == "file":
                new = _file(before, cur, K.display_set(cur["data"], e["disp"], 4), who)
            elif e.get("ini") and cur["t"] == "file":
                new = _file(before, cur, K.ini_set(cur["data"], [(g, k, n) for g, k, _, n in e["ini"]]), who)
            elif force:
                new = before
            else:
                return None
            F.write(who.home, rel, new)
        extra = poke(s, env, rel)
    save_user(who, "log.json", log[:-1])
    return tr("%s: your change is back (%s).%s") % (K.clean(e["name"]), K.clean(e["what"], 80), extra)


# ---- /etc --------------------------------------------------------------------------------------------------------------
def etc_sources(s, deps):
    prev = previous_of(deps)
    out = [("before the last update", s.p(prev["dir"] + "/etc"))] if prev and os.path.isdir(s.p(prev["dir"] + "/etc")) else []
    return out + [("as the system ships it", s.p("/usr/etc"))]


def etc_old(s, sources, rel, cur, since):
    """The version to go back to: the one of the previous system if it differs, else the shipped one. None: nothing."""
    shipped = _read(sources[-1][1], rel)
    if shipped is None or shipped["t"] != "none" and F.same(shipped, cur):
        return None  # it is what the running system ships: an update brought it, nobody here changed it
    had = False
    for i, (_, base) in enumerate(sources):
        old = _read(base, rel)
        if old is None:
            return None
        if old["t"] == "none":
            continue
        if not F.same(old, cur):
            return old
        had = True
        if i == len(sources) - 1 or old["mtime"] / 1e9 <= since:
            return None
    if had or rel in K.ETC_NEVER_REMOVE or cur["t"] == "none":
        return None
    return dict(F.NONE)


def etc_allowed(rel):
    F.parts(rel)
    return not K.ETC_NEVER.match(rel)


def went_with_the_image(s, sources, rel):
    """Gone because the system changed: the previous one shipped it, as it left it, and the running one does not."""
    if len(sources) < 2 or os.path.lexists(s.p("/usr/etc/" + rel)):
        return False
    shipped = os.path.join(os.path.dirname(sources[0][1]), "usr/etc")
    if not os.path.lexists(os.path.join(shipped, rel)):
        return False
    a, b = _read(sources[0][1], rel), _read(shipped, rel)
    return a is None or b is None or F.same(a, b)


def etc_items(s, since, deps):
    """(items, notes). Only entries changed after `since`."""
    sources = etc_sources(s, deps)
    top = s.p("/etc")
    items, notes = [], []

    def add(rel, gone, t):
        name, what = K.etc_item(rel, gone)
        items.append({"scope": "etc", "rel": rel, "kind": "etc", "name": name, "what": what, "time": t, "done": None})

    def denied(ex):
        # other folders only root can list get new times at every update: naming them all would only be noise
        try:
            if os.lstat(ex.filename).st_mtime > since and os.path.relpath(ex.filename, top) == K.NM.rstrip("/"):
                notes.append(tr("network: something changed that only an administrator can see: sudo unstick"))
        except OSError:
            pass

    for dp, dirs, files in os.walk(top, onerror=denied):
        relp = os.path.relpath(dp, top)
        pre = "" if relp == "." else relp + "/"
        names = files + [d for d in dirs if os.path.islink(os.path.join(dp, d))]
        for n in names:
            rel = pre + n
            if not etc_allowed(rel):
                continue
            try:
                t = os.lstat(os.path.join(dp, n)).st_mtime
            except OSError:
                continue
            if t <= since:
                continue
            cur = _read(top, rel)
            if cur is None:  # also what only root may read: without comparing it, it is not called a change
                continue
            old = etc_old(s, sources, rel, cur, since)
            if old is not None:
                add(rel, "added" if old["t"] == "none" else "changed", t)
        try:
            dt = os.lstat(dp).st_mtime
        except OSError:
            continue
        if dt > since:
            src = os.path.join(sources[0][1], relp)
            try:
                there = os.listdir(src)
            except OSError:
                continue
            have = set(files) | set(dirs)
            for n in there:
                if n not in have and etc_allowed(pre + n) and not (os.path.isdir(os.path.join(src, n))
                                                                  and not os.path.islink(os.path.join(src, n))):
                    if not went_with_the_image(s, sources, pre + n):
                        add(pre + n, "removed", dt)
    return items, notes


def etc_after(s, rel):
    if rel.startswith(K.NM):
        s.run([NMCLI, "connection", "reload"])
    elif rel.startswith("systemd/"):
        s.run([SYSTEMCTL, "daemon-reload"])


def system_log(s):
    return s.load("log.json", [])


def log_system(s, entry):
    s.save("log.json", (system_log(s) + [entry])[-KEEP:], 0o600)
    s.save("last.json", {"time": entry["time"]})


def etc_put(s, rel):
    if not etc_allowed(rel):
        raise Error(tr("That file is never changed by Unstick."))
    deps = deployments(s)
    top = s.p("/etc")
    cur = F.read(top, rel)
    old = etc_old(s, etc_sources(s, deps), rel, cur, 0)
    if old is None:
        raise Error(tr("There is nothing to take back there."))
    name, _ = K.etc_item(rel, "changed")
    new = dict(old)
    if new["t"] == "file":
        # never the SELinux label of the copy: one from /usr/etc would be wrong in /etc
        new["x"] = cur["x"] if cur["t"] == "file" else {k: v for k, v in old.get("x", {}).items() if not k.startswith("security.")}
        new["mtime"] = time.time_ns()
    log_system(s, {"time": time.time(), "scope": "etc", "rel": rel, "name": name, "before": F.pack(cur),
                   "after": F.digest(new)})
    F.write(top, rel, new, trusted=os.geteuid())
    if cur["t"] == "none":
        s.run(["/usr/sbin/restorecon", s.p("/etc/" + rel)])
    etc_after(s, rel)
    return tr("%s: /etc/%s is back as it was. the newer one is kept: unstick undo") % (name, K.clean(rel, 60))


# ---- the system version ------------------------------------------------------------------------------------------------
def system_item(s, pt, deps):
    b, d = booted_of(deps), default_of(deps)
    if not (pt and b and d and pt.get("system")) or pt["system"] == b["checksum"] or d["checksum"] == pt["system"]:
        return None
    was = next((x for x in deps if x["checksum"] == pt["system"] and not x["staged"]), None)
    if not was:
        return None
    try:
        t = os.lstat(s.p(b["dir"])).st_mtime
    except OSError:
        t = time.time()
    return {"scope": "system", "kind": "system", "name": tr("system"), "time": t, "target": was["checksum"],
            "what": "%s -> %s" % (K.clean(was["version"]), K.clean(b["version"])), "done": None}


def hold(s, digest, add):
    st = s.load("state.json", {})
    held = [x for x in st.get("hold", []) if x != digest]
    st["hold"] = (held + [digest] if add else held)[-10:]
    s.save("state.json", st)


def set_default(s, checksum):
    deps = deployments(s)
    want = next((d for d in deps if d["checksum"] == checksum and not d["staged"]), None)
    if not want:
        raise Error(tr("That system version is not on this computer any more."))
    if default_of(deps)["checksum"] != checksum:
        rc, out = s.run([OSTREE, "admin", "set-default", str(want["index"])], timeout=600)
        if rc != 0:
            raise Error(tr("ostree could not change the boot order: %s") % K.clean(out.strip(), 200))
    return want


def system_put(s, checksum):
    deps = deployments(s)
    b, d = booted_of(deps), default_of(deps)
    if not b or checksum == b["checksum"]:
        raise Error(tr("That is the running system."))
    want = next((x for x in deps if x["checksum"] == checksum and not x["staged"]), None)
    if not want:
        raise Error(tr("That system version is not on this computer any more."))
    log_system(s, {"time": time.time(), "scope": "system", "name": "system", "default": d["checksum"],
                   "digest": b["digest"]})
    set_default(s, checksum)
    hold(s, b["digest"], True)
    return tr("system is at %s after a restart. your %s is kept: unstick undo\n"
              "it is not installed again by itself; a newer one is.") % (K.clean(want["version"]), K.clean(b["version"]))


def system_undo(s, force=False):
    log = system_log(s)
    if not log:
        raise Error(tr("There is nothing to undo."))
    e = log[-1]
    if e["scope"] == "system":
        want = set_default(s, e["default"])
        hold(s, e.get("digest"), False)
        msg = tr("system: %s starts again after a restart.") % K.clean(want["version"])
    else:
        rel = e["rel"]
        if not etc_allowed(rel):
            raise Error(tr("That file is never changed by Unstick."))
        top = s.p("/etc")
        if F.digest(F.read(top, rel)) != e.get("after") and not force:
            return None
        old = F.unpack(e["before"])
        if old["t"] == "file":
            old["mtime"] = time.time_ns()  # the puzzle sync goes by time: with its old one it would be overwritten again
        F.write(top, rel, old, trusted=os.geteuid())
        etc_after(s, rel)
        msg = tr("%s: your change to /etc/%s is back.") % (e["name"], K.clean(rel, 60))
    s.save("log.json", log[:-1], 0o600)
    s.save("last.json", {"time": log[-2]["time"] if len(log) > 1 else 0})
    return msg


# ---- everything together ----------------------------------------------------------------------------------------------
def collect(s, who, back=0):
    pt, cut, header, older = as_user(who, lambda: baseline(s, who, back))
    items, notes = [], []
    try:
        items += as_user(who, lambda: home_items(s, who, cut))
    except (Error, OSError) as e:
        notes.append(str(e))
    deps = deployments(s)
    # without an administrator account, /etc is read with that person's own rights
    etc, n = etc_items(s, cut, deps) if who.admin else as_user(who, lambda: etc_items(s, cut, deps))
    items += etc
    notes += n
    sy = system_item(s, pt, deps)
    if sy:
        items.append(sy)
    items.sort(key=lambda i: (K.rank(i), -i["time"]))
    none = tr("nothing changed since it last worked (%s).") % when(pt["start"]) if pt else \
        tr("no session that worked is recorded yet. nothing changed %s.") % span(s)
    return {"header": header, "none": none, "items": items, "notes": notes, "older": older}
