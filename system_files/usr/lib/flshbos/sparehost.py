"""The spare piece seen from the running system: its copy on /boot and its boot entry. It is only replaced after the
version that carries it has started properly, written beside the old one, checked, then swapped by one rename.
SPDX-License-Identifier: Apache-2.0"""
import hashlib
import json
import os
import re
import shutil
import time

import boot as B
import core as C

DIR = "/boot/flshbos"
PAYLOAD = "/usr/lib/flshbos/payload"
FILES = ("vmlinuz", "initramfs.img")
# a system update needs about 260 MB on /boot for its kernel and initramfs
RESERVE = 300 << 20
MARK_A, MARK_B = "# >>> flshbos >>>", "# <<< flshbos <<<"
BLOCK = re.compile(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", re.S)
NAME = re.compile(r"[0-9]{1,12}(-[0-9])?")


def meta(folder):
    try:
        with open(os.path.join(folder, "version.json"), encoding="utf-8") as f:
            m = json.load(f)
        if isinstance(m["built"], int) and all(isinstance(m["files"][n]["size"], int) and
                                               re.fullmatch(r"[0-9a-f]{64}", m["files"][n]["sha256"]) for n in FILES):
            return m
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def sha256(path, fresh=False):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        if fresh:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def intact(folder, fresh=False):
    m = meta(folder)
    try:
        return m if m and all(sha256(os.path.join(folder, n), fresh) == m["files"][n]["sha256"] for n in FILES) else None
    except OSError:
        return None


def read_custom(s):
    pz, _ = B._pz(s)
    try:
        with open(s.p(pz.C.CUSTOM_CFG), encoding="utf-8", errors="replace") as f:
            return f.read(1 << 20)
    except FileNotFoundError:
        return ""


def active(s):
    """The version folder the boot entry starts, if it is there."""
    m = BLOCK.search(read_custom(s))
    n = re.search(r"/flshbos/([0-9-]+)/vmlinuz ", m.group()) if m else None
    if not n or not NAME.fullmatch(n.group(1)):
        return None
    folder = s.p(DIR + "/" + n.group(1))
    return n.group(1) if all(os.path.isfile(folder + "/" + f) for f in FILES) else None


def prefix(s):
    """What GRUB needs in front of a path on the boot partition: taken from ostree's own entries."""
    try:
        for f in sorted(os.listdir(s.p("/boot/loader/entries"))):
            m = re.search(r"^linux (/boot)?/ostree/", s.text("/boot/loader/entries/" + f), re.M)
            if m:
                return m.group(1) or ""
    except OSError:
        pass
    m = re.search(r"/flshbos/", read_custom(s))
    old = re.search(r"^\s*linux (/boot)?/flshbos/", read_custom(s), re.M) if m else None
    if old:
        return old.group(1) or ""
    return "/boot" if os.path.islink(s.p("/boot/boot")) else ""


def keymap(s):
    text = s.text("/etc/vconsole.conf")

    def get(key):
        m = re.search(r'^%s="?([A-Za-z0-9_.,-]*)' % key, text, re.M)
        return m.group(1) if m else ""
    if get("KEYMAP"):
        return get("KEYMAP")
    layout, variant = get("XKBLAYOUT").split(",")[0], get("XKBVARIANT").split(",")[0]
    return layout + ("-" + variant if layout and variant else "") or "us"


def boot_args(s):
    cmd = s.text("/proc/cmdline")
    out = []
    for name in ("root", "boot"):
        m = re.search(r"(?:^| )%s=UUID=([A-Fa-f0-9-]{4,40})(?: |$)" % name, cmd.strip())
        if m:
            out.append("flshbos.%s=%s" % (name, m.group(1)))
    m = re.search(r"(?:^| )rootflags=(?:[^ ]*,)?(subvol=[A-Za-z0-9@._/-]+)", cmd)
    if m:
        out.append("flshbos.rootflags=" + m.group(1))
    out.append("flshbos.keymap=" + re.sub(r"[^A-Za-z0-9_.-]", "", keymap(s)))
    out += re.findall(r"(?:^| )(console=[A-Za-z0-9,]+)", cmd)
    return " ".join(out + ["selinux=0", "panic=30", "loglevel=3"])


def block(s, name):
    where = "%s/flshbos/%s/" % (prefix(s), name)
    return "\n".join([MARK_A, 'menuentry "The spare piece" --id spare-piece {',
                      "  linux %svmlinuz %s" % (where, boot_args(s)), "  initrd %sinitramfs.img" % where, "}", MARK_B, ""])


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_block(s, name):
    """The swap: custom.cfg is replaced by one rename. /boot must be writable."""
    pz, _ = B._pz(s)
    from pzlib import store
    old, want = read_custom(s), block(s, name)
    rest = BLOCK.sub("", old)
    if rest and not rest.endswith("\n"):
        rest += "\n"
    if want in old:
        return False
    p = s.p(pz.C.CUSTOM_CFG)
    store.write_atomic(p, rest + want)
    sync_dir(os.path.dirname(p))
    return True


def sync(s):
    """Keeps the entry's words right (keyboard, disks). Copies nothing."""
    name = active(s)
    if not name or block(s, name) in read_custom(s):
        return False
    pz, host = B._pz(s)
    with pz.boot_writable(host):
        return write_block(s, name)


def note(s, why):
    s.save("spare.json", {"why": why, "time": int(time.time()), "have": active(s)})


def prune(s, keep):
    top = s.p(DIR)
    for n in os.listdir(top) if os.path.isdir(top) else []:
        if n not in keep and (NAME.fullmatch(n) or n == ".new"):
            shutil.rmtree(os.path.join(top, n))


def free_bytes(path):
    v = os.statvfs(path)
    return v.f_bavail * v.f_frsize


def copy(src, dst):
    with open(src, "rb") as a, open(dst, "wb") as b:
        shutil.copyfileobj(a, b, 1 << 20)
        b.flush()
        os.fsync(b.fileno())


def install(s, free=free_bytes, copy=copy):
    """Call only after this start has worked. Returns what happened; the old spare piece stays if anything goes wrong."""
    src = s.p(PAYLOAD)
    new = meta(src)
    if not new or not os.path.isdir(os.path.dirname(s.p("/boot/grub2/custom.cfg"))):
        return ""
    cur = active(s)
    have = intact(s.p(DIR + "/" + cur)) if cur else None
    pz, host = B._pz(s)
    same = have and all(have["files"][n]["sha256"] == new["files"][n]["sha256"] for n in FILES)
    if have and (same or have["built"] >= new["built"]):
        with pz.boot_writable(host):
            prune(s, {cur})
            write_block(s, cur)
        note(s, "")
        return "kept"
    name = str(new["built"])
    if name == cur:
        name += "-1"
    top = s.p(DIR)
    with pz.boot_writable(host):
        os.makedirs(top, mode=0o755, exist_ok=True)
        if intact(os.path.join(top, name)):
            write_block(s, name)
            note(s, "")
            return "installed"
        prune(s, {cur})
        need = sum(new["files"][n]["size"] for n in FILES)
        if free(top) - need < RESERVE:
            note(s, "/boot is short of space: %d MB free, the spare piece needs %d and the next update %d"
                 % (free(top) >> 20, need >> 20, RESERVE >> 20))
            return "no room"
        tmp = os.path.join(top, ".new")
        try:
            os.mkdir(tmp, 0o755)
            for n in FILES:
                copy(os.path.join(src, n), os.path.join(tmp, n))
            copy(os.path.join(src, "version.json"), os.path.join(tmp, "version.json"))
            if not intact(tmp, fresh=True):
                raise C.Error("the copy on /boot does not match its checksum")
            sync_dir(tmp)
            os.rename(tmp, os.path.join(top, name))
            sync_dir(top)
            sync_dir(s.p("/boot"))
            write_block(s, name)
        except (OSError, C.Error) as ex:
            shutil.rmtree(tmp, ignore_errors=True)
            note(s, "the copy to /boot failed: %s" % str(ex)[:200])
            return "failed"
    note(s, "")
    return "installed"


def describe(m):
    return "built %s, kernel %s" % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(m["built"])), C.K.clean(m.get("kernel", "?")))


def status(s):
    try:
        cur = active(s)
    except PermissionError:  # /boot/grub2 is for root only: go by what the last proper start wrote down
        cur = str(s.load("spare.json", {}).get("have"))
        cur = cur if NAME.fullmatch(cur) else None
    m = meta(s.p(DIR + "/" + cur)) if cur else None
    why = s.load("spare.json", {}).get("why", "")
    if not m:
        out = "the spare piece: not on /boot yet. it is copied after a start that works."
    else:
        out = "the spare piece: %s. in the boot menu as \"The spare piece\"." % describe(m)
        new = meta(s.p(PAYLOAD))
        if new and new["built"] > m["built"]:
            out += "\nthis system carries a newer one (%s)." % describe(new)
    return out + ("\n" + C.K.clean(why, 200) if why else "")
