#!/usr/bin/env python3
"""Offscreen preview of the Quick Settings popup (visual layer + open/close choreography).

Copies the plasmoid's QML into a temp dir, overlays mock backends and a mock QsIcon (no KDE modules are needed),
renders with Qt's software backend and writes PNGs. Also records the open/close animation frame by frame.

  LD_LIBRARY_PATH=... python3 run.py --shots DIR [--keep]   (needs PySide6, see README in this folder)
"""
import argparse, glob, json, os, re, shutil, sys, tempfile, time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QEventLoop, QObject, QPoint, QTimer, Qt, QUrl, QSize
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtQml import QQmlEngine
from PySide6.QtQuick import QQuickImageProvider, QQuickView
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest

HERE = os.path.dirname(os.path.abspath(__file__))
PLASMOID = os.path.join(HERE, "..", "..", "system_files/usr/share/plasma/plasmoids/org.puzzleos.quicksettings/contents")

# ---------------------------------------------------------------- icons
ICON_INDEX = {}
for root in ("/usr/share/icons/breeze-dark", "/usr/share/icons/breeze", "/usr/share/icons/hicolor"):
    for p in glob.glob(root + "/**/*.svg", recursive=True):
        ICON_INDEX.setdefault(os.path.basename(p)[:-4], []).append(p)
MISSING = set()


def pick(name):
    for cand in (name, name.replace("-symbolic", "")):
        if cand in ICON_INDEX:
            paths = ICON_INDEX[cand]
            for pref in ("/22/", "/16/", "/32/", "/48/", "/64/"):
                for p in paths:
                    if pref in p:
                        return p
            return paths[0]
    return None


class ThemeProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, id, size, requested):
        from urllib.parse import unquote
        id = unquote(id)
        if os.environ.get("QS_DEBUG_ICONS"):
            print("icon id:", id)
        if id.startswith("FILE|"):
            _, path, color = id.split("|")
            name = "FILE|" + path
        else:
            name, _, color = id.partition("|")
        tint = "#" + (color[2:] if len(color) == 8 else color[:6]) if color else "#fcfcfc"
        alpha = int(color[:2], 16) / 255 if len(color) == 8 else 1.0
        if name.startswith("FILE|"):
            path = name[5:]
        else:
            path = pick(name)
        w = max(1, requested.width() if requested.width() > 0 else 32)
        h = max(1, requested.height() if requested.height() > 0 else 32)
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        if not path:
            MISSING.add(name)
            return img
        text = open(path, encoding="utf-8").read()
        text = re.sub(r"currentColor", tint, text)
        text = re.sub(r"(?i)#(232629|fcfcfc|4d4d4d|eff0f1|31363b|bdc3c7)", tint, text)
        text = re.sub(r'stroke="#000"', f'stroke="{tint}"', text)
        r = QSvgRenderer(text.encode())
        p = QPainter(img)
        p.setOpacity(alpha)
        r.render(p)
        p.end()
        return img


