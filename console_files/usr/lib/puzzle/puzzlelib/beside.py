"""Installing next to another system: only unallocated space is used.

The one rule: a partition that PuzzleOS did not make is never shrunk, moved, formatted or mounted for writing, and the
partition table is never written anew. Our partitions carry our own GUIDs; everything is found by those.
Used by the guided installer (the plan in engine.py calls /usr/lib/puzzle/beside, the job comes in on stdin) and, for
the boot loader and the firmware entry, by pzdd."""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid

from . import disks, gpt, validate
from .l10n import N_, tr

HELPER = "/usr/lib/puzzle/beside"
TARGET = "/mnt/puzzle-target"
ESP_MIB, BOOT_GIB = 600, 2
ESP_SIZE, BOOT_SIZE = ESP_MIB * gpt.MIB, BOOT_GIB * disks.GIB
MIN_FREE = disks.MIN_DISK_GIB * disks.GIB
TAG = "50555a5a4c45"  # "PUZZLE": the end of the GUID of every partition we make
ROLES = ("efi", "boot", "root")
UNFINISHED = {"efi": "PuzzleOS-new EFI", "boot": "PuzzleOS-new boot", "root": "PuzzleOS-new root"}
FINISHED = {"efi": "PuzzleOS EFI", "boot": "PuzzleOS boot", "root": "PuzzleOS root"}
LOADER = "\\EFI\\fedora\\shimx64.efi"
BACKUPS = "/var/log/puzzle-gpt"
MARK_A, MARK_B = "# >>> puzzle other systems >>>", "# <<< puzzle other systems <<<"
DROPIN = "etc/systemd/system/bootloader-update.service.d/50-puzzle-own-esp.conf"

BASIC = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
TYPES = {
    gpt.ESP: N_("EFI (boot files)"), "e3c9e316-0b5c-4db8-817d-f92df00215ae": N_("Microsoft reserved"),
    "de94bba4-06d1-4d40-a16a-bfd50179d6ac": N_("Windows recovery"), gpt.LINUX: N_("Linux"), gpt.LUKS: N_("Linux, encrypted"),
    "4f68bce3-e8cd-4db1-96e7-fbcaf984b709": N_("Linux system"), "933ac7e1-2eb4-4f13-b844-0e14e2aef915": N_("Linux home"),
    "0657fd6d-a4ab-43c4-84e5-0933c84b4f4f": N_("Linux swap"), "e6d6d379-f507-44c2-a23c-238f2a3df928": N_("Linux LVM"),
    "a19d880f-05fc-4d3b-a006-743f0f84911e": N_("Linux RAID"), "bc13c2ff-59e6-4262-a352-b275fd6f7172": N_("Linux boot"),
}
MANAGED = {
    "5808c8aa-7e8f-42e0-85d2-e1e90434cfb3": N_("a Windows dynamic disk"),
    "af9b60a0-1431-4f62-bc68-3311714a69ad": N_("a Windows dynamic disk"),
    "e75caf8f-f680-4cee-afa3-b001e56efc2d": N_("part of Windows Storage Spaces"),
    "558d43c5-a1ac-43c0-aac8-d1472b2923d1": N_("part of a Windows storage replica"),
}
Refuse = gpt.Refuse


def new_guid():
    return str(uuid.uuid4())[:24] + TAG


def role_of(entry, sector, names):
    """Which of our partitions this entry is: tag, name, type and size must all fit."""
    size = (entry.last - entry.first + 1) * sector
    for role in ROLES:
        if entry.name == names[role] and entry.guid.endswith(TAG) \
                and entry.type in {"efi": (gpt.ESP,), "boot": (gpt.LINUX,), "root": (gpt.LINUX, gpt.LUKS)}[role] \
                and {"efi": size == ESP_SIZE, "boot": size == BOOT_SIZE, "root": size >= BOOT_SIZE}[role]:
            return role
    return None


def table(disk):
    ss = disk.sector
    return gpt.Table(disk, lambda e: bool(role_of(e, ss, UNFINISHED) or role_of(e, ss, FINISHED)),
                     lambda e: bool(role_of(e, ss, FINISHED)))


def digest(t):
    return hashlib.sha256(t.raw()).hexdigest()


class Analysis:
    def __init__(self, reason=None):
        self.reason = reason        # why the free space cannot be used, in plain words
        self.table = None
        self.regions = []           # large enough, the largest first
        self.unfinished = []        # our partitions of an installation that did not finish
        self.repair = False         # the two copies differ because our own write was interrupted

    @property
    def can(self):
        return not self.reason and bool(self.regions)


