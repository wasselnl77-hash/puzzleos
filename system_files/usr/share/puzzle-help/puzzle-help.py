#!/usr/bin/env python3
"""PuzzleOS Help Center: a small Qt Quick (QML) app that shows the Markdown files in content/<lang>/."""
import os
import sys

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtQml import QQmlApplicationEngine

HERE = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.environ.get("PUZZLE_HELP_CONTENT", os.path.join(HERE, "content"))


def content_dir():
    """content/<lang>/ for the user's language (e.g. de_DE.UTF-8 -> de), else content/en/."""
    lang = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "en")
    for name in (lang.split(".")[0], lang.split("_")[0], "en"):
        if os.path.isfile(os.path.join(CONTENT, name, "pages.txt")):
            return os.path.join(CONTENT, name)
    return os.path.join(CONTENT, "en")


def page_path(folder, filename):
    """Pages that speak of the Plasma desktop have a second version, NAME-other.md, for the other desktops."""
    if "KDE" not in os.environ.get("XDG_CURRENT_DESKTOP", "KDE").split(":"):
        for where in (folder, os.path.join(CONTENT, "en")):    # better in English than about the wrong desktop
            other = os.path.join(where, filename[:-3] + "-other.md")
            if os.path.isfile(other):
                return other
    return os.path.join(folder, filename)


def load_pages():
    folder = content_dir()
    pages = []
    with open(os.path.join(folder, "pages.txt"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "|" not in line:
                continue
            filename, title = line.split("|", 1)
            with open(page_path(folder, filename), encoding="utf-8") as page:
                pages.append({"title": title, "text": page.read()})
    return pages


class Helper(QObject):
    @pyqtSlot(str)
    def openLink(self, url):
        # Hand web links to the default browser (xdg-open); QDesktopServices would work too.
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(url))


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName("puzzle-help")
    app.setDesktopFileName("puzzle-help")
    app.setWindowIcon(QIcon.fromTheme("puzzle-help"))
    engine = QQmlApplicationEngine()
    helper = Helper()
    ctx = engine.rootContext()
    ctx.setContextProperty("pages", load_pages())
    ctx.setContextProperty("helper", helper)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "main.qml")))
    if not engine.rootObjects():
        sys.exit("puzzle-help: could not load main.qml")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
