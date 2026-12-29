"""The boot side: the "Unstick" entry in the boot menu, and going back after two failed starts of a new version.

GRUB counts: while a never-started version is the default, the block in custom.cfg adds one to unstick_try at every start;
the third start takes the previous version instead. A start that worked removes the block and the counter. Written like
the puzzle screen entries (pzlib.puzzles). SPDX-License-Identifier: Apache-2.0"""
import fcntl
import json
import os
import re
import sys
import time

import core as C
from kinds import N_, tr

EDITENV = "/usr/bin/grub2-editenv"
GRUBENV = "/boot/grub2/grubenv"
MARK_A, MARK_B = "# >>> unstick >>>", "# <<< unstick <<<"
FELL = re.compile(r"(?:^| )unstick\.fell=([0-9a-f]{16})(?: |$)")
UP_ENOUGH, SESSION_ENOUGH = 600, 120
HELD = N_("an update (%s) was not installed: it is the version that did not start, or that you went back from.\n"
          "to try it again: unstick undo")
NOTICE = N_("the new system (%s) did not start twice in a row. you are on the previous one (%s).\n"
            "the new one is not installed again by itself. to try it again: unstick undo")


def _pz(s):
    lib = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "puzzle", "pz")
    sys.path.append(lib)
    from pzlib import host, puzzles

    class Runner:
        def run(self, argv, **kw):
            rc, out = s.run(argv)
            return host.Result(rc, out, out)

    return puzzles, host.Host(runner=Runner(), root=s.root)


def auto_off(s):
    return os.path.exists(s.p(C.STATE + "/auto-off"))


def state(s):
    st = s.load("state.json", {})
    st.setdefault("ok", [])
    st.setdefault("armed", None)
    st.setdefault("hold", [])
    return st


def spare():
    """The spare piece's own code, if this system has it."""
    lib = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "flshbos")
    if lib not in sys.path:
        sys.path.append(lib)
    try:
        import sparehost
    except ImportError:
        return None
    return sparehost


def editenv(s, *args):
    if s.outside:  # the spare piece has already made /boot writable
        rc, out = s.run([EDITENV, s.p(GRUBENV)] + list(args))
        if rc != 0:
            raise C.Error(tr("could not change the GRUB environment: %s") % out.strip()[:200])
        return
    pz, host = _pz(s)
    with pz.boot_writable(host):
        rc, out = s.run([EDITENV, s.p(GRUBENV)] + list(args))
    if rc != 0:
        raise C.Error(tr("could not change the GRUB environment: %s") % out.strip()[:200])


def counter(s):
    rc, out = s.run([EDITENV, s.p(GRUBENV), "list"])
    m = re.search(r"^unstick_try=(\S*)$", out, re.M) if rc == 0 else None
    return m.group(1) if m else ""


def disarm(s, st):
    if st["armed"] is not None:
        st["armed"] = None
        s.save("state.json", st)
        editenv(s, "unset", "unstick_try")


# ---- the boot menu -----------------------------------------------------------------------------------------------------
def _entry(pz, host, checksum, title, ident, extra):
    files = pz.boot_files(host, checksum)
    if not files:
        return []
    lin, ini, opt = files
    args = " ".join(a for a in opt.split()
                    if a not in pz.DROP_ARGS and not a.startswith(("systemd.unit=", "puzzle.screen=", "unstick.")))
    return ['menuentry "%s" --id %s {' % (title, ident), "  linux %s %s %s" % (lin, args, extra),
            "  initrd %s" % " ".join(ini), "}"]


def has_unstick(s, d):
    """A version without it could neither show the screen nor ever say that it started."""
    return os.path.exists(s.p(d["dir"] + "/usr/libexec/unstick/unstick-helper"))


def in_trial(a, d):
    """Is the version that starts by default still being counted? Stage 2: we went back, and count the old one too."""
    return bool(a and d and (a["target"] == d["checksum"] or a.get("stage") == 2 and a["fallback"] == d["checksum"]))


def steps(installed):
    """The counter: two starts of the new version, two of the previous one, then the spare piece. Once somebody has
    pressed a key there it stays the default until a start works or a person chooses."""
    previous = ["  set default=unstick-previous"]
    table = [("0", "1", []), ("1", "2", []), ("2", "fell", previous), ("fell", "fell2", previous), ("retry", "fell", [])]
    if installed:
        # "spare-try" until a key is pressed in the spare piece. Still there at the next start: nobody could use it (black
        # screen, dead keyboard, it did not start), so the count begins again and this start is the default's first
        table += [("fell2", "spare-try", ["  set default=spare-piece"]), ("spare-try", "1", [])]
    else:
        table += [("fell2", "fell2", previous)]
    lines = []
    for n, (now, then, extra) in enumerate(table):
        lines += ['%s [ "${unstick_try}" = "%s" ]; then' % ("elif" if n else "if", now),
                  "  set unstick_try=%s" % then, "  save_env unstick_try"] + extra
    if installed:
        lines += ['elif [ "${unstick_try}" = "spare" ]; then', "  set default=spare-piece"]
    return lines + ["fi"]


