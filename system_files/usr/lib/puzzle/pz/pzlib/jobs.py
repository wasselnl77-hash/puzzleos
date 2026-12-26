"""Long work (a build) runs in its own process, apart from the screen: closing the screen does not stop it, and a failure
puts everything back. The screen only reads a small status file and the log."""
import json
import os
import re
import shutil
import sys
import time

from . import cmds
from . import consts as C
from . import puzzles as Z
from . import store
from .errors import PzError
from .l10n import N_, num, tr

JOBS = C.STATE_DIR + "/jobs"
STEPS = {"new": lambda n: [["pzmk", "--puzzle", n, "--yes"], ["pzsw", "--puzzle", n, "--keep-default"]],
         "change": lambda n: [["pzmk", "--puzzle", n, "--yes"], ["pzsw", "--puzzle", n, "--keep-default"]],
         "build": lambda n: [["pzmk", "--puzzle", n, "--yes"], ["pzsw", "--puzzle", n, "--keep-default"]],   # a failure keeps the recipe
         "change-running": lambda n: [["pzmk", "--yes"], ["pzsw"]],
         "update": lambda n: [["pzup"]]}


def status_path(name):
    return "%s/%s.json" % (JOBS, name)


def log_path(name):
    return "%s/%s.log" % (JOBS, name)


def read(host, name):
    return store.load_json(host, status_path(name))


def write(host, name, d):
    store.save_json(host, status_path(name), d)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def all_jobs(host):
    out = {}
    try:
        names = os.listdir(host.path(JOBS))
    except OSError:
        return out
    for f in sorted(names):
        m = re.fullmatch(r"([a-z][a-z0-9-]*)\.json", f)
        d = read(host, m.group(1)) if m else None
        if d:
            if d.get("state") == "running" and not alive(d.get("pid", 0)) and not host.rootless:
                d = dict(d, state="failed", error="The work stopped before it was done (the computer may have been restarted). "
                                                  "Nothing was changed.")
                cleanup(host, m.group(1), d)
                write(host, m.group(1), d)
            out[m.group(1)] = d
    return out


def start(host, name, kind, spawn=None, old_recipe=None, recipe_path=None):
    os.makedirs(host.path(JOBS), exist_ok=True)
    d = {"name": name, "kind": kind, "state": "running", "pid": 0, "time": int(time.time()), "old_recipe": old_recipe,
         "recipe_path": recipe_path}
    write(host, name, d)
    open(host.path(log_path(name)), "w").close()
    if spawn:
        spawn(name, kind)
    else:
        import subprocess
        with open(host.path(log_path(name)), "ab") as log:
            p = subprocess.Popen(["/usr/bin/pzui", "--job", name, kind], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True, cwd="/", env={"PATH": C.SAFE_PATH, "LC_ALL": "C", "TERM": "dumb"})
        d["pid"] = p.pid
        write(host, name, d)


def cleanup(host, name, d):
    """After a failure: take back what the job changed. The puzzle is removed only if it never reached the boot menu."""
    if d.get("kind") == "new":
        info = Z.load_info(host, name)
        if info and not info.get("kept") and not cmds._find(Z.deployments(host), {name: info}, name):
            for t in (C.TAG_CURRENT, C.TAG_PREVIOUS, C.TAG_NEXT):
                host.run([C.PODMAN, "rmi", "--ignore", "%s-%s:%s" % (C.IMAGE, name, t)])
            shutil.rmtree(host.path(Z.pdir(name)), ignore_errors=True)
    elif d.get("old_recipe") is not None and d.get("recipe_path"):
        store.write_atomic(host.path(d["recipe_path"]), d["old_recipe"])


def work(host, name, kind, out=None):
    """The worker process: runs the commands one after the other and records how it went."""
    d = read(host, name) or {"name": name, "kind": kind}
    d.update(state="running", pid=os.getpid())
    write(host, name, d)
    if out is None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    host.out = out or sys.stdout
    try:
        for argv in STEPS[kind](name):
            host.puzzle = host.recipe_path = None
            cmds.COMMANDS[argv[0]](host, argv[1:])
        infos = Z.load_all(host)
        d["in_menu"] = bool(cmds._find(Z.deployments(host), infos, name)) if kind in ("new", "change", "build") else False
        d["state"] = "done"
    except PzError as e:
        d.update(state="failed", error=str(e)[:400] + (" Nothing was changed." if "Nothing was changed" not in str(e) else ""))
    except Exception as e:
        d.update(state="failed", error="Something unexpected went wrong (%s). Nothing was changed." % type(e).__name__)
    if d["state"] == "failed":
        host.out.write("FAILED: %s\n" % d["error"])
        try:
            cleanup(host, name, d)
        except Exception:
            pass
    write(host, name, d)
    return 0 if d["state"] == "done" else 1


def progress_of(text):
    """(stage, fraction, last line) from what the commands printed so far."""
    stage, frac = N_("Starting"), 0.02
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for l in lines:
        m = re.search(r"STEP (\d+)/(\d+)", l)
        if l.startswith("pulling"):
            stage, frac = N_("Downloading the base system"), 0.10
        elif l.startswith("building"):
            stage, frac = N_("Building the system"), 0.30
        elif m and int(m.group(2)):
            stage, frac = N_("Building the system"), 0.30 + 0.5 * int(m.group(1)) / int(m.group(2))
        elif l.startswith("checking"):
            stage, frac = N_("Checking the new system"), 0.85
        elif l.startswith("staging"):
            stage, frac = N_("Adding it to the boot menu"), 0.92
    last = re.sub(r"[^ -~]", "?", lines[-1]) if lines else ""
    return stage, min(frac, 0.99), last


def received():
    total = 0
    try:
        with open("/proc/net/dev") as f:
            for ln in f:
                name, sep, rest = ln.partition(":")
                if sep and name.strip() != "lo" and rest.split():
                    total += int(rest.split()[0])
    except OSError:
        pass
    return total


class Meter:
    """podman reports no progress: bytes received since the current part began, against its usual size."""

    def __init__(self):
        self.part, self.start = None, 0

    def show(self, text, now):
        refs = re.findall(r"^pulling (\S+)", text, re.M)
        part = len(refs)
        if part != self.part:
            self.part, self.start = part, now
        got, size = max(0, now - self.start), 3.6e9
        share = min(got / size, 0.97)
        frac = 0.03 + 0.13 * (min(max(part, 1), 2) - 1 + share)
        what = tr("unpacking") if got >= size else tr("%s of about %s GB") % (num(got / 1e9), num(size / 1e9))
        return frac, tr("part %d: %s") % (max(part, 1), what)
