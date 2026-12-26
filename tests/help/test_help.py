#!/usr/bin/env python3
"""Every Help Center page, English and German, can be scrolled to its end with the wheel; a missing or broken
translated page shows the English one. Needs PyQt6 and the KDE style (run it on PuzzleOS):
python3 tests/help/test_help.py [FOLDER]"""
import importlib.util
import os
import shutil
import sys
import tempfile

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
bad = []


def in_language(lang):
    os.environ.pop("LANGUAGE", None)
    os.environ.pop("LC_ALL", None)
    os.environ.pop("LC_MESSAGES", None)
    os.environ["LANG"] = lang
    return h.load_pages()


english, german = in_language("C"), in_language("de_DE.UTF-8")
if len(german) != len(english) or any(e["text"] == g["text"] for e, g in zip(english, german)):
    bad.append("not every page is German with LANG=de_DE.UTF-8")
if in_language("fr_FR.UTF-8") != english:
    bad.append("a language without pages does not show English")
tmp = tempfile.mkdtemp(prefix="help-")
content = h.CONTENT
h.CONTENT = shutil.copytree(content, os.path.join(tmp, "content"))
de = os.path.join(h.CONTENT, "de")
os.unlink(os.path.join(de, "apps.md"))
with open(os.path.join(de, "updates.md"), "wb") as f:
    f.write(b"\xff\xfe broken")
open(os.path.join(de, "files.md"), "w").close()
broken = in_language("de_DE.UTF-8")
if [p == e for p, e in zip(broken, english)] != [False, True, True, True, False, False]:
    bad.append("missing, broken and empty German pages do not fall back to English")
os.unlink(os.path.join(de, "pages.txt"))
if in_language("de_DE.UTF-8") != english:
    bad.append("without pages.txt German is not English")
h.CONTENT = content
shutil.rmtree(tmp)
app, engine, helper, pages = QGuiApplication(sys.argv[:1]), QQmlApplicationEngine(), h.Helper(), english + german
ctx = engine.rootContext()
ctx.setContextProperty("pages", pages)
ctx.setContextProperty("helper", helper)
ctx.setContextProperty("uiTitle", "Hilfe")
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
