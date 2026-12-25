"""Unstick's own code, working on the mounted system from outside: paths are mapped, nothing of that system is run.
SPDX-License-Identifier: Apache-2.0"""
import contextlib
import glob
import os
import subprocess
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "unstick")]
import core as C  # noqa: E402

import disk  # noqa: E402

LABEL = "security.selinux"
AREAS = {"home": ("home",), "etc": ("sysroot", "var"), "system": ("sysroot", "boot", "var"), "counter": ("boot", "var"),
         "grubenv": ("boot",)}
WEEK = 7 * 86400


def label(path):
    try:
        return os.getxattr(path, LABEL, follow_symlinks=False)
    except OSError:
        return None


def tree(top):
    if os.path.lexists(top):
        yield top
    if os.path.isdir(top) and not os.path.islink(top):
        for dp, dirs, files in os.walk(top):
            for n in dirs + files:
                yield os.path.join(dp, n)


def beneath(home, rel):
    """rel names a place really below home. It can come from the person's own log, and labelling runs as root."""
    try:
        C.F.parts(rel)
    except C.F.Unsafe:
        return False
    up = os.path.dirname(os.path.join(home, rel))
    return os.path.realpath(up) == up


def kind(path):
    return "link" if os.path.islink(path) else "dir" if os.path.isdir(path) else "file"


class Outside(C.Sys):
    outside = True
    since = "in the last 7 days"

    def __init__(self, lay, programs="", run=disk.run):
        super().__init__(root="")
        self.lay, self.programs, self.mounter, self.changed = lay, programs, run, False
        self.put.SUBVOL = self.p("/var/home")
        self.put.BTRFS = programs + "/usr/bin/btrfs"

    def p(self, path):
        for top, base in (("/sysroot", self.lay.sysroot), ("/boot", self.lay.sysroot + "/boot"), ("/var", self.lay.var),
                          ("/home", self.lay.var + "/home"), ("/proc", "/proc"), ("/run", "/run"), ("/dev", "/dev")):
            if path == top or path.startswith(top + "/"):
                return base + path[len(top):]
        return self.lay.deploy + path

    def uptime(self):
        return WEEK

    def run(self, argv, env=None, timeout=60):
        name, args = os.path.basename(argv[0]), list(argv[1:])
        if name == "restorecon":
            self.relabel(args[0], self.lay.deploy)
            return 0, ""
        if name not in ("ostree", "grub2-editenv"):
            return (1 if "is-active" in args else 0), ""
        if name == "ostree" and args[:1] == ["admin"]:
            args.append("--sysroot=" + self.lay.sysroot)
        e = {"PATH": "/usr/bin", "LC_ALL": "C.UTF-8"}
        if self.programs:
            e["UNSTICK_ROOT"] = self.programs
        try:
            r = subprocess.run([self.programs + argv[0]] + args, env=e, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError) as ex:
            return 127, str(ex)
        if name == "ostree" and "set-default" in args and r.returncode == 0:
            import boot  # here: boot imports this module's neighbours
            boot.forget_entries(self)
        return r.returncode, r.stdout.decode("utf-8", "replace") or r.stderr.decode("utf-8", "replace")

    # ---- SELinux: no policy is loaded here, so new files get no label; give them the installed system's
    def setfiles(self, paths, base):
        conf = self.lay.deploy + "/etc/selinux/targeted/contexts/files/file_contexts"
        if paths and os.path.exists(conf):
            rc, out = self.mounter([self.programs + "/usr/bin/setfiles", "-F", "-r", base, conf] + paths)
            if rc != 0:
                sys.stderr.write("note: could not set the SELinux label of %s: %s\n" % (paths[0], out.strip()[:120]))

    def relabel(self, path, base):
        todo = [p for p in tree(path) if label(p) is None]
        up = os.path.dirname(path)
        while up.startswith(base.rstrip("/") + "/") and label(up) is None:
            todo.append(up)
            up = os.path.dirname(up)
        self.setfiles(todo, base)

    def boot_paths(self):
        tops = [self.p("/boot/loader")] + glob.glob(self.p("/boot/loader.[01]")) + glob.glob(self.p("/sysroot/ostree/boot.[01]*"))
        return dict.fromkeys(p for t in tops for p in tree(t))

    def copy_labels(self, before):
        for p in self.boot_paths():
            side = p.startswith(self.p("/boot") + "/")
            want = before.get((side, kind(p)))
            if want and label(p) is None:
                try:
                    os.setxattr(p, LABEL, want, follow_symlinks=False)
                except OSError as ex:
                    sys.stderr.write("note: could not set the SELinux label of %s: %s\n" % (p, ex))

    @contextlib.contextmanager
    def writable(self, what, rel=None, who=None):
        before = {}
        if what == "system":
            for p in self.boot_paths():
                if label(p):
                    before[(p.startswith(self.p("/boot") + "/"), kind(p))] = label(p)
        try:
            with disk.writable(self.lay, *AREAS[what], run=self.mounter):
                self.changed = True
                try:
                    yield
                finally:
                    if what == "home" and who:
                        base = os.path.dirname(self.lay.var)
                        self.relabel(os.path.join(who.home, C.USER_STATE), base)
                        if rel and beneath(who.home, rel):
                            self.relabel(os.path.join(who.home, rel), base)
                    elif what in ("etc", "system"):
                        self.relabel(self.p("/var/lib/unstick"), os.path.dirname(self.lay.var))
                        if rel:
                            self.relabel(self.p("/etc/" + rel), self.lay.deploy)
                        if what == "system":
                            self.copy_labels(before)
        except disk.Error as ex:
            raise C.Error(str(ex)) from None
