"""The manual installation: pzdd, pzroot, pzkey, pzarg, pzck, pzseal, lsdk, wlctl. See docs/INSTALL-SPEC.md.

Every step does what its name says on the real target; nothing here pretends. All system access goes through Env, so
tests can play the machine (a directory for the files, a fake runner for the programs)."""
import base64
import getpass
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import disks, engine, wifi
from .icodes import Diag, render
from .wrap import fit

RUN_DIR = "/run/puzzle"
STORAGE = "/var/lib/containers"
TMP = STORAGE + "/pz-tmp"
IMAGE_TAG = "localhost/puzzleos-custom:current"
OFFICIAL_KEY_RULE = "ghcr.io/wasselnl77-hash/puzzleos:latest"
SEAL_WINDOW = 300
DEFAULT_TARGET = "/mnt"
PZ_LIB = "/usr/lib/puzzle/pz"
MODE_FILE = RUN_DIR + "/mode"          # `puzzle install manual` (mode.py); /run is empty again after a restart
# in that mode these would do a step that is yours
REFUSED = {"pzdd": "I0103", "pzroot": "I0105", "pzarg": "I0107", "wlctl": "I0108"}
STATEROOT = "ostree/deploy/default"
POLICY = "etc/selinux/targeted/contexts/files/file_contexts"
ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
ESP_DROPIN = "etc/systemd/system/bootloader-update.service.d/50-puzzle-own-esp.conf"
# services that are never turned off: without them nothing starts, or nobody can log in
KEEP_PREFIX = ("systemd-", "dbus", "getty", "autovt", "kmsconvt@", "console-getty", "serial-getty", "ostree-", "plymouth", "auditd",
               "selinux-", "emergency", "rescue", "reboot", "poweroff", "halt", "kexec", "sysinit", "basic", "default",
               "bootloader-update.")   # or the boot loader on the EFI partition never gets its fixes
SAFE_ARG = re.compile(r"[A-Za-z0-9=_.,:/@+\[\]-]{1,200}")


class Env:
    """The machine. root = a directory that plays the console's file system (tests only)."""

    def __init__(self, root="", runner=None, boottime=None, out=None, err=None, inp=None, is_root=None, by_ai=False):
        self.root = root
        self.by_ai = by_ai
        self.runner = runner or engine.RealRunner(engine.LOGFILE if not root and os.geteuid() == 0 else None)
        self._boottime = boottime
        self.out, self.err, self.inp = out or sys.stdout, err or sys.stderr, inp or sys.stdin
        self.is_root = (os.geteuid() == 0) if is_root is None else is_root
        self.namespaces = 0

    @classmethod
    def from_env(cls):
        root = os.environ.get("PUZZLE_TEST_ROOT", "") if os.geteuid() != 0 else ""
        # set by the helper (guard.py) from who asked it; only root can start pzseal, so the agent cannot set it
        return cls(root=root, by_ai=os.environ.get("PUZZLE_BY_AI") == "1")

    def p(self, path):
        return self.root + path

    def run(self, argv, stdin=None, stream=False, secret=False):
        step = engine.Step("run", list(argv), stdin=stdin, secret=secret)
        return self.runner.run(step, (lambda l: self.say(l)) if stream else None)

    def private_namespace(self):
        self.namespaces += 1
        if self.root:
            return True
        try:
            os.unshare(os.CLONE_NEWNS)
        except (AttributeError, OSError):
            return False
        return self.run(["mount", "--make-rprivate", "/"])[0] == 0

    def boottime(self):
        return self._boottime() if self._boottime else time.clock_gettime(time.CLOCK_BOOTTIME)

    def say(self, s="", command=False):
        self.out.write(fit(s, self.out, command) + "\n")
        self.out.flush()

    def ask(self, prompt):
        self.out.write(fit(prompt, self.out))
        self.out.flush()
        return self.inp.readline().rstrip("\n")


# ---------------------------------------------------------------- reading the machine
def read(path, limit=1 << 20):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return None


