"""The install engine: turns the answers of the user into a list of commands (the plan) and runs them.

No UI in here. The plan is plain data (Step objects), so tests can check every command with a fake runner.
Secrets (passwords) are only ever given to a command on its standard input, never in argv, never in the
environment, never in the log.
"""
import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from . import beside, firmware, validate
from .beside import BOOT_GIB, ESP_MIB
from .l10n import num, tr

OFFICIAL_IMAGE = "ghcr.io/wasselnl77-hash/puzzleos:latest"
POST_INSTALL = "/usr/lib/puzzle/post-install.sh"
CHECK_IMAGE = "/usr/lib/puzzle/check-image.sh"
CHECK_UEFI = ["test", "-d", "/sys/firmware/efi"]
LOADER = "\\EFI\\fedora\\shimx64.efi"
TOP = "/mnt/puzzle-top"          # the whole btrfs file system (subvolid 5): the subvolumes live here
TARGET = beside.TARGET           # "/mnt/puzzle-target": subvolume "root" with /boot and /boot/efi
TMPVOL = TOP + "/_installtmp"    # scratch subvolume, deleted at the end: holds the image while it is installed
CSTORE = TMPVOL + "/containers"  # becomes /var/lib/containers inside the install container
# About the seconds these two take in a virtual machine; every other step is 1. The bar is made of these.
W_DOWNLOAD, W_COPY = 400, 600
LAYERS = TARGET + "/ostree/repo/refs/heads/ostree/container/blob"   # bootc leaves one entry here for every finished layer
PULLTMP = TMPVOL + "/tmp"        # podman unpacks blobs here (TMPDIR); the default /var/tmp is RAM on the live system
LIBCONT = "/var/lib/containers"  # podman's normal place; CSTORE is bind-mounted here (the path is stored in podman's database,
                                 # so it must be the same on the live system and inside the install container)
MAPPER = "puzzleroot"
LOGFILE = "/var/log/puzzle-install.log"


@dataclass
class Config:
    disk: str                      # whole disk, e.g. /dev/nvme0n1
    user: str
    password: str
    hostname: str
    keymap: str = "us"
    x11_layout: str = "us"
    x11_variant: str = ""
    timezone: str = "UTC"
    locale: str = "en_US.UTF-8"
    luks: bool = False
    luks_passphrase: str = ""
    image: str = OFFICIAL_IMAGE
    custom_image: bool = False     # --image was used: signature rule for :latest does not apply
    beside: Optional[dict] = None  # install into unallocated space only: the job made by beside.make_job


@dataclass
class Step:
    name: str                       # progress text shown to the user
    argv: List[str]
    stdin: Optional[str] = None     # may hold a secret; never logged, never put in argv
    secret: bool = False            # stdin (and the output) are secret: not logged
    capture: Optional[str] = None   # remember stdout under this key; later @KEY@ in argv/stdin is replaced
    fatal: bool = True
    weight: int = 1                 # share of the progress bar
    env: Optional[dict] = None      # extra NON-secret environment, e.g. TMPDIR
    tries: int = 1                  # a failed or stalled command is started again up to this often
    stall: int = 0                  # seconds without any progress after which it counts as stalled (0 = never)
    each: Optional[Callable] = None  # run argv once for every word this returns, given what was captured


def part(dev, n):
    return "%s%s%d" % (dev, "p" if dev[-1].isdigit() else "", n)


def start_entry(disk, number):
    """Adds our firmware entry. It removes none (dead ones of an erased disk: firmware.py)."""
    return ["efibootmgr", "--create", "--disk", disk, "--part", str(number), "--loader", LOADER, "--label", "PuzzleOS"]


def validate_config(cfg):
    validate.check_disk_path(cfg.disk)
    validate.check_user_name(cfg.user)
    validate.check_password(cfg.password)
    validate.check_host_name(cfg.hostname)
    validate.check_keymap(cfg.keymap)
    validate.check_x11(cfg.x11_layout, cfg.x11_variant)
    validate.check_time_zone(cfg.timezone)
    validate.check_locale(cfg.locale)
    validate.check_image_ref(cfg.image)
    if cfg.luks:
        validate.check_password(cfg.luks_passphrase)