def analyze(path, node, sector=None, uefi=None):
    a = Analysis()
    try:
        if not (os.path.isdir("/sys/firmware/efi") if uefi is None else uefi):
            raise Refuse(tr("the computer was not started in UEFI mode"))
        if node.get("fstype"):
            raise Refuse(tr("the disk as a whole is marked as %s (RAID or another manager)") % node["fstype"])
        with gpt.Disk(path, sector) as d:
            t = a.table = table(d)
        for e in t.entries:
            if e.type in MANAGED:
                raise Refuse(tr("partition %d is %s") % (e.slot + 1, tr(MANAGED[e.type])))
        for c in node.get("children") or []:
            if c.get("children") or [m for m in c.get("mountpoints") or [] if m]:
                raise Refuse(tr("%s is in use (mounted, swap, LVM, RAID or unlocked)") % c["name"])
        a.unfinished = [e for e in t.entries if role_of(e, t.sector, UNFINISHED)]
        a.repair = t.damaged
        if t.damaged:
            raise Refuse(tr("the two copies of the partition table differ, as after an interrupted write"))
        found = t.free_regions()
        a.regions = sorted((r for r in found if (r[1] - r[0] + 1) * t.sector >= MIN_FREE), key=lambda r: r[0] - r[1])
        if not a.regions:
            largest = max([(r[1] - r[0] + 1) * t.sector for r in found] or [0])
            raise Refuse(tr("not enough unallocated space: the largest piece has %s, needed are %s") %
                         (disks.human(largest), disks.human(MIN_FREE)))
        if len(t.free_slots()) < len(ROLES):
            raise Refuse(tr("the partition table has no free entries left"))
    except Refuse as e:
        a.reason = str(e)
    except OSError as e:
        a.reason = tr("the disk could not be read (%s)") % e.strerror
    return a


def esps(lsblk):
    """File system ids of the EFI partitions of all disks that exist now, for the Windows boot entry."""
    out = []
    for d in lsblk.get("blockdevices", []):
        nodes = [n for c in d.get("children") or [] for n in disks._walk(c)]
        if any(n.get("fstype") in ("iso9660", "squashfs") or n.get("label") == disks.ISO_LABEL for n in [d] + nodes):
            continue
        for n in nodes:
            if (n.get("parttype") or "").lower() == gpt.ESP and re.fullmatch(r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}", n.get("uuid") or ""):
                out.append(n["uuid"].upper())
    return out


def esp_disk(lsblk, device):
    """(disk, other EFI partitions) for the EFI partition `device`; (None, ..) if lsblk does not show it."""
    disk, others = None, []
    for d in lsblk.get("blockdevices", []):
        nodes = [n for c in d.get("children") or [] for n in disks._walk(c)]
        if any(n.get("path") == device for n in nodes):
            disk = d.get("path")
        if not any(n.get("fstype") in ("iso9660", "squashfs") or n.get("label") == disks.ISO_LABEL for n in [d] + nodes):
            others += [n["path"] for n in nodes if (n.get("parttype") or "").lower() == gpt.ESP and n.get("path") != device]
    return disk, others


