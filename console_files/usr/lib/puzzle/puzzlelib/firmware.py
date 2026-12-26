"""Start entries of the firmware that died with the disk that was just erased. Pure functions on the output of lsblk and
efibootmgr. Version 0.4 deleted the entries of other systems, so an entry goes only if all of this is certain: it starts
a file on a GPT partition that was an EFI partition of the erased disk, no other partition of this computer carries that
partition's id, the entry did not change in between, and it is not the one this computer was started from.
Anything unread, unknown or unusual is left alone."""
import json
import re

ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
GUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
# the short form that operating systems write. The long ones (PciRoot(..)/../HD(..)) are the firmware's own
FILE_ON_PARTITION = re.compile(r"HD\(([0-9]+),GPT,(%s),0x[0-9a-f]+,0x[0-9a-f]+\)/" % GUID, re.IGNORECASE)
ENTRY = re.compile(r"Boot([0-9A-F]{4})[* ] (.*)")
BLOCKS = ["lsblk", "-J", "-o", "NAME,PATH,TYPE,PARTUUID,PARTTYPE"]
ENTRIES = ["efibootmgr", "-v"]
DELETE = ["efibootmgr", "--delete-bootnum", "--bootnum"]


def _nodes(node):
    yield node
    for c in node.get("children") or []:
        yield from _nodes(c)


def partitions(blocks):
    """{device path: (partition id or "", type, path of its disk)}, or None if the list cannot be read."""
    try:
        found = {}
        for disk in json.loads(blocks)["blockdevices"]:
            for n in _nodes(disk):
                if n.get("type") == "part":
                    found[n["path"]] = ((n.get("partuuid") or "").lower(), (n.get("parttype") or "").lower(), disk["path"])
        return found
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def esp_ids(disk, blocks):
    """{partition id: partition number} of the EFI partitions on disk whose id no other partition carries (a copied disk
    carries the same ids as its original)."""
    parts = partitions(blocks) or {}
    seen = [p[0] for p in parts.values()]
    found = {}
    for path, (ident, kind, on) in parts.items():
        number = re.fullmatch(re.escape(disk) + r"p?([0-9]+)", path)
        if on == disk and kind == ESP_TYPE and number and re.fullmatch(GUID, ident) and seen.count(ident) == 1:
            found[ident] = int(number.group(1))
    return found


def entries(listing):
    """{number: the rest of its line}. A number listed twice is nobody's."""
    found, twice = {}, set()
    for line in (listing or "").split("\n"):
        m = ENTRY.fullmatch(line)
        if m:
            if m.group(1) in found:
                twice.add(m.group(1))
            found[m.group(1)] = m.group(2)
    return {k: v for k, v in found.items() if k not in twice}


def stale(disk, blocks_before, listing_before, blocks_now, listing_now):
    """Numbers of the entries to remove. "before" was read before the disk was erased."""
    old = esp_ids(disk, blocks_before)
    now = partitions(blocks_now)
    if not old or not now or not any(on == disk for _, _, on in now.values()):
        return []
    still_there = {p[0] for p in now.values()}
    before = entries(listing_before)
    current = re.search(r"^BootCurrent: ([0-9A-F]{4})$", listing_now or "", re.MULTILINE)
    if not current:
        return []
    out = []
    for number, text in sorted(entries(listing_now).items()):
        fields = text.split("\t")
        if number == current.group(1) or before.get(number) != text or len(fields) != 2 or fields[1].count("HD(") != 1:
            continue
        m = FILE_ON_PARTITION.match(fields[1])
        if m and old.get(m.group(2).lower()) == int(m.group(1)) and m.group(2).lower() not in still_there:
            out.append(number)
    return out