def build_plan(cfg):
    """The list of commands. Names of things that only exist after earlier steps are written @LIKE_THIS@."""
    validate_config(cfg)
    d = cfg.disk
    job = cfg.beside
    if job and job["disk"] != d:
        raise validate.InputError("the plan for the free space is for another disk")
    if job:
        esp, boot, root = (beside.path_of(job, r) for r in beside.ROLES)
    else:
        esp, boot, root = part(d, 1), part(d, 2), part(d, 3)
    fs_dev = "/dev/mapper/" + MAPPER if cfg.luks else root
    pm = ["podman"]
    S = []
    add = S.append
    add(Step("Checking the computer", list(CHECK_UEFI)))
    # Before anything is erased: is there an image to install, and is it signed?
    add(Step("Checking that PuzzleOS can be downloaded", [CHECK_IMAGE, cfg.image, "any" if cfg.custom_image else "signed"]))

    def ours(name, *args):
        add(Step(name, [beside.HELPER] + list(args), stdin=json.dumps(job or {"disk": d}, sort_keys=True)))

    def encrypt():
        add(Step("Encrypting the disk", ["cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode",
                                         "--key-file", "-", root], stdin=cfg.luks_passphrase, secret=True))
        add(Step("Unlocking the disk", ["cryptsetup", "open", "--key-file", "-", root, MAPPER],
                 stdin=cfg.luks_passphrase, secret=True))
        add(Step("Reading the encryption id", ["blkid", "-s", "UUID", "-o", "value", root], capture="LUKS_UUID"))

    if job:
        ours("Checking the disk", "preflight")
        ours("Adding the partitions in the free space", "add")
        add(Step("Waiting for the partitions", ["partprobe", d], fatal=False))
        add(Step("Waiting for the partitions", ["udevadm", "settle", "--timeout=30"], fatal=False))
        ours("Checking the new partitions", "check")
        ours("Formatting the boot partitions", "format", "efi")
        ours("Formatting the boot partitions", "format", "boot")
        if cfg.luks:
            ours("Checking the new partitions", "check", "root")
            encrypt()
            add(Step("Creating the file system", ["mkfs.btrfs", "--force", "--label", "puzzleos", fs_dev]))
        else:
            ours("Creating the file system", "format", "root")
    else:
        # read while the old system is still there: which firmware entries will die with this disk
        add(Step("Checking the start list", list(firmware.BLOCKS), capture="BLOCKS_BEFORE", fatal=False))
        add(Step("Checking the start list", list(firmware.ENTRIES), capture="ENTRIES_BEFORE", fatal=False))
        add(Step("Preparing the disk", ["wipefs", "--all", "--force", d]))
        add(Step("Partitioning the disk", [
            "sgdisk", "--zap-all", "--clear",
            "--new=1:0:+%dM" % ESP_MIB, "--typecode=1:ef00", "--change-name=1:EFI",
            "--new=2:0:+%dG" % BOOT_GIB, "--typecode=2:8300", "--change-name=2:boot",
            "--new=3:0:0", "--typecode=3:%s" % ("8309" if cfg.luks else "8300"), "--change-name=3:%s" % ("luks" if cfg.luks else "root"),
            d]))
        add(Step("Waiting for the partitions", ["partprobe", d], fatal=False))
        add(Step("Waiting for the partitions", ["udevadm", "settle", "--timeout=30"], fatal=False))
        # the new partitions start where old ones did: an old LUKS header outlives mkfs.btrfs and then wins at mount
        add(Step("Preparing the disk", ["wipefs", "--all", "--force", esp, boot, root]))
        add(Step("Formatting the boot partitions", ["mkfs.fat", "-F", "32", "-n", "EFI", esp]))
        add(Step("Formatting the boot partitions", ["mkfs.ext4", "-F", "-q", "-L", "boot", boot]))
        add(Step("Removing dead start entries", list(firmware.BLOCKS), capture="BLOCKS_NOW", fatal=False))
        add(Step("Removing dead start entries", list(firmware.ENTRIES), capture="ENTRIES_NOW", fatal=False))
        add(Step("Removing dead start entries", list(firmware.DELETE), fatal=False, each=lambda v: firmware.stale(
            d, *(v.get(k, "") for k in ("BLOCKS_BEFORE", "ENTRIES_BEFORE", "BLOCKS_NOW", "ENTRIES_NOW")))))
        if cfg.luks:
            encrypt()
        add(Step("Creating the file system", ["mkfs.btrfs", "--force", "--label", "puzzleos", fs_dev]))
    add(Step("Reading the file system id", ["blkid", "-s", "UUID", "-o", "value", fs_dev], capture="FS_UUID"))
    add(Step("Creating the file system", ["mkdir", "-p", TOP, TARGET]))
    add(Step("Creating the file system", ["mount", "-o", "compress=zstd:1", fs_dev, TOP]))
    for sv in ("root", "home", "_installtmp"):
        add(Step("Creating the file system", ["btrfs", "subvolume", "create", "%s/%s" % (TOP, sv)]))
    add(Step("Mounting the new system", ["mount", "-o", "subvol=root,compress=zstd:1", fs_dev, TARGET]))
    add(Step("Mounting the new system", ["mkdir", "-p", TARGET + "/boot"]))
    add(Step("Mounting the new system", ["mount", boot, TARGET + "/boot"]))
    add(Step("Mounting the new system", ["mkdir", "-p", TARGET + "/boot/efi"]))
    add(Step("Mounting the new system", ["mount", esp, TARGET + "/boot/efi"]))
    add(Step("Mounting the new system", ["mkdir", "-p", CSTORE, PULLTMP, LIBCONT]))
    add(Step("Mounting the new system", ["mount", "--bind", CSTORE, LIBCONT]))
    # The image goes to the new disk, never to RAM: podman's storage lives in the scratch subvolume.
    add(Step("Downloading PuzzleOS", pm + ["pull", "docker://" + cfg.image], weight=W_DOWNLOAD,
             env={"TMPDIR": PULLTMP}, tries=10, stall=120))
    install = ["bootc", "install", "to-filesystem", "--target-imgref", cfg.image if cfg.custom_image else OFFICIAL_IMAGE]
    if not cfg.custom_image:
        install.append("--enforce-container-sigpolicy")
    # --skip-finalize: bootc would remount the target read-only at the end, which fails while our scratch subvolume
    # (the install container's storage) is in use on the same btrfs. We sync and unmount ourselves below.
    # bootc does not add the subvolume to the kernel command line by itself: without it the initramfs mounts the top
    # level of the btrfs, finds no /ostree there and drops to an emergency shell (seen in the first VM boot).
    install += ["--skip-finalize", "--root-mount-spec", "UUID=@FS_UUID@", "--karg", "rootflags=subvol=root,compress=zstd:1"]
    # The initramfs does not know /etc/vconsole.conf. Without these the disk passphrase is read with a US keyboard at every
    # start, although it was set with the chosen one (y/z swapped: locked out; seen in a VM). First for text, then for the splash.
    install += ["--karg", "vconsole.keymap=" + cfg.keymap, "--karg", "vconsole.xkb_layout=" + cfg.x11_layout]
    if cfg.x11_variant:
        install += ["--karg", "vconsole.xkb_variant=" + cfg.x11_variant]
    if cfg.luks:
        install += ["--karg", "rd.luks.uuid=@LUKS_UUID@"]
    # Left to itself bootc runs bootupd with --update-firmware, which deletes every firmware entry named "Fedora", also the
    # one of a Fedora on another disk.
    install += ["--bootloader", "none"]
    if job:
        # another Linux on this disk: systemd would enable its swap and mount its /home, known by partition type alone
        install += ["--karg", "systemd.gpt_auto=0"]
    install.append("/target")
    inside = pm + ["run", "--rm", "--privileged", "--pid=host", "--net=host", "--security-opt", "label=disable",
                   "-v", "/dev:/dev", "-v", LIBCONT + ":/var/lib/containers", "-v", TARGET + ":/target", cfg.image]
    # bootc unpacks every layer in the console's own /var/tmp, also from inside its container: RAM unless it is the disk
    add(Step("Installing PuzzleOS", ["mount", "--bind", PULLTMP, "/var/tmp"]))
    add(Step("Installing PuzzleOS", inside + install, weight=W_COPY))
    add(Step("Installing PuzzleOS", ["umount", "/var/tmp"]))
    if job:
        ours("Installing the boot loader", "mounted")
    # without --device bootupd only writes to the EFI partition mounted at /target/boot/efi, and leaves the firmware alone
    add(Step("Installing the boot loader", inside + ["bootupctl", "backend", "install", "--write-uuid", "/target"]))
    ours("Installing the boot loader", "loader")
    # Our own subvolume for /var/home, then user, name, language, keyboard, time zone inside the new system.
    add(Step("Setting up your account", ["mkdir", "-p", TARGET + "/ostree/deploy/default/var/home"]))
    add(Step("Setting up your account", ["mount", "-o", "subvol=home,compress=zstd:1", fs_dev,
                                         TARGET + "/ostree/deploy/default/var/home"]))
    if job:
        ours("Setting up your account", "system")
    add(Step("Setting up your account", ["openssl", "passwd", "-6", "-stdin"], stdin=cfg.password, secret=True,
             capture="PWHASH"))
    post = pm + ["run", "--rm", "-i", "--privileged", "--net=none", "--security-opt", "label=disable",
                 "-v", LIBCONT + ":/var/lib/containers", "-v", TARGET + ":/target",
                 "-v", POST_INSTALL + ":/post-install.sh:ro", cfg.image, "/bin/sh", "/post-install.sh",
                 cfg.user, cfg.hostname, cfg.locale, cfg.keymap, cfg.x11_layout, cfg.x11_variant or "-",
                 cfg.timezone, "@FS_UUID@", "@LUKS_UUID@" if cfg.luks else "-"]
    add(Step("Setting up your account", post, stdin="%s:@PWHASH@\n" % cfg.user, secret=True))
    add(Step("Finishing", ["sync"]))
    add(Step("Finishing", ["umount", LIBCONT]))
    add(Step("Finishing", ["btrfs", "subvolume", "delete", "--commit-after", TMPVOL], fatal=False))
    add(Step("Finishing", ["umount", "--recursive", TARGET]))
    add(Step("Finishing", ["umount", TOP]))
    if cfg.luks:
        add(Step("Finishing", ["cryptsetup", "close", MAPPER], fatal=False))
    if job:
        # before the entry: whatever can be started is never offered for removal as unfinished
        ours("Finishing", "finish")
    ours("Adding the start entry", "entry")
    return S


