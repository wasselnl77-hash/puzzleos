"""A kernel that passes every check of kernelck.py, for the test worlds. SPDX-License-Identifier: Apache-2.0"""
import os
import struct

SYMBOLS = ("EFI_STUB EFIVAR_FS BLK_DEV_INITRD RD_ZSTD DEVTMPFS TMPFS CGROUPS EXT4_FS VFAT_FS EROFS_FS OVERLAY_FS "
           "SECURITY_SELINUX BTRFS_FS BLK_DEV_DM DM_CRYPT CRYPTO_XTS CRYPTO_AES VIRTIO_BLK").split()
SIGNED = b"module" + b"~Module signature appended~\n"


def write(base, rel, data):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data.encode() if isinstance(data, str) else data)
    os.chmod(p, 0o644)
    d = os.path.dirname(p)
    while d != base and d.startswith(base):
        os.chmod(d, 0o755)
        d = os.path.dirname(d)
    return p


def config(symbols=SYMBOLS, value="y"):
    return "".join("CONFIG_%s=%s\n" % (s, value) for s in symbols)


def pe(signature=b""):
    """The smallest PE32+ file that the certificate table can be read from."""
    head = bytearray(0x200)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3c, 0x40)
    head[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", head, 0x58, 0x20b)
    struct.pack_into("<I", head, 0x58 + 108, 16)
    if signature:
        blob = struct.pack("<IHH", 8 + len(signature), 0x200, 2) + signature
        struct.pack_into("<II", head, 0x58 + 144, len(head), len(blob))
        return bytes(head) + blob
    return bytes(head)


def stock_kernel(dep, version, vmlinuz=None):
    base = "usr/lib/modules/%s/" % version
    if vmlinuz is not None:
        write(dep, base + "vmlinuz", vmlinuz)
    write(dep, base + "modules.dep", "kernel/a.ko:\n")
    write(dep, base + "kernel/a.ko", SIGNED)
    write(dep, base + "config", config())