# ---------------------------------------------------------------- helpers
def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Runner:
    def __init__(self, shots, keep, own):
        self.shots = shots
        self.keep = keep
        self.tmp = tempfile.mkdtemp(prefix="qs-preview-")
        ui = os.path.join(self.tmp, "ui")
        shutil.copytree(os.path.join(PLASMOID, "ui"), ui)
        shutil.copytree(os.path.join(PLASMOID, "images"), os.path.join(ui, "images"))
        shutil.copytree(os.path.join(PLASMOID, "images"), os.path.join(self.tmp, "images"))   # QsContent uses ../images
        # overlay mocks
        shutil.copy(os.path.join(HERE, "mock", "QsIcon.qml"), ui)
        shutil.copy(os.path.join(HERE, "mock", "Harness.qml"), ui)
        shutil.rmtree(os.path.join(ui, "backends"))
        shutil.copytree(os.path.join(HERE, "mock", "backends"), os.path.join(ui, "backends"))
        for f in ("main.qml", "ThemeBridge.qml", "ConfigGeneral.qml"):  # Kirigami/Plasma-only, not part of the preview
            os.remove(os.path.join(ui, f))
        self.ui = ui
        self.app = QGuiApplication.instance() or QGuiApplication(sys.argv)
        self.view = QQuickView()
        self.view.engine().addImageProvider("theme", ThemeProvider())
        self.view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        self.view.setSource(QUrl.fromLocalFile(os.path.join(ui, "Harness.qml")))
        if self.view.status() != QQuickView.Status.Ready:
            for e in self.view.errors():
                print("QML ERROR:", e.toString())
            sys.exit(2)
        self.root = self.view.rootObject()
        self.root.setProperty("ownAnimation", own)
        self.view.resize(int(self.root.width()), int(self.root.height()))
        self.view.show()
        spin(300)

    def call(self, fn, *args):
        from PySide6.QtCore import QMetaObject, Q_RETURN_ARG, Q_ARG
        # Qt.invokable JS function: use QMetaObject through the root item
        import PySide6.QtQml as q
        return self.root.metaObject()  # placeholder (unused)

    def js(self, expr):
        from PySide6.QtQml import QQmlExpression
        e = QQmlExpression(self.view.rootContext(), self.root, expr)
        v = e.evaluate()
        if isinstance(v, tuple):
            v = v[0]
        if e.hasError():
            raise RuntimeError(e.error().toString())
        if hasattr(v, "toVariant"):
            v = v.toVariant()
        return v

    def shot(self, name):
        spin(250)
        img = self.view.grabWindow()
        path = os.path.join(self.shots, name)
        img.save(path)
        print("shot", path, img.width(), "x", img.height())
        return path

    def cleanup(self):
        if not self.keep:
            shutil.rmtree(self.tmp, ignore_errors=True)


def record(run, action, settle_ms, label):
    """Run `action` (a JS expression that starts open/close) while recording each rendered frame."""
    run.js("startRecording()")
    run.js(action)
    spin(settle_ms)
    run.js("stopRecording()")
    return run.js("samples")