def cleanup(cfg, runner):
    """After a failed install: let go of the disk, so that it is offered again on the next try. Errors do not matter."""
    for argv in (["umount", "/var/tmp"], ["umount", LIBCONT], ["umount", "--recursive", TARGET], ["umount", "--recursive", TOP],
                 ["cryptsetup", "close", MAPPER] if cfg.luks else None):
        if argv:
            try:
                runner.run(Step("Cleaning up", argv, fatal=False))
            except OSError:
                pass


def received_bytes(text):
    """Bytes received on all real network cards, from the text of /proc/net/dev."""
    total = 0
    for line in text.splitlines():
        name, sep, rest = line.partition(":")
        if sep and name.strip() not in ("lo",) and rest.split():
            total += int(rest.split()[0])
    return total


class Download:
    """Progress of the download, which podman itself does not report: bytes received since it started, against the size
    check-image.sh printed. An estimate, so it never claims to be finished."""

    def __init__(self, size, start_bytes, start_time):
        self.size, self.b0, self.t0 = size, start_bytes, start_time

    def state(self, now_bytes, now):
        got = max(0, now_bytes - self.b0)
        if not self.size:
            return 0.0, tr("%s GB so far") % num(got / 1e9)
        frac = min(0.99, got / self.size)
        text = tr("%s of %s GB") % (num(min(got, self.size) / 1e9), num(self.size / 1e9))
        dt = now - self.t0
        if dt > 10 and got > 5e6 and frac < 0.99:
            left = (self.size - got) / (got / dt) / 60
            text += tr(", about %d minutes left") % round(left) if left >= 1.5 else tr(", about a minute left")
        elif frac >= 0.99:
            text += tr(", unpacking")
        return frac, text


