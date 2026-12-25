"""Find the installed system, unlock it, mount it read-only, and make it writable only for the moment of a change.
SPDX-License-Identifier: Apache-2.0"""
import contextlib
import glob
import os
import re
import signal
import subprocess
import sys

import auth

MNT = "/mnt"
SAFE = "nosuid,nodev,noexec"
UUID = re.compile(r"[A-Fa-f0-9-]{4,40}")
SUBVOL = re.compile(r"subvol=/?([A-Za-z0-9@._/-]{1,100})")
HELD = {signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGTERM, signal.SIGTSTP}
EFI_HIBERNATE = "/sys/firmware/efi/efivars/HibernateLocation-8cf2644b-4b0b-428f-9387-6d876050dc67"


class Error(Exception):
    pass


def run(argv, data=None, timeout=600):
    try:
        r = subprocess.run(argv, input=data, stdin=None if data is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as ex:
        return 127, str(ex)
    return r.returncode, r.stdout.decode("utf-8", "replace") or r.stderr.decode("utf-8", "replace")


def params(cmdline):
    """Our own boot words, flshbos.NAME=VALUE. None of them can open a shell."""
    out = {}
    for w in cmdline.split():
        m = re.fullmatch(r"flshbos\.(root|boot|rootflags|keymap)=([A-Za-z0-9@._/=,:-]{1,200})", w)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def devices(run=run):
    rc, out = run(["/usr/bin/blkid", "-c", "/dev/null", "-o", "export"])
    found, cur = [], {}
    for line in out.splitlines() + [""] if rc == 0 else []:
        if "=" in line:
            k, v = line.split("=", 1)
            cur[k] = v
        elif cur:
            found.append(cur)
            cur = {}
    return found


def locked(devs):
    return [d for d in devs if d.get("TYPE") == "crypto_LUKS" and UUID.fullmatch(d.get("UUID", ""))
            and not os.path.exists("/dev/mapper/luks-" + d["UUID"])]


def unlock(dev, passphrase, run=run):
    rc, _ = run(["/usr/sbin/cryptsetup", "open", "--type", "luks", "--key-file", "-", dev["DEVNAME"],
                 "luks-" + dev["UUID"]], passphrase.encode("utf-8", "surrogateescape"))
    return rc == 0


def hibernated(devs, efivar=EFI_HIBERNATE):
    return os.path.exists(efivar) or any(d.get("TYPE") in ("swsuspend", "swsupend") for d in devs)


def mount(src, where, opts, run=run):
    os.makedirs(where, exist_ok=True)
    rc, out = run(["/usr/bin/mount", "-o", opts, src, where])
    if rc != 0:
        raise Error("could not mount %s: %s" % (src, out.strip()[:160]))


def umount(where, run=run):
    run(["/usr/bin/umount", where])


def mount_ro(dev, where, frozen, extra="", run=run):
    """Read-only. A sleeping (hibernated) disk must not even have its journal replayed. Returns "" or why it is damaged."""
    fs = dev.get("TYPE", "")
    quiet = {"btrfs": "rescue=nologreplay", "ext4": "noload"}.get(fs, "")
    base = ",".join(x for x in ("ro", SAFE, extra) if x)
    try:
        mount(dev["DEVNAME"], where, base + ("," + quiet if frozen and quiet else ""), run)
        return ""
    except Error as ex:
        if not quiet:
            raise
        mount(dev["DEVNAME"], where, base + ",rescue=all" if fs == "btrfs" else base + "," + quiet, run)
        return "a file system is damaged (%s)" % ex


def by_uuid(devs, uuid):
    return [d for d in devs if d.get("UUID") == uuid]


def candidates(devs, uuid, types):
    """A disk the boot entry names is the only one: never another system that happens to be plugged in."""
    return by_uuid(devs, uuid) if uuid else [d for d in devs if d.get("TYPE") in types]


def find_boot(devs, uuid, where, frozen, run=run):
    for dev in candidates(devs, uuid, ("ext4",)):
        try:
            mount_ro(dev, where, frozen, run=run)
        except Error:
            continue
        if os.path.isdir(where + "/grub2") or os.path.isdir(where + "/loader"):
            return dev
        umount(where, run)
    return None


def inside(root, path):
    """path below root, following links as that system would, never leaving root."""
    todo, done, hops = [p for p in path.split("/") if p not in ("", ".")], [], 0
    while todo:
        p = todo.pop(0)
        if p == "..":
            done = done[:-1]
            continue
        full = os.path.join(root, *done, p)
        if os.path.islink(full):
            hops += 1
            if hops > 40:
                raise Error("too many links")
            t = os.readlink(full)
            if t.startswith("/"):
                done = []
            todo = [x for x in t.split("/") if x not in ("", ".")] + todo
        else:
            done.append(p)
    return os.path.join(root, *done)


def real_home(lay, home):
    """Where the home folder named in passwd is now; never outside the mounted /var."""
    for top, sub in (("/var/home/", "home/"), ("/home/", "home/"), ("/var/", "")):
        if home.startswith(top):
            return inside(lay.var, sub + home[len(top):])
    raise Error("that home folder is not one I can look into: %s" % home[:80])


def deploy_dirs(sysroot):
    """Deployment folders, the one the boot menu would start first."""
    order = []
    entries = []
    for f in glob.glob(sysroot + "/boot/loader/entries/*.conf"):
        try:
            with open(f, encoding="utf-8", errors="replace") as h:
                text = h.read(65536)
        except OSError:
            continue
        o = re.search(r"^options .*\bostree=(/ostree/\S+)", text, re.M)
        v = re.search(r"^version (\d+)", text, re.M)
        if o:
            entries.append((int(v.group(1)) if v else 0, o.group(1)))
    for _, link in sorted(entries, reverse=True):
        try:
            d = inside(sysroot, link)
        except Error:
            continue
        if os.path.isdir(d + "/etc") and d not in order:
            order.append(d)
    rest = [d for d in glob.glob(sysroot + "/ostree/deploy/*/deploy/*.[0-9]*") if os.path.isdir(d + "/etc")
            and d not in order]
    return order + sorted(rest, key=lambda d: os.lstat(d).st_mtime, reverse=True)


def fstab(deploy):
    """{mount point: (uuid, subvolume)} of the entries we care about."""
    out = {}
    try:
        with open(deploy + "/etc/fstab", encoding="utf-8", errors="replace") as f:
            text = f.read(1 << 16)
    except OSError:
        return out
    for line in text.splitlines():
        w = line.split()
        if len(w) < 4 or w[0].startswith("#") or not w[0].startswith("UUID="):
            continue
        where = "/var/home" if w[1] in ("/home", "/var/home") else w[1]
        sub = SUBVOL.search(w[3])
        if where in ("/var", "/var/home"):
            out[where] = (w[0][5:].strip('"'), sub.group(1) if sub else "")
    return out


class Layout:
    FIELDS = ("sysroot", "var", "home", "deploy", "accounts", "stateroot", "bound", "frozen", "damaged", "why")

    def __init__(self, **kw):
        for k in self.FIELDS:
            setattr(self, k, kw.get(k, [] if k == "bound" else ""))
        self.accounts = self.accounts or self.deploy

    def dump(self):
        return {k: getattr(self, k) for k in self.FIELDS}


def open_system(want, devs, mnt=MNT, run=run, frozen=None):
    """Mounts the installed system below mnt, all read-only. want: our boot words."""
    frozen = hibernated(devs) if frozen is None else frozen
    sysroot, var = mnt + "/sysroot", mnt + "/var"
    lay = Layout(sysroot=sysroot, var=var, home=var, frozen=bool(frozen))
    flags = SUBVOL.search(want.get("rootflags", ""))
    subs = [flags.group(1)] if flags else []
    root = None
    for dev in candidates(devs, want.get("root"), ("btrfs", "ext4", "xfs")):
        tries = subs + ["root", ""] if dev.get("TYPE") == "btrfs" else [None]
        for sub in dict.fromkeys(tries):
            try:
                why = mount_ro(dev, sysroot, frozen, "subvol=" + sub if sub else "", run)
            except Error:
                continue
            if glob.glob(sysroot + "/ostree/deploy/*/deploy/*/etc"):
                root, lay.damaged = dev, why
                break
            umount(sysroot, run)
        if root:
            break
    if not root:
        raise Error("I cannot find PuzzleOS on any disk here.")
    if not find_boot(devs, want.get("boot"), sysroot + "/boot", frozen, run):
        lay.damaged = lay.damaged or "the boot partition could not be mounted"
    deploys = deploy_dirs(sysroot)
    good = [d for d in deploys if auth.usable(d + "/etc")]
    if not deploys or not good:
        raise Error("I found PuzzleOS but no account data in it, so nobody can log in here.")
    # changes always go to the default version; only names and passwords may come from an older one
    lay.deploy = deploys[0]
    lay.accounts = deploys[0] if deploys[0] in good else good[0]
    lay.stateroot = lay.deploy.split("/ostree/deploy/")[1].split("/")[0]
    table = fstab(lay.deploy)
    for where, target, default in (("/var", var, "var"), ("/var/home", var + "/home", "home")):
        uuid, sub = table.get(where, ("", ""))
        found = by_uuid(devs, uuid)
        if not found and root.get("TYPE") == "btrfs" and not table:
            found, sub = [root], default
        done = False
        if found:
            try:
                why = mount_ro(found[0], target, frozen, "subvol=" + sub if sub else "", run)
                lay.damaged, done = lay.damaged or why, True
            except Error:
                pass
        if where == "/var":
            if not done:
                if uuid:
                    lay.damaged = lay.damaged or "/var could not be mounted"
                os.makedirs(var, exist_ok=True)
                rc, out = run(["/usr/bin/mount", "--bind", "%s/ostree/deploy/%s/var" % (sysroot, lay.stateroot), var])
                if rc != 0:
                    raise Error("could not mount /var: %s" % out.strip()[:160])
                run(["/usr/bin/mount", "-o", "remount,bind,ro," + SAFE, var])
                lay.bound = [var]
        elif done:
            lay.home = target
    return lay


@contextlib.contextmanager
def writable(lay, *areas, run=run):
    """The named areas (sysroot, var, home, boot) are writable inside the with block, and read-only again after it."""
    where = {"sysroot": lay.sysroot, "var": lay.var, "home": lay.home, "boot": lay.sysroot + "/boot"}
    if set(areas) - {"boot"}:
        if lay.frozen:
            raise Error("PuzzleOS is asleep on the disk (hibernated), so nothing is changed. Start it once and shut it "
                        "down properly.")
        if lay.damaged:
            raise Error("Nothing is changed: %s." % lay.damaged)
    points = list(dict.fromkeys(where[a] for a in areas))
    if set(points) & set(lay.bound):
        points = list(dict.fromkeys([lay.sysroot] + points))
    done = []
    held = signal.pthread_sigmask(signal.SIG_BLOCK, HELD)  # Ctrl+\ or Ctrl+Z must not leave it writable
    try:
        for p in points:
            rc, out = run(["/usr/bin/mount", "-o", "remount,bind,rw" if p in lay.bound else "remount,rw", p])
            if rc != 0:
                raise Error("could not make %s writable: %s. Nothing was changed." % (p, out.strip()[:160]))
            done.append(p)
        yield
    finally:
        os.sync()
        for p in reversed(done):
            rc, out = run(["/usr/bin/mount", "-o", "remount,bind,ro" if p in lay.bound else "remount,ro", p])
            if rc != 0:
                sys.stderr.write("note: %s stays writable until you log out: %s\n" % (p, out.strip()[:120]))
        signal.pthread_sigmask(signal.SIG_SETMASK, held)