def make_job(path, t, region, guids, luks, esp_ids):
    align = gpt.MIB // t.sector
    first, last = region
    ends = [first + ESP_SIZE // t.sector - 1]
    ends.append(ends[0] + BOOT_SIZE // t.sector)
    ends.append(last)
    types = (gpt.ESP, gpt.LINUX, gpt.LUKS if luks else gpt.LINUX)
    slots = t.free_slots()
    parts, at = [], first
    for role, guid, typ, end, slot in zip(ROLES, guids, types, ends, slots):
        parts.append({"role": role, "guid": guid, "type": typ, "first": at, "last": end, "slot": slot})
        at = end + 1
    assert first % align == 0 and all(p["first"] % align == 0 for p in parts)
    return {"disk": path, "sector": t.sector, "digest": digest(t), "region": [first, last], "parts": parts, "esps": list(esp_ids)}


def by_partuuid(guid):
    return "/dev/disk/by-partuuid/" + guid


def path_of(job, role):
    return by_partuuid(next(p["guid"] for p in job["parts"] if p["role"] == role))


def number_of(job, role):
    return next(p["slot"] for p in job["parts"] if p["role"] == role) + 1


# ---- what the person sees ------------------------------------------------------------------------------------------
def what(entry, child):
    fs = child.get("fstype") or ""
    if entry.guid.endswith(TAG):
        return "PuzzleOS" + (tr(" (unfinished)") if entry.name.startswith("PuzzleOS-new") else "")
    if entry.type == BASIC:
        if fs == "ntfs":
            return "Windows (NTFS)"
        if fs.lower() == "bitlocker":
            return "Windows, BitLocker"
        return tr("data (%s)") % (fs or tr("unknown"))
    if entry.type in TYPES:
        return tr(TYPES[entry.type])
    return tr("other: %s") % (child.get("label") or child.get("partlabel") or entry.name or fs or tr("unknown"))


def rows(t, node, job=None):
    """The table as text lines, with the free space; with a job: as it will be afterwards."""
    children = {(c.get("partuuid") or "").lower(): c for c in node.get("children") or []}
    items = [(e.first, e.last, e.slot + 1, what(e, children.get(e.guid, {})), tr("not touched")) for e in t.entries]
    if job:
        names = {"efi": tr("PuzzleOS boot files"), "boot": tr("PuzzleOS kernels"), "root": tr("PuzzleOS system")}
        items += [(p["first"], p["last"], p["slot"] + 1, names[p["role"]], tr("NEW")) for p in job["parts"]]
    taken = sorted((i[0], i[1]) for i in items)
    at = t.first
    for first, last in taken + [(t.last + 1, t.last + 1)]:
        if (first - at) * t.sector >= 16 * gpt.MIB:
            items.append((at, first - 1, None, tr("unallocated"), ""))
        at = max(at, last + 1)
    out = []
    for first, last, number, name, note in sorted(items, key=lambda i: i[0]):
        head = "%3s %9s  " % (number if number else "-", disks.human((last - first + 1) * t.sector))
        mark = note if job else ""
        out.append((head + name[:52 - len(mark)].ljust(53 - len(mark)) + mark).rstrip())
    return out


def sectors(t):
    """Start and end of every partition: with this on a photo the old table can be typed in again."""
    return [tr("%3d  start %-12d end %-12d") % (e.slot + 1, e.first, e.last) for e in t.entries]


def preview(path, t, node, job):
    text = tr("No partition listed as 'not touched' is shrunk, moved, formatted or\nwritten. Only new entries are added to the "
              "partition table.\n\n"
              "BitLocker: if Windows is encrypted (also 'device encryption'), it may\nask for its RECOVERY KEY after this. "
              "Have the key on paper or on your\nphone BEFORE you go on. Without it the Windows files are lost.\n\n"
              "Windows must have been shut down fully, not asleep or hibernated.\n\n"
              "The firmware's start list gets a new entry, PuzzleOS, and starts it\nfirst. No existing entry is removed. "
              "The PuzzleOS menu offers Windows\nif it finds it.\n\n"
              "Take a photo of this screen and of the sector numbers below.")
    return ([tr("Disk %s. Only unallocated space is used.") % os.path.basename(path), "", tr("NOW")] + rows(t, node) +
            ["", tr("AFTERWARDS")] + rows(t, node, job) + [""] + text.split("\n") + sectors(t))


# ---- boot loader, firmware entry, the installed system -------------------------------------------------------------
def grub_block(ids):
    """Entries for Windows on the EFI partitions `ids`. They show only if the Windows loader is there.
    Choosing Windows is not a failed start of PuzzleOS: puzzle_try holds the count from before Unstick's block, which
    comes later in the file, and is put back."""
    if not ids:
        return ""
    lines = [MARK_A, "set timeout_style=menu", "set timeout=10", 'set puzzle_try="${unstick_try}"']
    n = 0
    for i in ids:
        if not re.fullmatch(r"[0-9A-F]{4}-[0-9A-F]{4}", i):
            raise Refuse("unexpected file system id %r" % i)
        n += 1
        title = "Windows" if n == 1 else "Windows (%d)" % n
        lines += ["if search --no-floppy --fs-uuid --set=puzzle_esp %s; then" % i,
                  "if [ -f ($puzzle_esp)/EFI/Microsoft/Boot/bootmgfw.efi ]; then",
                  'menuentry "%s" --id puzzle-windows-%d {' % (title, n)]
        lines += ['  if [ -n "${puzzle_try}" ]; then', "    set unstick_try=${puzzle_try}", "    save_env unstick_try"]
        lines += ["  fi", "  insmod part_gpt", "  insmod fat", "  insmod chain",
                  "  search --no-floppy --fs-uuid --set=root %s" % i,
                  "  chainloader /EFI/Microsoft/Boot/bootmgfw.efi", "}", "fi", "fi"]
    return "\n".join(lines + [MARK_B, ""])


def write_menu(target, ids):
    p = os.path.join(target, "boot/grub2/custom.cfg")
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            old = f.read(1 << 20)
    except FileNotFoundError:
        old = ""
    rest = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B) + r"\n?", "", old, flags=re.S)
    with open(p, "w", encoding="utf-8") as f:
        f.write(grub_block(ids) + rest)


