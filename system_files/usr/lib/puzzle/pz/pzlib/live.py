"""The console ISO: it runs from memory, so the build must happen on the disk that is being installed to."""
import os

from . import consts as C
from .errors import PzError

MARKER = "/etc/puzzle/live"
MODE_FILE = "/run/puzzle/mode"      # written by `puzzle install manual`
DISK_FS = ("btrfs", "ext4", "xfs")


def is_live(host):
    return os.path.exists(host.path(MARKER))


def tmpdir(host):
    return C.STORAGE + "/pz-tmp"


def check_storage(host):
    """On the console ISO, /var/lib/containers must be a mount of a disk file system. Raises error[I0118]."""
    r = host.run([C.FINDMNT, "-n", "-o", "FSTYPE", "-M", C.STORAGE])
    fs = r.out.strip()
    if r.rc != 0 or fs not in DISK_FS:
        raise PzError("error[I0118]: build storage is not on a disk file system\n  --> %s\n   = note: findmnt -M %s: %s"
                      % (C.STORAGE, C.STORAGE, ("file system type " + fs) if r.rc == 0 else "not a mount point"), 1)
    os.makedirs(host.path(tmpdir(host)), exist_ok=True)
