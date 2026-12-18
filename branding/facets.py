#!/usr/bin/env python3
"""Writes branding/facets.svg: the PuzzleOS Facets wallpaper (low-poly triangle mesh, purple to magenta).

Deterministic (seeded Park-Miller PRNG), python3 standard library only.
Render to PNG (headless Firefox):
  firefox --headless --screenshot out.png --window-size=3840,2160 file:///.../branding/facets.svg
"""
import math
import os

W, H = 3840, 2160
COLS = 9.7                        # cells across, as in the approved mockup (about 10)
CS = W / COLS                     # cell width
RS = CS * (H / 7.1) / (W / 9.7)   # row height: same cell shape as the approved mockup (H/7.1 : W/9.7)
JIT = 0.25                        # jitter: +-25% of the cell size
SEED = 11

_seed = SEED


def rnd():
    global _seed
    _seed = _seed * 16807 % 2147483647
    return _seed / 2147483647


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def colour(cx, cy):
    t = clamp(0.6 * cx / W + 0.4 * cy / H, 0, 1)
    band = math.exp(-(((t - 0.58) / 0.16) ** 2))
    hue = 262 + 52 * t
    sat = 46 + 14 * t
    lig = 13 + 13 * t + 9 * band + (rnd() - 0.5) * 3.2
    return f"hsl({hue:.1f},{sat:.1f}%,{lig:.2f}%)"


def main():
    ncols = int(W / CS) + 4
    nrows = int(H / RS) + 4
    r0, c0 = -2, -2   # extra rows/columns around the edges so the borders are covered
    pts = {}
    for r in range(r0, r0 + nrows + 1):
        for c in range(c0, c0 + ncols + 1):
            x = c * CS + (CS / 2 if r % 2 else 0) + (rnd() - 0.5) * 2 * JIT * CS
            y = r * RS + (rnd() - 0.5) * 2 * JIT * RS
            pts[(r, c)] = (x, y)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
           f'<rect width="{W}" height="{H}" fill="#2a1442"/>']
    for r in range(r0, r0 + nrows):
        for c in range(c0, c0 + ncols):
            a, b = pts[(r, c)], pts[(r, c + 1)]
            d, e = pts[(r + 1, c)], pts[(r + 1, c + 1)]
            tris = [(a, b, e), (a, e, d)] if r % 2 == 0 else [(a, b, d), (b, e, d)]
            for t in tris:
                cx = sum(p[0] for p in t) / 3
                cy = sum(p[1] for p in t) / 3
                f = colour(cx, cy)
                pts_s = " ".join(f"{p[0]:.1f},{p[1]:.1f}" for p in t)
                out.append(f'<polygon points="{pts_s}" fill="{f}" stroke="{f}" stroke-width="1" stroke-linejoin="round"/>')
    out.append("</svg>")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "facets.svg")
    with open(path, "w") as fh:
        fh.write("\n".join(out) + "\n")
    print(path, len(out) - 3, "triangles")


if __name__ == "__main__":
    main()
