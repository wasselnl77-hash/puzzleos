#!/usr/bin/env python3
"""Updates: the window, 'puzzle updates' in a terminal, and the daily look. SPDX-License-Identifier: Apache-2.0"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402
from core import Problem, tr  # noqa: E402

USAGE = """usage: puzzle updates              show what is new
       puzzle updates install      install all of it (the system part starts at the next restart)
       puzzle updates news         the creator news
       puzzle updates notice on|off    one notice when there is something new
       puzzle updates auto on|off      let updates install by themselves
"""


def size(n):
    return "%.1f GB" % (n / 1e9) if n >= 1e9 else "%d MB" % max(1, round(n / 1e6))


def ask_restart():
    """The desktop's own restart question, so open programs can still save."""
    for argv in (["busctl", "--user", "call", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt", "promptReboot"],
                 ["gnome-session-quit", "--reboot"], ["cinnamon-session-quit", "--reboot"], ["xfce4-session-logout"]):
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        if argv[0].split("-")[0].rstrip("4") not in desktop and not (argv[0] == "busctl" and "kde" in desktop):
            continue
        if shutil.which(argv[0]) and subprocess.run(argv, stdout=subprocess.DEVNULL).returncode == 0:
            return True
    return False


def look(what):
    try:
        return what(), ""
    except (Problem, ValueError, KeyError, TypeError, OSError) as e:
        return None, str(e)


def terminal(argv):
    if argv[:1] == ["news"]:
        n = core.news()
        for x in n["items"]:
            print("%s  %s\n  %s%s\n" % (x["date"], x["title"], x["text"], "\n  " + x["link"] if x["link"] else ""))
        if n["error"]:
            print("puzzle updates: " + n["error"], file=sys.stderr)
        return 1 if n["error"] else 0
    s, bad = look(core.system)
    if argv[:1] in (["notice"], ["auto"]) and argv[1:] in (["on"], ["off"]):
        on = argv[1] == "on"
        if argv[0] == "notice":
            core.set_notice(on)
        elif not core.set_auto((s or {}).get("kind"), on):
            raise core.no_password()
        return 0
    if argv not in ([], ["install"]):
        sys.stderr.write(USAGE)
        return 2
    print(tr("Looking for updates"), flush=True)
    a, bad2 = look(core.apps)
    a = a or {"apps": [], "parts": []}
    s = s or {"kind": "", "state": "unknown"}
    bad, bad2 = bad or s.get("error", ""), bad2 or a.get("error", "")
    state = {"current": tr("up to date"), "ready": tr("a new version is ready, it starts at the next restart"),
             "new": tr("a new version is there") + (" (%s, %s)" % (s.get("date"), size(s["size"])) if s.get("size") else ""),
             "unknown": bad or tr("not known")}[s["state"]]
    print("%s: %s" % (tr("System"), state))
    for x in a["apps"]:
        print("%s: %s -> %s (%s)" % (x["name"], x["old"] or "?", x["new"] or tr("new build"), x["size"]))
    if a["parts"]:
        print(tr("Parts that apps need: %d") % len(a["parts"]))
    if bad2 or (not a["apps"] and not a["parts"]):
        print("%s: %s" % (tr("Apps"), bad2 or tr("up to date")))
    if not argv:
        return 1 if bad or bad2 else 0
    last = [None]

    def progress(done, text):
        if text != last[0]:
            print("  " + text, flush=True)
            last[0] = text
    core.install_apps(a["parts"] + a["apps"], progress)
    if s["state"] == "new":
        core.install_system(s["kind"], progress, ask=True)
        print(tr("The new system starts at the next restart."))
    return 1 if bad or bad2 else 0


def daily():
    """Run once a day by puzzle-updates.timer. It looks and tells; it installs nothing."""
    if load_quiet() or core.metered():
        return 0
    s, _ = look(core.system)
    a, _ = look(core.apps)
    f = core.config("state", "updates.json")
    text, memory = core.notice_text(s or {}, a or {"apps": []}, core.load(f), int(time.time()))
    if not text or not shutil.which("notify-send"):
        return 0
    old = core.load(f)
    window = has_window()
    try:
        core.save(f, memory)
        r = subprocess.run(["notify-send", "-a", "PuzzleOS", "-i", "puzzle-updates",
                            *(["-A", "default=" + tr("Show")] if window else []), tr("Updates"),
                            text if window else text + " (puzzle updates)"], capture_output=True, text=True, timeout=120)
        if r.returncode:
            core.save(f, old)     # nobody saw it: tell again tomorrow
        if window and r.stdout.strip() == "default":
            subprocess.Popen(["systemd-run", "--user", "--quiet", "puzzle-updates"])
    except (OSError, subprocess.TimeoutExpired):
        pass
    return 0


def load_quiet():
    auto = core.enabled(core.SYSTEM_TIMERS[0]) or core.enabled(core.OWN_TIMER)
    return auto or core.load(core.config("config", "updates.json")).get("quiet", False)


def has_window():
    import importlib.util
    return importlib.util.find_spec("PyQt6") is not None


def run_app(argv):
    from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal, pyqtSlot
    from PyQt6.QtGui import QDesktopServices, QIcon
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtQml import QQmlApplicationEngine
    from PyQt6.QtQuick import QQuickWindow     # noqa: F401
    from PyQt6.QtWidgets import QApplication

    app = QApplication(argv)
    app.setApplicationName("puzzle-updates")
    app.setDesktopFileName("org.puzzleos.updates")
    app.setWindowIcon(QIcon.fromTheme("puzzle-updates"))
    app.setQuitOnLastWindowClosed(False)
    name = "puzzle-updates-%d" % os.getuid()
    other = QLocalSocket()
    other.connectToServer(name)
    if other.waitForConnected(300):            # one window only: show the one that is there
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(name)

    class Backend(QObject):
        """Slow things run in a thread; answers come back as JSON through told()."""
        told = pyqtSignal(str, str)

        def __init__(self):
            super().__init__()
            self.busy, self.procs, self.stopped, self.part = False, [], False, "apps"

        def tell(self, what, obj):
            self.told.emit(what, json.dumps(obj, ensure_ascii=False))

        def thread(self, f):
            threading.Thread(target=f, daemon=True).start()

        @pyqtSlot(str, result=str)
        def tr(self, text):
            return tr(text)

        @pyqtSlot()
        def check(self):
            def go():
                s, bad = look(core.system)
                s = s or {"kind": "", "state": "unknown", "size": 0, "date": "", "running": "", "error": bad}
                s["sizeText"] = size(s["size"]) if s["size"] else ""
                self.tell("system", s)
                a, bad = look(core.apps)
                self.tell("apps", a or {"apps": [], "parts": [], "error": bad})
                self.tell("switches", core.switches(s["kind"]))
            self.thread(go)

        @pyqtSlot()
        def news(self):
            self.thread(lambda: self.tell("news", look(core.news)[0] or {"items": [], "error": "-"}))

        @pyqtSlot(str)
        def readNews(self, items):
            look(lambda: core.read_all(json.loads(items)))

        @pyqtSlot(str, bool)
        def install(self, rows, with_system):
            if self.busy:
                return
            self.busy, self.stopped, self.procs, self.part = True, False, [], "apps"
            rows = json.loads(rows)

            def progress(done, text):
                self.tell("progress", {"done": done, "text": text})

            def go():
                _, bad = look(lambda: core.install_apps(rows, progress, self.procs, lambda: self.stopped))
                if with_system and not bad and not self.stopped:
                    self.part = "system"
                    _, bad = look(lambda: core.install_system(self.kind, progress, self.procs))
                self.busy = False
                self.tell("done", {"error": "" if self.stopped else bad, "stopped": self.stopped})
            self.thread(go)

        kind = ""

        @pyqtSlot(str)
        def setKind(self, kind):
            self.kind = kind

        @pyqtSlot()
        def stop(self):
            self.stopped = True
            if self.part == "system" and self.procs:
                def go():
                    self.stopped = core.stop_system(self.kind, self.procs[-1])
                self.thread(go)
            elif self.procs and self.procs[-1].poll() is None:
                self.procs[-1].terminate()     # flatpak cleans up after this

        @pyqtSlot(str, bool)
        def switch(self, which, on):
            def go():
                _, bad = look(lambda: core.set_notice(on) if which == "notice" else core.set_auto(self.kind, on))
                self.tell("switches", dict(core.switches(self.kind), error=bad))
            self.thread(go)

        @pyqtSlot(result=bool)
        def restart(self):
            return ask_restart()

        @pyqtSlot(str)
        def open(self, link):
            if link.startswith("https://"):
                QDesktopServices.openUrl(QUrl(link))

        @pyqtSlot(result=bool)
        def closing(self):
            """True: work goes on without the window."""
            if not self.busy:
                QTimer.singleShot(0, app.quit)
            return self.busy

        @pyqtSlot(str)
        def finished(self, text):
            if shutil.which("notify-send"):
                subprocess.Popen(["notify-send", "-a", "PuzzleOS", "-i", "puzzle-updates", tr("Updates"), text])
            app.quit()

    engine, backend = QQmlApplicationEngine(), Backend()
    ctx = engine.rootContext()
    ctx.setContextProperty("backend", backend)
    ctx.setContextProperty("startPage", 1 if "--news" in argv else 0)
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, "main.qml")))
    if not engine.rootObjects():
        sys.exit("puzzle-updates: could not load main.qml")
    window = engine.rootObjects()[0]

    def show():
        server.nextPendingConnection()
        window.show()
        window.raise_()
        window.requestActivate()
    server.newConnection.connect(show)
    shot = os.environ.get("PUZZLE_UPDATES_SHOT")            # tests and pictures: save the window, then quit
    if shot:
        def grab():
            window.grabWindow().save(shot)
            app.quit()
        QTimer.singleShot(int(os.environ.get("PUZZLE_UPDATES_WAIT", "6000")), grab)
    return app.exec()


def main(argv):
    if argv[:1] == ["--daily"]:
        return daily()
    if argv[:1] == ["--terminal"]:
        try:
            return terminal(argv[1:])
        except (Problem, KeyboardInterrupt) as e:
            print("puzzle updates: %s" % (e or "stopped"), file=sys.stderr)
            return 1
    if not has_window():
        print(tr("The window needs the piece look. In a terminal: puzzle updates"), file=sys.stderr)
        return 1
    return run_app([sys.argv[0], *argv])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