def protect(deploy, partuuid):
    """The installed system keeps OUR EFI partition mounted, and updates the boot loader only then. Without this
    `bootupctl update` takes the first EFI partition of the disk, which is the other system's."""
    with open(os.path.join(deploy, "etc/fstab"), "a+", encoding="utf-8") as f:
        f.seek(0)
        old = f.read()
        f.write("%sPARTUUID=%s /boot/efi vfat umask=0077,shortname=winnt 0 0\n" %
                ("\n" if old and not old.endswith("\n") else "", partuuid))
    p = os.path.join(deploy, DROPIN)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write("# PuzzleOS shares this disk: update only the boot loader on our own EFI partition\n"
                "[Unit]\nRequiresMountsFor=/boot/efi\nConditionPathIsMountPoint=/boot/efi\n")


def firmware(run):
    rc, out = run(["efibootmgr"])
    if rc != 0:
        raise Refuse("the firmware's start entries cannot be read (efibootmgr): %s" % out.strip()[-200:])
    entries = {m.group(1): m.group(0).rstrip() for m in re.finditer(r"^Boot([0-9A-Fa-f]{4})\*?[ \t].*$", out, re.M)}
    order = re.search(r"^BootOrder: *([0-9A-Fa-f,]*)", out, re.M)
    return entries, [x for x in order.group(1).split(",") if x] if order else []


def add_boot_entry(run, disk, number):
    """A new firmware entry for our EFI partition. Every entry that was there must still be there afterwards."""
    entries, order = firmware(run)
    rc, out = run(["efibootmgr", "--create", "--disk", disk, "--part", str(number), "--loader", LOADER, "--label", "PuzzleOS"])
    if rc != 0:
        raise Refuse("the firmware did not take the new start entry: %s" % out.strip()[-200:])
    after, order_after = firmware(run)
    lost = sorted(k for k, v in entries.items() if after.get(k) != v)
    lost += sorted(x for x in order if x not in order_after)
    if lost:
        raise Refuse("firmware start entries changed that should not have: Boot%s. Check the firmware's boot menu." %
                     ", Boot".join(lost))
    if not set(after) - set(entries):
        raise Refuse("the new firmware start entry is not there")


# ---- the steps of the helper ---------------------------------------------------------------------------------------
def run_command(argv):
    p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return p.returncode, p.stdout


class System:
    """root and run are replaced by the tests."""

    def __init__(self, root="", run=run_command):
        self.root, self.run = root, run

    def p(self, path):
        return self.root + path

    def open(self, job, write=False):
        return gpt.Disk(job["disk"], job["sector"], write)


def _expect(t, job):
    if digest(t) != job["digest"]:
        raise Refuse("the partition table is not the one you confirmed: something changed it. Nothing was written.")


def backup(s, job, t):
    """The old table, saved outside the disk: in memory, so it is gone after a restart."""
    d = s.p(BACKUPS)
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, "%s-%s" % (os.path.basename(job["disk"]), digest(t)[:8]))
    rc, out = s.run(["sfdisk", "--dump", job["disk"]])
    out = out[max(out.find("label:"), 0):]  # warnings before it would make sfdisk reject the file
    if rc != 0 or "start=" not in out and t.entries:
        raise Refuse("the old partition table could not be saved, so nothing was written: %s" % out.strip()[-200:])
    with open(base + ".sfdisk", "w") as f:
        f.write(out)
    with open(base + ".bin", "wb") as f:
        f.write(t.raw())
    return base


def _others_same(before, after, slots):
    for i, (x, y) in enumerate(zip(gpt.slots_of(before.array), gpt.slots_of(after.array))):
        if i not in slots and x != y:
            return False
    return before.mbr == after.mbr and before.disk_guid == after.disk_guid and len(before.array) == len(after.array)


