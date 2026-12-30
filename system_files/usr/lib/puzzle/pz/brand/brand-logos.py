#!/usr/bin/python3
"""Puts the PuzzleOS logo (logo.svg, and pixel.txt for pictures with a fixed size, next to this file) where Fedora's logo is, at image build. Base and every puzzle run this.
brand-logos.py [ROOT]   SPDX-License-Identifier: Apache-2.0"""
import glob
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = [
    "usr/share/pixmaps/fedora*logo*", "usr/share/pixmaps/system-logo-white.png",
    "usr/share/icons/hicolor/*/*/fedora-logo*", "usr/share/icons/hicolor/*/*/start-here*",
    "usr/share/plymouth/themes/spinner/watermark.png", "usr/share/anaconda/pixmaps/sidebar-logo.png",
    "usr/share/anaconda/pixmaps/*/sidebar-logo.png",
]
ICONS = "usr/share/icons/hicolor/scalable/apps"
WATERMARK = "themes/spinner/watermark.png"
BOOT = (144, 144)
SPLASH_DIR = rb"(?m)^d.* usr/share/plymouth/themes/spinner$"


COLOURS = [None, (26, 12, 34), (80, 28, 122), (112, 44, 160), (160, 92, 208), (216, 172, 244), (255, 255, 255), (250, 240, 214)]


def load_pixels(text):
    """{side: rows} from pixel.txt: a line with the side, then that many rows of colour numbers ('.' = nothing)."""
    lines, grids = text.split(), {}
    while lines:
        n = int(lines.pop(0))
        grids[n], lines = lines[:n], lines[n:]
        if len(grids[n]) != n or any(len(row) != n for row in grids[n]):
            raise ValueError("pixel.txt: the %d drawing is not square" % n)
    return grids


def render(grids, w, h):
    """PNG bytes of w x h with the pixel logo centred on a transparent background, in whole steps so it stays sharp."""
    side = min(w, h)
    fits = [n for n in grids if n <= side]
    n = max(fits, key=lambda g: (side // g * g, g)) if fits else min(grids)
    size = side // n * n if fits else side
    x0, y0 = (w - size) // 2, (h - size) // 2
    table = {".": bytes(4), **{str(i): bytes(c) + b"\xff" for i, c in enumerate(COLOURS) if c}}
    rows = []
    for y in range(h):
        row = b"".join(table[grids[n][(y - y0) * n // size][x * n // size]] for x in range(size)) if 0 <= y - y0 < size else b""
        rows.append(b"\0" + (bytes(4 * x0) + row).ljust(4 * w, b"\0"))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def write(path, data):
    if os.path.lexists(path):
        os.unlink(path)
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


def replace(root, grids, svg):
    done = []
    for pattern in TARGETS:
        for p in sorted(glob.glob(os.path.join(root, pattern))):
            if p.endswith(".svg"):
                write(p, svg.encode())
            elif p.endswith(".png"):
                with open(p, "rb") as f:
                    w, h = struct.unpack(">II", f.read(24)[16:])
                write(p, render(grids, *(BOOT if p.endswith(WATERMARK) else (w, h))))
            elif p.endswith(".ico"):
                png = render(grids, 256, 256)
                write(p, struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(png), 22) + png)
            else:
                continue
            done.append(os.path.relpath(p, root))
    mark = os.path.join("usr/share/plymouth", WATERMARK)
    p = os.path.join(root, mark)
    if os.path.isfile(os.path.join(os.path.dirname(p), "spinner.plymouth")) and not os.path.lexists(p):
        write(p, render(grids, *BOOT))
        done.append(mark)
    icons = os.path.join(root, ICONS)
    os.makedirs(icons, exist_ok=True)
    # GNOME's About page looks for these names first.
    for name in ("puzzleos-logo-text.svg", "puzzleos-logo-text-dark.svg"):
        write(os.path.join(icons, name), svg.encode())
    return done


def name_logo(root):
    path = os.path.join(root, "usr/lib/os-release")
    with open(path) as f:
        text = f.read()
    text, n = re.subn(r"(?m)^LOGO=.*$", "LOGO=puzzleos-logo", text)
    if not n:
        text = text.rstrip("\n") + "\nLOGO=puzzleos-logo\n"
    with open(path, "w") as f:
        f.write(text)
    if re.search(r"(?mi)^\s*LOGO\s*=.*fedora", text):
        sys.exit("brand-logos: os-release still names a Fedora logo")


def cpio(name, data):
    """One file as a newc cpio archive, padded to 512 bytes."""
    def entry(n, mode, body, ino):
        n = n.encode() + b"\0"
        head = "070701" + "".join("%08x" % v for v in (ino, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(n), 0))
        out = head.encode() + n
        out += b"\0" * (-len(out) % 4) + body
        return out + b"\0" * (-len(out) % 4)
    out = entry(name, 0o100644, data, 1) + entry("TRAILER!!!", 0, b"", 0)
    return out + b"\0" * (-len(out) % 512)


def initramfs(path="/usr/share/plymouth/" + WATERMARK, images="/usr/lib/modules/*/initramfs.img"):
    """The boot splash is a copy inside the initramfs. The kernel unpacks appended archives over the first one."""
    with open(path, "rb") as f:
        extra = cpio(path.lstrip("/"), f.read())
    for image in glob.glob(images):
        with open(image, "rb") as f:
            old = f.read()
        if old.endswith(extra):
            continue
        # the kernel creates no parent folders, so only an initramfs that already has this one can take the file
        if not re.search(SPLASH_DIR, subprocess.run(["/usr/bin/lsinitrd", image], capture_output=True, check=True).stdout):
            continue
        with open(image, "ab") as f:
            f.write(b"\0" * (-len(old) % 512) + extra)


def main(root="/"):
    with open(os.path.join(HERE, "logo.svg")) as f:
        svg = f.read()
    name_logo(root)
    with open(os.path.join(HERE, "pixel.txt")) as f:
        grids = load_pixels(f.read())
    done = replace(root, grids, svg)
    print("brand-logos: replaced %d files" % len(done))
    if root == "/":
        if shutil.which("gtk-update-icon-cache"):
            subprocess.run(["gtk-update-icon-cache", "-f", "/usr/share/icons/hicolor"], check=False)
        if "usr/share/plymouth/" + WATERMARK in done:
            initramfs()


if __name__ == "__main__":
    main(*sys.argv[1:2])
