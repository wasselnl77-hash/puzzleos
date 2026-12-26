"""put skip / put unskip: leave a folder out of Put, or take it back. Runs as the user, never as root.

A btrfs snapshot stops at the border of a subvolume, so a folder that is a subvolume of its own is not in Put's
snapshots. Changing a folder into one (and back) must not be able to lose data:
  1. a new folder is made next to it and filled with reflink copies (the data is shared, not doubled);
  2. names, contents and everything about them are compared;
  3. the two swap names in one step (RENAME_EXCHANGE): the folder's path never is missing or half full;
  4. only then, and only if nothing touched the old one, it is removed.
Interrupted before 3: the folder is untouched and the half copy carries a mark, the next run removes it. Interrupted
after 3: the folder is complete, the old copy stays next to it until a person removes it.
SPDX-License-Identifier: Apache-2.0
"""
import ctypes
import errno
import fcntl
import os
import signal
import stat
import struct

import putlib as P

SUFFIX = ".put-skip"
MARK = "user.put.skip"              # on a half made copy, never on an original
SPARE_BYTES, BYTES_PER_ENTRY = 256 << 20, 16 << 10
FICLONE = 0x40049409
GETFLAGS, SETFLAGS = 0x80086601, 0x40086602
SUBVOL_CREATE = 0x5000940E
IMMUTABLE, APPEND = 0x10, 0x20
KEPT_FLAGS = 0x00800000 | 0x00000400 | 0x00000004 | 0x00000080 | 0x00000040   # no-COW, no-compress, compress, noatime, nodump
RENAME_EXCHANGE = 2
F_SETLEASE = getattr(fcntl, "F_SETLEASE", 1024)


def plain(path):
    """A path as text for a terminal: names may hold anything."""
    return path if path.isprintable() else repr(path)


def quoted(path):
    return "'%s'" % path.replace("'", "'\\''")


# ---- subvolumes -------------------------------------------------------------------------------------------------
def make_subvolume(path):
    if not P.real_fs():
        os.mkdir(path, 0o700)
        P.mock_mark("mock-subvols", path)
        return
    fd = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.ioctl(fd, SUBVOL_CREATE, bytearray(struct.pack("q4088s", 0, os.fsencode(os.path.basename(path)))), True)
    finally:
        os.close(fd)


