"""Reading a GPT and changing single entries of it. Written by hand so that the bytes written are exactly the ones meant:
no tool that writes the whole table anew. The protective MBR (first sector) is never written.

Writes go to the backup copy first and to the primary copy last (the other way round if the primary is not sound), so
that at every instant one copy is complete."""
import fcntl
import os
import stat
import struct
import uuid
import zlib

HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
ENTRY = struct.Struct("<16s16sQQQ72s")
SIGNATURE = b"EFI PART"
ZERO = bytes(16)
MIB = 1024 ** 2
BLKSSZGET = 0x1268

ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
LINUX = "0fc63daf-8483-4772-8e79-3d69d8477de4"
LUKS = "ca7d7ccb-63ed-4c53-861c-1742536059cc"


class Refuse(Exception):
    """The message is shown to the person as it is."""


class Disk:
    """A block device or an image file."""

    def __init__(self, path, sector=None, write=False):
        self.path = path
        block = stat.S_ISBLK(os.stat(path).st_mode)
        flags = (os.O_RDWR | (os.O_EXCL if block else 0)) if write else os.O_RDONLY
        try:
            self.fd = os.open(path, flags)
        except OSError as e:
            raise Refuse("the disk cannot be opened (%s). Is a part of it in use?" % e.strerror)
        if sector is None:
            sector = struct.unpack("I", fcntl.ioctl(self.fd, BLKSSZGET, bytes(4)))[0] if block else 512
        self.sector = sector
        self.size = os.lseek(self.fd, 0, os.SEEK_END)

    def read(self, offset, length):
        data = os.pread(self.fd, length, offset)
        if len(data) != length:
            raise Refuse("the disk could not be read completely")
        return data

    def write(self, offset, data):
        if os.pwrite(self.fd, data, offset) != len(data):
            raise Refuse("the disk could not be written completely")

    def flush(self):
        os.fsync(self.fd)

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Entry:
    def __init__(self, slot, raw):
        t, u, self.first, self.last, self.attrs, name = ENTRY.unpack(raw)
        self.slot, self.raw = slot, raw
        self.used = t != ZERO
        self.type = str(uuid.UUID(bytes_le=t))
        self.guid = str(uuid.UUID(bytes_le=u))
        self.name = name.decode("utf-16-le", "replace").split("\0")[0]


def pack_entry(type_guid, guid, first, last, name):
    return ENTRY.pack(uuid.UUID(type_guid).bytes_le, uuid.UUID(guid).bytes_le, first, last, 0, name.encode("utf-16-le"))


def slots_of(array):
    return [array[i:i + 128] for i in range(0, len(array), 128)]


def entries_of(array):
    return [e for e in (Entry(i, raw) for i, raw in enumerate(slots_of(array))) if e.used]


class Copy:
    """One of the two copies of the table: header sector and entry array."""

    def __init__(self, disk, lba, what):
        ss = disk.sector
        self.lba = lba
        self.header = disk.read(lba * ss, ss)
        sig, rev, hsize, crc, _, my, self.alternate, self.first, self.last, self.guid, self.entries_lba, self.count, esize, \
            self.array_crc = HEADER.unpack(self.header[:HEADER.size])
        self.hsize = hsize
        damaged = Refuse("the %s partition table is damaged" % what)
        if sig != SIGNATURE or rev != 0x00010000 or not HEADER.size <= hsize <= ss:
            raise damaged
        if zlib.crc32(self.header[:16] + bytes(4) + self.header[20:hsize]) != crc or my != lba:
            raise damaged
        if esize != 128 or not 1 <= self.count <= 1024:
            raise Refuse("the partition table has a layout this installer does not know")
        self.sectors = (self.count * 128 + ss - 1) // ss
        if self.entries_lba < 2 or (self.entries_lba + self.sectors) * ss > disk.size:
            raise damaged
        self.padded = disk.read(self.entries_lba * ss, self.sectors * ss)
        self.array = self.padded[:self.count * 128]
        self.ok = zlib.crc32(self.array) == self.array_crc


