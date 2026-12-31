#!/usr/bin/env python3
"""Draws the banners of the creator news (site/news/*.png, 1200x400). Needs PyQt6. Run it from the repository."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen  # noqa: E402
from PyQt6.QtSvg import QSvgRenderer  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../site/news")
SHARE = os.path.join(HERE, "../system_files/usr/share")
W, H = 1200, 400
app = QGuiApplication(sys.argv)
WALL = QImage(SHARE + "/wallpapers/PuzzleOS-Facets/contents/images/3840x2160.png")


def font(size, weight=QFont.Weight.Black, family="Noto Sans"):
    f = QFont(family)
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


def banner(name, draw, back="#000000"):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    img.fill(QColor(back))
    q = QPainter(img)
    q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    draw(q)
    q.end()
    img.save(os.path.join(OUT, name + ".png"))


def text(q, x, y, s, f, colour="#ffffff"):
    q.setFont(f)
    q.setPen(QColor(colour))
    q.drawText(QPointF(x, y), s)
    return q.fontMetrics().horizontalAdvance(s)


def wall(q, x, y, w):
    q.drawImage(QRectF(0, 0, W, H), WALL, QRectF(x, y, w, w / 3))


def you_decide(q):
    wall(q, 300, 500, 2700)
    text(q, 70, 268, "0.8", font(210))
    q.setPen(Qt.PenStyle.NoPen)                    # the switch, off
    q.setBrush(QColor("#1b1220"))
    q.drawRoundedRect(QRectF(760, 120, 340, 160), 80, 80)
    q.setBrush(QColor("#ffffff"))
    q.drawEllipse(QRectF(776, 136, 128, 128))


def sleepy(q):
    wall(q, 900, 900, 2500)
    text(q, 70, 268, "0.9", font(210))
    QSvgRenderer(SHARE + "/icons/hicolor/scalable/apps/puzzleos.svg").render(q, QRectF(740, 20, 360, 360))


def music(q):
    wall(q, 1100, 200, 2300)
    text(q, 70, 268, "0.7", font(210))
    q.setPen(Qt.PenStyle.NoPen)
    q.setBrush(QColor("#ffffff"))
    for i, h in enumerate((70, 130, 210, 150, 250, 180, 100, 160, 60)):
        q.drawRoundedRect(QRectF(680 + i * 50, 200 - h / 2, 26, h), 13, 13)


def hell(q):
    f = font(40, QFont.Weight.Normal, "Noto Sans Mono")
    for i, (s, c) in enumerate((("root@puzzleos ~ # puzzle install manual", "#c8c8c8"), ("Nothing is done for you.", "#c8c8c8"),
                                ("root@puzzleos ~ # oh i made a mistake.", "#8a8a8a"), ("-bash: oh: command not found", "#5c5c5c"),
                                ("root@puzzleos ~ # pzseal", "#c8c8c8"), ("gg.", "#ffffff"))):
        text(q, 56, 78 + i * 56, s, f, c)


def dssl(q):
    text(q, 60, 262, "DSSL", font(200), "#ffffff")
    q.setPen(QPen(QColor("#d1006f"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    path = QPainterPath(QPointF(780, 200))
    path.lineTo(1060, 200)
    path.moveTo(980, 120)
    path.lineTo(1060, 200)
    path.lineTo(980, 280)
    q.drawPath(path)


banner("puzzleos-09", sleepy)
banner("puzzleos-08", you_decide)
banner("puzzleos-07", music)
banner("hell-mode", hell)
banner("dssl-moved", dssl, "#1c1626")