def exchange(a, b):
    """Swaps two names in one step, or does nothing at all."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(a), -100, os.fsencode(b), RENAME_EXCHANGE) != 0:
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), a)


# ---- looking ----------------------------------------------------------------------------------------------------
def mount_points():
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as f:
        return [P._unescape(l.split()[4]) for l in f if len(l.split()) > 4]


def get_flags(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return 0
    try:
        buf = bytearray(4)
        fcntl.ioctl(fd, GETFLAGS, buf, True)
        return int.from_bytes(buf, "little")
    except OSError:
        return 0
    finally:
        os.close(fd)


def set_flags(path, flags):
    """Must be done on a new file while it is still empty (no-COW)."""
    have = get_flags(path)
    want = (have & ~KEPT_FLAGS) | (flags & KEPT_FLAGS)
    if want == have:
        return
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, SETFLAGS, bytearray(want.to_bytes(4, "little")), True)
    finally:
        os.close(fd)


def walk(root):
    """[(path below root, lstat)], the root itself first as "", every folder before its content. Raises OSError for what
    cannot be read: nothing may be left out without saying so."""
    out = [("", os.lstat(root))]
    todo = [""]
    while todo:
        rel = todo.pop()
        with os.scandir(os.path.join(root, rel) if rel else root) as it:
            entries = sorted(it, key=lambda e: e.name)
        for e in entries:
            r = os.path.join(rel, e.name) if rel else e.name
            st = os.lstat(e.path)
            out.append((r, st))
            if stat.S_ISDIR(st.st_mode) and st.st_dev == out[0][1].st_dev and not P.left_out_dir(st):
                todo.append(r)
    return out


def check_entries(root, entries):
    """Refuses everything a copy could not keep as it is."""
    top = entries[0][1]
    groups = set(os.getgroups()) | {os.getgid()}
    links = {}
    for rel, st in entries:
        path = os.path.join(root, rel) if rel else root
        name = plain(path)
        if st.st_uid != os.getuid():
            raise P.PutError(P.tr("%s belongs to another user. A copy could not keep that.") % name)
        if st.st_gid not in groups:
            raise P.PutError(P.tr("%s belongs to a group you are not in. A copy could not keep that.") % name)
        if rel and stat.S_ISDIR(st.st_mode) and (st.st_dev != top.st_dev or P.left_out_dir(st)):
            raise P.PutError(P.tr("%s is a subvolume or another disk inside the folder. Take that one out first "
                             "(put unskip), or choose a smaller folder.") % name)
        kind = stat.S_IFMT(st.st_mode)
        if kind not in (stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK, stat.S_IFIFO):
            raise P.PutError(P.tr("%s is a socket or a device file. Close the program it belongs to, or remove it.") % name)
        if kind in (stat.S_IFDIR, stat.S_IFREG):
            if not os.access(path, os.R_OK if kind == stat.S_IFREG else os.R_OK | os.X_OK):
                raise P.PutError(P.tr("You cannot read %s.") % name)
            if get_flags(path) & (IMMUTABLE | APPEND):
                raise P.PutError(P.tr("%s is marked unchangeable (chattr +i or +a). A copy could not keep that.") % name)
        if "security.capability" in os.listxattr(path, follow_symlinks=False):
            raise P.PutError(P.tr("%s has file capabilities. A copy could not keep them.") % name)
        if kind != stat.S_IFDIR and st.st_nlink > 1:
            n, first, total = links.get((st.st_dev, st.st_ino), (0, name, st.st_nlink))
            links[(st.st_dev, st.st_ino)] = (n + 1, first, total)
    for n, first, total in links.values():
        if n < total:
            raise P.PutError(P.tr("%s is hard linked with a file outside this folder. The two would stop being one file.") % first)


def who(pid):
    try:
        with open("/proc/%s/comm" % pid, encoding="utf-8", errors="replace") as f:
            return P.tr("%s, process %s") % (plain(f.read().strip()), pid)
    except OSError:
        return P.tr("process %s") % pid


def check_unused(root, entries):
    """Refuses if a program stands in the folder or has something in it open. Two looks: the open files of every process
    we may see, and a write lease on every file, which the kernel refuses while anybody at all has it open or mapped."""
    inodes = {(st.st_dev, st.st_ino) for _, st in entries}
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            links = ["cwd", "root"] + ["fd/" + n for n in os.listdir("/proc/%s/fd" % pid)]
        except OSError:
            links = ["cwd", "root"]
        for link in links:
            try:
                st = os.stat("/proc/%s/%s" % (pid, link))
            except OSError:
                continue
            if (st.st_dev, st.st_ino) in inodes:
                hint = P.tr(" (a terminal that is inside it? type: cd ~)") if link == "cwd" else ""
                raise P.PutError(P.tr("The folder is in use by %s%s. Close it and try again. Nothing was changed.")
                                 % (who(pid), hint))
    old = signal.signal(signal.SIGIO, signal.SIG_IGN)   # a lease that is broken sends it, and it would end us
    try:
        for rel, st in entries:
            if not stat.S_ISREG(st.st_mode):
                continue
            path = os.path.join(root, rel)
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                fcntl.fcntl(fd, F_SETLEASE, fcntl.F_WRLCK)
                fcntl.fcntl(fd, F_SETLEASE, fcntl.F_UNLCK)
            except OSError as e:
                if e.errno in (errno.EAGAIN, errno.EBUSY):
                    raise P.PutError(P.tr("%s is open in a program. Close it and try again. Nothing was changed.")
                                     % plain(path))
                raise P.PutError(P.tr("I cannot check whether %s is in use (%s). Nothing was changed.")
                                 % (plain(path), e.strerror))
            finally:
                os.close(fd)
    finally:
        signal.signal(signal.SIGIO, old)


# ---- which folder -----------------------------------------------------------------------------------------------
def target(folder):
    """The folder's full path, or why it cannot be used."""
    if os.geteuid() == 0:
        raise P.PutError(P.tr("Run this as yourself, without sudo: it works on your own folders."))
    P.require_support()
    given = os.path.abspath(os.path.expanduser(folder))
    if os.path.islink(given):
        raise P.PutError(P.tr("%s is a link. Name the folder it points to.") % plain(given))
    home = P.home_dir()
    path = os.path.join(os.path.realpath(os.path.dirname(given)), os.path.basename(given))
    if path == home:
        raise P.PutError(P.tr("That is your whole home folder. Put cannot leave that out."))
    rel = P.home_rel_of(path)
    if not rel:
        raise P.PutError(P.tr("That is your whole home folder. Put cannot leave that out."))
    if not os.path.isdir(path):
        raise P.PutError(P.tr("%s is not a folder.") % plain(path))
    if rel.split("/")[0] == ".put" or os.path.basename(path).endswith(SUFFIX):
        raise P.PutError(P.tr("%s belongs to Put itself.") % plain(path))
    if len(os.fsencode(os.path.basename(path))) > 240:
        raise P.PutError(P.tr("The name of %s is too long.") % plain(path))
    if any(m == path or m.startswith(path + "/") for m in mount_points()):
        raise P.PutError(P.tr("%s is, or holds, a mount point: another disk or a bound folder.") % plain(path))
    return path