def block(s, st, deps):
    pz, host = _pz(s)
    d = C.default_of(deps)
    if not d:
        return ""
    mine = spare()
    installed = bool(mine and mine.active(s))
    screen = next((x for x in (d, C.booted_of(deps)) if x and has_unstick(s, x)), None)
    # one rescue to remember: the Unstick entry is only there while there is no spare piece on /boot
    lines = _entry(pz, host, screen["checksum"], "Unstick", "unstick",
                   "plymouth.enable=0 systemd.unit=unstick.target") if screen and not installed else []
    a = st["armed"]
    if in_trial(a, d) and not auto_off(s):
        back = _entry(pz, host, a["fallback"], tr("Unstick: previous system"), "unstick-previous",
                      "unstick.fell=%s" % a["target"][:16])
        if back:
            lines += back + steps(installed)
    return "\n".join([MARK_A] + lines + [MARK_B, ""]) if lines else ""


def sync_menu(s, st=None, deps=None):
    """Rewrites only our marked block of custom.cfg, and only if it changed."""
    if s.outside:  # the boot lines of the installed system are written by that system, at its next start
        return False
    pz, host = _pz(s)
    p = s.p(pz.C.CUSTOM_CFG)
    if not os.path.isdir(os.path.dirname(p)):
        return False
    mine = spare()
    if mine:
        try:
            mine.sync(s)
        except (OSError, pz.PzError) as ex:
            sys.stderr.write("flshbos: %s\n" % ex)
    deps = C.deployments(s) if deps is None else deps
    if not C.default_of(deps):
        return False
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            old = f.read(1 << 20)
    except FileNotFoundError:
        old = ""
    want = block(s, st or state(s), deps)
    rest = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "", old, flags=re.S)
    if rest and not rest.endswith("\n"):
        rest += "\n"
    if rest + want == old or (want and want in old) or (not want and MARK_A not in old):
        return False
    from pzlib import store
    with pz.boot_writable(host):
        store.write_atomic(p, rest + want)
    return True