def analyse(samples, key, label, sign=+1):
    vals = [s[key] for s in samples]
    ts = [s["t"] for s in samples]
    steps = [b - a for a, b in zip(vals, vals[1:])]
    mono_up = all(d >= -1e-6 for d in steps)
    mono_down = all(d <= 1e-6 for d in steps)
    dts = [b - a for a, b in zip(ts, ts[1:])]
    return {
        "label": label, "frames": len(vals), "first": round(vals[0], 3) if vals else None, "last": round(vals[-1], 3) if vals else None,
        "monotonic_up": mono_up, "monotonic_down": mono_down,
        "max_step": round(max(map(abs, steps)), 4) if steps else 0,
        "avg_frame_ms": round(sum(dts) / len(dts), 2) if dts else 0, "max_frame_ms": round(max(dts), 2) if dts else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", required=True)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.shots, exist_ok=True)
    results = {}

    # ---------- screenshots (settled states)
    r = Runner(a.shots, a.keep, own=False)
    try:
        # closed: only the stand-in panel
        r.shot("qs-01-closed.png")

        r.js("showSettled()")
        r.shot("qs-02-open.png")

        r.js("backend('media').available = true")
        r.shot("qs-03-open-media.png")
        r.js("backend('media').available = false")

        # all toggles on
        r.js("backend('net').wifiOn = true; backend('net').airplaneOn = false; backend('bt').on = true; backend('nl').on = true; backend('dnd').on = true")
        r.js("backend('bat').chargeState = 'charging'; backend('bat').percent = 64; backend('bat').remainingMinutes = 48")
        r.shot("qs-04-toggles-on.png")
        r.js("backend('net').wifiOn = true; backend('bt').on = false; backend('nl').on = true; backend('dnd').on = false; backend('bat').chargeState='discharging'; backend('bat').percent=82; backend('bat').remainingMinutes=213")

        # slider mid-drag: real mouse events
        g = r.js("geometry('sliderVolume')")
        view = r.view
        y = int(g["y"] + g["h"] / 2)
        x0 = int(g["x"] + g["w"] * 0.2)
        x1 = int(g["x"] + g["w"] * 0.58)
        writes0 = r.js("backend('vol').writes")
        QTest.mousePress(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x0, y))
        frames_at_start = len(r.js("samples")) if False else 0
        r.js("startRecording()")
        n_moves = 0
        for i in range(1, 41):
            QTest.mouseMove(view, QPoint(int(x0 + (x1 - x0) * i / 40), y))
            n_moves += 1
            QTest.qWait(4)  # events arrive faster than frames on purpose
        slider_shown = r.js("find(content, 'sliderVolume').shown")
        expect = (x1 - g["x"] - g["h"]) / (g["w"] - g["h"])
        r.shot("qs-05-slider-mid-drag.png")
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x1, y))
        r.js("stopRecording()")
        frames = len(r.js("samples"))
        writes = r.js("backend('vol').writes") - writes0
        results["slider"] = {
            "mouse_moves": n_moves, "frames_rendered": frames, "backend_writes": writes,
            "shown_after_moves": round(slider_shown, 3), "expected_from_pointer": round(expect, 3),
            "writes_leq_frames_plus_1": writes <= frames + 1,
        }

        # output picker and notification pages
        r.js("content.page = 1")
        r.shot("qs-06-outputs-page.png")
        r.js("content.page = 2")
        r.shot("qs-07-notifications-page.png")
        r.js("content.page = 0")
        r.js("backend('vol').muted = true; backend('vol').devices = [backend('vol').devices[1]]")
        r.shot("qs-08-muted-single-device.png")
        r.js("backend('vol').muted = false")
        # degraded: missing backends
        r.js("content.vol = null; content.bright = null; content.bat = null; content.ppd = null; content.media = null; content.bt = null")
        r.shot("qs-09-backends-missing.png")
    finally:
        r.view.hide()
        r.cleanup()

    # ---------- animation recordings (fresh runner per mode so state is clean)
    for mode, own in (("kwin", False), ("own", True)):
        r = Runner(a.shots, a.keep, own=own)
        try:
            r.js("win.visible = false")
            spin(100)
            samples = record(r, "driver.open(false)", 700, "open")
            json.dump(samples, open(os.path.join(a.shots, f"anim-open-{mode}.json"), "w"))
            results[f"open_{mode}"] = {
                "cardOpacity": analyse(samples, "cardOpacity", "card opacity"),
                "cardX": analyse(samples, "cardX", "card translate x"),
                "tileOpacity": analyse(samples, "tileOpacity", "tile opacity (first toggle)"),
                "tileY": analyse(samples, "tileY", "tile translate y"),
                "layer_on_during": any(s["layer"] for s in samples),
                "layer_on_at_end": samples[-1]["layer"] if samples else None,
            }
            # close
            samples = record(r, "driver.close()", 500, "close")
            json.dump(samples, open(os.path.join(a.shots, f"anim-close-{mode}.json"), "w"))
            results[f"close_{mode}"] = {
                "cardOpacity": analyse(samples, "cardOpacity", "card opacity"),
                "cardX": analyse(samples, "cardX", "card translate x"),
                "window_hidden_at_end": not samples[-1]["visible"] if samples else None,
            }
            if own:
                # interrupt: open, reverse at ~40 %, reverse again: must continue from the current value
                r.js("win.visible = false"); spin(50)
                r.js("startRecording()")
                r.js("driver.open(false)")
                spin(90)
                r.js("driver.close()")
                spin(60)
                r.js("driver.open(false)")
                spin(450)
                r.js("stopRecording()")
                s2 = r.js("samples")
                ops = [x["cardOpacity"] for x in s2]
                jumps = [abs(b - a) for a, b in zip(ops, ops[1:])]
                results["interrupt_own"] = {"frames": len(ops), "max_step": round(max(jumps), 4), "final": round(ops[-1], 3)}
        finally:
            r.view.hide()
            r.cleanup()

    # ---------- "reduce animations": speed 0 must show everything at once, no animation running
    for own in (False, True):
        r = Runner(a.shots, a.keep, own=own)
        try:
            r.js("setSpeed(0)")
            r.js("win.visible = false")
            r.js("driver.open(false)")
            spin(60)
            results[f"speed0_{'own' if own else 'kwin'}"] = r.js("snapshotNow()")
            r.js("driver.close()")
            spin(60)
            results[f"speed0_close_{'own' if own else 'kwin'}"] = r.js("snapshotNow()")
        finally:
            r.view.hide()
            r.cleanup()

    results["icons_missing_in_breeze"] = sorted(MISSING)
    out = os.path.join(a.shots, "results.json")
    json.dump(results, open(out, "w"), indent=1, default=str)
    print(json.dumps(results, indent=1, default=str))


if __name__ == "__main__":
    main()
