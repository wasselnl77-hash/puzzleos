#!/usr/bin/env python3
"""PuzzleOS Help Center: a small Qt Quick (QML) app that shows the Markdown files in content/<lang>/."""
import os
import re
import sys

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtQml import QQmlApplicationEngine

HERE = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.environ.get("PUZZLE_HELP_CONTENT", os.path.join(HERE, "content"))
sys.path.append(os.path.join(HERE, "../../lib/puzzle"))
import pzl10n  # noqa: E402


def read(path):
    """The text of a file, or "" if it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def page_list(folder):
    """{file name: title} in the order of pages.txt."""
    pages = {}
    for line in read(os.path.join(folder, "pages.txt")).splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "|" in line:
            filename, title = line.split("|", 1)
            pages[filename] = title
    return pages


def language_folders():
    """content/<lang>/ for the person's languages, best first (de_DE.UTF-8 -> de_DE, de). English is not among them."""
    names = []
    for lang in pzl10n.wanted():
        names += [re.split("[.@]", lang)[0], re.split("[_.@]", lang)[0]]
    return [os.path.join(CONTENT, n) for n in dict.fromkeys(names)]


def variants(filename):
    """Pages that speak of the Plasma desktop have a second version, NAME-other.md, for the other desktops."""
    other = filename[:-3] + "-other.md"
    if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "KDE").split(":") or not os.path.isfile(os.path.join(CONTENT, "en", other)):
        return filename
    return other                     # better in English than about the wrong desktop


def load_pages():
    """The English pages, each replaced by its translation where there is a whole one (title and text)."""
    english = os.path.join(CONTENT, "en")
    folders = [(folder, page_list(folder)) for folder in language_folders()]
    pages = []
    for filename, title in page_list(english).items():
        for folder, titles in folders:
            text = read(os.path.join(folder, variants(filename))) if titles.get(filename) else ""
            if text.strip():
                title = titles[filename]
                break
        else:
            text = read(os.path.join(english, variants(filename)))
        pages.append({"title": title, "text": text})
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
    ctx.setContextProperty("uiTitle", pzl10n.tr("Help Center"))
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "main.qml")))
    if not engine.rootObjects():
        sys.exit("puzzle-help: could not load main.qml")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
