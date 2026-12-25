"""Reading and writing one entry below a base folder without ever following a link. SPDX-License-Identifier: Apache-2.0"""
import base64
import errno
import hashlib
import json
import os
import secrets
import stat

MAX_BYTES = 4 << 20
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class Unsafe(Exception):
    pass


def parts(rel):
    p = rel.split("/")
    if not rel or rel.startswith("/") or "\0" in rel or any(x in ("", ".", "..") for x in p):
        raise Unsafe("not a path inside the folder")
    return p


def open_parent(base, rel, make=False, trusted=None):
    """(fd of the folder that holds rel, last name), or (None, name) if the folder is missing.
    trusted: every folder on the way must belong to this user and be writable by nobody else."""
    p = parts(rel)
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for name in [None] + p[:-1]:
            if name is not None:
                try:
                    try:
                        nfd = os.open(name, _DIR, dir_fd=fd)
                    except FileNotFoundError:
                        if not make:
                            os.close(fd)
                            return None, p[-1]
                        os.mkdir(name, 0o755 if trusted is not None else 0o700, dir_fd=fd)
                        nfd = os.open(name, _DIR, dir_fd=fd)
                except OSError as e:
                    if e.errno in (errno.ELOOP, errno.ENOTDIR):
                        raise Unsafe("a folder on the way is a link or not a folder")
                    raise
                os.close(fd)
                fd = nfd
            if trusted is not None:
                st = os.fstat(fd)
                if st.st_uid != trusted or st.st_mode & 0o022:
                    raise Unsafe("a folder on the way can be written by others")
        return fd, p[-1]
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def _xattrs(fd):
    try:
        return {n: os.getxattr(fd, n) for n in os.listxattr(fd)}
    except OSError:
        return {}


NONE = {"t": "none"}


def read(base, rel):
    """The state of base/rel: none, a link or a plain file. Anything else raises Unsafe."""
    d, name = open_parent(base, rel)
    if d is None:
        return dict(NONE)
    try:
        try:
            st = os.stat(name, dir_fd=d, follow_symlinks=False)
        except FileNotFoundError:
            return dict(NONE)
        meta = {"uid": st.st_uid, "gid": st.st_gid, "mtime": st.st_mtime_ns}
        if stat.S_ISLNK(st.st_mode):
            return dict(meta, t="link", to=os.readlink(name, dir_fd=d))
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            raise Unsafe("not a plain file of reasonable size")
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=d)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise Unsafe("not a plain file")
            data = b""
            while len(data) <= MAX_BYTES:
                b = os.read(fd, 65536)
                if not b:
                    break
                data += b
            if len(data) > MAX_BYTES:
                raise Unsafe("too large")
            return dict(meta, t="file", data=data, mode=stat.S_IMODE(st.st_mode), x=_xattrs(fd))
        finally:
            os.close(fd)
    finally:
        os.close(d)


def same(a, b):
    return a["t"] == b["t"] and a.get("data") == b.get("data") and a.get("to") == b.get("to")


def digest(s):
    body = s.get("data", b"") if s["t"] == "file" else os.fsencode(s.get("to", ""))
    return hashlib.sha256(s["t"].encode() + b"\0" + body).hexdigest()


def write(base, rel, s, trusted=None):
    """Makes base/rel exactly the state s, by replacing the name: an existing link there is replaced, never followed."""
    d, name = open_parent(base, rel, make=s["t"] != "none", trusted=trusted)
    if d is None:
        return
    tmp = ".unstick-" + secrets.token_hex(8)
    try:
        if s["t"] == "none":
            try:
                os.unlink(name, dir_fd=d)
            except FileNotFoundError:
                pass
            return
        try:
            if s["t"] == "link":
                os.symlink(s["to"], tmp, dir_fd=d)
                st = os.stat(tmp, dir_fd=d, follow_symlinks=False)
                if (st.st_uid, st.st_gid) != (s["uid"], s["gid"]):
                    os.chown(tmp, s["uid"], s["gid"], dir_fd=d, follow_symlinks=False)
            else:
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=d)
                try:
                    view = memoryview(s["data"])
                    while view:
                        view = view[os.write(fd, view):]
                    st = os.fstat(fd)
                    if (st.st_uid, st.st_gid) != (s["uid"], s["gid"]):
                        os.fchown(fd, s["uid"], s["gid"])
                    os.fchmod(fd, s["mode"])
                    for k, v in s.get("x", {}).items():
                        try:
                            os.setxattr(fd, k, v)
                        except OSError:
                            if not k.startswith("security."):
                                raise
                    os.utime(fd, ns=(s["mtime"], s["mtime"]))
                    os.fsync(fd)
                finally:
                    os.close(fd)
            os.rename(tmp, name, src_dir_fd=d, dst_dir_fd=d)
            os.fsync(d)
        finally:
            try:
                os.unlink(tmp, dir_fd=d)
            except FileNotFoundError:
                pass
    finally:
        os.close(d)


def pack(s):
    out = dict(s)
    if "data" in out:
        out["data"] = base64.b64encode(out["data"]).decode()
    if "x" in out:
        out["x"] = {k: base64.b64encode(v).decode() for k, v in out["x"].items()}
    return out


def unpack(s):
    out = dict(s)
    if "data" in out:
        out["data"] = base64.b64decode(out["data"])
    if "x" in out:
        out["x"] = {k: base64.b64decode(v) for k, v in out["x"].items()}
    return out


def load_json(base, rel, default):
    try:
        s = read(base, rel)
        return json.loads(s["data"]) if s["t"] == "file" else default
    except (OSError, Unsafe, ValueError, KeyError):
        return default


def save_json(base, rel, obj, mode=0o600):
    write(base, rel, {"t": "file", "data": (json.dumps(obj, indent=1) + "\n").encode(), "mode": mode,
                      "uid": os.geteuid(), "gid": os.getegid(), "mtime": _now_ns()})


def _now_ns():
    import time
    return time.time_ns()