def write_atomic(path, text, mode=0o644):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".pz-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def mount_of(env, path):
    """The findmnt record of a mount point, or None if path is not one."""
    rc, out = env.run(["findmnt", "-J", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,UUID", "-M", path])
    if rc != 0:
        return None
    try:
        fs = json.loads(out)["filesystems"][0]
    except (ValueError, KeyError, IndexError):
        return None
    src = fs.get("source") or ""
    fs["device"] = src.split("[")[0]
    m = re.search(r"(?:^|,)subvol=/?([^,]*)", fs.get("options") or "")
    fs["subvol"] = m.group(1) if m and m.group(1) else None
    return fs


def blkid(env, dev):
    rc, out = env.run(["blkid", "-s", "UUID", "-o", "value", dev])
    return out.strip() if rc == 0 and out.strip() else None


def blkid_uuid_exists(env, uuid):
    rc, out = env.run(["blkid", "-U", uuid])
    return rc == 0 and bool(out.strip())


class Target:
    pass


def probe(env, path, prog):
    """Facts about the mounted target; raises I0111 if path is not a mount point."""
    fs = mount_of(env, path)
    if not fs:
        raise Diag("I0111", loc=path, notes=["findmnt -M %s: not a mount point" % path])
    t = Target()
    t.path, t.fs = path, fs
    t.dev, t.fstype, t.uuid, t.subvol = fs["device"], fs.get("fstype"), fs.get("uuid"), fs["subvol"]
    t.luks = None
    if t.dev.startswith("/dev/mapper/"):
        rc, out = env.run(["cryptsetup", "status", os.path.basename(t.dev)])
        m = re.search(r"^\s*device:\s+(\S+)", out, re.M) if rc == 0 else None
        if m:
            t.luks = {"name": os.path.basename(t.dev), "dev": m.group(1), "uuid": blkid(env, m.group(1))}
    return t


def deployment(path):
    found = sorted(glob.glob(os.path.join(path, STATEROOT, "deploy", "*.[0-9]")))
    if len(found) != 1:
        return None
    base = os.path.basename(found[0])
    return {"dir": found[0], "csum": base.rsplit(".", 1)[0], "serial": base.rsplit(".", 1)[1],
            "var": os.path.join(path, STATEROOT, "var")}


def need_deploy(path):
    d = deployment(path)
    if not d:
        raise Diag("I0140", loc=os.path.join(path, STATEROOT, "deploy"),
                   notes=["expected exactly one deployment directory named CHECKSUM.N"])
    return d


def need_root(env):
    if not env.is_root:
        raise Diag("I0002", notes=["effective uid is not 0"])


def bls_entries(path):
    out = []
    for f in sorted(glob.glob(os.path.join(path, "boot/loader/entries/*.conf"))):
        text = read(f) or ""
        kv = {}
        for line in text.splitlines():
            k, _, v = line.partition(" ")
            if k and not line.startswith("#"):
                kv[k] = v.strip()
        out.append((f, kv))
    return out


def entry_for(path, dep):
    """(file, fields) of the boot entry whose ostree= argument names this deployment, or None."""
    for f, kv in bls_entries(path):
        m = re.search(r"(?:^|\s)ostree=(\S+)", kv.get("options", ""))
        if m and os.path.realpath(path + m.group(1)) == os.path.realpath(dep["dir"]):
            return f, kv
    return None


# ---------------------------------------------------------------- the kernel command line
def tokens_of(line):
    return line.split()


def key_of(tok):
    return tok.split("=", 1)[0]


def check_cmdline(env, t, tokens, loc):
    """None, or the I0217 diagnostic: does this command line find the root file system of the target?"""
    line = " ".join(tokens)
    notes = []

    def bad(mark, label, *more):
        return Diag("I0217", loc=loc, snippet=[(line, mark, label)], notes=list(more) or notes)
    roots = [x for x in tokens if x.startswith("root=")]
    if len(roots) != 1:
        return bad("", "", "root= appears %d times, expected once" % len(roots))
    r = roots[0]
    if r.startswith("root=UUID="):
        if r[10:].lower() != (t.uuid or "").lower():
            return bad(r, "expected `root=UUID=%s`" % t.uuid, "blkid: the file system mounted at %s has UUID %s" % (t.path, t.uuid))
    elif r.startswith("root=/dev/"):
        if os.path.realpath(r[5:]) != os.path.realpath(t.dev):
            return bad(r, "expected `root=%s`" % t.dev)
    else:
        return bad(r, "expected `root=UUID=%s`" % t.uuid, "only UUID= and /dev/ paths are resolved")
    if "rw" not in tokens:
        ro = [x for x in tokens if x == "ro"]
        return bad(ro[0] if ro else "", "expected `rw`", "ostree remounts nothing before it needs to write")
    if t.subvol:
        flags = [x[len("rootflags="):] for x in tokens if x.startswith("rootflags=")]
        subs = [i[len("subvol="):].lstrip("/") for f in flags for i in f.split(",") if i.startswith("subvol=")]
        if t.subvol not in subs:
            return bad(flags[0] if flags else "", "expected `rootflags=subvol=%s`" % t.subvol,
                       "findmnt: %s is subvolume `%s` of %s; without it the initramfs mounts the top level and finds no /ostree"
                       % (t.path, t.subvol, t.dev))
    if t.luks:
        vals = [x.split("=", 1)[1] for x in tokens if x.startswith("rd.luks.uuid=")]
        want = {(t.luks["uuid"] or "").lower(), ("luks-%s" % t.luks["uuid"]).lower()}
        if not any(v.lower() in want for v in vals):
            return bad(next((x for x in tokens if x.startswith("rd.luks.uuid=")), ""),
                       "expected `rd.luks.uuid=%s`" % t.luks["uuid"],
                       "cryptsetup status: %s is backed by %s with UUID %s" % (t.luks["name"], t.luks["dev"], t.luks["uuid"]))
    return None


def current_options(path, dep):
    e = entry_for(path, dep)
    return (e[0], tokens_of(e[1].get("options", ""))) if e else (None, [])


# ---------------------------------------------------------------- the key
def fingerprint(pem, full=False):
    m = re.search(r"-----BEGIN PUBLIC KEY-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END PUBLIC KEY-----", pem or "")
    if not m:
        return None
    try:
        der = base64.b64decode("".join(m.group(1).split()), validate=True)
    except ValueError:
        return None
    return hashlib.sha256(der).hexdigest() if full else hashlib.sha256(der).hexdigest()[:40]


def target_key(path, dep):
    """(path of the key file, text) that the policy of the new system demands for the PuzzleOS image, or (None, None)."""
    try:
        pol = json.loads(read(os.path.join(dep["dir"], "etc/containers/policy.json")) or "")
        from . import hell
        rule = next(x for x in hell.rules(pol, OFFICIAL_KEY_RULE) if x.get("type") == "sigstoreSigned")
        kp = rule.get("keyPath") or rule["keyPaths"][0]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, StopIteration):
        return None, None
    f = os.path.join(dep["dir"], kp.lstrip("/"))
    return f, read(f)


def pzkey(env, argv):
    need_root(env)
    args = [a for a in argv]
    if not args or args[0] != "-f" or len(args) > 2:
        raise Diag("I0001", notes=["usage: pzkey -f [FINGERPRINT]"])
    typed = args[1] if len(args) == 2 else env.ask("fingerprint of the signing key: ")
    typed = re.sub(r"[\s:]", "", typed).lower()
    path = DEFAULT_TARGET
    dep = need_deploy(path)
    kfile, ktext = target_key(path, dep)
    fp = fingerprint(ktext)
    if fp and len(typed) == 64 and typed == fingerprint(ktext, True):
        typed = fp   # the whole SHA-256, as openssl prints it
    if not fp or not re.fullmatch(r"[0-9a-f]{40}", typed) or typed != fp:
        raise Diag("I0104", loc=kfile or os.path.join(dep["dir"], "etc/containers/policy.json"),
                   notes=["the typed value is not the fingerprint of the key the new system trusts"
                          if fp else "the new system names no usable key for %s" % OFFICIAL_KEY_RULE])
    ours = read(env.p("/etc/pki/containers/puzzleos.pub"))
    if fingerprint(ours) != fp:
        raise Diag("I0106", loc=kfile, notes=["console key fingerprint: %s" % fingerprint(ours), "new system key fingerprint: %s" % fp])
    os.makedirs(env.p(RUN_DIR), exist_ok=True)
    write_atomic(env.p(RUN_DIR + "/key.json"), json.dumps({"fp": fp, "sha256": hashlib.sha256(ktext.encode()).hexdigest(),
                                                           "boottime": env.boottime()}))
    env.say("pzkey: %s  %s" % (fp, os.path.basename(kfile)))
    return 0


# ---------------------------------------------------------------- pzarg
def merge_args(current, typed):
    """The typed arguments replace the current ones with the same name; ostree's own ostree= argument stays."""
    keys = {key_of(x) for x in typed}
    return [x for x in current if key_of(x) not in keys or x.startswith("ostree=")] + [x for x in typed]


def pzarg(env, argv):
    need_root(env)
    path = DEFAULT_TARGET
    if len(argv) != 1:
        raise Diag("I0001", notes=["usage: pzarg \"ARGUMENT ...\""])
    typed = tokens_of(argv[0])
    for x in typed:
        if not SAFE_ARG.fullmatch(x) or x.startswith("ostree=") or x.startswith("-"):
            raise Diag("I0001", snippet=[(argv[0], x, "")], notes=["not an argument pzarg writes"])
    t = probe(env, path, "pzarg")
    dep = need_deploy(path)
    f, cur = current_options(path, dep)
    if f is None:
        raise Diag("I0223", loc=os.path.join(path, "boot/loader/entries"),
                   notes=["no entry names ostree=...%s.%s" % (dep["csum"], dep["serial"])])
    merged = merge_args(cur, typed)
    d = check_cmdline(env, t, merged, f)
    if d:
        raise d
    text = read(f) or ""
    line = "options " + " ".join(merged)
    lines = text.split("\n")
    for i, l in enumerate(lines):
        if l.startswith("options "):
            lines[i] = line
            break
    else:
        raise Diag("I0223", loc=f, notes=["the entry has no options line"])
    mode = os.stat(f).st_mode & 0o777
    write_atomic(f, "\n".join(lines), mode)
    env.say("pzarg: %s" % " ".join(merge_args(current_options(path, dep)[1], [])))
    return 0


# ---------------------------------------------------------------- pzdd
def read_state(env):
    return load_json(env.p("/var/lib/puzzle/state.json")) or {}


def storage_checks(env):
    st = mount_of(env, STORAGE)
    if not st or st.get("fstype") not in ("btrfs", "ext4", "xfs"):
        raise Diag("I0118", loc=STORAGE, notes=["findmnt -M %s: %s" % (STORAGE, "not a mount point" if not st else "file system type " + str(st.get("fstype")))])
    return st


def services_off(env, dep):
    """Turns every enabled service off, except the few the system cannot start or be logged in to without."""
    root = "--root=" + dep["dir"]
    rc, out = env.run(["systemctl", root, "list-unit-files", "--state=enabled", "--no-legend", "--no-pager"])
    names = [l.split()[0] for l in out.splitlines() if l.split()]
    off = [n for n in names if not n.startswith(KEEP_PREFIX)]
    done = []
    for n in off:
        env.run(["systemctl", root, "disable", n])
        done.append(n)
    rc, out = env.run(["systemctl", root, "list-unit-files", "--state=enabled", "--no-legend", "--no-pager"])
    left = [l.split()[0] for l in out.splitlines() if l.split() and not l.split()[0].startswith(KEEP_PREFIX)]
    for n in left:
        env.run(["systemctl", root, "mask", n])
    return len(done), len(left)


def relabel(env, pol, root, sub, prefix=""):
    """setfiles with the policy of the NEW system. prefix = where root will be mounted, below /."""
    if not os.path.exists(pol):
        return False
    bins = sorted(glob.glob(os.path.normpath(os.path.join(os.path.dirname(pol), "../../policy/policy.*"))))
    sf = ["setfiles", "-F"] + (["-c", bins[-1]] if bins else [])
    if not prefix:
        rc, _ = env.run(sf + ["-r", root, pol, os.path.join(root, sub)])
        return rc == 0
    tmp = tempfile.mkdtemp(prefix="relabel-", dir=env.p("/run") if os.path.isdir(env.p("/run")) else None)
    at = os.path.join(tmp, prefix.lstrip("/"))
    try:
        os.makedirs(at)
        rc, _ = env.run(["mount", "--bind", root, at])
        if rc != 0:
            return False
        rc, _ = env.run(sf + ["-r", tmp, pol, os.path.join(at, sub)])
        return rc == 0
    finally:
        env.run(["umount", at])
        shutil.rmtree(tmp, ignore_errors=True)


def own_esp(env, path, device):
    """(disk, partition number, PARTUUID, is there another EFI partition) for the empty EFI partition `device`."""
    base = path + "/boot/efi"
    top = next((x for x in (os.listdir(base) if os.path.isdir(base) else []) if x.lower() == "efi"), None)
    # also files in EFI/fedora and EFI/BOOT: another Fedora starts from exactly the files that would be written
    foreign = sorted(x for x in (os.listdir(os.path.join(base, top)) if top else [])
                     if x.lower() not in ("boot", "fedora") or any(f for _, _, f in os.walk(os.path.join(base, top, x))))
    if foreign:
        raise Diag("I0125", loc=base, notes=["found: EFI/" + " EFI/".join(foreign)])
    rc, out = env.run(["lsblk", "-J", "-o", "NAME,PATH,TYPE,FSTYPE,LABEL,PARTTYPE"])
    try:
        found = json.loads(out)["blockdevices"] if rc == 0 else []
    except (ValueError, KeyError):
        found = []
    disk, others = None, False
    for d in found:
        nodes = [d] + [n for c in d.get("children") or [] for n in disks._walk(c)]
        if any(n.get("path") == device for n in nodes[1:]):
            disk = d.get("path")
        if not any(n.get("fstype") in ("iso9660", "squashfs") or n.get("label") == disks.ISO_LABEL for n in nodes):
            others |= any((n.get("parttype") or "").lower() == ESP_TYPE and n.get("path") != device for n in nodes)
    number = (read(env.p("/sys/class/block/%s/partition" % os.path.basename(device))) or "").strip()
    rc, partuuid = env.run(["blkid", "-s", "PARTUUID", "-o", "value", device])
    if not disk or not number.isdigit() or rc != 0 or not partuuid.strip():
        raise Diag("I0125", loc=base, notes=["disk, partition number or PARTUUID of %s unknown" % device])
    return disk, int(number), partuuid.strip(), others


def keep_own_esp(dep, partuuid):
    """`bootupctl update` takes the disk's first EFI partition unless ours is mounted at /boot/efi."""
    fstab = os.path.join(dep, "etc/fstab")
    write_atomic(fstab, (read(fstab) or "") + "PARTUUID=%s /boot/efi vfat umask=0077,shortname=winnt 0 0\n" % partuuid)
    p = os.path.join(dep, ESP_DROPIN)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    write_atomic(p, "[Unit]\nRequiresMountsFor=/boot/efi\nConditionPathIsMountPoint=/boot/efi\n")


def pzdd(env, argv):
    need_root(env)
    if len(argv) != 1 or not argv[0].startswith("/"):
        raise Diag("I0001", notes=["usage: pzdd TARGET"])
    path = os.path.normpath(argv[0])
    t = probe(env, path, "pzdd")
    if t.fstype != "btrfs":
        raise Diag("I0121", loc=path, notes=["findmnt: %s is %s" % (path, t.fstype)])
    b = mount_of(env, path + "/boot")
    if not b or b.get("fstype") != "ext4":
        raise Diag("I0122", loc=path + "/boot", notes=["findmnt: %s" % ("not a mount point" if not b else "file system type " + str(b.get("fstype")))])
    e = mount_of(env, path + "/boot/efi")
    if not e or e.get("fstype") != "vfat":
        raise Diag("I0123", loc=path + "/boot/efi", notes=["findmnt: %s" % ("not a mount point" if not e else "file system type " + str(e.get("fstype")))])
    s = storage_checks(env)
    if s.get("uuid") != t.uuid:
        raise Diag("I0119", loc=STORAGE, notes=["%s is on %s, %s is on %s" % (STORAGE, s.get("uuid"), path, t.uuid)])
    extra = sorted(x for x in os.listdir(path) if x not in ("lost+found", "boot"))
    extra += ["boot/" + x for x in sorted(os.listdir(path + "/boot")) if x not in ("lost+found", "efi")]
    if extra:
        raise Diag("I0124", loc=path, notes=["found: " + " ".join(extra)])
    state = read_state(env)
    built = state.get("built") or {}
    rc, _ = env.run(["podman", "image", "exists", IMAGE_TAG])
    if not built or not state.get("checked") or rc != 0:
        raise Diag("I0112", loc="/var/lib/puzzle/state.json",
                   notes=["state.json: %s" % ("no built image" if not built else "built, not checked"),
                          "podman image exists %s: exit %d" % (IMAGE_TAG, rc)])
    recipe = read(env.p("/etc/puzzle/recipe"))
    if recipe is None or recipe_digest(recipe) != built.get("recipe_sha256"):
        raise Diag("I0113", loc="/etc/puzzle/recipe", notes=["digest of the recipe differs from the one pzmk recorded"])
    if not os.path.isdir(env.p("/sys/firmware/efi")):
        raise Diag("I0126", loc="/sys/firmware/efi", notes=["no such directory"])
    disk, number, partuuid, others = own_esp(env, path, e["device"])
    os.makedirs(env.p(TMP), exist_ok=True)
    inside = ["podman", "run", "--rm", "--privileged", "--pid=host", "--net=host", "--security-opt", "label=disable",
              "-v", "/dev:/dev", "-v", STORAGE + ":" + STORAGE, "-v", path + ":/target", IMAGE_TAG]
    # gpt_auto=0: systemd would use every swap and /home on this disk by partition type, also another Linux's
    # --bootloader none: bootc would delete every firmware entry "Fedora" and take the disk's first EFI partition
    cmd = inside + ["bootc", "install", "to-filesystem", "--target-transport", "containers-storage",
                    "--target-imgref", IMAGE_TAG, "--enforce-container-sigpolicy", "--skip-finalize",
                    "--root-mount-spec", "UUID=" + t.uuid, "--bootloader", "none",
                    "--karg", "systemd.gpt_auto=0", "/target"]
    env.say("pzdd: bootc install to-filesystem %s" % path)
    rc, out = env.run(["mount", "--bind", TMP, "/var/tmp"])
    if rc != 0:
        raise Diag("I0130", loc="/var/tmp", notes=["mount --bind %s /var/tmp exited with status %d" % (TMP, rc)])
    try:
        what = "bootc install"
        rc, out = env.run(cmd, stream=True)
        if rc == 0:
            # without --device bootupd writes only to the EFI partition mounted at /target/boot/efi
            what = "bootupctl backend install"
            rc, out = env.run(inside + ["bootupctl", "backend", "install", "--write-uuid", "/target"], stream=True)
    finally:
        env.run(["umount", "/var/tmp"])
    if rc != 0:
        raise Diag("I0130", loc=path, notes=["podman run ... %s exited with status %d" % (what, rc)] + out.strip().splitlines()[-4:])
    dep = need_deploy(path)
    rec_dst = os.path.join(dep["dir"], "etc/puzzle/recipe")
    write_atomic(rec_dst, recipe or "")
    sw = dict(state)
    sw["switched"] = {"image": built["image"], "recipe_sha256": built["recipe_sha256"]}
    write_atomic(os.path.join(dep["var"], "lib/puzzle/state.json"), json.dumps(sw, indent=2, sort_keys=True) + "\n")
    bdir = env.p("/var/lib/puzzle/build")
    if os.path.isdir(bdir):
        dst = os.path.join(dep["var"], "lib/puzzle/build")
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(bdir, dst, symlinks=True)
    env.say("pzdd: recipe and build state written")
    opts = re.findall(r"(?:^|,)(compress=[^,]+)", s.get("options") or "")
    sv = s["subvol"]
    fstab = os.path.join(dep["dir"], "etc/fstab")
    line = "UUID=%s %s btrfs %s 0 0\n" % (t.uuid, STORAGE, ",".join((["subvol=" + sv] if sv else []) + opts))
    old = read(fstab) or ""
    write_atomic(fstab, old + ("" if not old or old.endswith("\n") else "\n") + line)
    os.makedirs(os.path.join(dep["var"], "lib/containers"), exist_ok=True)
    if t.luks:
        ct = os.path.join(dep["dir"], "etc/crypttab")
        write_atomic(ct, (read(ct) or "") + "luks-%s UUID=%s none discard\n" % (t.luks["uuid"], t.luks["uuid"]))
    env.say("pzdd: /etc/fstab: %s" % line.strip())
    if others:
        keep_own_esp(dep["dir"], partuuid)
        env.say("pzdd: other EFI partition found: /etc/fstab keeps %s at /boot/efi" % e["device"])
    n_off, n_mask = services_off(env, dep)
    env.say("pzdd: services off: %d disabled, %d masked" % (n_off, n_mask))
    pol = os.path.join(dep["dir"], POLICY)
    ok = relabel(env, pol, dep["dir"], "etc")
    ok = relabel(env, pol, dep["var"], "lib/puzzle", "/var") and ok
    ok = relabel(env, pol, STORAGE, "", "/var/lib/containers") and ok
    env.say("pzdd: labels %s" % ("set" if ok else "NOT set (setfiles failed)"))
    env.run(["sync"])
    add = engine.start_entry(disk, number)
    rc, out = env.run(add)
    if rc != 0:
        env.say("pzdd: the firmware did not take the start entry PuzzleOS: %s" % (out.strip().splitlines() or ["?"])[-1])
        env.say("pzdd: the system is written all the same. To try again (pzck reports I0226 until then):")
        env.say("pzdd:   %s --loader '%s' --label PuzzleOS" % (" ".join(add[:6]), engine.LOADER), command=True)
    else:
        env.say("pzdd: firmware start entry PuzzleOS added")
    env.say("pzdd: done")
    return 0


def recipe_digest(text):
    """The digest pzmk records: computed by the recipe module of the pieces tools."""
    try:
        if PZ_LIB not in sys.path:
            sys.path.insert(0, PZ_LIB)
        from pzlib import recipe as R
        return R.digest(R.parse(text.encode()))
    except Exception:
        return None


# ---------------------------------------------------------------- pzroot
def pzroot(env, argv, path=None):
    need_root(env)
    if not argv or not argv[0].startswith("/"):
        raise Diag("I0001", notes=["usage: pzroot TARGET [COMMAND ...]"])
    path = os.path.normpath(argv[0])
    probe(env, path, "pzroot")
    dep = need_deploy(path)
    d = dep["dir"]
    if not env.private_namespace():
        raise Diag("I0140", loc=d, notes=["unshare of the mount namespace failed"])
    mounts = [(["mount", "--bind", dep["var"], d + "/var"], d + "/var"),
              (["mount", "-t", "proc", "proc", d + "/proc"], d + "/proc"),
              (["mount", "--rbind", "/sys", d + "/sys"], d + "/sys"),
              (["mount", "--rbind", "/dev", d + "/dev"], d + "/dev"),
              (["mount", "-t", "tmpfs", "tmpfs", d + "/run"], d + "/run"),
              (["mount", "--rbind", path + "/boot", d + "/boot"], d + "/boot")]
    done = []
    rc = 1
    try:
        for cmd, where in mounts:
            os.makedirs(where, exist_ok=True)
            r, out = env.run(cmd)
            if r != 0:
                raise Diag("I0140", loc=where, notes=["%s exited with status %d" % (" ".join(cmd), r)] + out.strip().splitlines()[-2:])
            done.append(where)
        shell = argv[1:] or ["/bin/bash", "-l"]
        cenv = {"HOME": "/root", "TERM": os.environ.get("TERM", "linux"), "PATH": "/usr/sbin:/usr/bin", "LANG": "C"}
        rc = subprocess.call(["chroot", d] + shell, env=cenv)
    finally:
        for where in reversed(done):
            env.run(["umount", "-R", where])
    pol = os.path.join(d, POLICY)
    ok = relabel(env, pol, d, "etc") and relabel(env, pol, dep["var"], "home", "/var")
    env.say("pzroot: labels %s" % ("set" if ok else "NOT set"))
    return rc


# ---------------------------------------------------------------- pzck
def usable(h):
    return bool(h) and not h.startswith(("!", "*"))


def accounts(dep):
    users = {}
    for line in (read(os.path.join(dep["dir"], "etc/passwd")) or "").splitlines():
        f = line.split(":")
        if len(f) >= 4:
            users[f[0]] = {"uid": int(f[2]) if f[2].isdigit() else -1, "gid": f[3]}
    for line in (read(os.path.join(dep["dir"], "etc/shadow")) or "").splitlines():
        f = line.split(":")
        if f[0] in users and len(f) > 1:
            users[f[0]]["hash"] = f[1]
    wheel, wgid = set(), None
    for line in (read(os.path.join(dep["dir"], "etc/group")) or "").splitlines():
        f = line.split(":")
        if len(f) >= 4 and f[0] == "wheel":
            wgid, wheel = f[2], set(x for x in f[3].split(",") if x)
    wheel |= {u for u, v in users.items() if wgid is not None and v["gid"] == wgid}
    return users, wheel


def sudoers_text(dep):
    texts = [read(os.path.join(dep["dir"], "etc/sudoers")) or ""]
    for f in sorted(glob.glob(os.path.join(dep["dir"], "etc/sudoers.d/*"))):
        texts.append(read(f) or "")
    return [l.strip() for t in texts for l in t.splitlines() if l.strip() and not l.strip().startswith(("#", "Defaults"))]


def check_accounts(dep):
    users, wheel = accounts(dep)
    out = []
    if not any(usable(v.get("hash")) for v in users.values()):
        out.append(Diag("I0332", loc=os.path.join(dep["dir"], "etc/shadow"),
                        notes=["%d accounts, none with a password hash" % len(users)]))
    rules = sudoers_text(dep)
    wheel_rule = any(re.match(r"%wheel\s+ALL\s*=", r) for r in rules)
    named = {r.split()[0] for r in rules if re.match(r"[A-Za-z_][A-Za-z0-9_-]*\s+ALL\s*=", r)}
    root_ok = usable(users.get("root", {}).get("hash"))
    elevated = [u for u, v in users.items() if usable(v.get("hash")) and u != "root" and
                ((u in wheel and wheel_rule) or u in named)]
    if not root_ok and not elevated:
        out.append(Diag("I0331", loc=os.path.join(dep["dir"], "etc/sudoers"),
                        notes=["root password: %s" % ("locked" if "root" in users else "no root entry"),
                               "members of wheel with a password: %s" % (", ".join(sorted(u for u in wheel if usable(users.get(u, {}).get("hash")))) or "none"),
                               "active rule for %wheel: " + ("yes" if wheel_rule else "no")]))
    return out


def efi_entries(env):
    rc, out = env.run(["efibootmgr", "-v"])
    if rc != 0:
        return None
    ents = []
    for l in out.splitlines():
        m = re.match(r"Boot([0-9A-Fa-f]{4})\*?\s+(.*)", l)
        if m:
            ents.append((m.group(1), m.group(2)))
    return ents


def check_firmware(env, path):
    esp = mount_of(env, path + "/boot/efi")
    ents = efi_entries(env)
    loc = path + "/boot/efi"
    if ents is None:
        return Diag("I0226", loc=loc, notes=["efibootmgr -v: the firmware has no EFI variables or the program failed"])
    partuuid = ""
    if esp:
        rc, out = env.run(["blkid", "-s", "PARTUUID", "-o", "value", esp["device"]])
        partuuid = out.strip().lower() if rc == 0 else ""
    for num, text in ents:
        m = re.search(r"File\(([^)]+)\)|\)/(\\\S+)", text)
        if not m:
            continue
        rel = (m.group(1) or m.group(2)).replace("\\", "/").lstrip("/")
        d, base = os.path.split(os.path.join(path, "boot/efi", rel))
        try:
            hit = any(x.lower() == base.lower() for x in os.listdir(d))
        except OSError:
            hit = False
        if hit and (not partuuid or partuuid in text.lower()):
            return None
    return Diag("I0226", loc=loc, snippet=[(text, "", "") for _, text in ents[:3]],
                notes=["%d firmware entries, none with a file path on this ESP naming a file that exists" % len(ents)])


def check_boot_entry(path, dep):
    e = entry_for(path, dep)
    loc = os.path.join(path, "boot/loader/entries")
    if not e:
        return Diag("I0223", loc=loc, notes=["entries: %s" % (", ".join(os.path.basename(f) for f, _ in bls_entries(path)) or "none"),
                                              "none has ostree= pointing at %s.%s" % (dep["csum"], dep["serial"])])
    f, kv = e
    for k in ("linux", "initrd"):
        v = kv.get(k, "").split()
        if not v or not os.path.exists(os.path.join(path, "boot") + v[0]):
            return Diag("I0223", loc=f, snippet=[("%s %s" % (k, kv.get(k, "")), kv.get(k, ""), "does not exist in /boot")])
    return None


def check_fstab(env, dep, recipe):
    out = []
    ft = read(os.path.join(dep["dir"], "etc/fstab")) or ""
    for l in ft.splitlines():
        f = l.split()
        if len(f) >= 2 and not l.lstrip().startswith("#") and f[0].startswith("UUID=") and not blkid_uuid_exists(env, f[0][5:]):
            out.append(Diag("I0351", loc=os.path.join(dep["dir"], "etc/fstab"), snippet=[(l, f[0], "no such file system")]))
    if re.search(r"^piece put$", recipe or "", re.M):
        if not any(len(l.split()) >= 4 and l.split()[1] == "/var/home" and "subvol=" in l.split()[3] for l in ft.splitlines()):
            out.append(Diag("I0360", loc=os.path.join(dep["dir"], "etc/fstab"), notes=["recipe: piece put", "fstab: no /var/home entry with subvol="]))
    return out


def state_hash(env, path, dep):
    h = hashlib.sha256()
    files = ["etc/passwd", "etc/group", "etc/shadow", "etc/sudoers", "etc/fstab", "etc/crypttab", "etc/puzzle/recipe",
             "etc/containers/policy.json"] + [os.path.relpath(f, dep["dir"]) for f in sorted(glob.glob(dep["dir"] + "/etc/sudoers.d/*"))]
    for f in files:
        h.update(f.encode() + b"\0" + (read(os.path.join(dep["dir"], f)) or "").encode() + b"\0")
    e = entry_for(path, dep)
    h.update((read(e[0]) or "").encode() if e else b"-")
    for root, dirs, fs in os.walk(os.path.join(dep["dir"], "etc/systemd/system")):
        dirs.sort()
        for n in sorted(fs + [d for d in dirs if os.path.islink(os.path.join(root, d))]):
            p = os.path.join(root, n)
            h.update((os.path.relpath(p, dep["dir"]) + "->" + (os.readlink(p) if os.path.islink(p) else "")).encode() + b"\0")
    from . import hell
    if hell.manual(env, dep):
        for p in hell.state_files(env, dep):
            h.update(p.encode() + b"\0" + (read(p) or "").encode() + b"\0")
    k = load_json(env.p(RUN_DIR + "/key.json")) or {}
    h.update(json.dumps(k, sort_keys=True).encode())
    return h.hexdigest()


def run_checks(env, path):
    """All diagnostics, in order. Raises only when the target itself is unusable."""
    t = probe(env, path, "pzck")
    dep = need_deploy(path)
    diags = []
    k = load_json(env.p(RUN_DIR + "/key.json"))
    kf, ktext = target_key(path, dep)
    if not k or not ktext or hashlib.sha256(ktext.encode()).hexdigest() != k.get("sha256"):
        diags.append(Diag("I0104", loc=kf or os.path.join(dep["dir"], "etc/containers/policy.json"),
                          notes=["/run/puzzle/key.json: " + ("absent" if not k else "does not match the key file")]))
    f, cur = current_options(path, dep)
    if f is not None:
        d = check_cmdline(env, t, cur, f)
        if d:
            diags.append(d)
    d = check_boot_entry(path, dep)
    if d:
        diags.append(d)
    d = check_firmware(env, path)
    if d:
        diags.append(d)
    diags += check_accounts(dep)
    from . import hell
    if hell.manual(env, dep):
        diags += check_fstab(env, dep, None) + hell.checks(env, t, path, dep)
        return diags, state_hash(env, path, dep)
    recipe = read(os.path.join(dep["dir"], "etc/puzzle/recipe"))
    diags += check_fstab(env, dep, recipe)
    built = (load_json(os.path.join(dep["var"], "lib/puzzle/state.json")) or {}).get("built") or {}
    if recipe is None or recipe_digest(recipe) != built.get("recipe_sha256"):
        diags.append(Diag("I0151", loc=os.path.join(dep["dir"], "etc/puzzle/recipe"),
                          notes=["the recipe of the new system is not the one pzmk built from"]))
    return diags, state_hash(env, path, dep)


def pzck(env, argv):
    need_root(env)
    if len(argv) > 1 or (argv and not argv[0].startswith("/")):
        raise Diag("I0001", notes=["usage: pzck [TARGET]"])
    path = os.path.normpath(argv[0]) if argv else DEFAULT_TARGET
    diags, h = run_checks(env, path)
    for d in diags:
        env.err.write(fit(render("pzck", d, fatal=False) + "\n", env.err))
    if diags:
        codes = ", ".join(sorted({d.code for d in diags}))
        env.err.write(fit("error: aborting; %d diagnostics (%s)\n" % (len(diags), codes), env.err))
        try:
            os.unlink(env.p(RUN_DIR + "/ck.json"))
        except OSError:
            pass
        return 1
    os.makedirs(env.p(RUN_DIR), exist_ok=True)
    write_atomic(env.p(RUN_DIR + "/ck.json"), json.dumps({"boottime": env.boottime(), "hash": h, "target": path}))
    env.say("pzck: 0 diagnostics")
    return 0


# ---------------------------------------------------------------- pzseal
def holders(env, places):
    """Programs that would keep the disk busy: they stand in one of the places, or have a file open there."""
    out = []
    proc = env.p("/proc")
    for pid in sorted((x for x in (os.listdir(proc) if os.path.isdir(proc) else []) if x.isdigit()), key=int):
        if int(pid) == os.getpid():
            continue
        links = ["cwd", "root"]
        try:
            links += ["fd/" + x for x in os.listdir("%s/%s/fd" % (proc, pid))]
            with open("%s/%s/comm" % (proc, pid)) as f:
                name = f.read().strip()[:20]
        except OSError:
            continue
        for link in links:
            try:
                where = os.readlink("%s/%s/%s" % (proc, pid, link))
            except OSError:
                continue
            if any(where == x or where.startswith(x + "/") for x in places):
                out.append("%s (pid %s) %s %s" % (name, pid, "stands in" if link == "cwd" else "holds", where))
                break
    return out


def pzseal(env, argv):
    need_root(env)
    if argv:
        raise Diag("I0001", notes=["usage: pzseal"])
    ck = load_json(env.p(RUN_DIR + "/ck.json"))
    if not ck:
        raise Diag("I0491", loc=RUN_DIR + "/ck.json", notes=["no record of a passing pzck in this boot"])
    age = env.boottime() - float(ck["boottime"])
    if age > SEAL_WINDOW:
        raise Diag("I0490", loc=RUN_DIR + "/ck.json", notes=["pzck passed %d s ago, the window is %d s" % (age, SEAL_WINDOW)])
    path = ck["target"]
    t = probe(env, path, "pzseal")
    dep = need_deploy(path)
    if state_hash(env, path, dep) != ck["hash"]:
        raise Diag("I0492", loc=path, notes=["the files named in pzseal(8) differ from the state pzck passed"])
    if env.p("/") == "/":
        os.chdir("/")
    busy = holders(env, [path, STORAGE])
    if busy:
        raise Diag("I0495", loc=path, notes=busy[:4] + ["nothing was released and nothing is sealed yet"])
    write_atomic(os.path.join(dep["dir"], "etc/puzzle/sealed"), "sealed %s\nstate-sha256 %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), ck["hash"]))
    env.run(["sync"])
    problems = []
    release = [["umount", "-R", path], ["umount", STORAGE]]
    from . import hell
    if hell.manual_mode(env):
        tmp = mount_of(env, "/var/tmp")           # the bind mount for the unpacking, made by hand
        release = [["umount", "-R", path]] + ([["umount", "/var/tmp"]] if tmp and tmp.get("uuid") == t.uuid else []) + \
            [["umount", "-R", STORAGE]]
    for argv2 in release:
        rc, out = env.run(argv2)
        if rc != 0:
            problems.append("%s: %s" % (" ".join(argv2), out.strip().splitlines()[-1] if out.strip() else "exit %d" % rc))
    if t.luks:
        rc, out = env.run(["cryptsetup", "close", t.luks["name"]])
        if rc != 0:
            problems.append("cryptsetup close %s: exit %d" % (t.luks["name"], rc))
    try:
        os.unlink(env.p(RUN_DIR + "/ck.json"))
    except OSError:
        pass
    if problems:
        raise Diag("I0495", loc=path, notes=problems)
    env.say("gg. (the AI did it)" if env.by_ai else "gg.")
    return 0


# ---------------------------------------------------------------- lsdk, wlctl
def lsdk(env, argv):
    if argv:
        raise Diag("I0001", notes=["usage: lsdk"])
    data = disks.lsblk_json()
    for d in data.get("blockdevices", []):
        if d.get("type") != "disk" or d.get("name", "").startswith(("loop", "zram", "ram", "sr", "fd")):
            continue
        why = disks.refusal(d)
        env.say("%-12s %9s  %s  %s" % (d["path"], disks.human(int(d.get("size") or 0)), disks.describe(d)["model"], "(%s)" % why if why else ""))
        for line in disks.contents(d):
            env.say("    " + line)
    return 0


def wlctl(env, argv):
    usage = "usage: wlctl dev | scan DEVICE | ls DEVICE | assoc DEVICE SSID"
    if not argv:
        raise Diag("I0001", notes=[usage])
    cmd, rest = argv[0], argv[1:]
    if cmd == "dev" and not rest:
        r = wifi._nmcli("-t", "-f", "DEVICE,TYPE,STATE", "device")
        wl = [wifi.split_terse(l) for l in r.stdout.splitlines()]
        wl = [f for f in wl if len(f) >= 3 and f[1] == "wifi"]
        if not wl:
            raise Diag("I0010", notes=["nmcli device: no device of type wifi"])
        for f in wl:
            env.say("%-12s %s" % (f[0], f[2]))
        return 0
    if cmd in ("scan", "ls") and len(rest) == 1 and re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", rest[0]):
        if cmd == "scan":
            r = wifi._nmcli("device", "wifi", "rescan", "ifname", rest[0], timeout=30)
            return 0 if r.returncode == 0 else _wl_fail("I0010", r.stdout)
        r = wifi._nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", rest[0], "--rescan", "no")
        for n in wifi.parse_networks(r.stdout):
            env.say("%-32s %3d  %s" % (n["ssid"], n["signal"], n["security"] or "open"))
        return 0
    if cmd == "assoc" and len(rest) == 2 and re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", rest[0]):
        dev, ssid = rest
        r = wifi._nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", dev, "--rescan", "no")
        match = [n for n in wifi.parse_networks(r.stdout) if n["ssid"] == ssid]
        if not match:
            raise Diag("I0011", notes=["no network named %s on %s" % (ssid, dev)])
        pw = getpass.getpass("passphrase: ") if match[0]["security"] not in ("", "--") else ""
        ok, msg = wifi.connect(dev, ssid, pw, match[0]["security"])
        if not ok:
            raise Diag("I0012", notes=["nmcli connection up puzzle-%s: failed" % ssid])
        return 0
    raise Diag("I0001", notes=[usage])


def _wl_fail(code, text):
    raise Diag(code, notes=text.strip().splitlines()[-2:])


COMMANDS = {"pzdd": pzdd, "pzroot": pzroot, "pzkey": pzkey, "pzarg": pzarg, "pzck": pzck, "pzseal": pzseal,
            "lsdk": lsdk, "wlctl": wlctl}


def main(name, argv, env=None):
    env = env or Env.from_env()
    try:
        if name in REFUSED and os.path.exists(env.p(MODE_FILE)):
            raise Diag(REFUSED[name], notes=["puzzle install manual"])
        return COMMANDS[name](env, list(argv))
    except Diag as d:
        env.err.write(fit(render(name, d), env.err))
        return 1
    except KeyboardInterrupt:
        env.err.write("%s: stopped\n" % name)
        return 130
