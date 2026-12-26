#!/usr/bin/env python3
"""Tests of installing next to another system. No root and no real disk: a disk is a sparse image file made by sfdisk
(an independent tool), sysfs, /dev/disk and /var are a folder, programs are played. TEST_LIB=<dir with puzzlelib> lets
negative-control-beside.sh test mutated copies. Set TMPDIR to a folder on a real disk. SPDX-License-Identifier: Apache-2.0"""
import hashlib
import io
import json
import os
import re
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
import uuid
import zlib
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LIB = os.environ.get("TEST_LIB") or os.path.join(ROOT, "console_files", "usr", "lib", "puzzle")
sys.path.insert(0, LIB)
sys.dont_write_bytecode = True
from puzzlelib import beside, disks, engine, gpt  # noqa: E402

MIB = 1024 ** 2
# small stand-ins, so that whole partitions can be checksummed
beside.ESP_SIZE, beside.BOOT_SIZE, beside.MIN_FREE = 4 * MIB, 8 * MIB, 64 * MIB

SFDISK = ["sfdisk"] if shutil.which("sfdisk") else ["distrobox-host-exec", "sfdisk"]
ESP, BASIC, LINUX = gpt.ESP, beside.BASIC, gpt.LINUX
MSR, RECOVERY = "e3c9e316-0b5c-4db8-817d-f92df00215ae", "de94bba4-06d1-4d40-a16a-bfd50179d6ac"
SWAP, ROOTX = "0657fd6d-a4ab-43c4-84e5-0933c84b4f4f", "4f68bce3-e8cd-4db1-96e7-fbcaf984b709"
VENDOR = "bfbfafe7-a34f-448a-9a5b-6213eb736c22"
GUIDS = ["11111111-1111-4111-8111-" + beside.TAG, "22222222-2222-4222-8222-" + beside.TAG, "33333333-3333-4333-8333-" + beside.TAG]

WIN = [("EFI system partition", ESP, 16, None), ("Microsoft reserved", MSR, 4, None), ("Basic data", BASIC, 48, "ntfs"),
       ("Recovery", RECOVERY, 12, "ntfs")]
# (partitions as (name, type, MiB, fstype), "free" marks the gap), disk MiB
LAYOUTS = {
    "windows-free-middle": ([WIN[0], WIN[1], WIN[2], ("free", None, 128, None), WIN[3]], 224),
    "windows-free-end": (WIN + [("free", None, 160, None)], 256),
    "maker": ([("SYSTEM", ESP, 16, "vfat"), ("Vendor recovery", VENDOR, 20, "ntfs"), WIN[1], WIN[2],
               ("free", None, 100, None), ("DIAGS", "de94bba4-06d1-4d40-a16a-bfd50179d6ac", 8, "vfat"),
               ("MYASUS", BASIC, 8, "vfat")], 232),
    "other-linux": ([("ESP", ESP, 12, "vfat"), ("boot", LINUX, 16, "ext4"), ("root", ROOTX, 40, "btrfs"),
                     ("swap", SWAP, 8, "swap"), ("free", None, 96, None)], 184),
    "two-regions": ([WIN[0], ("free", None, 80, None), WIN[2], ("free", None, 120, None), WIN[3]], 296),
    "no-free": (WIN, 88),
    "small-free": (WIN + [("free", None, 40, None)], 128),
}


def sfdisk(args, stdin=None):
    return subprocess.run(SFDISK + args, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True, check=True).stdout


TEMPLATES = tempfile.TemporaryDirectory(prefix="beside-t-")


