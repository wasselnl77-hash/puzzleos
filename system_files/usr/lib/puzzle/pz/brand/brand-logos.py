#!/usr/bin/python3
"""Puts the PuzzleOS logo (logo.svg next to this file) where Fedora's logo is, at image build. Base and every puzzle run this.
brand-logos.py [ROOT]   SPDX-License-Identifier: Apache-2.0"""
import glob
import math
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
SPLASH_DIR = rb"(?m)^d.* usr/share/plymouth/themes/spinner$"


def load_shape(svg):
    """The paths of logo.svg as line segments (M H h V v L and half-circle arcs), its stroke, colour and socket."""
    paths = []
    for d, masked in re.findall(r'<path d="([^"]+)"( mask=)?', svg):
        tok = re.findall(r"[A-Za-z]|-?\d*\.?\d+", d)
        i, cmd, x, y, segs = 0, "", 0.0, 0.0, []
        while i < len(tok):
            if tok[i].isalpha():
                cmd, i = tok[i], i + 1
            n = {"M": 2, "L": 2, "H": 1, "h": 1, "V": 1, "v": 1, "a": 7}[cmd]
            v = [float(t) for t in tok[i:i + n]]
            i += n
            if cmd == "a":
                rx, _, _, _, sweep, dx, dy = v
                cx, cy = x + dx / 2, y + dy / 2
                if abs(math.hypot(dx, dy) - 2 * rx) > 0.01:
                    raise ValueError("only half circles are drawn")
                a0 = math.atan2(y - cy, x - cx)
                for k in range(1, 49):
                    a = a0 + (1 if sweep else -1) * math.pi * k / 48
                    nx, ny = cx + rx * math.cos(a), cy + rx * math.sin(a)
                    segs.append((x, y, nx, ny))
                    x, y = nx, ny
                continue
            nx, ny = {"M": lambda: v, "L": lambda: v, "H": lambda: (v[0], y), "h": lambda: (x + v[0], y),
                      "V": lambda: (x, v[0]), "v": lambda: (x, y + v[0])}[cmd]()
            if cmd != "M":
                segs.append((x, y, nx, ny))
            x, y = nx, ny
            if cmd == "M":
                cmd = "L"
        paths.append((segs, bool(masked)))
    hole = tuple(float(v) for v in re.search(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', svg).groups())
    half = float(re.search(r'stroke-width="([\d.]+)"', svg).group(1)) / 2
    rgb = bytes.fromhex(re.search(r'stroke="#([0-9a-fA-F]{6})"', svg).group(1))
    return paths, hole, half, rgb


def render(shape, w, h):
    """PNG bytes of w x h with the logo centred on a transparent background."""
    paths, (hx, hy, hr), half, rgb = shape
    xs = [c for segs, _ in paths for s in segs for c in (s[0], s[2])]
    ys = [c for segs, _ in paths for s in segs for c in (s[1], s[3])]
    bw, bh = max(xs) - min(xs) + 2 * half, max(ys) - min(ys) + 2 * half
    k = 0.92 * min(w / bw, h / bh)
    ox, oy = (min(xs) + max(xs)) / 2 - w / 2 / k, (min(ys) + max(ys)) / 2 - h / 2 / k
    alpha = [0.0] * (w * h)
    reach = half + 1 / k
    for segs, masked in paths:
        near = {}
        for ax, ay, bx, by in segs:
            for py in range(max(0, int((min(ay, by) - reach - oy) * k)), min(h, int((max(ay, by) + reach - oy) * k) + 2)):
                y = oy + (py + .5) / k
                for px in range(max(0, int((min(ax, bx) - reach - ox) * k)), min(w, int((max(ax, bx) + reach - ox) * k) + 2)):
                    x = ox + (px + .5) / k
                    dx, dy = bx - ax, by - ay
                    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)))
                    d = math.hypot(x - ax - t * dx, y - ay - t * dy)
                    i = py * w + px
                    if d < near.get(i, reach):
                        near[i] = d
        for i, d in near.items():
            a = max(0.0, min(1.0, (half - d) * k + .5))
            if masked:
                d = math.hypot(ox + (i % w + .5) / k - hx, oy + (i // w + .5) / k - hy)
                a *= max(0.0, min(1.0, (d - hr) * k + .5))
            alpha[i] = max(alpha[i], a)
    raw = b"".join(b"\0" + b"".join(rgb + bytes([round(a * 255)]) for a in alpha[r * w:(r + 1) * w]) for r in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def write(path, data):
    if os.path.lexists(path):
        os.unlink(path)
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


def replace(root, shape, svg):
    done = []
    for pattern in TARGETS:
        for p in sorted(glob.glob(os.path.join(root, pattern))):
            if p.endswith(".svg"):
                write(p, svg.encode())
            elif p.endswith(".png"):
                with open(p, "rb") as f:
                    w, h = struct.unpack(">II", f.read(24)[16:])
                write(p, render(shape, w, h))
            elif p.endswith(".ico"):
                png = render(shape, 256, 256)
                write(p, struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(png), 22) + png)
            else:
                continue
            done.append(os.path.relpath(p, root))
    mark = os.path.join("usr/share/plymouth", WATERMARK)
    p = os.path.join(root, mark)
    if os.path.isfile(os.path.join(os.path.dirname(p), "spinner.plymouth")) and not os.path.lexists(p):
        write(p, render(shape, 96, 96))
        done.append(mark)
    icons = os.path.join(root, ICONS)
    os.makedirs(icons, exist_ok=True)
    # GNOME's About page looks for these names first; the menu logo itself is white and vanishes on a light page.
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
    done = replace(root, load_shape(svg), svg)
    print("brand-logos: replaced %d files" % len(done))
    if root == "/":
        if shutil.which("gtk-update-icon-cache"):
            subprocess.run(["gtk-update-icon-cache", "-f", "/usr/share/icons/hicolor"], check=False)
        if "usr/share/plymouth/" + WATERMARK in done:
            initramfs()


if __name__ == "__main__":
    main(*sys.argv[1:2])
