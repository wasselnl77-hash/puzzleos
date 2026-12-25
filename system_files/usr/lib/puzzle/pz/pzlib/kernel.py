"""The checks of a kernel of one's own (I0601 to I0607): one copy, used by pzck on the console (puzzlelib/kernelck.py)
and by pzup before it names a built image. It only reads and judges. Handbook: kernel-by-hand.md."""
import base64
import gzip
import lzma
import os
import re
import struct

from . import consts as C

PAGE = "ref-kernel-by-hand.md"
TITLES = {
    "I0601": "the image holds more than one kernel",
    "I0602": "a kernel is without its modules",
    "I0603": "the kernel was built without something this system starts with",
    "I0604": "the kernel is not signed and Secure Boot is on",
    "I0605": "this computer does not trust the signature of the kernel",
    "I0606": "modules of the kernel are not signed and Secure Boot is on",
    "I0607": "a private signing key is inside the image",
}
CONTEXT = "/etc/puzzle/hand"
EFIVARS = "/sys/firmware/efi/efivars/"
SECUREBOOT = "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
ENROLLED = ("MokListRT-605dab50-e046-4300-abb6-3dd810dd8b23", "db-d719b2cb-3d3a-4596-a3bc-dad00e67656f")
WAITING = "MokNew-605dab50-e046-4300-abb6-3dd810dd8b23"
X509 = bytes.fromhex("a159c0a5e494a74a87b5ab155c2bf072")
MODSIG = b"~Module signature appended~\n"
FEDORA = re.compile(r"\.fc\d+")
KEYNAMES = (".key", ".pem", ".priv", ".pk8")
SAMPLE = 12


def raw(path, limit=256 << 20):
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            return None
        with open(path, "rb") as f:
            return f.read(limit)
    except OSError:
        return None


def text(path, limit=8 << 20):
    data = raw(path, limit)
    return None if data is None else data.decode("utf-8", "replace")


