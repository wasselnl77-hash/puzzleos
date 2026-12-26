"""Finding the disks that may be erased. Pure functions on lsblk's JSON, so they can be tested without hardware."""
import json
import re
import subprocess

from .l10n import num, tr

GIB = 1024 ** 3
DISK_NAME = re.compile(r"vd[a-z]+|sd[a-z]+|xvd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+")  # the same as validate.check_disk_path
MIN_DISK_GIB = 24
LIVE_MOUNTS = ("/run/initramfs/live", "/run/initramfs/squashfs", "/run/initramfs/isoscan", "/run/rootfsbase")
ISO_LABEL = "PuzzleOS-Console"
LSBLK_COLS = "NAME,PATH,SIZE,MODEL,VENDOR,TYPE,RM,RO,TRAN,FSTYPE,LABEL,PARTLABEL,MOUNTPOINTS,SERIAL,WWN,PTUUID,UUID,PARTUUID,PARTTYPE"


def lsblk_json():
    out = subprocess.run(["lsblk", "-J", "-b", "-o", LSBLK_COLS], check=True, stdout=subprocess.PIPE,
                         universal_newlines=True).stdout
    return json.loads(out)


def _walk(node):
    yield node
    for c in node.get("children") or []:
        yield from _walk(c)


def _mounts(node):
    return [m for m in (node.get("mountpoints") or []) if m]


def _truthy(v):
    return v in (True, 1, "1", "true")


def refusal(disk, min_bytes=None):
    """Why this disk must not be offered, or None if it may be."""
    min_bytes = MIN_DISK_GIB * GIB if min_bytes is None else min_bytes
    name = disk.get("name", "")
    if disk.get("type") != "disk":
        return "not a disk"
    if name.startswith(("loop", "zram", "ram", "sr", "fd", "dm-", "md")):
        return "not a real disk"
    if _truthy(disk.get("ro")):
        return "read-only"
    for n in _walk(disk):
        if any(m in LIVE_MOUNTS or m.startswith("/run/initramfs/") for m in _mounts(n)):
            return "this is the stick PuzzleOS is running from"
        if n.get("fstype") in ("iso9660", "squashfs") or n.get("label") == ISO_LABEL:
            return "this is the stick PuzzleOS is running from"
    if not DISK_NAME.fullmatch(name):
        return "a kind of disk the installer does not know"
    for n in _walk(disk):
        if _mounts(n):
            return "in use (mounted at %s)" % _mounts(n)[0]
    if int(disk.get("size") or 0) < min_bytes:
        return "too small (needs %d GB)" % MIN_DISK_GIB
    return None


def installable_disks(lsblk, min_bytes=None):
    """List of dicts: path, name, size, model, content (list of text lines)."""
    res = []
    for d in lsblk.get("blockdevices", []):
        if refusal(d, min_bytes) is None:
            res.append(describe(d))
    return res


def describe(d):
    model = " ".join(x for x in ((d.get("vendor") or "").strip(), (d.get("model") or "").strip()) if x) or tr("unknown model")
    return {
        "path": d["path"], "name": d["name"], "size": int(d.get("size") or 0), "model": model,
        "tran": d.get("tran") or "", "content": contents(d),
        "ident": [d.get(k) for k in ("serial", "wwn", "ptuuid")],  # tells two equal disks apart
    }


def contents(d):
    lines = []
    for c in d.get("children") or []:
        for n in _walk(c):
            what = n.get("fstype") or tr("no file system")
            lab = n.get("label") or n.get("partlabel") or ""
            lines.append("%s  %s  %s%s" % (n["name"], human(int(n.get("size") or 0)), what, "  '%s'" % lab if lab else ""))
    if not lines and d.get("fstype"):
        lines = [tr("the whole disk holds %s%s") % (d["fstype"], "  '%s'" % d["label"] if d.get("label") else "")]
    return lines or [tr("empty (no partitions)")]


def human(n):
    for unit, div in (("TB", 1000 ** 4), ("GB", 1000 ** 3), ("MB", 1000 ** 2)):
        if n >= div:
            return "%s %s" % (num(n / div), unit) if n < 100 * div else "%d %s" % (n // div, unit)
    return "%d kB" % (n // 1000)


def disk_label(d):
    usb = "  (USB)" if d.get("tran") == "usb" else ""
    room = 66 - 21 - len(usb)
    model = d["model"] if len(d["model"]) <= room else d["model"][:room - 3] + "..."
    return "%-9s %9s  %s%s" % (d["name"], human(d["size"]), model, usb)
