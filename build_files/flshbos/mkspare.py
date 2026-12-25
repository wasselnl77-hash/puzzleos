#!/usr/bin/python3
"""Builds the spare piece from the packages of the running (image being built) system: the image's own kernel and one
initramfs that holds everything. No dracut, no systemd, no shell but flsh. SPDX-License-Identifier: Apache-2.0"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

# what goes in, and why
PROGRAMS = {
    "python3": "process 1 and Unstick's own code",
    "cryptsetup": "unlock LUKS", "kmod": "load drivers", "mount": "mount", "umount": "unmount",
    "blkid": "find the disks without udev", "btrfs": "snapshots for unstick, repairs", "loadkeys": "keyboard layout",
    "setfont": "console font", "ostree": "list versions, change which one starts", "setfiles": "SELinux labels",
    "grub2-editenv": "the count of failed starts", "gzip": "kbd reads packed keymaps with it",
}
TOOLS = ("ls cat cp mv rm mkdir rmdir ln chmod chown df du head tail wc sort date id touch sync stat find grep sed "
         "less dmesg lsblk findmnt uname sleep").split()
EDITORS = ("nano", "vi")
LIBS = ("libcrypt.so.2", "libgcc_s.so.1")
PY_SKIP_DIRS = {"test", "tests", "idlelib", "idle_test", "tkinter", "turtledemo", "ensurepip", "pydoc_data", "venv",
                "__pycache__", "site-packages", "sqlite3", "unittest", "lib2to3", "multiprocessing", "asyncio", "xmlrpc",
                "wsgiref", "http", "xml", "dbm", "curses", "email", "html", "_pyrepl", "tomllib", "profiling"}
PY_SKIP_DYN = re.compile(r"(_test|xx|_tkinter|_sqlite3|_curses|_dbm|_gdbm|_codecs_|_multibytecodec|_ssl|readline)")
OURS = {"flshbos": ("auth.py", "disk.py", "outside.py", "spare.py"),
        "unstick": ("boot.py", "cli.py", "core.py", "fsafe.py", "kinds.py"), "put": ("putlib.py",)}
MODULES = (r"drivers/(ata|nvme/host|nvme/common|hid|mmc/core|mmc/host|virtio|hv|mfd/intel-lpss|pinctrl)",
           r"drivers/usb/(common|core|host|storage)/", r"drivers/i2c/(i2c-core|busses/i2c-(designware|i801|piix4))",
           r"drivers/scsi/(sd_mod|scsi_common|virtio_scsi|vmw_pvscsi|hv_storvsc|libsas|scsi_transport_sas)",
           r"drivers/pci/controller/vmd", r"drivers/block/virtio_blk", r"drivers/md/(dm-mod|dm-crypt)",
           r"drivers/gpu/drm/(tiny|sysfb)/(simpledrm|efidrm|vesadrm)", r"drivers/input/(serio|keyboard/atkbd)",
           r"fs/(btrfs|ext4|fat|jbd2|mbcache|efivarfs|nls/nls_(cp437|iso8859-1|ascii|utf8))", r"crypto/",
           r"arch/x86/crypto/", r"lib/")
SKIP_MODULES = re.compile(r"(^|/)(tests?|.*[_-](test|kunit)[^/]*\.ko|hid-sensor|hid-wiimote|hid-playstation|hid-nintendo)")
NEEDED = ("nvme", "ahci", "sd_mod", "usb_storage", "uas", "xhci_pci", "ehci_pci", "usbhid", "hid_generic", "btrfs",
          "ext4", "vfat", "dm_crypt", "xts", "virtio_blk", "simpledrm")
LIMIT = 160 << 20


def fail(text):
    sys.exit("mkspare: " + text)


class Stage:
    def __init__(self, root, top):
        self.root, self.top, self.done = root.rstrip("/"), top, set()
        for d in ("usr/bin", "usr/lib64", "usr/lib", "etc", "proc", "sys", "dev", "run", "tmp", "mnt", "root"):
            os.makedirs(os.path.join(top, d), exist_ok=True)
        for name, to in (("bin", "usr/bin"), ("sbin", "usr/bin"), ("lib", "usr/lib"), ("lib64", "usr/lib64"),
                         ("usr/sbin", "bin")):
            os.symlink(to, os.path.join(top, name))

    def src(self, path):
        return self.root + path

    def put(self, source, dest, mode=0o644):
        target = os.path.join(self.top, dest.lstrip("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        os.chmod(target, mode)

    def text(self, dest, data):
        with open(os.path.join(self.top, dest), "w", encoding="utf-8") as f:
            f.write(data)
        os.chmod(f.name, 0o644)

    def which(self, name):
        for d in ("/usr/bin/", "/usr/sbin/"):
            if os.path.isfile(self.src(d + name)):
                return self.src(d + name)
        return None

    def libraries(self, path):
        """Copies what ldd says path needs. All of them go to /usr/lib64 under the name they are asked for."""
        r = subprocess.run(["ldd", path], capture_output=True, text=True)
        if "not found" in r.stdout:
            fail("%s: a library is missing:\n%s" % (path, r.stdout))
        for m in re.finditer(r"^\s*(?:(\S+) => )?(/\S+) \(0x", r.stdout, re.M):
            name = os.path.basename(m.group(1) or m.group(2))
            if name not in self.done:
                self.done.add(name)
                self.put(os.path.realpath(m.group(2)), "usr/lib64/" + name, 0o755)

    def program(self, path, name=None):
        self.put(os.path.realpath(path), "usr/bin/" + (name or os.path.basename(path)), 0o755)
        self.libraries(os.path.realpath(path))

    def copytree(self, path, skip=lambda rel: False):
        base = self.src(path)
        if not os.path.isdir(base):
            fail("missing: " + path)
        for dp, dirs, files in os.walk(base):
            rel = os.path.relpath(dp, base)
            dirs[:] = [d for d in dirs if not skip(os.path.normpath(os.path.join(rel, d)))]
            for n in files + [d for d in dirs if os.path.islink(os.path.join(dp, d))]:
                p = os.path.join(dp, n)
                dest = os.path.join(self.top, path.lstrip("/"), os.path.normpath(os.path.join(rel, n)))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                if os.path.islink(p):
                    os.symlink(os.readlink(p), dest)
                elif not skip(os.path.normpath(os.path.join(rel, n))):
                    self.put(p, os.path.relpath(dest, self.top))


def python(stage):
    exe = stage.which("python3") or fail("no python3")
    version = re.search(r"python(3\.\d+)$", os.path.realpath(exe)) or fail("cannot tell the python version")
    lib = "/usr/lib64/python" + version.group(1)
    if not os.path.isdir(stage.src(lib + "/encodings")):
        lib = "/usr/lib/python" + version.group(1)
    stage.copytree(lib, lambda rel: os.path.basename(rel) in PY_SKIP_DIRS or os.path.basename(rel).startswith("config-")
                   or rel.startswith("lib-dynload/") and bool(PY_SKIP_DYN.search(rel)))
    dyn = os.path.join(stage.top, lib.lstrip("/"), "lib-dynload")
    for n in os.listdir(dyn):
        stage.libraries(os.path.join(stage.src(lib), "lib-dynload", n))


def modules(stage, kver):
    base = stage.src("/usr/lib/modules/%s" % kver)
    with open(base + "/modules.dep", encoding="utf-8") as f:
        dep = {line.split(":")[0]: line.split(":")[1].split() for line in f.read().splitlines() if ":" in line}

    def name(path):
        return os.path.basename(path).split(".ko")[0].replace("-", "_")
    by_name = {name(p): p for p in dep}
    soft = {}
    if os.path.exists(base + "/modules.softdep"):
        with open(base + "/modules.softdep", encoding="utf-8") as f:
            for w in (line.split() for line in f):
                if len(w) > 2 and w[0] == "softdep":
                    soft[w[1].replace("-", "_")] = [x.replace("-", "_") for x in w[2:] if not x.endswith(":")]
    pattern = re.compile(r"^kernel/(%s)" % "|".join(MODULES))
    todo = [p for p in dep if pattern.match(p) and not SKIP_MODULES.search(p)]
    seen = set()
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo += dep.get(p, []) + [by_name[x] for x in soft.get(name(p), []) if x in by_name]
    for p in sorted(seen):
        stage.put(base + "/" + p, "usr/lib/modules/%s/%s" % (kver, p))
    builtin = set()
    for n in ("modules.order", "modules.builtin", "modules.builtin.modinfo"):
        if os.path.exists(base + "/" + n):
            stage.put(base + "/" + n, "usr/lib/modules/%s/%s" % (kver, n))
    with open(base + "/modules.builtin", encoding="utf-8") as f:
        builtin = {name(p) for p in f.read().split()}
    have = builtin | {name(p) for p in seen}
    missing = [n for n in NEEDED if n not in have]
    if missing:
        fail("drivers that are needed are not there: " + ", ".join(missing))
    if subprocess.run(["depmod", "-b", stage.top, kver]).returncode != 0:
        fail("depmod failed")


def fill(stage, kver, lib, flsh, wrapper, label):
    for n in PROGRAMS:
        if n != "python3":
            stage.program(stage.which(n) or fail("missing program: " + n))
    stage.program(os.path.realpath(stage.which("python3") or fail("no python3")), "python3")
    os.symlink("kmod", stage.top + "/usr/bin/modprobe")
    for n in TOOLS:
        stage.program(stage.which(n) or fail("missing program: " + n), n)
    editor = next((n for n in EDITORS if stage.which(n)), None) or fail("no editor")
    stage.program(stage.which(editor), editor)
    stage.program(flsh, "flsh")
    stage.program(wrapper, "spare-root")
    os.chmod(stage.top + "/usr/bin/spare-root", 0o4755)
    for n in LIBS:
        p = stage.src("/usr/lib64/" + n)
        if not os.path.exists(p):
            fail("missing library " + n)
        stage.put(os.path.realpath(p), "usr/lib64/" + n, 0o755)
        stage.libraries(os.path.realpath(p))
    python(stage)
    modules(stage, kver)
    for part, names in OURS.items():
        for n in names:
            stage.put("%s/%s/%s" % (lib, part, n), "usr/lib/%s/%s" % (part, n))
    stage.put(lib + "/flshbos/init.py", "init", 0o755)
    stage.put(lib + "/flshbos/flshrc", "etc/flshrc")
    stage.put(lib + "/flshbos/help.txt", "usr/lib/flshbos/help.txt")
    stage.copytree("/usr/lib/kbd/keymaps")
    font = next((f for f in ("eurlatgr.psfu.gz",) if os.path.exists(stage.src("/usr/lib/kbd/consolefonts/" + f))), None)
    stage.put(stage.src("/usr/lib/kbd/consolefonts/" + (font or fail("no console font"))),
              "usr/lib/kbd/consolefonts/" + font)
    if os.path.isdir(stage.src("/usr/lib/locale/C.utf8")):
        stage.copytree("/usr/lib/locale/C.utf8")
    for t in ("l/linux", "v/vt100", "x/xterm"):
        p = stage.src("/usr/share/terminfo/" + t)
        if os.path.exists(p):
            stage.put(os.path.realpath(p), "usr/share/terminfo/" + t)
    stage.text("etc/passwd", "root:x:0:0:root:/root:/usr/bin/flsh\n")
    stage.text("etc/group", "root:x:0:\n")
    stage.text("etc/nsswitch.conf", "passwd: files\ngroup: files\nshadow: files\n")
    stage.text("etc/flshbos-version", label + "\n")


def cpio(top, out, mtime):
    """newc, everything owned by root, plus the device nodes process 1 needs before devtmpfs."""
    def header(ino, mode, nlink, size, major, minor, name):
        fields = (ino, mode, 0, 0, nlink, mtime, size, 0, 0, major, minor, len(name) + 1, 0)
        head = b"070701" + b"".join(b"%08X" % f for f in fields) + name.encode() + b"\0"
        return head + b"\0" * (-len(head) % 4)

    paths = []
    for dp, dirs, files in os.walk(top):
        paths += [os.path.relpath(os.path.join(dp, n), top) for n in dirs + files]
    ino = 1
    for rel in sorted(paths):
        st = os.lstat(os.path.join(top, rel))
        if stat.S_ISLNK(st.st_mode):
            data, mode = os.readlink(os.path.join(top, rel)).encode(), 0o120777
        elif stat.S_ISDIR(st.st_mode):
            data, mode = b"", 0o041777 if rel == "tmp" else 0o040755
        else:
            with open(os.path.join(top, rel), "rb") as f:
                data = f.read()
            mode = 0o100000 | stat.S_IMODE(st.st_mode)
        out.write(header(ino, mode, 2 if stat.S_ISDIR(st.st_mode) else 1, len(data), 0, 0, rel))
        out.write(data + b"\0" * (-len(data) % 4))
        ino += 1
    for name, major, minor, mode in (("dev/console", 5, 1, 0o020600), ("dev/null", 1, 3, 0o020666),
                                     ("dev/kmsg", 1, 11, 0o020644)):
        out.write(header(ino, mode, 1, 0, major, minor, name))
        ino += 1
    out.write(header(0, 0, 1, 0, 0, 0, "TRAILER!!!"))


def measure(top):
    parts = {}
    for dp, _, files in os.walk(top):
        for n in files:
            p = os.path.join(dp, n)
            if os.path.islink(p):
                continue
            rel = os.path.relpath(p, top)
            part = ("kernel drivers" if "/modules/" in rel else "python" if "/python3." in rel else
                    "libraries" if rel.startswith("usr/lib64") else "programs" if rel.startswith("usr/bin") else
                    "keyboard, font, locale" if "/kbd/" in rel or "/locale/" in rel else "rest")
            parts[part] = parts.get(part, 0) + os.path.getsize(p)
    return parts


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--root", default="/")
    a.add_argument("--kver")
    a.add_argument("--lib", default="/usr/lib")
    a.add_argument("--flsh", required=True)
    a.add_argument("--wrapper", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--stage", help="keep the unpacked tree in this (new) folder")
    a.add_argument("--level", default="19")
    args = a.parse_args()
    root = args.root.rstrip("/")
    kvers = [k for k in os.listdir(root + "/usr/lib/modules") if os.path.isfile(root + "/usr/lib/modules/%s/vmlinuz" % k)]
    if not args.kver and len(kvers) != 1:
        fail("say which kernel with --kver: %s" % kvers)
    kver = args.kver or kvers[0]
    built = int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())
    top = args.stage or args.out + "/.stage"
    if os.path.exists(top):
        fail("%s is already there" % top)
    stage = Stage(args.root, top)
    label = "%s, kernel %s" % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(built)), kver)
    fill(stage, kver, args.lib, args.flsh, args.wrapper, label)
    os.makedirs(args.out, exist_ok=True)
    raw = args.out + "/initramfs.cpio"
    with open(raw, "wb") as f:
        cpio(top, f, built)
    unpacked = os.path.getsize(raw)
    subprocess.run(["zstd", "-q", "-f", "--rm", "-T2", "-" + args.level, raw, "-o", args.out + "/initramfs.img"],
                   check=True)
    shutil.copyfile(root + "/usr/lib/modules/%s/vmlinuz" % kver, args.out + "/vmlinuz")
    files = {}
    for n in ("vmlinuz", "initramfs.img"):
        os.chmod(args.out + "/" + n, 0o644)
        with open(args.out + "/" + n, "rb") as f:
            files[n] = {"size": os.path.getsize(args.out + "/" + n), "sha256": hashlib.sha256(f.read()).hexdigest()}
    with open(args.out + "/version.json", "w", encoding="utf-8") as f:
        json.dump({"built": built, "kernel": kver, "files": files}, f)
    for part, size in sorted(measure(top).items(), key=lambda x: -x[1]):
        print("mkspare: %-24s %6.1f MB unpacked" % (part, size / 1e6))
    total = sum(x["size"] for x in files.values())
    print("mkspare: kernel %.1f MB, initramfs %.1f MB (unpacked %.1f MB), together %.1f MB"
          % (files["vmlinuz"]["size"] / 1e6, files["initramfs.img"]["size"] / 1e6, unpacked / 1e6, total / 1e6))
    if not args.stage:
        shutil.rmtree(top)
    if total > LIMIT:
        fail("too big for /boot: %d MB" % (total >> 20))


if __name__ == "__main__":
    main()