def _change(s, job, make, expect_job=True):
    """Writes the entries make(table) gives ({slot: 128 bytes}) and proves that nothing else changed."""
    with s.open(job, write=True) as d:
        t = table(d)
        _expect(t, job)
        changes = make(t)
        slots = gpt.slots_of(t.array)
        for i, raw in changes.items():
            slots[i] = raw
        array = b"".join(slots)
        ordered = sorted((e.first, e.last) for e in gpt.entries_of(array))
        if any(a[1] >= b[0] for a, b in zip(ordered, ordered[1:])) or \
                any(not t.first <= first <= last <= t.last for first, last in ordered):
            raise Refuse("internal check failed: the new table would not be sound. Nothing was written.")
        saved = backup(s, job, t)
        gpt.write(d, t, array)
        try:
            new = table(d)
            good = not new.damaged and new.array == array and _others_same(t, new, set(changes))
        except Refuse:
            good = False
        if not good:
            raise Refuse("STOP: the table on the disk is not what was written. Nothing else is done and nothing is\n"
                         "restored by itself. The old table is in %s.sfdisk (in memory only: copy it or\n"
                         "photograph it before a restart). To put it back:\n"
                         "sfdisk --wipe never --wipe-partitions never %s < %s.sfdisk" % (saved, job["disk"], saved))
    return saved


def add(s, job):
    def make(t):
        first, last = job["region"]
        align = gpt.MIB // t.sector
        if not any(r[0] <= first and last <= r[1] for r in t.free_regions()) or [p["role"] for p in job["parts"]] != list(ROLES):
            raise Refuse("the space that was free is not free any more. Nothing was written.")
        out, at = {}, first
        for p in job["parts"]:
            entry = gpt.pack_entry(p["type"], p["guid"], p["first"], p["last"], UNFINISHED[p["role"]])
            if p["first"] != at or p["first"] % align or p["last"] > last or p["slot"] not in t.free_slots() \
                    or p["slot"] in out or role_of(gpt.Entry(p["slot"], entry), t.sector, UNFINISHED) != p["role"]:
                raise Refuse("internal check failed: the planned partitions are not right. Nothing was written.")
            out[p["slot"]], at = entry, p["last"] + 1
        return out
    return _change(s, job, make)


def verify(s, job, role):
    """The device of our partition, found by the GUID we chose, after proving it is the one in the table."""
    p = next(p for p in job["parts"] if p["role"] == role)
    link = s.p(by_partuuid(p["guid"]))
    if not os.path.exists(link):
        raise Refuse("the system does not show the new partition for %s. Nothing on it was formatted." % role)
    node = os.path.realpath(link)
    name = os.path.basename(node)
    sysfs = os.path.realpath(s.p("/sys/class/block/" + name))

    def number(n):
        with open(os.path.join(sysfs, n)) as f:
            return int(f.read())
    ss = job["sector"]
    with s.open(job) as d:
        entry = next((e for e in table(d).entries if e.guid == p["guid"]), None)
    ok = entry and (entry.first, entry.last, entry.slot) == (p["first"], p["last"], p["slot"]) \
        and role_of(entry, ss, UNFINISHED) == role and os.path.exists(os.path.join(sysfs, "partition")) \
        and os.path.basename(os.path.dirname(sysfs)) == os.path.basename(os.path.realpath(job["disk"])) \
        and number("start") * 512 == p["first"] * ss and number("size") * 512 == (p["last"] - p["first"] + 1) * ss
    if not ok:
        raise Refuse("the partition %s does not match what was made for %s. It was not formatted." % (name, role))
    return node


def check(s, job, role=None):
    for r in (role,) if role else ROLES:
        print("ok: %s is %s" % (r, verify(s, job, r)))


def format_part(s, job, role):
    node = verify(s, job, role)
    # not "EFI" or "boot": another system on this disk may mount or search its own by those names
    mkfs = {"efi": ["mkfs.fat", "-F", "32", "-n", "PZEFI"], "boot": ["mkfs.ext4", "-F", "-q", "-L", "pzboot"],
            "root": ["mkfs.btrfs", "--force", "--label", "puzzleos"]}[role]
    for argv in (["wipefs", "--all", "--force", node], mkfs + [node]):
        rc, out = s.run(argv)
        if rc != 0:
            raise Refuse("%s failed: %s" % (argv[0], out.strip()[-300:]))


