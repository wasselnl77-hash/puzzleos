#!/usr/bin/env python3
"""Welcome: the first steps after the first login. Look, fine-tuning, what is missing, done. A small Qt Quick (QML) app
like the Help Center; the settings are changed by puzzle-look. It closes completely.
puzzle-welcome [--first-login]   SPDX-License-Identifier: Apache-2.0"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "../../lib/puzzle/look"))
import look  # noqa: E402
import missing  # noqa: E402
from missing import N_, tr  # noqa: E402

LOOK = os.environ.get("PUZZLE_LOOK", "puzzle-look")
HANDBOOK = "https://wasselnl77-hash.github.io/puzzleos/docs/"
NAMES = {"cinnamon": "Cinnamon", "xfce": "Xfce", "gnome": "GNOME", "plasma": "Plasma"}


def seen_file(desktop):
    return os.path.join(look.state_home(), "puzzleos", "welcome-%s" % desktop)


def should_open(desktop):
    """Only at the first login on an installed system: not live, not after an install by hand, not twice."""
    if not desktop or os.getuid() < 1000:
        return False
    if os.path.exists(look.p("/etc/puzzle/live")) or os.path.exists(look.p("/etc/puzzle/sealed")):
        return False
    cmdline = os.environ.get("PUZZLE_CMDLINE", "/proc/cmdline")
    if "rd.live.image" in (look.read_text(cmdline) or "").split():
        return False
    return not os.path.exists(seen_file(desktop))


def mark_seen(desktop):
    try:
        look.atomic(seen_file(desktop), "shown\n")
    except OSError as e:
        print("puzzle-welcome: %s" % e, file=sys.stderr)


def puzzle_look(desktop, *args):
    """Runs the command line core and returns its answer."""
    try:
        r = subprocess.run([LOOK, "--desktop", desktop, "--json", *args], capture_output=True, text=True, timeout=120)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        return out if isinstance(out, dict) else {"ok": False, "error": r.stdout}
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError) as e:
        return {"ok": False, "error": str(e)}


def problem(answer):
    if answer.get("error"):
        return answer["error"]
    if answer.get("errors"):
        return tr("Some settings could not be changed: %s") % "; ".join(answer["errors"][:2])
    return ""


def start(desktop):
    """What the window shows when it opens."""
    status = puzzle_look(desktop, "status")
    if status.get("error"):
        status = {"look": False, "possible": False, "changes": 0, "rows": {}, "colours": "dark", "bar": None,
                  "wallpaper": None, "error": status["error"]}
    state = look.read_text(seen_file(desktop) + ".choice")
    has_look_page = desktop != "plasma" and bool(status.get("possible") or status.get("look"))
    pages = [{"id": "look", "title": tr("Look")}] if has_look_page else []
    pages += [{"id": "tune", "title": tr("Fine-tuning")}, {"id": "missing", "title": tr("What is missing")},
              {"id": "done", "title": tr("Done")}]
    choice = "pz" if status.get("look") else ("keep" if (state or "").strip() == "keep" else "pz")
    return {"desktop": desktop, "name": NAMES[desktop], "pages": pages, "choice": choice, "status": status,
            "usualBar": look.USUAL_BAR[desktop], "help": shutil.which("puzzle-help") is not None}


def run_app(desktop, argv):
    from PyQt6.QtCore import QMetaObject, QObject, QTimer, QUrl, pyqtSlot
    from PyQt6.QtGui import QDesktopServices, QIcon
    from PyQt6.QtQml import QQmlApplicationEngine
    from PyQt6.QtQuick import QQuickWindow     # noqa: F401  rootObjects() then gives a window that can be drawn
    from PyQt6.QtWidgets import QApplication, QFileDialog

    def j(obj):
        return json.dumps(obj, ensure_ascii=False)

    class Backend(QObject):
        """Every slot returns a JSON string and never raises into QML."""

        def __init__(self):
            super().__init__()
            self.status = None

        @pyqtSlot(str, result=str)
        def tr(self, text):
            return tr(text)

        @pyqtSlot(str, result=str)
        def choose(self, choice):
            """Next on the first page: switch the look on, or take it back."""
            status = puzzle_look(desktop, "status")
            answer, note = {}, ""
            if choice == "pz" and not status.get("look"):
                answer = puzzle_look(desktop, "apply")
            elif choice == "keep" and status.get("look"):
                answer = puzzle_look(desktop, "undo")
                note = self.kept(answer)
            try:
                look.atomic(seen_file(desktop) + ".choice", choice + "\n")
            except OSError:
                pass
            return j({"error": problem(answer), "note": note, "status": puzzle_look(desktop, "status")})

        def kept(self, answer):
            if answer.get("kept"):
                return tr("%d settings you changed yourself were left as they are.") % len(answer["kept"])
            return ""

        @pyqtSlot(str, str, result=str)
        def set(self, option, value):
            answer = puzzle_look(desktop, "set", option, value)
            return j({"error": problem(answer), "status": puzzle_look(desktop, "status")})

        @pyqtSlot(result=str)
        def pickPicture(self):
            path, _ = QFileDialog.getOpenFileName(None, tr("Your picture"), os.path.expanduser("~"),
                                                  tr("Pictures") + " (*.png *.jpg *.jpeg *.webp)")
            if not path:
                return j({"error": "", "status": puzzle_look(desktop, "status")})
            return self.set("wallpaper", path)

        @pyqtSlot(bool, result=str)
        def undo(self, force):
            answer = puzzle_look(desktop, "undo", *(["--force"] if force else []))
            return j({"error": problem(answer), "note": self.kept(answer), "kept": len(answer.get("kept", [])),
                      "status": puzzle_look(desktop, "status")})

        @pyqtSlot(result=str)
        def missing(self):
            found = missing.check()
            found["already"] = missing.sentence(found["present"])
            return j(found)

        @pyqtSlot(str)
        def copy(self, text):
            app.clipboard().setText(text)

        @pyqtSlot()
        def openHelp(self):
            try:
                subprocess.Popen(["puzzle-help"], start_new_session=True)
            except OSError as e:
                print("puzzle-welcome: %s" % e, file=sys.stderr)

        @pyqtSlot()
        def openHandbook(self):
            QDesktopServices.openUrl(QUrl(HANDBOOK))

    app = QApplication(argv)
    app.setApplicationName("puzzle-welcome")
    app.setDesktopFileName("org.puzzleos.welcome")
    app.setWindowIcon(QIcon.fromTheme("puzzle-welcome"))
    engine = QQmlApplicationEngine()
    backend = Backend()
    ctx = engine.rootContext()
    ctx.setContextProperty("l10n", backend)
    ctx.setContextProperty("backend", backend)
    data = start(desktop)
    ctx.setContextProperty("startData", j(data))
    ctx.setContextProperty("wallpaperUrl", QUrl.fromLocalFile(look.p(look.FACETS)).toString())
    ctx.setContextProperty("darkLogoUrl", QUrl.fromLocalFile(
        look.p("/usr/share/puzzle-welcome/logo-dark.svg")).toString())
    ctx.setContextProperty("logoUrl", QUrl.fromLocalFile(
        look.p("/usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg")).toString())
    ctx.setContextProperty("helpIconUrl", QUrl.fromLocalFile(
        look.p("/usr/share/icons/hicolor/scalable/apps/puzzle-help.svg")).toString())
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "main.qml")))
    if not engine.rootObjects():
        sys.exit("puzzle-welcome: could not load main.qml")
    shots = os.environ.get("PUZZLE_WELCOME_SHOTS")       # tests and pictures: save every page, then quit
    if shots:
        window = engine.rootObjects()[0]

        def shoot():
            for i, page in enumerate(data["pages"]):
                if i:
                    QMetaObject.invokeMethod(window, "next")     # as the button does: leaving Look applies it
                for _ in range(20):
                    app.processEvents()
                window.grabWindow().save(os.path.join(shots, "%d-%s.png" % (i + 1, page["id"])))
                if page["id"] == "missing":
                    window.setProperty("openItem", window.property("firstItem"))
                    for _ in range(20):
                        app.processEvents()
                    window.grabWindow().save(os.path.join(shots, "%d-%s-open.png" % (i + 1, page["id"])))
            app.quit()
        QTimer.singleShot(700, shoot)
    return app.exec()


def main(argv=None):
    argv = sys.argv if argv is None else argv
    desktop = look.detect()
    if "--first-login" in argv:
        if not should_open(desktop):
            return 0
        mark_seen(desktop)
    if not desktop:
        print("puzzle-welcome: " + tr("This works on Cinnamon, Xfce, GNOME and Plasma."), file=sys.stderr)
        return 1
    return run_app(desktop, [a for a in argv if a != "--first-login"])


if __name__ == "__main__":
    sys.exit(main())
