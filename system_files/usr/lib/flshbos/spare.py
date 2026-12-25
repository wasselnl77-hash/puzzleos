"""The commands of the spare piece. Started by /usr/bin/spare-root with the number of the account that typed it.
SPDX-License-Identifier: Apache-2.0"""
import ctypes
import getpass
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auth  # noqa: E402
import disk  # noqa: E402
import outside  # noqa: E402

import boot as B  # noqa: E402
import cli  # noqa: E402
import core as C  # noqa: E402

RUN = "/run/flshbos"
VERSION = "/etc/flshbos-version"
ASK_NEXT = "the next start goes to puzzleos again? [Y/n] "


def load(name, run_dir=RUN):
    with open(os.path.join(run_dir, name), encoding="utf-8") as f:
        return json.load(f)


def version():
    try:
        with open(VERSION, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def person(s, caller, session):
    """The account that typed the command; in the root shell, the one who opened it."""
    name, uid, gid, home = session["name"], session["uid"], session["gid"], session["home"]
    if caller not in (0, uid):
        raise C.Error("that account is not logged in here.")
    admin = auth.is_admin(s.lay.accounts + "/etc", s.lay.accounts + "/usr/lib", name, gid)
    return C.Person(name, uid, gid, disk.real_home(s.lay, home), admin)


def counter(s):
    return B.counter(s)


def chose(s, ask=None):
    """The person has decided something: the spare piece stops being the default. PuzzleOS gets two new tries."""
    if counter(s) != "spare" or ask and not ask(ASK_NEXT):
        return
    try:
        with s.writable("counter"):
            return B.rearm(s)
    except (C.Error, OSError):
        pass
    try:  # a sleeping, damaged or full system: the count on /boot alone can still be set
        with s.writable("grubenv"):
            B.editenv(s, "set", "unstick_try=retry")
    except (C.Error, OSError) as e:
        print("could not change the boot menu: %s. choose PuzzleOS in the menu yourself." % e)


def yes_default(prompt):
    try:
        return input(prompt).strip().lower() in ("", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def back(s, who, ask=cli.yes):
    if not who.admin:
        raise C.Error("going back a version needs an administrator account.")
    deps = C.deployments(s)
    d, other = C.default_of(deps), C.previous_of(deps)
    if not d or not other:
        raise C.Error("there is only one version on this computer. nothing to go back to.")
    if other["time"] > d["time"]:
        raise C.Error("the default is already the older one (%s). unstick undo takes back a change." % d["version"])
    print("default now: %s\nprevious:    %s" % (d["version"], other["version"]))
    if not ask("make the previous one the default? [y/N] "):
        print("nothing changed.")
        return 0
    with s.writable("system"):
        print(B.locked(s, lambda: C.system_put(s, other["checksum"])))
    chose(s)
    return 0


def remount_all(lay):
    for p in (lay.home, lay.var, lay.sysroot + "/boot", lay.sysroot):
        disk.run(["/usr/bin/mount", "-o", "remount,bind,ro" if p in lay.bound else "remount,ro", p])


def rootshell(s, who, ask=getpass.getpass, start=subprocess.run):
    if not who.admin:
        raise C.Error("a root shell needs an administrator account.")
    if not auth.check(s.lay.accounts + "/etc", s.lay.accounts + "/usr/lib", who.name, ask("password of %s again: " % who.name)):
        raise C.Error("wrong password.")
    print("root shell. the system is in %s, still read-only: mount -o remount,rw %s\nexit goes back."
          % (s.lay.sysroot, s.lay.sysroot))
    env = {"PATH": "/usr/bin", "HOME": "/root", "USER": "root", "TERM": os.environ.get("TERM", "linux"),
           "SPARE_ROOT_SHELL": "1", "SPARE_HOME": who.home, "LC_ALL": "C.UTF-8"}
    try:
        start(["/usr/bin/flsh", "-i"], env=env, cwd=s.lay.sysroot, check=False)
    finally:
        remount_all(s.lay)
    return 0


def stop(how, lay=None, call=None):
    os.sync()
    if lay:
        remount_all(lay)
    os.sync()
    (call or ctypes.CDLL(None, use_errno=True).reboot)(0x4321fedc if how == "poweroff" else 0x01234567)


def run(argv, s, who):
    cmd, args = argv[0], argv[1:]
    if cmd == "unstick" and args == ["spare"]:
        print("the spare piece: %s. you are in it." % version())
        return 0
    if cmd == "unstick":
        s.changed = False
        code = cli.run(args, s, who)
        if s.changed and args[:1] != ["auto"]:
            chose(s)
        return code
    if cmd == "back" and not args:
        return back(s, who)
    if cmd == "rootshell" and not args:
        return rootshell(s, who)
    if cmd in ("reboot", "poweroff") and not args:
        if sys.stdin.isatty():
            chose(s, yes_default)
        stop(cmd, s.lay)
        return 0
    sys.stderr.write("type help.\n")
    return 2


def main(argv):
    if os.geteuid() != 0 or len(argv) < 2 or not argv[0].isdigit():
        sys.stderr.write("type help.\n")
        return 1
    caller, argv = int(argv[0]), argv[1:]
    try:
        s = outside.Outside(disk.Layout(**load("layout.json")))
        return run(argv, s, person(s, caller, load("session.json")))
    except (C.Error, C.F.Unsafe, disk.Error, OSError, ValueError, KeyError) as e:
        sys.stderr.write("%s: %s\n" % (argv[0], e))
        return 1
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