def mounted(s, job):
    """bootupctl writes to whatever FAT file system is mounted at TARGET/boot/efi: it has to be ours."""
    node = verify(s, job, "efi")
    rc, out = s.run(["findmnt", "-n", "-o", "SOURCE", "-M", TARGET + "/boot/efi"])
    if rc != 0 or os.path.realpath(s.p(out.strip())) != node and out.strip() != node:
        raise Refuse("the EFI partition mounted for the boot loader is not ours. Nothing was written to it.")


def installed_loader(s, job):
    for f in ("/boot/efi/EFI/fedora/shimx64.efi", "/boot/efi/EFI/fedora/grub.cfg", "/boot/grub2/grub.cfg"):
        if not os.path.isfile(s.p(TARGET + f)):
            raise Refuse("the boot loader is not complete: %s is missing" % f)


def system(s, job):
    found = glob.glob(s.p(TARGET) + "/ostree/deploy/default/deploy/*.0")
    if len(found) != 1:
        raise Refuse("expected one installed system, found %d" % len(found))
    protect(found[0], next(p["guid"] for p in job["parts"] if p["role"] == "efi"))
    write_menu(s.p(TARGET), job["esps"])


def preflight(s, job):
    if not os.path.isdir(s.p("/sys/firmware/efi")):
        raise Refuse("the computer was not started in UEFI mode. Nothing was changed.")
    firmware(s.run)
    with s.open(job, write=True) as d:
        t = table(d)
        _expect(t, job)
        print("old table saved in %s.sfdisk" % backup(s, job, t))


def boot_entry(s, job):
    if "parts" not in job:  # the whole disk was erased: our EFI partition is its first
        add_boot_entry(s.run, job["disk"], 1)
        return
    with s.open(job) as d:
        t = table(d)
    for p in job["parts"]:
        if not any(e.guid == p["guid"] and e.slot == p["slot"] for e in t.entries):
            raise Refuse("our partitions are not where they were made; no firmware entry was added")
    add_boot_entry(s.run, job["disk"], number_of(job, "efi"))


def finish(s, job):
    """The last step: the names say 'finished', so no later run offers to remove these."""
    with s.open(job) as d:
        now = digest(table(d))

    def make(t):
        out = {}
        for p in job["parts"]:
            e = next((e for e in t.entries if e.guid == p["guid"]), None)
            if not e or role_of(e, t.sector, UNFINISHED) != p["role"]:
                raise Refuse("our partitions are not as they were made")
            out[e.slot] = gpt.pack_entry(e.type, e.guid, e.first, e.last, FINISHED[p["role"]])
        return out
    _change(s, dict(job, digest=now), make)


def remove(s, job):
    """Takes our unfinished entries out again (job["guids"]) and makes the two copies of the table agree."""
    def make(t):
        out = {}
        for guid in job["guids"]:
            e = next((e for e in t.entries if e.guid == guid), None)
            if not e or not role_of(e, t.sector, UNFINISHED):
                raise Refuse("that is not an unfinished partition of PuzzleOS. Nothing was written.")
            out[e.slot] = bytes(128)
        return out
    _change(s, job, make)
    s.run(["partprobe", job["disk"]])
    s.run(["udevadm", "settle", "--timeout=30"])


STEPS = {"preflight": preflight, "add": add, "check": check, "format": format_part, "mounted": mounted,
         "loader": installed_loader, "system": system, "entry": boot_entry, "finish": finish, "remove": remove}


def main(argv, stdin=None, s=None):
    try:
        if not argv or argv[0] not in STEPS or len(argv) > (2 if argv[0] in ("check", "format") else 1):
            raise Refuse("usage: beside %s [efi|boot|root] < job.json" % "|".join(STEPS))
        if len(argv) == 2 and argv[1] not in ROLES or argv[0] == "format" and len(argv) != 2:
            raise Refuse("unknown partition")
        job = json.load(stdin or sys.stdin)
        validate.check_disk_path(job["disk"])
        if not all(re.fullmatch(r"[0-9a-f-]{36}", p["guid"]) and p["guid"].endswith(TAG) for p in job.get("parts", [])):
            raise Refuse("unexpected partition ids")
        STEPS[argv[0]](s or System(), job, *argv[1:])
    except (Refuse, validate.InputError, OSError, ValueError, KeyError) as e:
        print("%s" % e)
        return 1
    return 0