def written_bytes(disk):
    try:
        with open("/sys/class/block/%s/stat" % os.path.basename(disk)) as f:
            return int(f.read().split()[6]) * 512
    except (OSError, ValueError, IndexError):
        return 0


class Copying:
    """Progress of `bootc install`, which says how many layers it needs and then nothing for many minutes. First the
    layers arrive one by one (60 percent of the time), then they become one system. That part only shows in what is
    written to the disk: about 0.65 times as much as before (measured with 0.6)."""
    LAYER_SHARE, REST = 0.6, 0.65

    def __init__(self, total, start_time, written=0, folder=LAYERS):
        self.total, self.t0, self.w0, self.folder, self.full = total, start_time, written, folder, None

    def done(self):
        return sum(len(f) for _, _, f in os.walk(self.folder))

    def state(self, now, written=0):
        n = self.total if self.full else min(self.done(), self.total)
        if n == self.total:
            self.full = self.full or written
            rest = max(1, (self.full - self.w0) * self.REST)
            return self.LAYER_SHARE + (0.99 - self.LAYER_SHARE) * min(1.0, (written - self.full) / rest), \
                tr("all parts are here, putting them together")
        text = tr("part %d of %d") % (n, self.total)
        dt = now - self.t0
        if dt > 20 and n > 5:
            left = dt / n * (self.total / self.LAYER_SHARE - n) / 60
            text += tr(", about %d minutes left") % round(left) if left >= 1.5 else tr(", about a minute left")
        return self.LAYER_SHARE * n / self.total, text


def fill(text, values):
    if text is None:
        return None
    return re.sub(r"@([A-Z_]+)@", lambda m: values[m.group(1)], text)


