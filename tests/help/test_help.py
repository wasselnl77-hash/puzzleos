#!/usr/bin/env python3
"""Every Help Center page can be scrolled to its end with the wheel. Needs PyQt6 and the KDE style (run it on PuzzleOS):
python3 tests/help/test_help.py [FOLDER]"""
import importlib.util
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "org.kde.desktop")
from PyQt6.QtCore import QPoint, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QWheelEvent  # noqa: E402
from PyQt6.QtQml import QQmlApplicationEngine  # noqa: E402
from PyQt6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402,F401

D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                       "../../system_files/usr/share/puzzle-help")
spec = importlib.util.spec_from_file_location("h", os.path.join(D, "puzzle-help.py"))
h = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(h)
app, engine, helper, pages, bad = QGuiApplication(sys.argv[:1]), QQmlApplicationEngine(), h.Helper(), h.load_pages(), []
ctx = engine.rootContext()
ctx.setContextProperty("pages", pages)
ctx.setContextProperty("helper", helper)
engine.warnings.connect(lambda w: bad.extend("QML: " + x.toString() for x in w))
engine.load(QUrl.fromLocalFile(os.path.abspath(os.path.join(D, "main.qml"))))
win = engine.rootObjects()[0]
win.setProperty("height", 180)


def find(item):
    for k in item.childItems():
        n = k.metaObject().className()
        if "Flickable" in n:
            return k
        f = None if "ListView" in n else find(k)
        if f is not None:
            return f


def show(i):
    if i == len(pages):
        for b in bad:
            print("FAIL " + b)
        print("help: %d pages, %d failed" % (len(pages), len(bad)))
        app.exit(1 if bad else 0)
        return
    win.setProperty("current", i)
    QTimer.singleShot(400, lambda: wheel(i))


def wheel(i):
    f = find(win.contentItem())
    if f.property("contentY") != 0:
        bad.append("%s does not start at the top" % pages[i]["title"])
    p = QPointF(550, 90)
    for _ in range(30):
        app.sendEvent(win, QWheelEvent(p, p, QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                       Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    QTimer.singleShot(900, lambda: end(i, f))


def end(i, f):
    text = [k for k in f.childItems()[0].childItems() if k.property("text")][0]
    left = text.implicitHeight() - f.height() - f.property("contentY")
    if left > 1:
        bad.append("%s: %d pixels below the end of the scrolling" % (pages[i]["title"], left))
    show(i + 1)


QTimer.singleShot(500, lambda: show(0))
sys.exit(app.exec())