class Table:
    """mbr, primary, backup, array (the entries to believe), damaged (the two copies do not agree)."""

    def __init__(self, disk, is_ours=lambda entry: False, finished=lambda entry: False):
        ss = disk.sector
        if ss not in (512, 4096):
            raise Refuse("the disk has sectors of %d bytes, which this installer does not handle" % ss)
        if disk.size % ss or disk.size < 4 * MIB:
            raise Refuse("the size of the disk makes no sense")
        self.sector, self.size = ss, disk.size
        end = disk.size // ss - 1
        self.mbr = disk.read(0, ss)
        types = [self.mbr[446 + 16 * i + 4] for i in range(4)] if self.mbr[510:512] == b"\x55\xaa" else []
        if 0xEE not in types:
            if any(types):
                raise Refuse("the disk has an old-style (MBR) partition table, not GPT")
            raise Refuse("the disk has no GPT partition table")
        if any(t not in (0, 0xEE) for t in types):
            raise Refuse("the disk has a mixed (hybrid) MBR and GPT table")
        p = self.primary = Copy(disk, 1, "first")
        if p.alternate != end:
            raise Refuse("the backup partition table is not at the end of the disk")
        b = self.backup = Copy(disk, end, "backup")
        nsec = p.sectors
        if (b.alternate, b.guid, b.count, b.first, b.last) != (1, p.guid, p.count, p.first, p.last):
            raise Refuse("the backup partition table does not match the first one")
        if not (p.entries_lba + nsec <= p.first <= p.last < b.entries_lba and b.entries_lba + nsec <= end):
            raise Refuse("the partition table is damaged: its own limits do not fit")
        self.first, self.last, self.count, self.disk_guid = p.first, p.last, p.count, str(uuid.UUID(bytes_le=p.guid))
        self.damaged = not (p.ok and b.ok and p.array == b.array)
        self.array = self._merge(is_ours, finished)
        self.entries = entries_of(self.array)
        self._check()

    def _merge(self, is_ours, finished):
        """The two copies may only disagree the way an interrupted write of OUR entries leaves them."""
        p, b = self.primary, self.backup
        good = p if p.ok else b if b.ok else None
        bad = Refuse("the two copies of the partition table do not match")
        if good is None:
            raise bad
        other = b if good is p else p
        out = slots_of(good.array)
        for i, (x, y) in enumerate(zip(slots_of(good.array), slots_of(other.array))):
            if x == y:
                continue
            found = [e for e in (Entry(i, x), Entry(i, y)) if e.used]
            if not found or not all(is_ours(e) for e in found) or len({e.guid for e in found}) != 1:
                raise bad
            if p.ok and b.ok:  # both written completely: the finished, or else the existing, entry counts
                out[i] = next((e for e in found if finished(e)), found[0]).raw
        return b"".join(out)  # otherwise the sound copy is taken as a whole, so that no half of a write is mixed in

    def _check(self):
        seen, before = set(), None
        for e in sorted(self.entries, key=lambda e: e.first):
            if not self.first <= e.first <= e.last <= self.last:
                raise Refuse("partition %d lies outside the space the table allows" % (e.slot + 1))
            if before and e.first <= before.last:
                raise Refuse("partitions %d and %d overlap" % (before.slot + 1, e.slot + 1))
            if e.guid in seen or e.guid == str(uuid.UUID(bytes=ZERO)):
                raise Refuse("two partitions carry the same id")
            seen.add(e.guid)
            before = e

    def raw(self):
        """Every byte of the disk that describes the table."""
        p, b = self.primary, self.backup
        return self.mbr + p.header + p.padded + b.padded + b.header

    def free_regions(self):
        """Aligned unallocated regions as (first, last) sectors."""
        align = MIB // self.sector
        out, at = [], self.first
        for first, last in sorted((e.first, e.last) for e in self.entries) + [(self.last + 1, self.last + 1)]:
            lo, hi = -(-at // align) * align, first // align * align - 1
            if hi > lo:
                out.append((lo, hi))
            at = max(at, last + 1)
        return out

    def free_slots(self):
        return [i for i, raw in enumerate(slots_of(self.array)) if raw == bytes(128)]


def write(disk, table, array):
    """Makes both copies hold `array`. Only the sectors that change are written."""
    ss = disk.sector
    order = (table.backup, table.primary) if table.primary.ok else (table.primary, table.backup)
    for copy in order:
        new = array + copy.padded[len(array):]
        for i in range(copy.sectors):
            if new[i * ss:(i + 1) * ss] != copy.padded[i * ss:(i + 1) * ss]:
                disk.write((copy.entries_lba + i) * ss, new[i * ss:(i + 1) * ss])
        disk.flush()
        head = bytearray(copy.header)
        head[88:92] = struct.pack("<I", zlib.crc32(array))
        head[16:20] = bytes(4)
        head[16:20] = struct.pack("<I", zlib.crc32(bytes(head[:copy.hsize])))
        if bytes(head) != copy.header:
            disk.write(copy.lba * ss, bytes(head))
        disk.flush()
