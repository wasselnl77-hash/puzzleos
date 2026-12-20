"""The kept systems ("puzzles"): their names, their files under /var, and which ostree deployment is which."""
import contextlib
import json
import os
import re
import time

from . import consts as C
from . import store
from .errors import PzError


def check_name(name):
    if not isinstance(name, str) or not C.RE_NAME.fullmatch(name):
        raise PzError("a puzzle name has 1 to 24 characters: lower-case letters, digits and '-', and it starts with a letter", 2)
    return name


def pdir(name):
    return "%s/%s" % (C.PUZZLES_DIR, name)


def load_info(host, name):
    d = store.load_json(host, pdir(name) + "/puzzle.json")
    if d and d.get("name") == name and isinstance(d.get("ref"), str):
        return d
    return None


def load_all(host):
    out = {}
    try:
        names = sorted(os.listdir(host.path(C.PUZZLES_DIR)))
    except OSError:
        return out
    for n in names:
        if C.RE_NAME.fullmatch(n):
            d = load_info(host, n)
            if d:
                out[n] = d
    return out


def save_info(host, info):
    store.save_json(host, pdir(info["name"]) + "/puzzle.json", info)


def _legacy(host):
    if not host.puzzle:
        return True
    info = load_info(host, host.puzzle)
    return bool(info and info.get("legacy"))


def state_file(host):
    return C.STATE_FILE if _legacy(host) else pdir(host.puzzle) + "/state.json"


def build_dir(host):
    return C.BUILD_DIR if _legacy(host) else pdir(host.puzzle) + "/build"


def lock_file(host):
    return C.BUILD_DIR + "/lock.json" if _legacy(host) else pdir(host.puzzle) + "/build/lock.json"


def log_file(host):
    return C.LOG_FILE if _legacy(host) else pdir(host.puzzle) + "/last-build.log"


def image_repo(host):
    return C.IMAGE if _legacy(host) else "%s-%s" % (C.IMAGE, host.puzzle)


def _json(r):
    try:
        d = json.loads(r.out) if r.rc == 0 else {}
    except ValueError:
        return {}
    return d if isinstance(d, (dict, list)) else {}


def deployments(host):
    """Every deployment: role, image ref, checksum, pinned, image time, and its place in the boot order (index)."""
    st = _json(host.run([C.BOOTC, "status", "--json"]))
    st = (st.get("status") if isinstance(st, dict) else None) or {}
    out = []

    def add(role, e):
        if not isinstance(e, dict):
            return
        img = e.get("image") or {}
        im = img.get("image") or {}
        out.append({"role": role, "ref": im.get("image"), "transport": im.get("transport"), "digest": img.get("imageDigest"),
                    "version": img.get("version"), "time": img.get("timestamp"), "pinned": bool(e.get("pinned")),
                    "checksum": (e.get("ostree") or {}).get("checksum"), "index": None})

    add("staged", st.get("staged"))
    add("booted", st.get("booted"))
    add("rollback", st.get("rollback"))
    for e in st.get("otherDeployments") or []:
        add("other", e)
    ot = _json(host.run([C.OSTREE, "admin", "status", "--json"]))
    byc = {x.get("checksum"): x for x in (ot.get("deployments") or []) if isinstance(x, dict)}
    for d in out:
        o = byc.get(d["checksum"])
        if o:
            d["index"] = o.get("index")
            d["pinned"] = d["pinned"] or bool(o.get("pinned"))
    out.sort(key=lambda d: (d["index"] is None, d["index"] if d["index"] is not None else 0))
    return out


def name_of(dep, infos):
    for n, i in infos.items():
        if i["ref"] == dep["ref"] and i.get("transport") in (None, dep["transport"]):
            return n
    return None


def running(host, deps=None, infos=None):
    for d in (deps if deps is not None else deployments(host)):
        if d["role"] == "booted":
            return name_of(d, infos if infos is not None else load_all(host))
    return None


def age_days(ts, now=None):
    if not isinstance(ts, str) or not re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d.*", ts):
        return None
    try:
        t = time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except (ValueError, OverflowError):
        return None
    return max(0, int(((now if now is not None else time.time()) - t) // 86400))


@contextlib.contextmanager
def boot_writable(host):
    """/boot is mounted read-only; it is writable only for the moment of one change."""
    r = host.run([C.MOUNT, "-o", "remount,rw", C.BOOT])
    if r.rc != 0:
        raise PzError("could not make %s writable (%s). Nothing was changed." % (C.BOOT, r.err.strip()[:120]), 4)
    try:
        yield
    finally:
        host.run([C.MOUNT, "-o", "remount,ro", C.BOOT])


def read_menu(host):
    d = store.load_json(host, C.MENU_FILE) or {}
    ask = d.get("ask")
    return {"default": d.get("default") if isinstance(d.get("default"), str) and C.RE_NAME.fullmatch(d.get("default")) else None,
            "ask": ask if isinstance(ask, int) and 1 <= ask <= C.ASK_MAX else None}


MARK_A, MARK_B = "# >>> puzzle menu (pzmenu) >>>", "# <<< puzzle menu (pzmenu) <<<"


def grub_block(ask):
    L = [MARK_A, "set menu_color_normal=light-gray/black", "set menu_color_highlight=white/magenta"]
    if ask:
        L += ["set timeout_style=menu", "set timeout=%d" % ask]
    else:
        L += ["set timeout_style=hidden", "set timeout=2"]
    return "\n".join(L + [MARK_B, ""])


def write_grub(host, ask):
    p = host.path(C.CUSTOM_CFG)
    if not os.path.isdir(os.path.dirname(p)):
        raise PzError("this computer does not boot with the GRUB of bootupd (%s is missing); the menu cannot be set" % os.path.dirname(C.CUSTOM_CFG), 4)
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            old = f.read(1 << 20)
    except FileNotFoundError:
        old = ""
    keep = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "", old, flags=re.S)
    with boot_writable(host):
        store.write_atomic(p, keep + grub_block(ask))


def retitle(host, deps, infos):
    """Boot entry titles: 'PuzzleOS NAME' for every deployment that belongs to a kept puzzle."""
    ed = host.path(C.BLS_DIR)
    try:
        files = sorted(f for f in os.listdir(ed) if re.fullmatch(r"ostree-[0-9]+\.conf", f))
    except OSError:
        return 0
    by = {d["checksum"]: name_of(d, infos) for d in deps if d["checksum"]}
    todo = []
    shown = set()
    for f in sorted(files, key=lambda f: -int(f[7:-5])):
        p = os.path.join(ed, f)
        try:
            text = open(p, encoding="utf-8", errors="replace").read(65536)
        except OSError:
            continue
        m = re.search(r"^options .*\bostree=(/ostree/boot\.[0-9]+(?:\.[0-9]+)?/[A-Za-z0-9_.-]+/[0-9a-f]+/[0-9]+)", text, re.M)
        if not m:
            continue
        real = os.path.realpath(host.path(m.group(1)))
        m2 = re.search(r"/deploy/([0-9a-f]{64})\.[0-9]+$", real)
        name = by.get(m2.group(1)) if m2 else None
        want = "title PuzzleOS %s%s" % (name, " (previous)" if name in shown else "") if name else None
        shown.add(name)
        if want and re.search(r"^title .*$", text, re.M) and re.search(r"^title .*$", text, re.M).group() != want:
            todo.append((p, re.sub(r"^title .*$", want, text, count=1, flags=re.M)))
    if todo:
        with boot_writable(host):
            for p, t in todo:
                store.write_atomic(p, t)
    return len(todo)