def listed(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def versions(root):
    base = root + "/usr/lib/modules"
    return [x for x in listed(base) if os.path.isdir(os.path.join(base, x))]


def foreign(root):
    """Anything but exactly one kernel of Fedora's."""
    found = versions(root)
    return len(found) > 1 or any(not FEDORA.search(k) for k in found)


# ---------------------------------------------------------------- the kernel file and the firmware
def pe_signature(data):
    """The certificate table of a PE file: b"" if it has none, None if this is no PE file."""
    try:
        if data[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", data, 0x3c)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return None
        opt = pe + 24
        dirs = {0x10b: 96, 0x20b: 112}[struct.unpack_from("<H", data, opt)[0]]
        if struct.unpack_from("<I", data, opt + dirs - 4)[0] < 5:
            return b""
        at, size = struct.unpack_from("<II", data, opt + dirs + 32)
    except (struct.error, KeyError):
        return None
    return data[at:at + size] if at and size > 8 else b""


def certificates(data):
    """The DER certificates of an EFI variable (4 bytes of attributes, then signature lists)."""
    out, i = [], 4
    while i + 28 <= len(data):
        total, header, size = struct.unpack_from("<III", data, i + 16)
        if total < 28 or i + total > len(data) or size <= 16:
            break
        if data[i:i + 16] == X509:
            for p in range(i + 28 + header, i + total - size + 1, size):
                out.append(data[p + 16:p + size])
        i += total
    return out


def secure_boot(efivars):
    d = raw(efivars + SECUREBOOT, 16)
    return bool(d) and len(d) >= 5 and d[4] == 1


# ---------------------------------------------------------------- configuration and modules
def config_of(root, k):
    conf = text("%s/usr/lib/modules/%s/config" % (root, k))
    return None if conf is None else dict(re.findall(r"^CONFIG_(\w+)=(.*)$", conf, re.M))


def needed(fstype, encrypted, disk):
    out = ["EFI_STUB", "EFIVAR_FS", "BLK_DEV_INITRD", "RD_ZSTD", "DEVTMPFS", "TMPFS", "CGROUPS", "EXT4_FS", "VFAT_FS",
           "EROFS_FS", "OVERLAY_FS", "SECURITY_SELINUX"]
    if fstype == "btrfs":
        out.append("BTRFS_FS")
    if encrypted:
        out += ["BLK_DEV_DM", "DM_CRYPT", "CRYPTO_XTS", "CRYPTO_AES"]
    for start, symbol in (("nvme", "BLK_DEV_NVME"), ("sd", "BLK_DEV_SD"), ("vd", "VIRTIO_BLK"), ("mmcblk", "MMC_BLOCK")):
        if disk.startswith(start):
            out.append(symbol)
    return out


def modules_missing(root, k):
    base = "%s/usr/lib/modules/%s/" % (root, k)
    dep = text(base + "modules.dep")
    if dep is None:
        return "no modules.dep"
    names = [l.split(":")[0] for l in dep.splitlines() if ":" in l]
    if not names:
        conf = config_of(root, k)
        return "modules.dep lists nothing" if conf is None or "m" in conf.values() else None
    gone = [n for n in names if not os.path.isfile(base + n)]
    if gone:
        return "%d of %d modules in modules.dep are not there, the first: %s" % (len(gone), len(names), gone[0])
    return None


def unpacked(path):
    data = raw(path)
    if data is None:
        return None
    try:
        if path.endswith(".xz"):
            return lzma.decompress(data)
        if path.endswith(".gz"):
            return gzip.decompress(data)
        if path.endswith(".zst"):
            from compression import zstd
            return zstd.decompress(data)
    except ImportError:
        return None
    except Exception:
        return b""
    return data


def unsigned_modules(root, k):
    all_ = sorted(os.path.join(d, n) for d, _, files in os.walk("%s/usr/lib/modules/%s" % (root, k)) for n in files
                  if n.endswith((".ko", ".ko.xz", ".ko.gz", ".ko.zst")))
    out = []
    for p in all_[::max(1, len(all_) // SAMPLE)]:
        data = unpacked(p)
        if data is not None and not data.endswith(MODSIG):
            out.append(os.path.basename(p))
    return out


# ---------------------------------------------------------------- private keys
def _der(data, i):
    tag, n, i = data[i], data[i + 1], i + 2
    if n & 0x80:
        n, i = int.from_bytes(data[i:i + (n & 0x7f)], "big"), i + (n & 0x7f)
    return tag, i, i + n


def rsa_modulus(pem):
    """The encoded modulus of an unencrypted RSA private key (PKCS#1 or PKCS#8); its certificate holds the same bytes."""
    m = re.search(rb"-----BEGIN (RSA )?PRIVATE KEY-----([A-Za-z0-9+/=\s]+)-----END", pem)
    if not m:
        return None
    try:
        data = base64.b64decode(m.group(2))
        _, i, _ = _der(data, 0)
        _, _, i = _der(data, i)                 # version
        tag, _, end = _der(data, i)
        if tag == 0x30:                         # PKCS#8: the algorithm, then the key inside an OCTET STRING
            _, octets, _ = _der(data, end)
            _, i, _ = _der(data, octets)
            _, _, i = _der(data, i)
            tag, _, end = _der(data, i)
        return data[i:end] if tag == 2 and 128 <= end - i <= len(data) - i else None
    except (ValueError, IndexError):
        return None


def private_keys(root, context):
    """[(path as the system names it, bytes, beside the Containerfile)] of the files that hold a private key."""
    out = []

    def look(p, shown, beside):
        try:
            if os.path.getsize(p) > 65536:
                return
        except OSError:
            return
        data = raw(p, 65536) or b""
        if re.search(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----", data):
            out.append((shown, data, beside))

    for d, dirs, files in os.walk(context):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(d, n)
            look(p, CONTEXT + p[len(context):], True)
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if os.path.join(d, x) != context)
        for n in sorted(files):
            if n.endswith(KEYNAMES):
                p = os.path.join(d, n)
                look(p, p[len(root):], False)
    return out


# ---------------------------------------------------------------- the verdict
def check(root, efivars, facts, context):
    """(findings, waiting). root: the files of the system to be judged. facts: (file system, encrypted, disk) it runs
    on. context: the folder of its Containerfile. findings: [(code, place below root, [notes])]. waiting: the kernel's
    certificate is only in MokNew."""
    found = versions(root)
    kernels = [k for k in found if os.path.isfile("%s/usr/lib/modules/%s/vmlinuz" % (root, k))]
    out, signatures, waiting = [], [], False
    if len(found) > 1:
        out.append(("I0601", "/usr/lib/modules", ["directories: " + " ".join(found)]))
    secure = secure_boot(efivars)
    enrolled = [c for v in ENROLLED for c in certificates(raw(efivars + v, 4 << 20) or b"")]
    new = certificates(raw(efivars + WAITING, 4 << 20) or b"")
    for k in kernels:
        where = "/usr/lib/modules/" + k
        own = not FEDORA.search(k)
        missing = modules_missing(root, k)
        if missing:
            out.append(("I0602", where, [missing]))
        sig = pe_signature(raw(root + where + "/vmlinuz") or b"")
        if sig:
            signatures.append(sig)
        if secure and not sig:
            out.append(("I0604", where + "/vmlinuz", ["no certificate table in the file"]))
        if not own:
            continue
        conf = config_of(root, k)
        if conf is None:
            out.append(("I0603", where, ["there is no file named config, so this cannot be judged"]))
        else:
            off = [s for s in needed(*facts) if conf.get(s) not in ("y", "m")]
            if off:
                out.append(("I0603", where + "/config", ["not set: " + " ".join("CONFIG_" + s for s in off)]))
        if not secure:
            continue
        if sig and (enrolled or new) and not any(c in sig for c in enrolled):
            if any(c in sig for c in new):
                waiting = True
            else:
                out.append(("I0605", where + "/vmlinuz", ["no certificate of the signature is in MokListRT, MokNew or db"]))
        unsigned = unsigned_modules(root, k)
        if unsigned:
            out.append(("I0606", where, ["without a signature, for example: " + " ".join(unsigned[:4])]))
    bad = []
    for name, data, beside in private_keys(root, context):
        modulus = None if beside else rsa_modulus(data)
        if beside:
            bad.append(name + " (beside the Containerfile)")
        elif modulus and any(modulus in s for s in signatures):
            bad.append(name + " (the key that signed the kernel)")
    if bad:
        out.append(("I0607", bad[0].split(" (")[0], bad[:4]))
    return out, waiting


# ---------------------------------------------------------------- the installed system (pzup)
def running(host):
    """(file system, encrypted, disk or partition) below the running system."""
    r = host.run([C.FINDMNT, "-n", "-o", "FSTYPE,SOURCE", "/sysroot"])
    f = r.out.split() if r.rc == 0 else []
    if len(f) != 2:
        return None, False, ""
    name, encrypted = os.path.basename(f[1].split("[")[0]), False
    blocks = host.path("/sys/class/block")
    for _ in range(4):                  # down through device mapper layers
        dm = next((n for n in listed(blocks) if n == name or (text("%s/%s/dm/name" % (blocks, n)) or "").strip() == name), None)
        below = listed("%s/%s/slaves" % (blocks, dm)) if dm else []
        if not below:
            break
        encrypted = encrypted or (text("%s/%s/dm/uuid" % (blocks, dm)) or "").startswith("CRYPT-")
        name = below[0]
    return f[0], encrypted, name


def judge(host, iid, say):
    """What the kernel of a built image fails with, as [code]; [] without a word for Fedora's kernel."""
    r = host.run([C.PODMAN, "image", "mount", iid])
    root = r.out.strip()
    if r.rc != 0 or not os.path.isabs(root):
        say("  [FAILED] podman could not mount the built image, so its kernel was not looked at")
        return ["not looked at"]
    try:
        if not foreign(root):
            return []
        say("checking the kernel: it is not Fedora's")
        findings, waiting = check(root, host.path(EFIVARS), running(host), host.path(CONTEXT))
    finally:
        host.run([C.PODMAN, "image", "unmount", iid])
    for code, where, notes in findings:
        say("pzup: error[%s]: %s\n  --> %s\n   |" % (code, TITLES[code], where))
        for n in notes:
            say("   = note: " + n)
    if findings:
        say("each code is explained in the handbook page " + PAGE)
    else:
        say("  [ok] the kernel")
    if waiting:
        say("note: the key of this kernel is only waiting in MokNew. Confirm it in MokManager at the next start, or the "
            "new kernel does not start.")
    return sorted({code for code, _, _ in findings})
