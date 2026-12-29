#!/usr/bin/env python3
"""Updates: looks without installing, installs only what was asked for, takes nothing odd from the news.
Run: python3 tests/updates/test_updates.py   (fake programs, no network, no root)   SPDX-License-Identifier: Apache-2.0"""
import json
import os
import stat
import subprocess
import sys
import tempfile

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SF = os.path.join(R, "system_files")
T = tempfile.mkdtemp(prefix="updates-test-")
BIN, LOG = T + "/bin", T + "/log"
os.makedirs(BIN)
for k in ("CONFIG", "STATE", "CACHE"):
    os.environ["XDG_%s_HOME" % k] = T + "/" + k.lower()
os.environ.update(PATH=BIN + ":" + os.environ["PATH"], PUZZLE_ROOT=T + "/root", LANG="C", LANGUAGE="", LC_ALL="C",
                  PUZZLE_NEWS="file://" + T + "/web/news.json", PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
sys.path.insert(0, SF + "/usr/share/puzzle-updates")
import core  # noqa: E402
import updates  # noqa: E402

A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64
passed = failed = 0


def check(name, ok, info=""):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  %r" % (info,)))


def fake(name, body):
    f = BIN + "/" + name
    with open(f, "w") as o:
        o.write('#!/bin/sh\necho "%s $*" >> %s\n%s\n' % (name, LOG, body))
    os.chmod(f, 0o755)


def calls():
    try:
        with open(LOG) as f:
            return f.read().splitlines()
    except OSError:
        return []


def clear():
    open(LOG, "w").close()


def status(ref="ostree-image-signed:docker://ghcr.io/x/puzzleos:latest", staged=False, digest=A):
    d = [{"booted": True, "container-image-reference": ref, "container-image-reference-digest": digest, "timestamp": 1798376537,
          "base-commit-meta": {"ostree.manifest": json.dumps({"layers": [{"digest": A}]})}}]
    if staged:
        d.insert(0, {"staged": True, "booted": False, "container-image-reference-digest": B, "timestamp": 1798386537})
    fake("rpm-ostree", "case $1 in status) cat <<'E'\n%s\nE\n;; upgrade) echo 'layers needed: 2 (10 MB)'; "
         "echo 'Fetching layer a'; echo 'Fetching layer b'; echo 'Staging deployment';; esac" % json.dumps({"deployments": d}))


def registry(digest):
    fake("skopeo", "cat <<'E'\n%s\nE" % json.dumps({"Digest": digest, "Created": "2026-12-27T12:00:00.123456789Z", "LayersData": [
        {"Digest": A, "Size": 5000000}, {"Digest": B, "Size": 7000000}]}))


def flatpak(rows):
    fake("flatpak", "case \"$1 $2 $3\" in 'remote-ls --updates --system') printf '%s';; 'list --system '*) "
         "printf 'app/org.a.App/x86_64/stable\\t1.0\\n';; esac" % rows.replace("\t", "\\t").replace("\n", "\\n"))


INSTALLS = ("upgrade", "flatpak update", "install", "start", "reboot")


def installs():
    return [c for c in calls() if any(w in c for w in INSTALLS) and not c.startswith("notify-send")]


fake("systemctl", "exit 1")
fake("busctl", "echo 'u 2'")
fake("notify-send", "exit 0")
os.makedirs(T + "/root/usr/lib")
open(T + "/root/usr/lib/os-release", "w").write('PRETTY_NAME="PuzzleOS Base"\n')
APP = "app/org.a.App/x86_64/stable\tThe App\t1.1\t3.0 MB\n"
PART = "runtime/org.a.Platform/x86_64/45\tPlatform\t\t9.0 MB\n"

status()
registry(A)
flatpak("")
check("the same digest is up to date", core.system()["state"] == "current")
registry(B)
s = core.system()
check("another digest is a new version", s["state"] == "new" and s["date"] == "2026-12-27", s)
check("the size counts only the layers this computer lacks", s["size"] == 7000000, s)
status(staged=True)
check("a version that waits for the restart is ready, nothing is asked again", core.system()["state"] == "ready")
status("ostree-unverified-registry:ghcr.io/x/y:latest;rm -rf")
check("a strange image name is never handed to a program", core.system()["kind"] == "other")
registry("nonsense")
status()
check("a strange answer of the registry is an error", core.system()["error"] != "", core.system())
registry(B)
flatpak(APP + PART + "app/../../etc\tbad\t1\t1 MB\n")
a = core.apps()
check("apps and the parts they need are told apart", [x["name"] for x in a["apps"]] == ["The App"] and len(a["parts"]) == 1, a)
check("old and new version", (a["apps"][0]["old"], a["apps"][0]["new"]) == ("1.0", "1.1"), a)

own = {"built": {"lock": {"base": {"ref": "ghcr.io/u/base:latest", "digest": A}, "tools": None}}}
os.makedirs(T + "/root/var/lib/puzzle")
json.dump(own, open(T + "/root/var/lib/puzzle/state.json", "w"))
status("ostree-image-signed:containers-storage:localhost/puzzleos-custom:current")
check("a self-built system: newer base", core.system()["state"] == "new" and core.system()["kind"] == "own")
registry(A)
check("a self-built system: same base", core.system()["state"] == "current")
state = T + "/root/var/lib/puzzle/state.json"
json.dump(dict(own, unstaged=True), open(state, "w"))
check("a rebuild that could not be staged is offered again", core.system()["state"] == "new")
json.dump({"built": {"image": "x"}, "hand": {"lock": {"images": {"ghcr.io/u/base:latest": A}}}, "update_check": {"needed": True}}, open(state, "w"))
check("built by hand: same images, up to date", core.system()["state"] == "current")
registry(B)
check("built by hand: a newer image", core.system()["state"] == "new")
fake("skopeo", "case \"$*\" in *--raw*) echo '{\"manifests\": [{\"digest\": \"%s\"}]}';; *) echo '{\"Digest\": \"%s\"}';; esac" % (A, B))
check("an image for several processors: our own part of it counts", core.system()["state"] == "current", core.system())
json.dump(own, open(state, "w"))

status()
registry(B)
clear()
updates.terminal([])
check("'puzzle updates' looks and installs nothing", calls() and not installs(), installs())
clear()
updates.daily()
check("the daily look installs nothing", calls() and not installs(), installs())
check("the daily look tells about it once", sum(c.startswith("notify-send") for c in calls()) == 1)
updates.daily()
check("... and not again the next day", sum(c.startswith("notify-send") for c in calls()) == 1)
core.set_notice(False)
clear()
updates.daily()
check("switched off, it does not even look", not [c for c in calls() if "skopeo" in c or "flatpak" in c], calls())
core.set_notice(True)
fake("busctl", "echo 'u 1'")
clear()
updates.daily()
check("no look on a metered connection", not [c for c in calls() if "skopeo" in c], calls())

clear()
updates.terminal(["install"])
i = installs()
check("'install' updates the parts, the app, cleans up, then the system", len(i) == 4 and "Platform" in i[0] and "org.a.App" in i[1] and
      i[2:] == ["flatpak uninstall --unused -y --noninteractive --system", "rpm-ostree upgrade"], i)
check("it never restarts the computer", not [c for c in calls() if "reboot" in c])
m = core.Meter()
for text, net in (("ostree chunk layers already present: 60", 5e6), ("ostree chunk layers needed: 2 (100.0 MB)", 5e6), ("custom layers needed: 1 (300.0\xa0MB)", 6e6)):
    m.line(text, net)
check("progress: what is needed is added up", m.all == 400e6, m.all)
check("progress: goes by what has come in", m.now(105e6)[1].endswith("100 / 400 MB") and .2 < m.now(105e6)[0] < .25, m.now(105e6))
check("progress: never past the end", m.now(900e6)[0] == .97 and m.now(0)[0] == 0, m.now(900e6))
m.line("Staging deployment...done", 0)
check("progress: at the end it says so", m.now(0)[0] == .97)
fake("pkexec", "exit 0")
clear()
core.set_auto("registry", True)
check("the switch asks for the password once, for all of it", [c for c in calls() if c.startswith("pkexec")] ==
      ["pkexec /usr/bin/systemctl enable --now rpm-ostreed-automatic.timer flatpak-system-update.timer"], calls())
fake("pkexec", "exit 126")
clear()
closed = core.set_auto("registry", True)
check("closing the password question changes nothing and is no error", closed is False and not [c for c in calls() if c.startswith("systemctl")], calls())
fake("pkexec", "exit 127")
check("nothing that can ask for the password is an error", updates.look(lambda: core.set_auto("own", True))[1] != "")
check("no switch for a system nobody knows", updates.look(lambda: core.set_auto("", True))[1] != "")
fake("systemctl", "case $1 in start) echo 'Failed to start puzzle-up.service: Access denied'; exit 1;; is-enabled) exit 1;; esac")
fake("journalctl", "exit 0")
check("a rebuild without a password says so", "password" in updates.look(lambda: core.install_system("own", lambda d, t: None))[1])
clear()
check("Stop ends the rebuild itself", core.stop_system("own", None) and calls() == ["systemctl stop puzzle-up.service"], calls())
fake("systemctl", "exit 1")
check("... and says when it could not", core.stop_system("own", None) is False)
clear()
core.install_apps([{"ref": "org.a.App/x86_64/stable", "where": "--system", "name": "x"}], lambda d, t: None, None, lambda: True)
check("Stop between two apps starts no other", not calls(), calls())
fake("rpm-ostree", "echo 'error: no space left'; exit 1")
check("a failed install says why", "no space" in updates.look(lambda: core.install_system("registry", lambda d, t: None))[1])
fake("skopeo", "echo 'Get https://ghcr.io/v2/: dial tcp: lookup ghcr.io: no such host' >&2; exit 1")
status()
check("without internet it says just that", core.system()["error"] == "No internet connection.", core.system())
status("ostree-image-signed:containers-storage:localhost/puzzleos-custom:current")
s = core.system()
check("without internet a self-built system is still known as one", s["kind"] == "own" and s["state"] == "unknown" and s["error"], s)
status()
check("an odd app name is refused", updates.look(lambda: core.install_apps([{"ref": "--all", "where": "--system", "name": "x"}], lambda d, t: None))[1] != "")
clear()
row = {"ref": "org.a.App/x86_64/stable", "where": "--user", "name": "x"}
core.install_apps([row, row], lambda d, t: None)
check("after the apps, runtimes nobody needs are removed once", [c for c in calls() if c.startswith("flatpak")][2:] ==
      ["flatpak uninstall --unused -y --noninteractive --user"], calls())

fake("flatpak", "case \"$*\" in *--user*) echo 'broken remote' >&2; exit 1;; *remote-ls*) printf 'app/org.a.App/x86_64/stable\\tThe App\\t1.1\\t3.0 MB\\n';; esac")
a = core.apps()
check("one broken source does not hide the other", len(a["apps"]) == 1 and a["error"] == "broken remote", a)
check("'install' that could not do all of it says so", updates.terminal(["install"]) == 1)
fake("busctl", "echo 'u 2'")
fake("notify-send", "exit 1")
os.path.exists(core.config("state", "updates.json")) and os.remove(core.config("state", "updates.json"))
updates.daily()
check("a notice nobody saw comes again", core.load(core.config("state", "updates.json")) == {})
fake("notify-send", "exit 0")

os.makedirs(T + "/web")
PNG = b"\x89PNG\r\n\x1a\n"
open(T + "/web/a.png", "wb").write(PNG)
open(T + "/web/evil.png", "wb").write(b"<svg onload=x>")
good = {"id": "a", "date": "2026-12-27", "title": "Hello", "text": "x " * 900, "banner": "a.png", "link": "https://example.org/x", "de": {"title": "Hallo"}}
json.dump({"items": [good, dict(good, id="b", date="2026-12-28", banner="evil.png", link="javascript:alert(1)"), dict(good, id="../c"),
                     dict(good, id="d", date="soon"), dict(good, id=7), dict(good, id="e", banner="../../etc/passwd", link="https://a@evil.example/"), "x", None]},
          open(T + "/web/news.json", "w"))
n = core.news()
by = {x["id"]: x for x in n["items"]}
check("news: broken entries are left out, newest first", [x["id"] for x in n["items"]] == ["b", "a", "e"], n)
check("news: only https links to a plain host", by["a"]["link"] and by["a"]["host"] == "example.org" and not by["b"]["link"] and not by["e"]["link"], by)
check("news: only real pictures from our own folder", os.path.isfile(by["a"]["banner"]) and not by["b"]["banner"] and not by["e"]["banner"], by)
check("news: long texts are cut", len(by["a"]["text"]) <= 600)
os.environ["LANG"], os.environ["LC_ALL"] = "de_DE.UTF-8", ""
check("news: German where there is German", core.clean_news({"items": [good]})[0]["title"] == "Hallo")
core.read_all(n["items"])
check("news: read once is read", not any(x["unread"] for x in core.news()["items"]))
os.rename(T + "/web", T + "/gone")
n = core.news()
check("news: without internet the last ones stay", len(n["items"]) == 3 and n["error"])
qml = open(SF + "/usr/share/puzzle-updates/main.qml").read()
check("the window shows plain text only", "Text.PlainText" in qml and "RichText" not in qml and "StyledText" not in qml)

real = json.load(open(R + "/site/news/news.json"))
os.environ["LANG"] = "C"
clean = core.clean_news(real)
check("our own news file: every entry is taken, with link and banner", len(clean) == len(real["items"]) and all(x["link"] and x["banner"] for x in clean))
check("our own news file: banners are there, 1200 wide or less than 300 kB", all(
    os.path.getsize(R + "/site/news/" + x["banner"]) < 300000 for x in real["items"]))
build = open(R + "/build_files/build.sh").read()
check("the image turns the three update timers off", "systemctl disable rpm-ostreed-automatic.timer flatpak-system-update.timer" in build and
      "systemctl --global disable flatpak-user-update.timer" in build)
for name in ("busctl", "gnome-session-quit", "cinnamon-session-quit", "xfce4-session-logout"):
    fake(name, "exit 0")
for desktop, want in (("KDE", "busctl"), ("GNOME", "gnome-session-quit"), ("X-Cinnamon", "cinnamon-session-quit"), ("XFCE", "xfce4-session-logout"), ("sway", None)):
    clear()
    os.environ["XDG_CURRENT_DESKTOP"] = desktop
    done, c = updates.ask_restart(), calls()
    check("Restart on %s asks with its own window" % desktop, done == bool(want) and len(c) == bool(want) and (not want or c[0].startswith(want)), c)
check("the launcher is executable", os.stat(SF + "/usr/bin/puzzle-updates").st_mode & stat.S_IXUSR)
check("Python 3 reads it", subprocess.run([sys.executable, "-c", "import ast,sys;ast.parse(open(sys.argv[1]).read())", SF + "/usr/share/puzzle-updates/updates.py"]).returncode == 0)
print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