def forget_entries(s):
    """The spare piece has had ostree write new boot entries: the ostree= paths in ours name nothing now. Without those
    entries GRUB starts the default at those steps of the count, which is what a choice made there means. The running
    system writes them again. /boot must be writable."""
    p = s.p("/boot/grub2/custom.cfg")
    try:
        with open(p, encoding="utf-8", errors="surrogateescape") as f:
            old = f.read(1 << 20)
    except FileNotFoundError:
        return

    def strip(m):
        return re.sub(r"(?ms)^menuentry .*?^}\n", "", m.group(0)).replace("  set default=unstick-previous\n", "")
    new = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), strip, old, flags=re.S)
    if new == old:
        return
    with open(p + ".new", "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(new)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.setxattr(p + ".new", "security.selinux", os.getxattr(p, "security.selinux"))
    except OSError:
        pass
    os.replace(p + ".new", p)
    fd = os.open(os.path.dirname(p), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# ---- arming, succeeding, falling back ----------------------------------------------------------------------------------
def shutdown(s):
    """After ostree has put a staged version first: start counting if it is newer and has never started."""
    st = state(s)
    deps = C.deployments(s)
    b, d = C.booted_of(deps), C.default_of(deps)
    if not b or not d:
        return
    a = st["armed"]
    trial = not auto_off(s) and has_unstick(s, d)
    if trial and d["checksum"] != b["checksum"] and d["checksum"] not in st["ok"] and d["time"] > b["time"]:
        # stage 2 and the new one is first again: 'unstick undo' right after we went back, so its count starts afresh
        if not a or a["target"] != d["checksum"] or a.get("stage") == 2:
            fallback = b if b["checksum"] in st["ok"] or not a else next(
                (x for x in deps if x["checksum"] == a["fallback"]), b)
            st["armed"] = {"target": d["checksum"], "fallback": fallback["checksum"], "digest": d["digest"],
                           "version": d["version"], "from": fallback["version"]}
            editenv(s, "set", "unstick_try=0")
            s.save("state.json", st)
    elif a and (auto_off(s) or not in_trial(a, d)):
        disarm(s, st)
    sync_menu(s, st, deps)


def boot(s):
    st = state(s)
    deps = C.deployments(s)
    b, d = C.booted_of(deps), C.default_of(deps)
    if not b or not d:
        return
    a = st["armed"]
    m = FELL.search(s.text("/proc/cmdline").strip())
    # without "fell" in the counter the person picked that entry in the menu: then nothing is done for them
    if m and a and a.get("stage") != 2 and a["target"].startswith(m.group(1)) and b["checksum"] == a["fallback"] \
            and counter(s) in ("fell", "fell2") and not auto_off(s):
        C.hold(s, a["digest"], True)
        C.log_system(s, {"time": time.time(), "scope": "system", "name": "system", "default": a["target"],
                         "digest": a["digest"]})
        text = tr(NOTICE) % (a["version"], a["from"])
        try:
            C.set_default(s, b["checksum"])
        except C.Error as ex:
            text = tr("the new system (%s) did not start twice in a row. you are on the previous one (%s).\n"
                      "it could not be made the default: %s") % (a["version"], a["from"], ex)
            s.save("notice.json", {"id": time.time_ns(), "text": text})
            return
        s.save("notice.json", {"id": time.time_ns(), "text": text})
        sys.stderr.write("unstick: %s\n" % text)
        st = state(s)
        st["armed"]["stage"] = 2  # the previous one has to prove itself as well
        s.save("state.json", st)
        deps = C.deployments(s)
    elif a and not in_trial(a, d):
        disarm(s, st)
    sync_menu(s, st, deps)


def worked(s):
    """Has this start worked? A person's session two minutes old, or ten minutes up with the login screen running."""
    rc, out = s.run(["/usr/bin/loginctl", "list-sessions", "--json=short"])
    try:
        sessions = json.loads(out) if rc == 0 else []
    except ValueError:
        sessions = []
    for x in sessions:
        sid = str(x.get("session", ""))
        if x.get("class") != "user" or not re.fullmatch(r"[A-Za-z0-9]+", sid):
            continue
        rc, out = s.run(["/usr/bin/loginctl", "show-session", sid, "-p", "TimestampMonotonic", "--value"])
        if rc == 0 and out.strip().isdigit() and s.uptime() - int(out.strip()) / 1e6 >= SESSION_ENOUGH:
            return True
    if s.uptime() < UP_ENOUGH:
        return False
    if s.run([C.SYSTEMCTL, "get-default"])[1].strip() == "graphical.target":
        return s.run([C.SYSTEMCTL, "is-active", "--quiet", "display-manager.service"])[0] == 0
    return True


def ok(s):
    if not worked(s):
        return False
    st = state(s)
    deps = C.deployments(s)
    b = C.booted_of(deps)
    if not b:
        return False
    if b["checksum"] not in st["ok"]:
        st["ok"] = (st["ok"] + [b["checksum"]])[-10:]
        s.save("state.json", st)
    a = st["armed"]
    # anything that GRUB's count did not take to the previous version was the default, or the person's own pick: a start
    # that works ends the count and the spare piece being the default
    by_grub = FELL.search(s.text("/proc/cmdline").strip()) and counter(s) in ("fell", "fell2")
    if not by_grub or a and a.get("stage") == 2 and a["fallback"] == b["checksum"]:
        if a:
            disarm(s, st)
        elif counter(s):
            editenv(s, "unset", "unstick_try")
    mine = spare()
    if mine:
        try:
            mine.install(s)
        except Exception as ex:  # noqa: a full or odd /boot must not undo "this start worked"
            sys.stderr.write("flshbos: %s\n" % ex)
    sync_menu(s, st, deps)
    s.run([C.SYSTEMCTL, "stop", "--no-block", "unstick-ok.timer"])
    return True


def rearm(s):
    """Someone chose in the spare piece: the version that starts by default gets two starts, then it is back here."""
    st = state(s)
    d = C.default_of(C.deployments(s))
    if auto_off(s) or not d:
        st["armed"] = None
        s.save("state.json", st)
        editenv(s, "unset", "unstick_try")
        return
    st["armed"] = {"target": d["checksum"], "fallback": d["checksum"], "digest": d["digest"], "version": d["version"],
                   "from": d["version"], "stage": 2}
    s.save("state.json", st)
    editenv(s, "set", "unstick_try=retry")


def held(s):
    """A version that did not start was staged again: remove that staged version, and nothing else."""
    if auto_off(s):
        return False
    st = state(s)
    deps = C.deployments(s)
    b = C.booted_of(deps)
    staged = next((d for d in deps if d["staged"]), None)
    if not b or not staged or staged["digest"] not in st["hold"] or staged["pinned"]:
        return False
    if any(not d["staged"] and d["index"] < b["index"] for d in deps):
        return False
    rc, out = s.run([C.RPM_OSTREE, "cleanup", "--pending"], timeout=300)
    if rc != 0:
        raise C.Error(tr("could not remove the staged version: %s") % out.strip()[:200])
    text = tr(HELD) % staged["version"]
    sys.stderr.write("unstick: %s\n" % text)
    if st.get("told") != staged["digest"]:
        st["told"] = staged["digest"]
        s.save("state.json", st)
        s.save("notice.json", {"id": time.time_ns(), "text": text})
    return True


def auto(s, on):
    flag = s.p(C.STATE + "/auto-off")
    if on:
        if os.path.exists(flag):
            os.unlink(flag)
    else:
        s.save("auto-off", "off")
        st = state(s)
        disarm(s, st)
        sync_menu(s, st)


def locked(s, fn):
    os.makedirs(s.p(C.STATE), mode=0o755, exist_ok=True)
    fd = os.open(s.p(C.STATE + "/.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fn()
    finally:
        os.close(fd)