def sibling(path):
    return os.path.join(os.path.dirname(path), ".%s%s" % (os.path.basename(path), SUFFIX))


def leftover_text(path, other):
    how = ("chmod -R u+w %s && rm -rf %s" % (quoted(other), quoted(other)) if other.isprintable()
           else P.tr("in Dolphin, with hidden files shown (the name has unusual characters)"))
    return (P.tr("An earlier run was stopped after the switch. %s is complete and in use. The folder as it was before is\n"
                 "still here: %s\nLook at it, then remove it: %s") % (plain(path), plain(other), how))


def is_mark(path):
    try:
        return MARK in os.listxattr(path, follow_symlinks=False)
    except OSError:
        return False


def unmark(path):
    if not is_mark(path):
        return
    mode = stat.S_IMODE(os.lstat(path).st_mode)
    if not mode & stat.S_IWUSR:
        os.chmod(path, mode | stat.S_IWUSR)
    try:
        os.removexattr(path, MARK)
    finally:
        if not mode & stat.S_IWUSR:
            os.chmod(path, mode)


def cannot(e):
    return "%s%s" % (e.strerror, ": " + plain(str(e.filename)) if e.filename else "")


def check(folder, leave_out):
    """Everything that can be said before the question. Returns {"folder", "done", "files", "bytes", "cleanup"}."""
    try:
        return _check(folder, leave_out)
    except OSError as e:
        raise P.PutError(P.tr("I cannot look at all of the folder (%s). Nothing was changed.") % cannot(e))


