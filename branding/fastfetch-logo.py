#!/usr/bin/env python3
"""Draw the approved P> logo (branding/logo.svg geometry) as terminal art for fastfetch, in plain ASCII (letters as corners, like old figlet fonts).
fastfetch-logo.py [ROWS] > system_files/usr/share/puzzleos/fastfetch-logo.txt   ($1 = P, $2 = chevron)
SPDX-License-Identifier: Apache-2.0"""
import math
import sys

rows = int(sys.argv[1]) if len(sys.argv) > 1 else 12
R = 4.5  # half the stroke width
X0, X1, Y0, Y1 = 5.0, 58.7, 10.0, 54.0


def seg(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    t = max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
    return math.hypot(px - ax - t * (bx - ax), py - ay - t * (by - ay))


def in_p(x, y):  # M9.5 49V15H17a9.2 9.2 0 0 1 0 18.4H9.5
    p = (x, y)
    d = min(seg(p, (9.5, 49), (9.5, 15)), seg(p, (9.5, 15), (17, 15)), seg(p, (9.5, 33.4), (17, 33.4)))
    if x >= 17:
        d = min(d, abs(math.hypot(x - 17, y - 24.2) - 9.2))
    return d <= R


def in_c(x, y):  # M37 14.5L54 32 37 49.5 minus the socket
    p = (x, y)
    return min(seg(p, (37, 14.5), (54, 32)), seg(p, (54, 32), (37, 49.5))) <= R and math.hypot(x - 46.9, y - 32) > 4.2


s = (Y1 - Y0) / (rows * 2)  # a quadrant is s tall and s/2 wide (terminal cells are about 1:2)
cols = math.ceil((X1 - X0) / s)
# index = filled quadrants: 1 top left, 2 top right, 4 bottom left, 8 bottom right
QUAD = " ''\".88P.88Yobd8"


def pixel(f, c, r):  # majority of 6x6 samples in half-column c, half-row r
    x0 = X0 - (s * 4 / 11 if f is in_c else 0)  # puts the chevron on the grid where its corners come out round
    return sum(f(x0 + (c + (i + .5) / 6) * s / 2, Y0 + (r + (j + .5) / 6) * s) for i in range(6) for j in range(6)) >= 18


for r in range(rows):
    line, cur = "", ""
    for c in range(cols):
        for f, col in ((in_p, "$1"), (in_c, "$2")):
            q = sum(b for b, dc, dr in ((1, 0, 0), (2, 1, 0), (4, 0, 1), (8, 1, 1)) if pixel(f, c * 2 + dc, r * 2 + dr))
            if q:
                line += (col if col != cur else "") + QUAD[q]
                cur = col
                break
        else:
            line += " "
    print(line.rstrip())