class StepFailed(Exception):
    def __init__(self, step, rc, tail):
        super().__init__("%s failed (exit code %s)" % (step.name, rc))
        self.step, self.rc, self.tail = step, rc, tail


def activity():
    """A number that grows while anything is downloaded or written to a disk."""
    with open("/proc/net/dev") as f:
        total = received_bytes(f.read())
    with open("/proc/diskstats") as f:
        for line in f:
            p = line.split()
            if len(p) > 9 and not p[2].startswith(("loop", "ram", "zram", "dm-")):
                total += int(p[9]) * 512
    return total


class DiskChanged(Exception):
    pass


class RealRunner:
    """Runs a step. Writes what it runs to the log (argv and output, never stdin, never secret output)."""
    activity = staticmethod(activity)
    pause = 20           # seconds before another try
    poll = 5             # seconds between two looks at the activity
    enough = 2_000_000   # bytes within `stall` seconds that count as progress (background noise is far less)

    def __init__(self, logfile=None):
        self.log = open(logfile, "a", buffering=1) if logfile else None
        if self.log:
            os.chmod(logfile, 0o600)

    def _w(self, text):
        if self.log:
            self.log.write(text + "\n")

    def run(self, step, on_line=None):
        """podman waits forever when a connection goes quiet (seen in a VM), so steps with `stall` are watched. Trying again
        is cheap: podman keeps the parts it already has."""
        for n in range(1, step.tries + 1):
            rc, out = self._once(step, on_line)
            if rc == 0 or n == step.tries:
                return rc, out
            self._w("-> try %d of %d" % (n + 1, step.tries))
            if on_line:
                on_line("try-again %d %d" % (n + 1, step.tries))
            time.sleep(self.pause)

    def _watch(self, p, stall):
        last, since = self.activity(), time.monotonic()
        while p.poll() is None:
            time.sleep(self.poll)
            now = self.activity()
            if now - last >= self.enough:
                last, since = now, time.monotonic()
            elif time.monotonic() - since >= stall:
                self._w("-> no progress for %d s, stopping it" % stall)
                p.terminate()
                try:
                    p.wait(20)
                except subprocess.TimeoutExpired:
                    p.kill()
                return

    def _once(self, step, on_line=None):
        # a clean environment: nothing of ours (and nothing secret) is handed down
        env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C", "LC_ALL": "C", "HOME": "/root"}
        env.update(step.env or {})
        self._w("$ " + " ".join(step.argv) + ("   (secret input)" if step.stdin is not None and step.secret else ""))
        p = subprocess.Popen(step.argv, stdin=subprocess.PIPE if step.stdin is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, universal_newlines=True,
                             errors="replace")   # firmware entries may hold any bytes
        if step.stdin is not None:
            p.stdin.write(step.stdin)
            p.stdin.close()
        if step.stall:
            threading.Thread(target=self._watch, args=(p, step.stall), daemon=True).start()
        out = []
        for line in p.stdout:
            line = line.rstrip("\n")
            out.append(line)
            if not step.secret:
                self._w(line)
            if on_line and not step.secret:
                on_line(line)
        p.stdout.close()
        rc = p.wait()
        self._w("-> exit %d" % rc)
        return rc, "\n".join(out)


def run_plan(plan, runner, on_progress=None, on_line=None, unchanged=None):
    """Runs all steps; raises StepFailed at the first fatal failure."""
    total = sum(s.weight for s in plan)
    done = 0
    values = {}
    for step in plan:
        if on_progress:
            on_progress(step.name, done / total)
        argv = [fill(a, values) for a in step.argv]
        real = Step(step.name, argv, fill(step.stdin, values), step.secret, step.capture, step.fatal, step.weight, step.env,
                    step.tries, step.stall)
        if unchanged and argv[0] == "wipefs":  # the first wipefs is the first step that writes
            if not unchanged():
                raise DiskChanged()
            unchanged = None
        if step.each:
            try:
                words = step.each(values)
            except Exception:  # in doubt nothing is removed, and the install goes on
                words = []
            for word in words:
                runner.run(Step(step.name, argv + [word], fatal=False), on_line)
            done += step.weight
            continue
        rc, out = runner.run(real, on_line)
        if rc != 0 and step.fatal:
            raise StepFailed(step, rc, "\n".join([x for x in out.splitlines() if not x.startswith("download-size ")][-8:]) if not step.secret else "")
        if step.capture:
            values[step.capture] = out.strip() if rc == 0 else ""
        done += step.weight
    if on_progress:
        on_progress("Done", 1.0)
