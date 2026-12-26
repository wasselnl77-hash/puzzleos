#!/usr/bin/env python3
"""Put: the window. A timeline slider on top, your home folder as it was at that point below.
Qt Quick (QML) like the Help Center. All the logic is in /usr/lib/put/putlib.py; this file only connects it to QML.
Usage: put-gui [--file PATH | --folder PATH [--ghost]]   SPDX-License-Identifier: Apache-2.0"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("PUT_LIB", "/usr/lib/put"))
import putlib as P  # noqa: E402

from PyQt6.QtCore import QLibraryInfo, QLocale, QObject, QTranslator, QUrl, pyqtProperty, pyqtSlot  # noqa: E402
from PyQt6.QtGui import QGuiApplication, QIcon  # noqa: E402
from PyQt6.QtQml import QQmlApplicationEngine  # noqa: E402


def j(obj):
    return json.dumps(obj, ensure_ascii=False)


class L10n(QObject):
    """The window's words: l10n.tr(english) in QML."""

    @pyqtSlot(str, result=str)
    def tr(self, text):
        return P.tr(text)

    @pyqtProperty(str, constant=True)
    def locale(self):
        return "C" if P.lang() == "en" else P.lang()


class Backend(QObject):
    """Every slot returns a JSON string; errors come back as {"error": "..."} and never raise into QML."""

    def _guard(self, fn):
        try:
            return j(fn())
        except P.PutError as e:
            return j({"error": str(e)})
        except Exception as e:  # keep the window alive whatever happens
            return j({"error": P.tr("Something went wrong: %s") % e})

    @pyqtSlot(result=str)
    def snapshots(self):
        def go():
            out = []
            for s in P.load_snaps():
                s = dict(s)
                s["label"] = P.label(s)
                s["reason_text"] = P.reason_text(s)
                out.append(s)
            return out
        return self._guard(go)

    @pyqtSlot(int, str, bool, result=str)
    def browse(self, snap, folder, ghosts):
        return self._guard(lambda: P.browse(snap, folder, ghosts))

    @pyqtSlot(int, str, result=str)
    def putBack(self, snap, rel):
        """snap 0 = the file in the live view: put back its newest older version."""
        def go():
            path = os.path.join(P.home_dir(), rel)
            chosen = None
            if snap:
                chosen = P.find_snap(P.load_snaps(), snap)
            r = P.put_back(path, chosen)
            return {"ok": True, "restored": r["restored"], "name": os.path.basename(r["restored"]),
                    "from": r["snapshot_label"]}
        return self._guard(go)

    @pyqtSlot(int, str, result=str)
    def pin(self, n, name):
        return self._guard(lambda: P.call_helper(["pin", str(n)] + ([name] if name else [])))

    @pyqtSlot(int, result=str)
    def unpin(self, n):
        return self._guard(lambda: P.call_helper(["unpin", str(n)]))

    @pyqtSlot(int, str, result=str)
    def rename(self, n, name):
        return self._guard(lambda: P.call_helper(["rename", str(n), name]))

    @pyqtSlot(int, int, str, result=str)
    def changed(self, a, b, folder):
        def go():
            snaps = P.load_snaps()
            sa = P.find_snap(snaps, a) if a else None
            sb = P.find_snap(snaps, b) if b else None
            return P.changed(sa, sb, folder)
        return self._guard(go)

    @pyqtSlot(str)
    def openLink(self, url):
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))


def start_state(argv):
    """What the window should show first, from --file / --folder / --ghost."""
    st = {"folder": "", "select": "", "snap": 0, "ghost": False, "note": ""}
    if "--ghost" in argv:
        st["ghost"] = True
    for flag in ("--file", "--folder"):
        if flag in argv and argv.index(flag) + 1 < len(argv):
            arg = argv[argv.index(flag) + 1]
            if arg.startswith("file://"):
                arg = QUrl(arg).toLocalFile()
            try:
                rel = P.home_rel_of(arg)
            except P.PutError as e:
                st["note"] = str(e)
                continue
            if flag == "--file":
                st["folder"], st["select"] = os.path.dirname(rel), os.path.basename(rel)
                try:
                    s = P.default_snapshot_for(rel)
                except OSError:
                    s = None
                if s:
                    st["snap"] = s["number"]
                else:
                    st["note"] = P.tr("I found no older version of this file.")
            else:
                st["folder"] = rel
    return st


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName("put")
    app.setDesktopFileName("put")
    app.setWindowIcon(QIcon.fromTheme("put"))
    qt_words = QTranslator()  # OK, Cancel and Close of the dialogs
    if P.lang() != "en" and qt_words.load(QLocale(P.lang()), "qtbase", "_",
                                          QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt_words)
    ok, why = P.check_support()
    info = {"supported": ok, "reason": why, "home": P.home_dir() if ok else ""}
    engine = QQmlApplicationEngine()
    backend = Backend()
    ctx = engine.rootContext()
    words = L10n()
    ctx.setContextProperty("l10n", words)
    ctx.setContextProperty("info", info)
    ctx.setContextProperty("start", start_state(sys.argv[1:]) if ok else {})
    ctx.setContextProperty("backend", backend)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "main.qml")))
    if not engine.rootObjects():
        sys.exit("put-gui: could not load main.qml")
    code = app.exec()
    del engine  # before l10n: the texts in the window are still bound to it
    sys.exit(code)


if __name__ == "__main__":
    main()