class Image:
    made = {}

    def __init__(self, folder, layout="windows-free-middle", sector=512, parts=None, total=None):
        self.path = os.path.join(folder, "disk-%s.img" % uuid.uuid4().hex[:8])
        self.sector = sector
        key = (layout, sector)
        if not parts and key in self.made:
            template, self.names = self.made[key]
            subprocess.run(["cp", "--sparse=always", "--reflink=auto", template, self.path], check=True)
            return
        spec, size = (parts, total) if parts else LAYOUTS[layout]
        with open(self.path, "wb") as f:
            f.truncate((size + 2) * MIB)
        lines, at, self.names = ["label: gpt"], 1, []
        for name, type_, mib, fs in spec:
            if name != "free":
                lines.append('start=%d, size=%d, type=%s, name="%s", uuid=%s%s' % (
                    at * MIB // sector, mib * MIB // sector, type_, name, uuid.uuid4(),
                    ', attrs="RequiredPartition"' if type_ == RECOVERY else ""))
                self.names.append(fs)
            at += mib
        sfdisk(["--sector-size", str(sector), "--quiet", self.path] if sector != 512 else ["--quiet", self.path],
               "\n".join(lines) + "\n")
        self.fill()
        if not parts:
            template = os.path.join(TEMPLATES.name, "%s-%d.img" % key)
            subprocess.run(["cp", "--sparse=always", "--reflink=auto", self.path, template], check=True)
            self.made[key] = (template, self.names)

    def table(self):
        with self.open() as d:
            return beside.table(d)

    def open(self, write=False):
        return gpt.Disk(self.path, self.sector, write)

    def fill(self):
        """Every partition gets its own bytes, at the start, in the middle and at the very end."""
        with open(self.path, "r+b") as f:
            for e in self.table().entries:
                first, length = e.first * self.sector, (e.last - e.first + 1) * self.sector
                for off in (0, length // 2, length - 65536):
                    f.seek(first + off)
                    f.write(hashlib.sha256(e.guid.encode()).digest() * 2048)

    def node(self):
        """What lsblk says about it."""
        children = []
        for e, fs in zip(self.table().entries, self.names):
            children.append({"name": "vda%d" % (e.slot + 1), "path": "/dev/vda%d" % (e.slot + 1), "type": "part", "fstype": fs,
                             "partuuid": e.guid, "parttype": e.type, "partlabel": e.name, "uuid": "AB12-CD34" if e.type == ESP else None,
                             "size": (e.last - e.first + 1) * self.sector, "mountpoints": [None]})
        return {"name": "vda", "path": "/dev/vda", "type": "disk", "size": os.path.getsize(self.path), "fstype": None,
                "mountpoints": [None], "children": children}

    def area_hash(self, first, last):
        h = hashlib.sha256()
        with open(self.path, "rb") as f:
            f.seek(first * self.sector)
            left = (last - first + 1) * self.sector
            while left:
                block = f.read(min(left, 4 * MIB))
                h.update(block)
                left -= len(block)
        return h.hexdigest()

    def foreign(self):
        """Entry bytes and content checksum of every partition we did not make."""
        with self.open() as d:
            t = beside.table(d)
        return {e.slot: (e.raw, self.area_hash(e.first, e.last)) for e in t.entries if not e.guid.endswith(beside.TAG)}

    def copies(self):
        """The raw entry slots of every copy that a system would accept as sound."""
        out = []
        with self.open() as d:
            for lba in (1, d.size // d.sector - 1):
                try:
                    c = gpt.Copy(d, lba, "")
                except gpt.Refuse:
                    continue
                if c.ok:
                    out.append(gpt.slots_of(c.array))
        return out

    def gpt_bytes(self):
        with self.open() as d:
            return beside.table(d).raw()

    def dump_lines(self):
        return [x.split(":", 1)[1] for x in sfdisk(["--sector-size", str(self.sector), "--dump", self.path] if self.sector != 512
                                                    else ["--dump", self.path]).splitlines() if "start=" in x]


def differs(a, b, lo, hi):
    """Is any byte in [lo, hi) of the two files different? Read in pieces: images are large and sparse."""
    with open(a, "rb") as x, open(b, "rb") as y:
        x.seek(lo)
        y.seek(lo)
        while lo < hi:
            n = min(hi - lo, MIB)
            if x.read(n) != y.read(n):
                return lo
            lo += n
    return None


def job_for(img, luks=False, esp_ids=("AB12-CD34",), guids=GUIDS):
    a = beside.analyze(img.path, img.node(), img.sector, uefi=True)
    assert a.can, a.reason
    job = beside.make_job(img.path, a.table, a.regions[0], guids, luks, esp_ids)
    job["disk"] = "/dev/vda"  # what the plan says; the tests' System opens the image instead
    return job


class Cut(Exception):
    pass


class CutDisk(gpt.Disk):
    """Writes are recorded; the k-th one never happens (torn: only its first half does) and the power is off."""

    def __init__(self, path, sector, write, state):
        super().__init__(path, sector, write)
        self.state = state

    def write(self, offset, data):
        self.state["writes"].append((offset, len(data)))
        if len(self.state["writes"]) == self.state.get("cut"):
            if self.state.get("torn"):
                super().write(offset, data[:len(data) // 2])
            raise Cut()
        super().write(offset, data)


class FakeSystem(beside.System):
    """The machine around the image: /dev/disk/by-partuuid and sysfs are folders that partprobe fills."""

    def __init__(self, img, folder):
        super().__init__(root=tempfile.mkdtemp(dir=folder), run=self.command)
        self.img = img
        self.state = {"writes": []}
        self.calls = []
        self.boot = {"0000": "Boot0000* Windows Boot Manager\tHD(1,GPT,x)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)",
                     "0001": "Boot0001* Fedora\tHD(1,GPT,y)/File(\\EFI\\fedora\\shimx64.efi)"}
        self.order = ["0000", "0001"]
        for d in ("/sys/firmware/efi", "/sys/class/block", "/dev/disk/by-partuuid", "/sys/devices/vda"):
            os.makedirs(self.p(d))

    def open(self, job, write=False):
        return CutDisk(self.img.path, job["sector"], write, self.state)

    def publish(self):
        """What the kernel and udev do after the table was read again."""
        with self.img.open() as d:
            try:
                t = beside.table(d)
            except gpt.Refuse:
                return
        for e in t.entries:
            name, ss = "vda%d" % (e.slot + 1), self.img.sector
            d = self.p("/sys/devices/vda/" + name)
            os.makedirs(d, exist_ok=True)
            for f, v in (("partition", e.slot + 1), ("start", e.first * ss // 512), ("size", (e.last - e.first + 1) * ss // 512)):
                with open(os.path.join(d, f), "w") as h:
                    h.write("%d\n" % v)
            for link, target in ((self.p("/sys/class/block/" + name), d),
                                 (self.p("/dev/disk/by-partuuid/" + e.guid), self.p("/dev/" + name))):
                if not os.path.lexists(link):
                    os.symlink(target, link)
            open(self.p("/dev/" + name), "w").close()

    def command(self, argv):
        self.calls.append(argv)
        if argv[0] == "sfdisk":
            return 0, sfdisk(["--sector-size", str(self.img.sector), "--dump", self.img.path] if self.img.sector != 512
                             else ["--dump", self.img.path])
        if argv[0] == "efibootmgr":
            if "--create" in argv:
                self.boot["0002"] = "Boot0002* PuzzleOS\tHD(%s,GPT,z)/File(\\EFI\\fedora\\shimx64.efi)" % argv[argv.index("--part") + 1]
                self.order.insert(0, "0002")
            return 0, "BootCurrent: 0001\nBootOrder: %s\n%s\n" % (",".join(self.order), "\n".join(self.boot.values()))
        if argv[0] == "findmnt":
            job = self.job
            return 0, os.path.realpath(self.p(beside.path_of(job, "efi"))) + "\n"
        if argv[0].startswith("mkfs.") or argv[0] == "wipefs":
            name = os.path.basename(argv[-1])
            with open(self.p("/sys/devices/vda/%s/start" % name)) as f:
                start = int(f.read()) * 512
            with open(self.img.path, "r+b") as f:
                f.seek(start)
                f.write(argv[0].encode().ljust(512, b"."))
        return 0, ""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="beside-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def machine(self, layout="windows-free-middle", **kw):
        img = Image(self.tmp, layout, **kw)
        s = FakeSystem(img, self.tmp)
        return img, s

    def step(self, s, fn, job, *args):
        s.job = job
        with redirect_stdout(io.StringIO()):
            return fn(s, job, *args)

    def clear(self, img, s):
        """What the installer does on the next run: offer to remove what is unfinished, and do it."""
        a = beside.analyze(img.path, img.node_now(), img.sector, uefi=True)
        if a.unfinished or a.repair:
            self.step(s, beside.remove, {"disk": "/dev/vda", "sector": img.sector, "digest": beside.digest(a.table),
                                         "guids": [e.guid for e in a.unfinished]})
        return a


def node_now(img):
    return {"name": "vda", "path": "/dev/vda", "fstype": None, "children": []}


Image.node_now = node_now


class Analyze(Base):
    def test_layouts_that_take_a_second_system(self):
        for name in ("windows-free-middle", "windows-free-end", "maker", "other-linux", "two-regions"):
            for ss in (512, 4096):
                with self.subTest(name=name, sector=ss):
                    img = Image(self.tmp, name, sector=ss)
                    a = beside.analyze(img.path, img.node(), ss, uefi=True)
                    self.assertTrue(a.can, a.reason)
                    first, last = a.regions[0]
                    self.assertEqual(first % (MIB // ss), 0)
                    self.assertEqual((last + 1) % (MIB // ss), 0)
                    for e in a.table.entries:
                        self.assertTrue(e.last < first or e.first > last)

    def test_two_regions_largest_first(self):
        img = Image(self.tmp, "two-regions")
        a = beside.analyze(img.path, img.node(), 512, uefi=True)
        self.assertEqual([(last - first + 1) * 512 // MIB for first, last in a.regions][0], 120)
        self.assertEqual(len(a.regions), 2)

    def reason(self, img, node=None, **kw):
        a = beside.analyze(img.path, node or img.node(), img.sector, uefi=kw.get("uefi", True))
        self.assertFalse(a.can)
        return a.reason

    def test_refusals(self):
        self.assertIn("not enough unallocated", self.reason(Image(self.tmp, "no-free")))
        self.assertIn("not enough unallocated", self.reason(Image(self.tmp, "small-free")))
        img = Image(self.tmp)
        self.assertIn("UEFI", self.reason(img, uefi=False))
        node = img.node()
        node["children"][2]["mountpoints"] = ["/mnt/x"]
        self.assertIn("in use", self.reason(img, node))
        node = img.node()
        node["children"][2]["children"] = [{"name": "dm-0"}]
        self.assertIn("in use", self.reason(img, node))
        self.assertIn("RAID", self.reason(img, dict(img.node(), fstype="isw_raid_member")))
        for type_, word in (("af9b60a0-1431-4f62-bc68-3311714a69ad", "dynamic"), ("5808c8aa-7e8f-42e0-85d2-e1e90434cfb3", "dynamic"),
                            ("e75caf8f-f680-4cee-afa3-b001e56efc2d", "Storage Spaces")):
            img = Image(self.tmp, parts=[WIN[0], ("x", type_, 16, None)], total=200)
            self.assertIn(word, self.reason(img))

    def poke(self, img, offset, data):
        with open(img.path, "r+b") as f:
            f.seek(offset)
            f.write(data)

    def test_broken_tables(self):
        def broken(offset_of, data=b"\xa5" * 8):
            img = Image(self.tmp)
            node = img.node()
            size = os.path.getsize(img.path)
            self.poke(img, offset_of(size), data)
            return self.reason(img, node)
        self.assertIn("backup", broken(lambda n: n - 512 + 40))                   # backup header
        self.assertIn("do not match", broken(lambda n: n - 33 * 512 + 40))        # a foreign entry in the backup array
        self.assertIn("damaged", broken(lambda n: 512 + 40))                      # primary header
        self.assertIn("do not match", broken(lambda n: 1024 + 40))                # a foreign entry in the primary array
        self.assertIn("backup", broken(lambda n: n - 512, bytes(512)))            # no backup at all
        img = Image(self.tmp)
        with open(img.path, "ab") as f:
            f.truncate(os.path.getsize(img.path) + 64 * MIB)                      # cloned to a larger disk
        self.assertIn("not at the end", self.reason(img, img.node_now()))

    def test_mbr_hybrid_and_empty(self):
        p = os.path.join(self.tmp, "mbr.img")
        with open(p, "wb") as f:
            f.truncate(200 * MIB)
        self.assertIn("no GPT", beside.analyze(p, {}, 512, uefi=True).reason)
        sfdisk(["--quiet", p], "label: dos\nstart=2048, size=40960, type=7\n")
        self.assertIn("MBR", beside.analyze(p, {}, 512, uefi=True).reason)
        img = Image(self.tmp)
        node = img.node()
        self.poke(img, 446 + 16 + 4, b"\x07")
        self.assertIn("hybrid", self.reason(img, node))

    def rewrite(self, img, change):
        """Changes the entry array in both copies with right checksums: a table that is wrong but not damaged."""
        with img.open(True) as d:
            t = beside.table(d)
            gpt.write(d, t, change(t))

    def test_a_whole_disk_file_system_is_not_called_empty(self):
        d = {"name": "sdb", "path": "/dev/sdb", "fstype": "ext4", "label": "photos", "children": []}
        self.assertEqual(disks.contents(d), ["the whole disk holds ext4  'photos'"])
        self.assertEqual(disks.contents({"name": "sdb", "fstype": None}), ["empty (no partitions)"])

    def test_overlap_and_full_table(self):
        img = Image(self.tmp)
        node = img.node()

        def overlap(t):
            slots = gpt.slots_of(t.array)
            e = t.entries[2]
            slots[9] = gpt.pack_entry(BASIC, str(uuid.uuid4()), e.first + 2048, e.last, "bad")
            return b"".join(slots)
        self.rewrite(img, overlap)
        self.assertIn("overlap", self.reason(img, node))
        parts = [("p%d" % i, LINUX, 1, None) for i in range(128)] + [("free", None, 100, None)]
        img = Image(self.tmp, parts=parts, total=236)
        self.assertEqual(len(img.table().entries), 128)
        self.assertIn("no free entries", self.reason(img))


class Add(Base):
    def test_only_new_entries_and_nothing_else_changes(self):
        for layout in ("windows-free-middle", "windows-free-end", "maker", "other-linux", "two-regions"):
            for ss in (512, 4096):
                with self.subTest(layout=layout, sector=ss):
                    img, s = self.machine(layout, sector=ss)
                    before, dump, raw = img.foreign(), img.dump_lines(), img.gpt_bytes()
                    job = job_for(img)
                    self.step(s, beside.preflight, job)
                    self.assertEqual(img.gpt_bytes(), raw)          # preflight writes nothing
                    self.step(s, beside.add, job)
                    self.assertEqual(img.foreign(), before)
                    after = img.dump_lines()
                    self.assertEqual(len(after), len(dump) + 3)
                    self.assertTrue(set(dump) <= set(after))         # sfdisk reads the same foreign entries
                    self.assertNotIn("orrupt", sfdisk(["--sector-size", str(ss), "--verify", img.path] if ss != 512
                                                      else ["--verify", img.path]))
                    t = img.table()
                    self.assertFalse(t.damaged)
                    self.assertEqual(t.mbr, raw[:ss])
                    ours = [e for e in t.entries if e.guid.endswith(beside.TAG)]
                    self.assertEqual([e.guid for e in sorted(ours, key=lambda e: e.first)], GUIDS)
                    self.assertEqual([(e.last - e.first + 1) * ss for e in sorted(ours, key=lambda e: e.first)][:2],
                                     [beside.ESP_SIZE, beside.BOOT_SIZE])

    def test_free_slot_is_used_and_numbers_stay(self):
        img, s = self.machine()
        with img.open(True) as d:                 # a hole in the numbering, as after deleting a partition
            t = beside.table(d)
            slots = gpt.slots_of(t.array)
            slots[6], slots[3] = slots[3], bytes(128)
            gpt.write(d, t, b"".join(slots))
        before = img.foreign()
        self.step(s, beside.add, job_for(img))
        self.assertEqual(img.foreign(), before)
        self.assertEqual(sorted(e.slot for e in img.table().entries), [0, 1, 2, 3, 4, 5, 6])

    def test_table_changed_after_the_confirmation(self):
        img, s = self.machine()
        job = job_for(img)
        sfdisk(["--quiet", "--delete", img.path, "4"])
        raw = img.gpt_bytes()
        with self.assertRaisesRegex(beside.Refuse, "changed"):
            self.step(s, beside.add, job)
        self.assertEqual(img.gpt_bytes(), raw)
        self.assertEqual(s.state["writes"], [])

    def test_wrong_plans_are_refused_before_writing(self):
        img, s = self.machine()
        good = job_for(img)
        windows = img.table().entries[2]

        def bad(change):
            job = json.loads(json.dumps(good))
            change(job)
            with self.assertRaises(beside.Refuse):
                self.step(s, beside.add, job)
            self.assertEqual(s.state["writes"], [])
        bad(lambda j: j["parts"][0].update(first=windows.first, last=windows.first + beside.ESP_SIZE // 512 - 1))
        bad(lambda j: j["parts"][2].update(slot=2))                       # Windows' slot
        bad(lambda j: j["parts"][2].update(slot=j["parts"][1]["slot"]))
        bad(lambda j: j["parts"][2].update(last=j["region"][1] + 2048))
        bad(lambda j: j.update(region=[windows.first, windows.last]))
        bad(lambda j: j["parts"][1].update(first=j["parts"][1]["first"] + 1, last=j["parts"][1]["last"] + 1))
        bad(lambda j: j["parts"][0].update(guid=str(uuid.uuid4())))
        bad(lambda j: j["parts"].pop())

    def test_no_backup_no_write(self):
        img, s = self.machine()
        job = job_for(img)
        s.run = lambda argv: (1, "nope")
        with self.assertRaisesRegex(beside.Refuse, "nothing was written"):
            self.step(s, beside.add, job)
        self.assertEqual(s.state["writes"], [])

    def test_the_saved_copy_brings_the_old_table_back(self):
        img, s = self.machine()
        lines, before = img.dump_lines(), img.foreign()
        self.step(s, beside.add, job_for(img))
        saved = [f for f in os.listdir(s.p(beside.BACKUPS)) if f.endswith(".sfdisk")]
        with open(os.path.join(s.p(beside.BACKUPS), saved[0])) as f:
            sfdisk(["--quiet", "--wipe", "never", "--wipe-partitions", "never", img.path], f.read())
        self.assertEqual(img.foreign(), before)
        self.assertEqual(img.dump_lines(), lines)

    def test_the_saved_copy_of_a_damaged_table_is_usable(self):
        img, s = self.machine()
        self.step(s, beside.add, job_for(img))
        with open(img.path, "r+b") as f:
            f.seek(2 * 512 + 4 * 128 + 50)
            f.write(b"x")                                   # the first copy no longer fits its checksum
        t = img.table()
        self.assertTrue(t.damaged)
        lines = img.dump_lines()
        with redirect_stdout(io.StringIO()):
            saved = beside.backup(s, {"disk": img.path}, t)
        with open(saved + ".sfdisk") as f:
            script = f.read()
        self.assertTrue(script.startswith("label:"), script[:80])
        sfdisk(["--quiet", "--wipe", "never", "--wipe-partitions", "never", img.path], script)
        self.assertEqual(img.dump_lines(), lines)

    def test_mismatch_after_writing_stops(self):
        real = gpt.write
        self.addCleanup(setattr, gpt, "write", real)

        def liar(disk, t, array):       # a writer that changes a foreign entry and gets every checksum right
            at = 4 * 128 + 60
            real(disk, t, array[:at] + bytes([array[at] ^ 1]) + array[at + 1:])

        class Torn(CutDisk):            # and one whose array does not fit its checksum
            def write(self, offset, data):
                super().write(offset, data if data[:8] == b"EFI PART" else data[:60] + bytes([data[60] ^ 1]) + data[61:])
        for case in ("consistent", "checksum"):
            img, s = self.machine("maker")
            job = job_for(img)
            gpt.write = liar if case == "consistent" else real
            if case == "checksum":
                s.open = lambda job, write=False: Torn(img.path, 512, write, s.state)
            with self.subTest(case=case):
                with self.assertRaisesRegex(beside.Refuse, "STOP(.|\n)*--wipe-partitions never /dev/vda <"):
                    self.step(s, beside.add, job)
                self.assertFalse(any(c[0].startswith("mkfs") for c in s.calls))


class Verify(Base):
    def ready(self):
        img, s = self.machine()
        job = job_for(img)
        self.step(s, beside.add, job)
        s.publish()
        return img, s, job

    def test_format_only_ours(self):
        img, s, job = self.ready()
        before = img.foreign()
        for role in beside.ROLES:
            self.step(s, beside.format_part, job, role)
        self.assertEqual(img.foreign(), before)
        self.assertEqual([c[0] for c in s.calls if c[0].startswith("mkfs")], ["mkfs.fat", "mkfs.ext4", "mkfs.btrfs"])

    def refused(self, s, job, role="efi"):
        with self.assertRaises(beside.Refuse):
            self.step(s, beside.format_part, job, role)
        self.assertFalse(any(c[0] == "wipefs" or c[0].startswith("mkfs") for c in s.calls))

    def test_anything_odd_means_no_format(self):
        img, s, job = self.ready()
        link = s.p(beside.path_of(job, "efi"))
        node = os.readlink(link)
        os.unlink(link)
        self.refused(s, job)                                             # no such partition shown
        os.symlink(s.p("/dev/vda1"), link)
        self.refused(s, job)                                             # the name points at Windows' partition
        os.unlink(link)
        os.symlink(node, link)
        sysfs = s.p("/sys/devices/vda/" + os.path.basename(node))
        for f in ("start", "size"):
            old = open(os.path.join(sysfs, f)).read()
            open(os.path.join(sysfs, f), "w").write("12345\n")
            self.refused(s, job)                                         # the kernel sees something else
            open(os.path.join(sysfs, f), "w").write(old)
        other = s.p("/sys/devices/sdb/" + os.path.basename(node))
        shutil.copytree(sysfs, other)
        os.unlink(s.p("/sys/class/block/" + os.path.basename(node)))
        os.symlink(other, s.p("/sys/class/block/" + os.path.basename(node)))
        self.refused(s, job)                                             # another disk
        windows = img.table().entries[2]
        lie = json.loads(json.dumps(job))
        lie["parts"][0]["guid"] = windows.guid
        self.refused(s, lie)

    def test_loader_only_to_our_efi_partition(self):
        img, s, job = self.ready()
        self.step(s, beside.mounted, job)
        s.run = lambda argv: (0, "/dev/vda1\n")
        with self.assertRaisesRegex(beside.Refuse, "not ours"):
            self.step(s, beside.mounted, job)
        with self.assertRaisesRegex(beside.Refuse, "missing"):
            self.step(s, beside.installed_loader, job)

    def test_no_boot_entry_is_lost(self):
        img, s, job = self.ready()
        old = dict(s.boot)
        self.step(s, beside.boot_entry, job)
        self.assertTrue(all(s.boot[k] == v for k, v in old.items()))
        self.assertEqual(s.order, ["0002", "0000", "0001"])
        create = next(c for c in s.calls if "--create" in c)
        self.assertEqual(create[create.index("--part") + 1], str(beside.number_of(job, "efi")))
        self.assertFalse({"-B", "--delete-bootnum", "-o", "--bootorder"} & {a for c in s.calls for a in c})
        real = s.command

        def eats(argv):
            if "--create" in argv:
                del s.boot["0000"]
            return real(argv)
        with self.assertRaisesRegex(beside.Refuse, "Boot0000"):
            beside.add_boot_entry(eats, "/dev/vda", 5)
        with self.assertRaisesRegex(beside.Refuse, "did not take"):
            beside.add_boot_entry(lambda a: (1, "full") if "--create" in a else real(a), "/dev/vda", 5)

    def test_new_file_systems_take_no_name_another_system_may_look_for(self):
        img, s, job = self.ready()
        for role in ("efi", "boot"):
            self.step(s, beside.format_part, job, role)
        mkfs = {c[0]: c for c in s.calls if c[0].startswith("mkfs")}
        self.assertEqual(mkfs["mkfs.fat"][mkfs["mkfs.fat"].index("-n") + 1], "PZEFI")
        self.assertEqual(mkfs["mkfs.ext4"][mkfs["mkfs.ext4"].index("-L") + 1], "pzboot")

    def test_entry_after_erasing_the_whole_disk(self):
        img, s = self.machine()
        old = dict(s.boot)
        self.step(s, beside.boot_entry, {"disk": "/dev/vda"})
        self.assertTrue(all(s.boot[k] == v for k, v in old.items()))       # also the "Fedora" of another disk
        create = next(c for c in s.calls if "--create" in c)
        self.assertEqual(create[2:6], ["--disk", "/dev/vda", "--part", "1"])

    def test_finished_is_never_offered_for_removal(self):
        img, s, job = self.ready()
        self.assertEqual(len(beside.analyze(img.path, img.node_now(), 512, uefi=True).unfinished), 3)
        before = img.foreign()
        self.step(s, beside.finish, job)
        self.assertEqual(img.foreign(), before)
        a = beside.analyze(img.path, img.node_now(), 512, uefi=True)
        self.assertEqual((a.unfinished, a.repair), ([], False))
        with self.assertRaises(beside.Refuse):
            self.step(s, beside.remove, {"disk": "/dev/vda", "sector": 512, "digest": beside.digest(a.table), "guids": [GUIDS[0]]})

    def test_remove_refuses_foreign_partitions(self):
        img, s = self.machine()
        raw, t = img.gpt_bytes(), img.table()
        for e in t.entries:
            with self.assertRaises(beside.Refuse):
                self.step(s, beside.remove, {"disk": "/dev/vda", "sector": 512, "digest": beside.digest(t), "guids": [e.guid]})
        self.assertEqual(img.gpt_bytes(), raw)


class PowerCut(Base):
    def foreign_in_every_sound_copy(self, img, foreign):
        copies = img.copies()
        self.assertTrue(copies, "no sound copy of the table left")
        for slots in copies:
            for slot, (raw, _) in foreign.items():
                self.assertEqual(slots[slot], raw)

    def cut_every_write(self, prepare, act, sector, layout="windows-free-middle"):
        for torn in (False, True):
            k = 0
            while True:
                k += 1
                img, s = self.machine(layout, sector=sector)
                foreign, original = img.foreign(), img.gpt_bytes()
                job = prepare(img, s)
                s.state.update(writes=[], cut=k, torn=torn)
                try:
                    self.step(s, act, job)
                    break
                except Cut:
                    pass
                s.state.pop("cut")
                self.foreign_in_every_sound_copy(img, foreign)
                for slot, (_, checksum) in foreign.items():
                    e = gpt.Entry(slot, foreign[slot][0])
                    self.assertEqual(img.area_hash(e.first, e.last), checksum)
                yield img, s, k, torn, original
            self.assertGreaterEqual(k, 3)

    def next_run(self, img, s, original):
        a = self.clear(img, s)
        b = beside.analyze(img.path, img.node_now(), img.sector, uefi=True)
        self.assertEqual((b.unfinished, b.repair, b.reason), ([], False, None), a.reason)
        self.assertEqual(img.gpt_bytes(), original)

    def test_while_adding(self):
        # "maker": our three entries lie in two sectors of the table, so a write can stop between them
        for ss, layout in ((512, "windows-free-middle"), (512, "maker"), (4096, "windows-free-middle")):
            def prepare(img, s):
                return job_for(img)
            for img, s, k, torn, original in self.cut_every_write(prepare, beside.add, ss, layout):
                with self.subTest(sector=ss, layout=layout, write=k, torn=torn):
                    self.next_run(img, s, original)

    def test_while_removing(self):
        def prepare(img, s):
            self.step(s, beside.add, job_for(img))
            t = img.table()
            return {"disk": "/dev/vda", "sector": 512, "digest": beside.digest(t),
                    "guids": [e.guid for e in t.entries if e.guid.endswith(beside.TAG)]}
        for img, s, k, torn, original in self.cut_every_write(prepare, beside.remove, 512):
            with self.subTest(write=k, torn=torn):
                a = beside.analyze(img.path, img.node_now(), 512, uefi=True)
                self.assertTrue(a.can or a.unfinished or a.repair, a.reason)
                self.clear(img, s)
                self.assertEqual(img.gpt_bytes(), original)

    def test_repair_after_a_torn_first_copy_never_leaves_no_copy(self):
        def prepare(img, s):
            s.state.update(writes=[], cut=3, torn=True)     # the power goes while the first copy is written
            with self.assertRaises(Cut):
                self.step(s, beside.add, job_for(img))
            s.state.pop("cut")
            self.assertEqual(len(img.copies()), 1)
            a = beside.analyze(img.path, img.node_now(), 512, uefi=True)
            return {"disk": "/dev/vda", "sector": 512, "digest": beside.digest(a.table), "guids": [e.guid for e in a.unfinished]}
        for torn in (False, True):
            for k in range(1, 9):
                img, s = self.machine()
                foreign = img.foreign()
                job = prepare(img, s)
                s.state.update(writes=[], cut=k, torn=torn)
                try:
                    self.step(s, beside.remove, job)
                except Cut:
                    pass
                with self.subTest(write=k, torn=torn):
                    self.foreign_in_every_sound_copy(img, foreign)

    def test_while_finishing(self):
        def prepare(img, s):
            job = job_for(img)
            self.step(s, beside.add, job)
            return job
        cuts = 0
        for layout in ("windows-free-middle", "maker"):
            for img, s, k, torn, original in self.cut_every_write(prepare, beside.finish, 512, layout):
                cuts += 1
                with self.subTest(layout=layout, write=k, torn=torn):
                    self.after_cut_in_finish(img, s)
        self.assertGreater(cuts, 10)

    def after_cut_in_finish(self, img, s):
        a = beside.analyze(img.path, img.node_now(), 512, uefi=True)
        # either all three are offered (not finished yet) or none; never a mix
        self.assertIn(len(a.unfinished), (0, 3))
        if not a.unfinished:
            self.clear(img, s)
            self.assertEqual([e.name for e in img.table().entries if e.guid.endswith(beside.TAG)],
                             ["PuzzleOS EFI", "PuzzleOS boot", "PuzzleOS root"])


def engine_config(job, luks=False):
    return engine.Config(disk=job["disk"], user="anna", password="correct horse", hostname="puzzlebox", keymap="de",
                 x11_layout="de", timezone="Europe/Berlin", locale="de_DE.UTF-8", luks=luks,
                 luks_passphrase="open sesame" if luks else "", beside=job)


class Runner:
    """Plays the whole plan on the image. fail = number of the step that fails (before or after doing its work)."""

    def __init__(self, test, s, job, fail=None, after=False):
        self.test, self.s, self.job, self.fail, self.after, self.n = test, s, job, fail, after, -1
        self.steps = []

    def run(self, step, on_line=None):
        self.n += 1
        self.steps.append(step)
        if self.n == self.fail and not self.after:
            return 1, "injected"
        rc, out = self.play(step)
        return (1, "injected") if self.n == self.fail else (rc, out)

    def play(self, step):
        a, s, t = step.argv, self.s, self.s.p(beside.TARGET)
        if a[0] == beside.HELPER:
            s.job = json.loads(step.stdin)
            with redirect_stdout(io.StringIO()) as out:
                try:
                    beside.STEPS[a[1]](s, s.job, *a[2:])
                except beside.Refuse as e:
                    return 1, str(e)
            return 0, out.getvalue()
        if a[0] == "partprobe":
            s.publish()
        if a[0] == "podman" and "bootc" in a:
            os.makedirs(t + "/ostree/deploy/default/deploy/abc.0/etc", exist_ok=True)
        if a[0] == "podman" and "bootupctl" in a:
            for f in ("/boot/efi/EFI/fedora/shimx64.efi", "/boot/efi/EFI/fedora/grub.cfg", "/boot/grub2/grub.cfg"):
                os.makedirs(os.path.dirname(t + f), exist_ok=True)
                open(t + f, "w").close()
        return 0, {"FS_UUID": "fs", "LUKS_UUID": "luks", "PWHASH": "hash"}.get(step.capture, "")


class WholePlan(Base):
    def test_the_plan(self):
        img, s = self.machine()
        for luks in (False, True):
            job = job_for(img, luks=luks)
            plan = engine.build_plan(engine_config(job, luks))
            self.assertFalse([p for p in plan if p.each or p.argv[0] in ("efibootmgr", "wipefs", "sgdisk")],
                             "nothing here may clean up start entries or erase: the other system stays")
            argvs = [p.argv for p in plan]
            flat = [x for a in argvs for x in a]
            for tool in ("sgdisk", "sfdisk", "wipefs", "parted", "efibootmgr"):
                self.assertFalse([a for a in argvs if a[0] == tool], tool)
            ours = {beside.by_partuuid(g) for g in GUIDS}
            for a in argvs:
                if a[0].startswith("mkfs") or a[0] == "cryptsetup":
                    self.assertTrue(a[-1] in ours | {"/dev/mapper/puzzleroot", "puzzleroot"} or "puzzleroot" in a, a)
                for x in a:
                    self.assertFalse(x.startswith("/dev/vda") and x not in ("/dev/vda",), a)
            self.assertEqual([a for a in argvs if "/dev/vda" in a], [["partprobe", "/dev/vda"]])
            boot = next(a for a in argvs if "to-filesystem" in a)
            self.assertEqual(boot[boot.index("--bootloader") + 1], "none")
            loader = next(a for a in argvs if "bootupctl" in a)
            self.assertEqual(loader[loader.index("bootupctl"):], ["bootupctl", "backend", "install", "--write-uuid", "/target"])
            self.assertFalse({"--device", "--update-firmware", "--auto", "--replace", "--wipe"} & set(flat))
            i = argvs.index(loader)
            self.assertEqual(argvs[i - 1][1], "mounted")
            self.assertIn("systemd.gpt_auto=0", boot)
            names = [a[1] for a in argvs if a[0] == beside.HELPER]
            self.assertEqual(names, ["preflight", "add", "check", "format", "format"] + (["check"] if luks else ["format"]) +
                             ["mounted", "loader", "system", "finish", "entry"])
            self.assertLess(argvs.index([beside.HELPER, "add"]), next(i for i, a in enumerate(argvs) if a[1:2] == ["format"]))
            self.assertEqual([a[0] for a in argvs[:3]], ["test", engine.CHECK_IMAGE, beside.HELPER])  # nothing before the image is checked

    def test_erase_plan_has_no_trace_of_it(self):
        cfg = engine_config({"disk": "/dev/vda"})
        cfg.beside = None
        argvs = [p.argv for p in engine.build_plan(cfg)]
        flat = [x for a in argvs for x in a]
        self.assertIn("--zap-all", flat)
        boot = next(a for a in argvs if "to-filesystem" in a)
        self.assertEqual(boot[boot.index("--bootloader") + 1], "none")
        loader = next(a for a in argvs if "bootupctl" in a)
        self.assertEqual(loader[loader.index("bootupctl"):], ["bootupctl", "backend", "install", "--write-uuid", "/target"])
        self.assertFalse({"--device", "--update-firmware", "--auto", "systemd.gpt_auto=0"} & set(flat))
        self.assertEqual([a[1] for a in argvs if a[0] == beside.HELPER], ["loader", "entry"])

    def test_plan_for_another_disk_is_refused(self):
        img, s = self.machine()
        cfg = engine_config(job_for(img))
        cfg.disk = "/dev/sdb"
        with self.assertRaises(ValueError):
            engine.build_plan(cfg)

    def run_it(self, luks, fail=None, after=False):
        img, s = self.machine()
        foreign, original, mbr = img.foreign(), img.gpt_bytes(), img.table().mbr
        job = job_for(img, luks=luks)
        r = Runner(self, s, job, fail, after)
        r.plan = engine.build_plan(engine_config(job, luks))
        try:
            engine.run_plan(r.plan, r)
            done = True
        except engine.StepFailed:
            done = False
        return img, s, r, done, foreign, original, mbr

    def test_runs_through(self):
        img, s, r, done, foreign, original, mbr = self.run_it(False)
        self.assertTrue(done)
        self.assertEqual(img.foreign(), foreign)
        self.assertEqual(img.table().mbr, mbr)
        dep = s.p(beside.TARGET) + "/ostree/deploy/default/deploy/abc.0"
        self.assertIn("PARTUUID=%s /boot/efi vfat" % GUIDS[0], open(dep + "/etc/fstab").read())
        self.assertIn("ConditionPathIsMountPoint=/boot/efi", open(dep + "/" + beside.DROPIN).read())
        self.assertIn("bootmgfw.efi", open(s.p(beside.TARGET) + "/boot/grub2/custom.cfg").read())
        self.assertEqual([e.name for e in img.table().entries if e.guid.endswith(beside.TAG)],
                         ["PuzzleOS EFI", "PuzzleOS boot", "PuzzleOS root"])

    def test_failure_at_every_step(self):
        for luks in (False, True):
            steps = len(self.run_it(luks)[2].steps)
            for fail in range(steps):
                for after in (False, True):
                    img, s, r, done, foreign, original, mbr = self.run_it(luks, fail, after)
                    with self.subTest(luks=luks, step=r.steps[min(fail, len(r.steps) - 1)].argv[:3], after=after):
                        if done:        # only steps that are allowed to fail; the plan then ran to its end
                            self.assertFalse(r.plan[fail].fatal)
                        self.assertEqual(img.foreign(), foreign)
                        self.assertEqual(img.table().mbr, mbr)
                        a = self.clear(img, s)
                        t = img.table()
                        ours = [e for e in t.entries if e.guid.endswith(beside.TAG)]
                        if a.unfinished:
                            self.assertEqual(ours, [])
                            self.assertEqual(img.gpt_bytes(), original)
                        elif ours:              # finished: the plan ran through, or only the start entry is missing
                            self.assertTrue(done or fail == steps - 1 or (fail, after) == (steps - 2, True))
                        else:
                            self.assertEqual(img.gpt_bytes(), original)


class Property(Base):
    def setUp(self):
        super().setUp()
        sizes = beside.ESP_SIZE, beside.BOOT_SIZE, beside.MIN_FREE
        beside.ESP_SIZE, beside.BOOT_SIZE, beside.MIN_FREE = MIB, 2 * MIB, 8 * MIB   # smaller disks, many of them
        self.addCleanup(lambda: (setattr(beside, "ESP_SIZE", sizes[0]), setattr(beside, "BOOT_SIZE", sizes[1]),
                                 setattr(beside, "MIN_FREE", sizes[2])))

    def test_random_disks(self):
        rng = random.Random(20261225)
        types = [ESP, MSR, BASIC, RECOVERY, LINUX, ROOTX, SWAP, VENDOR, str(uuid.UUID(int=77))]
        could = 0
        for n in range(int(os.environ.get("BESIDE_RANDOM", "150"))):
            ss = rng.choice((512, 512, 4096))
            parts, total = [], 4
            for i in range(rng.randint(1, 9)):
                if rng.random() < 0.5:
                    gap = rng.choice((1, 3, 6, 9, 12, 20))
                    parts.append(("free", None, gap, None))
                    total += gap
                size = rng.choice((1, 2, 3, 5))
                parts.append(("p%d" % i, rng.choice(types), size, None))
                total += size
            if rng.random() < 0.5:
                gap = rng.randint(1, 24)
                parts.append(("free", None, gap, None))
                total += gap
            with self.subTest(n=n, sector=ss, parts=parts):
                img = Image(self.tmp, sector=ss, parts=parts, total=total + 1)
                s = FakeSystem(img, self.tmp)
                with img.open(True) as d:     # scatter the entries over the slots, and move some off the MiB grid
                    t = beside.table(d)
                    slots = [bytes(128)] * 128
                    for e, slot in zip(t.entries, rng.sample(range(128), len(t.entries))):
                        first = e.first + rng.choice((0, 0, 1, 7))
                        slots[slot] = e.raw[:32] + struct.pack("<Q", first) + e.raw[40:]
                    gpt.write(d, t, b"".join(slots))
                a = beside.analyze(img.path, img.node_now(), ss, uefi=True)
                largest_gap = max([p[2] for p in parts if p[0] == "free"] or [0])
                if not a.can:
                    self.assertLess(largest_gap, 11, a.reason)
                    continue
                could += 1
                foreign = img.foreign()
                job = beside.make_job(img.path, a.table, a.regions[0], GUIDS, rng.random() < 0.5, [])
                job["disk"] = "/dev/vda"
                whole = img.path + ".before"
                subprocess.run(["cp", "--sparse=always", "--reflink=auto", img.path, whole], check=True)
                self.step(s, beside.add, job)
                s.publish()
                for role in beside.ROLES:
                    self.step(s, beside.format_part, job, role)
                size = os.path.getsize(img.path)
                first, last = a.regions[0]
                nsec = 128 * 128 // ss
                allowed = [(ss, (2 + nsec) * ss), (size - (nsec + 1) * ss, size), (first * ss, (last + 1) * ss)]
                at = 0
                for lo, hi in sorted(allowed):
                    self.assertIsNone(differs(img.path, whole, at, lo), "changed outside the free region and the table")
                    at = hi
                for off, length in s.state["writes"]:
                    self.assertTrue(any(lo <= off and off + length <= hi for lo, hi in allowed[:2]), (off, length))
                self.assertEqual(img.foreign(), foreign)
                for e in a.table.entries:
                    self.assertTrue(e.last < first or e.first > last)
                os.unlink(img.path)
                os.unlink(whole)
                shutil.rmtree(s.root)
        self.assertGreater(could, 20)


class Menu(Base):
    def test_windows_entry(self):
        block = beside.grub_block(["AB12-CD34", "0000-1111"])
        self.assertIn("chainloader /EFI/Microsoft/Boot/bootmgfw.efi", block)
        self.assertIn('menuentry "Windows (2)"', block)
        self.assertIn("search --no-floppy --fs-uuid --set=root AB12-CD34", block)
        self.assertEqual(beside.grub_block([]), "")
        self.assertLess(block.index('set unstick_try=${puzzle_try}\n    save_env unstick_try'), block.index("search --no-floppy --fs-uuid --set=root"))
        with self.assertRaises(beside.Refuse):
            beside.grub_block(['x"; halt'])
        check = ["grub2-script-check"] if shutil.which("grub2-script-check") else \
            ["distrobox-host-exec", "grub2-script-check"] if shutil.which("distrobox-host-exec") else None
        if check:
            p = os.path.join(self.tmp, "custom.cfg")
            open(p, "w").write(block)
            subprocess.run(check + [p], check=True)

    def test_other_blocks_stay(self):
        os.makedirs(self.tmp + "/boot/grub2")
        p = self.tmp + "/boot/grub2/custom.cfg"
        open(p, "w").write("# >>> unstick >>>\nx\n# <<< unstick <<<\n")
        beside.write_menu(self.tmp, ["AB12-CD34"])
        beside.write_menu(self.tmp, ["AB12-CD34"])
        text = open(p).read()
        self.assertEqual(text.count(beside.MARK_A), 1)
        self.assertIn("# >>> unstick >>>", text)

    def test_our_block_is_the_first(self):
        """It must read the count before Unstick's block changes it."""
        os.makedirs(self.tmp + "/boot/grub2")
        p = self.tmp + "/boot/grub2/custom.cfg"
        open(p, "w").write("# >>> unstick >>>\nset unstick_try=1\n# <<< unstick <<<\n")
        for _ in range(2):
            beside.write_menu(self.tmp, ["AB12-CD34"])
            text = open(p).read()
            self.assertLess(text.index('set puzzle_try="${unstick_try}"'), text.index("# >>> unstick >>>"))

    def test_windows_puts_every_count_back(self):
        """Runs the real Unstick steps, then the lines of the Windows entry, in a shell with GRUB's words."""
        sys.path.insert(0, os.path.join(ROOT, "system_files", "usr", "lib", "unstick"))
        sys.path.insert(0, os.path.join(ROOT, "system_files", "usr", "lib"))
        from unstick import boot
        entry = re.search(r'(  if \[ -n "\$\{puzzle_try\}".*?\n  fi\n)', beside.grub_block(["AB12-CD34"]), re.S).group(1)
        sh = lambda text: re.sub(r"(?m)^(\s*)set (\w+)=", r"\1\2=", text)
        for installed in (True, False):
            for count in ("0", "1", "2", "fell", "fell2", "retry", "spare", "spare-try"):
                script = "save_env() { saved=$unstick_try; }\nunstick_try=%s\nsaved=$unstick_try\n" % count + \
                    'puzzle_try="${unstick_try}"\n' + sh("\n".join(boot.steps(installed))) + "\n" + sh(entry) + 'echo "$saved"\n'
                out = subprocess.run(["sh", "-c", script], stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
                self.assertEqual(out.strip(), count, (installed, count))

    def test_puzzle_menu_keeps_the_menu_visible(self):
        sys.path.insert(0, os.path.join(ROOT, "system_files", "usr", "lib", "puzzle", "pz"))
        from pzlib import puzzles
        self.assertEqual(puzzles.OTHERS, beside.MARK_A)
        self.assertIn("set timeout_style=hidden", puzzles.grub_block(None))
        self.assertIn("set timeout_style=menu\nset timeout=10", puzzles.grub_block(None, others=True))
        self.assertIn("set timeout=5", puzzles.grub_block(5, others=True))

    def test_efi_partitions_without_the_stick(self):
        def part(p, **kw):
            return dict({"path": p, "parttype": ESP, "uuid": "AB12-CD34"}, **kw)
        data = {"blockdevices": [
            {"path": "/dev/sda", "children": [part("/dev/sda1", fstype="iso9660"), part("/dev/sda2", uuid="1111-2222")]},
            {"path": "/dev/vda", "children": [part("/dev/vda1"), part("/dev/vda2", parttype=LINUX), part("/dev/vda3", uuid=None)]}]}
        self.assertEqual(beside.esps(data), ["AB12-CD34"])
        self.assertEqual(beside.esp_disk(data, "/dev/vda1"), ("/dev/vda", ["/dev/vda3"]))


class Helper(Base):
    def test_arguments(self):
        for argv in ([], ["erase"], ["add", "x"], ["format"], ["format", "windows"]):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(beside.main(argv, io.StringIO("{}")), 1, argv)
        for job in ({"disk": "/dev/vda1"}, {"disk": "/dev/vda", "parts": [{"guid": str(uuid.uuid4())}]}, []):
            with redirect_stdout(io.StringIO()):
                try:
                    rc = beside.main(["add"], io.StringIO(json.dumps(job)))
                except TypeError:
                    rc = 1
            self.assertEqual(rc, 1, job)


class FakeUI:
    def __init__(self, answers):
        self.answers, self.seen = list(answers), []

    def ask(self, kind, title, extra):
        self.seen.append((kind, title, extra))
        want_kind, value = self.answers.pop(0)
        assert want_kind == kind, (kind, title)
        return value

    def menu(self, title, items, text="", selected=0, **kw):
        v = self.ask("menu", title, (items, selected, text))
        if v == "back":
            from puzzlelib import tui
            raise tui.Back()
        return selected if v is None else v

    def text(self, title, prompt, **kw):
        return self.ask("text", title, prompt)

    def message(self, title, text, **kw):
        self.ask("message", title, text)

    def pager(self, title, lines):
        self.ask("pager", title, lines)


class Screens(Base):
    def wizard(self, img, answers):
        from puzzlelib import tui
        ui = FakeUI(answers)
        w = tui.Wizard(ui, ("ref", False), lambda: None, lsblk=lambda: {"blockdevices": [img.node()]},
                       analyze=lambda p, node: beside.analyze(img.path, node, img.sector, uefi=True))
        d = dict(disks.describe(img.node()), path="/dev/vda")
        return tui, w, ui, d

    def use(self, img, answers):
        tui, w, ui, d = self.wizard(img, answers)
        w.use_disk(d, img.node(), {"blockdevices": [img.node()]})
        self.assertEqual(ui.answers, [])
        return w, ui

    def test_free_space_is_the_default_and_has_its_own_confirmation(self):
        img = Image(self.tmp)
        w, ui = self.use(img, [("menu", None), ("pager", None), ("menu", 1)])
        self.assertIn("free space", ui.seen[0][2][0][0])
        lines = ui.seen[1][2]
        text = "\n".join(lines)
        self.assertEqual(len([x for x in lines if x.endswith("not touched")]), 4)
        for word in ("Windows (NTFS)", "Windows recovery", "EFI (boot files)", "BitLocker", "RECOVERY KEY", "NEW", "unallocated"):
            self.assertIn(word, text)
        self.assertLessEqual(max(map(len, lines)), 70)
        self.assertEqual(ui.seen[2][2][1], 0)                        # the default is "No, go back"
        a = w.a
        a.update(user="anna", pw="pass word", host="puzzlebox", luks=True, luks_pw="open sesame")
        cfg = w.config()
        self.assertEqual(cfg.beside["parts"][2]["type"], gpt.LUKS)
        self.assertEqual(cfg.beside["esps"], ["AB12-CD34"])
        self.assertEqual(cfg.beside["parts"], w.config().beside["parts"])

    def test_no_at_the_confirmation_goes_back(self):
        img = Image(self.tmp)
        tui, w, ui, d = self.wizard(img, [("menu", None), ("pager", None), ("menu", None)])
        with self.assertRaises(tui.Back):
            w.use_disk(d, img.node(), {"blockdevices": [img.node()]})
        self.assertIsNone(w.a.get("beside"))

    def test_erase_keeps_the_typed_name(self):
        img = Image(self.tmp)
        w, ui = self.use(img, [("menu", 1), ("text", "vdb"), ("message", None), ("text", "vda")])
        self.assertIsNone(w.a["beside"])
        self.assertIn("EVERYTHING", ui.seen[1][2])

    def install(self, img, fail=None, changed=False):
        tui, w, ui, d = self.wizard(img, [("message", None)])
        ran = []

        class R:
            def run(self, step, on_line=None):
                ran.append(step.argv)
                return (1, "no room") if step.argv == fail else (0, "x")
        w.runner_factory = R
        ui.progress = lambda shared, t: t.join()
        w.a.update(disk=disks.installable_disks(w.lsblk(), 0)[0], user="anna", pw="pass word", host="puzzlebox")
        if changed:
            node = dict(img.node(), children=img.node()["children"][:1])
            w.lsblk = lambda: {"blockdevices": [node]}
        with mock.patch.object(disks, "MIN_DISK_GIB", 0), self.assertRaises(SystemExit):
            w.s_install()
        return ui, ran

    def test_erase_only_the_disk_that_was_confirmed(self):
        with mock.patch.object(disks, "MIN_DISK_GIB", 0):
            ui, ran = self.install(Image(self.tmp), changed=True)
        self.assertEqual([a[0] for a in ran if a[0] != "umount"], ["test", engine.CHECK_IMAGE])
        self.assertEqual(ui.seen[0][1], "Nothing was installed")

    def test_a_refused_start_entry_is_told_as_what_it_is(self):
        with mock.patch.object(disks, "MIN_DISK_GIB", 0):
            ui, ran = self.install(Image(self.tmp), fail=[beside.HELPER, "entry"])
        self.assertIn([beside.HELPER, "entry"], ran)
        self.assertEqual(ui.seen[0][1], "Installed, without a start entry")

    def test_no_second_choice_without_room(self):
        img = Image(self.tmp, "no-free")
        w, ui = self.use(img, [("message", None), ("text", "vda")])
        self.assertIn("not enough unallocated", ui.seen[0][2])

    def test_largest_region_only_with_a_yes(self):
        img = Image(self.tmp, "two-regions")
        tui, w, ui, d = self.wizard(img, [("menu", None), ("menu", None)])
        with self.assertRaises(tui.Back):
            w.use_disk(d, img.node(), {"blockdevices": [img.node()]})
        self.assertIn("largest", ui.seen[1][2][0][1])

    def test_unfinished_is_offered(self):
        img, s = self.machine()
        self.step(s, beside.add, job_for(img))
        sent = []

        class R:
            def run(self, step, on_line=None):
                sent.append(step)
                return 0, ""
        tui, w, ui, d = self.wizard(img, [("menu", 1), ("message", None)])
        w.runner_factory = R
        with self.assertRaises(tui.Back):
            w.use_disk(d, img.node(), {"blockdevices": [img.node()]})
        self.assertEqual(sent[0].argv, [beside.HELPER, "remove"])
        self.assertEqual(sorted(json.loads(sent[0].stdin)["guids"]), GUIDS)
        self.assertEqual(ui.seen[0][2][1], 0)                        # default: go back


class Loader(unittest.TestCase):
    FILES = ("/boot/efi/EFI/fedora/shimx64.efi", "/boot/efi/EFI/fedora/grub.cfg", "/boot/grub2/grub.cfg")

    def test_every_boot_file_has_to_be_there(self):
        for lost in (None,) + self.FILES:
            with tempfile.TemporaryDirectory() as d:
                for f in self.FILES:
                    p = d + beside.TARGET + f
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    if f != lost:
                        open(p, "w").close()
                s = unittest.mock.Mock(p=lambda x: d + x)
                if lost:
                    with self.assertRaisesRegex(beside.Refuse, re.escape(lost)):
                        beside.installed_loader(s, {})
                else:
                    beside.installed_loader(s, {})


if __name__ == "__main__":
    unittest.main(verbosity=1)
