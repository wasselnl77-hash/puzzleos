"""Who may use the spare piece: the accounts of the installed system, read from outside. SPDX-License-Identifier: Apache-2.0"""
import ctypes
import hmac
import re
import time

NAME = re.compile(r"[a-z_][a-z0-9_.-]{0,31}")


def lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [line.rstrip("\n").split(":") for line in f.read(1 << 22).splitlines() if line and line[0] != "#"]
    except OSError:
        return []


def crypt(password, setting):
    for name in ("libcrypt.so.2", "libcrypt.so.1"):
        try:
            lib = ctypes.CDLL(name)
            break
        except OSError:
            continue
    else:
        return None
    lib.crypt.restype = ctypes.c_char_p
    lib.crypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    return lib.crypt(password, setting)


def usable(etc):
    """Does this /etc have account data a person could log in with?"""
    return any(len(f) > 1 and f[1].startswith("$") for f in lines(etc + "/shadow")) and bool(lines(etc + "/passwd"))


def is_admin(etc, usr_lib, name, gid):
    for path in (etc + "/group", usr_lib + "/group"):
        for f in lines(path):
            if len(f) >= 4 and f[0] == "wheel" and (name in f[3].split(",") or f[2] == str(gid)):
                return True
    return False


def check(etc, usr_lib, name, password, now=None):
    """(name, uid, gid, home, admin) for a person with this password, else None. Never root, never a system account."""
    if not NAME.fullmatch(name) or not password or "\0" in password:
        return None
    pw = [f for f in lines(etc + "/passwd") if len(f) == 7 and f[0] == name]
    sh = [f for f in lines(etc + "/shadow") if len(f) >= 2 and f[0] == name]
    if len(pw) != 1 or len(sh) != 1 or not pw[0][2].isdigit() or not pw[0][3].isdigit():
        return None
    if pw[0][6].rsplit("/", 1)[-1] in ("nologin", "false"):
        return None
    uid, gid = int(pw[0][2]), int(pw[0][3])
    stored = sh[0][1]
    if not 1000 <= uid < 65534 or gid == 0 or not stored.startswith("$"):
        return None
    expires = sh[0][7] if len(sh[0]) > 7 else ""
    if expires.isdigit() and int(expires) <= (time.time() if now is None else now) // 86400:
        return None
    got = crypt(password.encode("utf-8", "surrogateescape"), stored.encode())
    if not got or not hmac.compare_digest(got, stored.encode()):
        return None
    return name, uid, gid, pw[0][5], is_admin(etc, usr_lib, name, gid)