def _check(folder, leave_out):
    path = target(folder)
    rel = P.home_rel_of(path)
    out = P.left_out(rel)
    info = {"folder": path, "done": False, "files": 0, "bytes": 0, "cleanup": None}
    other = sibling(path)
    if os.path.lexists(other):
        if not (os.path.isdir(other) and not os.path.islink(other) and is_mark(other)):
            if os.path.isdir(other) and not os.path.islink(other):
                raise P.PutError(leftover_text(path, other))
            raise P.PutError(P.tr("%s is in the way. Move it somewhere else.") % plain(other))
        info["cleanup"] = other   # a half made copy of ours: the folder itself was never touched
    if leave_out and out is not None:
        if out != rel:
            raise P.PutError(P.tr("%s is already left out: it is inside %s.") % (plain(path), plain(out or P.tr("your home folder"))))
        info["done"] = True
        return info
    if not leave_out:
        if out is None:
            info["done"] = True
            return info
        if out != rel:
            raise P.PutError(P.tr("%s is inside %s, which is left out as a whole. Name that one.") % (plain(path), plain(out)))
    if os.lstat(path).st_mode & stat.S_IWUSR and not os.access(path, os.W_OK):
        raise P.PutError(P.tr("%s is read-only (a read-only snapshot or disk).") % plain(path))
    entries = walk(path)
    check_entries(path, entries)
    check_unused(path, entries)
    st = os.statvfs(os.path.dirname(path))
    need = SPARE_BYTES + BYTES_PER_ENTRY * len(entries)
    if st.f_bavail * st.f_frsize < need:
        raise P.PutError(P.tr("Not enough free space: at least %d MB are needed to do this safely.") % (need // 10**6))
    if not os.access(os.path.dirname(path), os.W_OK | os.X_OK):
        raise P.PutError(P.tr("You cannot write into %s.") % plain(os.path.dirname(path)))
    info["files"] = sum(1 for _, s in entries if not stat.S_ISDIR(s.st_mode))
    info["bytes"] = sum(s.st_size for _, s in entries if stat.S_ISREG(s.st_mode))
    return info


# ---- copying and comparing --------------------------------------------------------------------------------------
def clone(src, dst, size):
    if not size:
        return
    with open(src, "rb") as a, open(dst, "r+b") as b:
        if P.real_fs():
            fcntl.ioctl(b.fileno(), FICLONE, a.fileno())
        else:
            while True:
                block = a.read(1 << 20)
                if not block:
                    break
                b.write(block)


def set_metadata(src, dst, st):
    link = stat.S_ISLNK(st.st_mode)
    new = os.lstat(dst)
    if (new.st_uid, new.st_gid) != (st.st_uid, st.st_gid):
        os.chown(dst, st.st_uid, st.st_gid, follow_symlinks=False)
    names = [n for n in os.listxattr(src, follow_symlinks=False) if n != MARK]
    for n in os.listxattr(dst, follow_symlinks=False):   # what the folder around it hands down, the original lacks
        if n not in names and n != MARK and not n.startswith("security."):
            os.removexattr(dst, n, follow_symlinks=False)
    last = [n for n in names if n.startswith(("system.", "security."))]
    for n in names:
        if n not in last:
            os.setxattr(dst, n, os.getxattr(src, n, follow_symlinks=False), follow_symlinks=False)
    if not link:
        os.chmod(dst, stat.S_IMODE(st.st_mode))
    for n in last:   # access lists after the mode, the SELinux label after everything that needs the old one
        value = os.getxattr(src, n, follow_symlinks=False)
        try:
            same = os.getxattr(dst, n, follow_symlinks=False) == value
        except OSError:
            same = False
        if not same:
            os.setxattr(dst, n, value, follow_symlinks=False)
    os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)


def fill(src, dst, entries):
    """Fills the empty folder dst like src."""
    first = {}
    set_flags(dst, get_flags(src))
    for rel, st in entries[1:]:
        a, b = os.path.join(src, rel), os.path.join(dst, rel)
        if stat.S_ISDIR(st.st_mode):
            os.mkdir(b, 0o700)
            set_flags(b, get_flags(a))
        elif (st.st_dev, st.st_ino) in first:
            os.link(first[(st.st_dev, st.st_ino)], b, follow_symlinks=False)
        else:
            if stat.S_ISLNK(st.st_mode):
                os.symlink(os.readlink(a), b)
            elif stat.S_ISFIFO(st.st_mode):
                os.mkfifo(b, 0o600)
            else:
                os.close(os.open(b, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
                set_flags(b, get_flags(a))
                clone(a, b, st.st_size)
            first[(st.st_dev, st.st_ino)] = b
    for rel, st in reversed(entries):   # content before its folder, or the folder's time would be now
        set_metadata(os.path.join(src, rel) if rel else src, os.path.join(dst, rel) if rel else dst, st)


def facts(root):
    """All that a copy has to have like its original."""
    out, first = {}, {}
    for rel, st in walk(root):
        path = os.path.join(root, rel) if rel else root
        kind = stat.S_IFMT(st.st_mode)
        out[rel] = (
            kind, stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid, st.st_mtime_ns,
            None if kind == stat.S_IFDIR else st.st_size,
            os.readlink(path) if kind == stat.S_IFLNK else None,
            sorted((n, os.getxattr(path, n, follow_symlinks=False))
                   for n in os.listxattr(path, follow_symlinks=False) if n != MARK),
            get_flags(path) & KEPT_FLAGS if kind in (stat.S_IFDIR, stat.S_IFREG) else 0,
            None if kind == stat.S_IFDIR else first.setdefault((st.st_dev, st.st_ino), rel))
    return out


def same_content(a, b):
    with open(a, "rb") as x, open(b, "rb") as y:
        while True:
            p, q = x.read(1 << 20), y.read(1 << 20)
            if p != q:
                return False
            if not p:
                return True


def compare(src, dst):
    a, b = facts(src), facts(dst)
    for rel in sorted(set(a) | set(b)):
        if a.get(rel) != b.get(rel):
            raise P.PutError(P.tr("The copy is not like the original at %s. Nothing was changed.") % plain(rel or P.tr("the folder")))
    for rel, f in a.items():
        if f[0] == stat.S_IFREG and not same_content(os.path.join(src, rel), os.path.join(dst, rel)):
            raise P.PutError(P.tr("The copy of %s has another content. Nothing was changed.") % plain(rel))


def marks(root, moved=False):
    """Changes whenever anybody writes, renames or re-labels something. moved: the folder itself has been renamed."""
    return {rel: (st.st_ino, st.st_mode, st.st_uid, st.st_gid, st.st_size, st.st_mtime_ns,
                  None if moved and not rel else st.st_ctime_ns) for rel, st in walk(root)}


def remove_tree(root):
    """Removes a folder we made or have copied. Never follows a link, never goes onto another disk or subvolume."""
    device = os.lstat(root).st_dev
    mounts = mount_points()
    if any(m == root or m.startswith(root + "/") for m in mounts):
        raise P.PutError(P.tr("Something is mounted inside %s; it is not removed.") % plain(root))

    def down(path):
        st = os.lstat(path)
        if st.st_dev != device:
            raise P.PutError(P.tr("%s is on another disk or subvolume; it is not removed.") % plain(path))
        os.chmod(path, stat.S_IMODE(st.st_mode) | 0o700)
        with os.scandir(path) as it:
            entries = list(it)
        for e in entries:
            if e.is_dir(follow_symlinks=False):
                down(e.path)
            else:
                os.unlink(e.path)
        os.rmdir(path)   # also works for an empty subvolume, without any special right
        P.mock_forget(st.st_ino)
    down(root)


class Stopped(KeyboardInterrupt):
    pass


def _stop(*_):
    raise Stopped()


def convert(folder, leave_out, say=lambda text: None):
    """Makes folder a subvolume of its own (leave_out) or a plain folder again. Returns {"folder", "done", ...}."""
    info = check(folder, leave_out)
    path, other = info["folder"], sibling(info["folder"])
    try:
        if info["cleanup"]:
            say(P.tr("Removing the half made copy of an earlier run..."))
            remove_tree(other)
        unmark(path)   # an original never carries the mark: what carries it may be removed
    except OSError as e:
        raise P.PutError(P.tr("It could not be done (%s). Nothing was changed.") % cannot(e))
    if info["done"]:
        return info
    old = {s: signal.signal(s, _stop) for s in (signal.SIGTERM, signal.SIGHUP)}
    made = switched = False
    try:
        before = marks(path)
        entries = walk(path)
        say(P.tr("Copying (the data is shared, not doubled)..."))
        if leave_out:
            make_subvolume(other)
        else:
            os.mkdir(other, 0o700)
        made = True
        os.setxattr(other, MARK, b"copy")
        fill(path, other, entries)
        say(P.tr("Comparing..."))
        compare(path, other)
        if marks(path) != before:
            raise P.PutError(P.tr("Something changed the folder while it was copied. Close what uses it and try again. "
                             "Nothing was changed."))
        check_unused(path, entries)
        os.sync()
        say(P.tr("Switching..."))
        exchange(path, other)
        switched = True
        unmark(path)
        os.sync()
        # whoever wrote between the last look and the switch wrote into the old one: then nothing is removed
        if marks(other, moved=True) != marks_moved(before):
            raise P.PutError(P.tr("Something changed the folder while it was switched. Nothing is lost: both are kept.\n")
                             + leftover_text(path, other))
        try:
            check_unused(other, walk(other))
        except P.PutError as e:
            raise P.PutError(P.tr("A program still uses the folder as it was. Nothing is lost: both are kept. (%s)\n%s")
                             % (str(e).replace(P.tr("Nothing was changed."), "").rstrip(), leftover_text(path, other)))
        say(P.tr("Removing the old copy..."))
        remove_tree(other)
    except BaseException as e:
        switched = switched or (made and is_mark(path))   # stopped between the switch and the note of it
        if made and not switched and os.path.lexists(other):
            try:
                if is_mark(other):   # only ever our copy: an original never carries it
                    remove_tree(other)
                else:
                    os.rmdir(other)   # ours too if it was made and not yet marked; anything with content stays
            except (OSError, P.PutError):
                pass   # it carries the mark: the next run removes it
        if isinstance(e, KeyboardInterrupt):
            raise P.PutError(P.tr("Stopped. ") + (leftover_text(path, other) if switched else P.tr("Nothing was changed.")))
        if isinstance(e, OSError):
            raise P.PutError((P.tr("It could not be finished (%s). ") % cannot(e))
                             + (leftover_text(path, other) if switched else P.tr("Nothing was changed.")))
        raise
    finally:
        for s, handler in old.items():
            signal.signal(s, handler)
    info["done"] = True
    return info


def marks_moved(before):
    return {rel: m[:-1] + (None,) if not rel else m for rel, m in before.items()}


def listing():
    """What is left out below the home folder, and what an interrupted run left behind. Looks at the folders
    themselves, not at a list that could be out of date."""
    home = P.home_dir()
    if P.left_out("") is not None:
        return {"folders": ["."], "leftovers": []}
    folders, leftovers = [], []
    mounts = set(mount_points())   # another disk is not looked into
    todo = [home]
    while todo:
        try:
            with os.scandir(todo.pop()) as it:
                entries = list(it)
        except OSError:
            continue
        for e in entries:
            try:
                if not e.is_dir(follow_symlinks=False) or e.path in mounts:
                    continue
                st = os.lstat(e.path)
            except OSError:
                continue
            rel = os.path.relpath(e.path, home)
            if e.name.startswith(".") and e.name.endswith(SUFFIX):
                leftovers.append(rel)
            elif P.left_out_dir(st):
                folders.append(rel)
            else:
                todo.append(e.path)
    return {"folders": sorted(folders), "leftovers": sorted(leftovers)}
