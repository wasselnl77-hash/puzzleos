"""The machine: paths, running programs, disk space, the terminal. Tests replace Host.runner and the root prefix.

Test hooks (PZ_ROOT = a directory that plays the file system, PZ_ROOTLESS=1 = run without root) are read ONLY when the
process is not root, so a hook can never redirect the privileged process (same rule as pry's PRY_MOCK)."""
import os
import subprocess
import sys

from . import consts as C
from .errors import PzError
from .wrap import fit

ALLOWED = (C.PODMAN, C.BOOTC, C.SYSTEMCTL, C.OSTREE, C.MOUNT, C.DNF5, C.FLATPAK, C.FINDMNT, C.RESTORECON)


class Result:
    def __init__(self, rc=0, out="", err=""):
        self.rc, self.out, self.err = rc, out, err


def forget_slow_storage(run="/run/containers/storage", storage="/var/lib/containers/storage"):
    """On the stick podman may have been called before the disk was mounted at /var/lib/containers. It then remembers
    that the kernel's overlay does not work there and builds with fuse-overlayfs: 45 minutes instead of a few. Once the
    disk has layers it is too late, so only an empty storage is put right."""
    if not os.path.ismount(os.path.dirname(storage)):
        return
    try:
        if any(not n.startswith(".") and n != "l" for n in os.listdir(storage + "/overlay")):
            return
    except OSError:
        pass
    for path in (run + "/overlay/overlay-false", storage + "/overlay/.has-mount-program"):
        try:
            os.unlink(path)
        except OSError:
            pass


class RealRunner:
    """The only place where programs are started. argv[0] must be one of the compiled-in absolute paths; no shell."""

    def __init__(self, rootless=False, tmpdir=None, allowed=ALLOWED):
        self.allowed = allowed
        self.rootless = rootless
        self.tmpdir = tmpdir

    def env(self):
        env = {"PATH": C.SAFE_PATH, "LC_ALL": "C"}
        if self.rootless:       # a test run without root: podman needs the user's own runtime directory
            for k in ("HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
                if k in os.environ:
                    env[k] = os.environ[k]
        else:
            env["HOME"] = "/root"
        if self.tmpdir:
            env["TMPDIR"] = self.tmpdir
        return env

    def run(self, argv, stream=False, log=None, stdin=None, timeout=None):
        if argv[0] not in self.allowed:
            raise PzError("internal error: %s is not a program pz may run" % argv[0], 4)
        env = self.env()
        if argv[0] == C.NOTIFY:    # only reaches the running session
            env.update({k: os.environ[k] for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if k in os.environ})
        try:
            if stream:
                p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     env=env, cwd="/", text=True, errors="replace")
                for line in p.stdout:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                    if log:
                        log.write(line)
                return Result(p.wait(), "", "")
            r = subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd="/",
                               text=True, errors="replace", timeout=timeout)
            if log:
                log.write(r.stdout + r.stderr)
            return Result(r.returncode, r.stdout, r.stderr)
        except (OSError, subprocess.SubprocessError) as e:
            return Result(127, "", str(e))


class Host:
    def __init__(self, runner=None, root="", is_root=None, rootless=False, interactive=None, free=None, out=None, inp=None):
        self.root = root
        self.puzzle = None
        self.recipe_path = None
        self.rootless = rootless
        self.is_root = (os.geteuid() == 0) if is_root is None else is_root
        self.runner = runner or RealRunner(rootless)
        self._interactive = interactive
        self._free = free
        self.out = out or sys.stdout
        self.inp = inp or sys.stdin

    @classmethod
    def from_env(cls):
        if os.geteuid() != 0:
            root = os.environ.get("PZ_ROOT", "")
            rootless = os.environ.get("PZ_ROOTLESS") == "1"
            return cls(root=root, rootless=rootless or bool(root))
        live = os.path.exists("/etc/puzzle/live")
        if live:
            forget_slow_storage()
        return cls(runner=RealRunner(tmpdir="/var/lib/containers/pz-tmp") if live else None)

    def path(self, p):
        assert p.startswith("/")
        return self.root + p

    def need_root(self, cmd):
        if not self.is_root and not self.rootless:
            raise PzError("%s changes the system, so it needs root: run it with sudo (sudo %s)" % (cmd, cmd), 3)

    def run(self, argv, **kw):
        return self.runner.run(argv, **kw)

    def free_bytes(self, path):
        if self._free is not None:
            return self._free(path)
        p = self.path(path)
        while not os.path.exists(p) and p != "/":
            p = os.path.dirname(p)
        st = os.statvfs(p)
        return st.f_bavail * st.f_frsize

    def interactive(self):
        if self._interactive is not None:
            return self._interactive
        try:
            return self.inp.isatty()
        except (AttributeError, ValueError):
            return False

    def say(self, s=""):
        self.out.write(fit(s, self.out) + "\n")

    def ask(self, prompt):
        self.out.write(fit(prompt, self.out))
        self.out.flush()
        return self.inp.readline().rstrip("\n")
