"""The `unstick` command and its root helper. SPDX-License-Identifier: Apache-2.0"""
import os
import subprocess
import sys

import core as C
import boot as B
import kinds as K
from kinds import N_, tr, trn

HELP = """usage: unstick            list what changed since it last worked, and ask what to put back
       unstick list       only list
       unstick undo       bring the last change you put back back again
       unstick auto       say if "go back after two failed starts" is on
       unstick auto off   switch that off (auto on: on again)
       unstick spare      which spare piece is on this computer

It asks before it changes anything. It takes back one change at a time and never resets everything.
  list --back N     compare with the Nth working session before the last one
See: man unstick"""


class Usage(Exception):
    pass


def say(s=""):
    print(s)


def table(res):
    say(res["header"] if res["items"] else res["none"])
    shown = res["items"][:30]
    if shown:
        w1 = max(len(i["name"]) for i in shown)
        w2 = max(len(i["what"]) for i in shown)
        for n, i in enumerate(shown, 1):
            say("  %2d  %-*s  %-*s  %s" % (n, w1, i["name"], w2, i["what"], C.when(i["time"])))
    if len(res["items"]) > len(shown):
        older = len(res["items"]) - len(shown)
        say("      " + trn("and %d older one", "and %d older ones", older) % older)
    for n in res["notes"]:
        say(tr("note: %s") % n)
    return shown


def helper(args):
    """A change that needs root, asked for by a normal person: pkexec asks for the password, the helper decides."""
    r = subprocess.run([C.PKEXEC, C.HELPER] + args, check=False)
    return r.returncode


def must_ask(s):
    """A change needs the root helper. Not in the spare piece (already root for this one command) or in tests."""
    return os.geteuid() != 0 and not s.root and not s.outside


def need_admin(who):
    if not who.admin:
        raise C.Error(tr("That is a part of the system: it needs an administrator account."))


def apply(s, who, it):
    if it["scope"] == "home":
        with s.writable("home", it["rel"], who):
            say(C.as_user(who, lambda: C.home_put(s, who, it)))
        return 0
    need_admin(who)
    if must_ask(s):
        return helper(["etc", it["rel"]] if it["scope"] == "etc" else ["system", it["target"]])
    if it["scope"] == "etc":
        with s.writable("etc", it["rel"]):
            say(B.locked(s, lambda: C.etc_put(s, it["rel"])))
    else:
        with s.writable("system"):
            say(B.locked(s, lambda: C.system_put(s, it["target"])))
        B.sync_menu(s)
    return 0


def undo(s, who, ask):
    home = C.as_user(who, lambda: C.home_log(who))
    system_time = s.load("last.json", {}).get("time", 0)
    if home and home[-1]["time"] >= system_time:
        with s.writable("home", home[-1]["rel"], who):
            msg = C.as_user(who, lambda: C.home_undo(s, who))
            if msg is None:
                if not ask(tr("it changed again since. undo anyway and lose that? [y/N] ")):
                    say(tr("nothing changed."))
                    return 0
                msg = C.as_user(who, lambda: C.home_undo(s, who, True))
            say(msg)
        return 0
    if not system_time:
        raise C.Error(tr("There is nothing to undo."))
    need_admin(who)
    if must_ask(s):
        return helper(["undo"])
    last = (C.system_log(s) or [{}])[-1]
    with s.writable(last.get("scope", "system"), last.get("rel")):
        msg = B.locked(s, lambda: C.system_undo(s))
        if msg is None:
            if not ask(tr("it changed again since. undo anyway and lose that? [y/N] ")):
                say(tr("nothing changed."))
                return 0
            msg = B.locked(s, lambda: C.system_undo(s, True))
        say(msg)
    B.sync_menu(s)
    return 0


def yes(prompt):
    if not sys.stdin.isatty():
        return False
    try:
        return input(prompt).strip().lower() in ["y", "yes"] + tr("y yes").split()
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def notice(s, who, mark=True):
    """The text of something unstick did by itself that the person has not been told about yet."""
    n = s.load("notice.json", {})
    seen = C.F.load_json(who.home, C.USER_STATE + "/seen.json", 0)
    if not n.get("id") or n["id"] == seen:
        return None
    if mark:
        C.save_user(who, "seen.json", n["id"])
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in n.get("text", ""))


def interactive(s, who, back, screen=False):
    """screen: the Unstick boot screen, where there is no other shell: asks again until Enter, and offers undo."""
    while True:
        res = C.collect(s, who, back)
        shown = table(res)
        keys = [tr(k) for k, there in ((N_("o: look further back"), res["older"]), (N_("u: undo"), screen)) if there]
        if not sys.stdin.isatty() or not (shown or keys):
            return 0
        if screen:
            keys.append(tr("Enter: restart"))
        extra = " (%s)" % ", ".join(keys) if keys else ""
        try:
            a = input((tr("put back which?%s ") % extra) if shown else "%s: " % ", ".join(keys)).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            a = ""
        if a == "o" and res["older"]:
            back += 1
            continue
        if not a:
            if not screen:
                say(tr("nothing changed."))
            return 0
        try:
            if a == "u" and screen:
                undo(s, who, yes)
            elif not a.isdigit() or not 1 <= int(a) <= len(shown):
                say(tr("there is no %s in the list. nothing changed.") % K.clean(a, 10))
                if not screen:
                    return 1
            else:
                code = apply(s, who, shown[int(a) - 1])
                if not screen:
                    return code
        except (C.Error, C.F.Unsafe, OSError) as e:
            if not screen:
                raise
            say("unstick: %s" % e)
        say()


def run(argv, sys_=None, person=None):
    hold, screen = "--hold" in argv, "--screen" in argv
    argv = [a for a in argv if a not in ("--hold", "--screen")]
    if argv and argv[0] in ("-h", "--help", "help"):
        say(tr(HELP))
        return 0
    s = sys_ or C.Sys()
    who = person or C.person(s)
    code = 0
    try:
        back = 0
        if "--back" in argv:
            i = argv.index("--back")
            if i + 1 >= len(argv) or not argv[i + 1].isdigit():
                raise Usage
            back = int(argv[i + 1])
            del argv[i:i + 2]
        cmd = argv[0] if argv else ""
        if cmd == "_session" and argv[1:] in (["start"], ["end"]):
            C.as_user(who, lambda: C.session(s, who, argv[1]))
        elif cmd == "_notice" and len(argv) == 1:
            text = C.as_user(who, lambda: notice(s, who, mark=False))
            if not text:
                pass
            elif sys.stdout.isatty():
                say("unstick: " + C.as_user(who, lambda: notice(s, who)))
            elif s.run(["/usr/bin/notify-send", "-a", "Unstick", "-u", "critical", "Unstick", text],
                       {k: v for k, v in os.environ.items() if k in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")})[0] == 0:
                C.as_user(who, lambda: notice(s, who))  # only now it counts as told
        elif cmd in ("", "list", "undo") and len(argv) <= 1:
            text = None if s.outside else C.as_user(who, lambda: notice(s, who))  # it would write into the home
            if text:
                say(text + "\n")
            if cmd == "undo":
                code = undo(s, who, yes)
            elif cmd == "list":
                table(C.collect(s, who, back))
            else:
                code = interactive(s, who, back, screen)
        elif cmd == "spare" and len(argv) == 1 and B.spare():
            say(B.spare().status(s))
        elif cmd == "auto" and argv[1:] in ([], ["on"], ["off"]):
            if len(argv) == 1:
                say(tr("going back after two failed starts is %s.") % (tr("off") if B.auto_off(s) else tr("on")))
            elif must_ask(s):
                need_admin(who)
                code = helper(["auto", argv[1]])
            else:
                need_admin(who)
                with s.writable("counter"):
                    B.locked(s, lambda: B.auto(s, argv[1] == "on"))
                say(tr("going back after two failed starts is %s.") % tr(argv[1]))
        else:
            raise Usage
    except Usage:
        sys.stderr.write(tr(HELP) + "\n")
        code = 2
    except (C.Error, C.F.Unsafe, OSError, ValueError, KeyError, TypeError) as e:
        sys.stderr.write("unstick: %s\n" % e)
        code = 1
    except KeyboardInterrupt:
        code = 1
    if hold:
        try:
            input(tr("\nEnter closes this window."))
        except (EOFError, KeyboardInterrupt):
            pass
    return code


def helper_main(argv):
    """unstick-helper: started by pkexec (a change the person asked for) or by the units (boot side)."""
    via_pkexec = "PKEXEC_UID" in os.environ
    mock = C.mock_root()
    if os.geteuid() != 0 and not mock:
        sys.stderr.write("unstick-helper: needs root\n")
        return 1
    s = C.Sys()
    if os.geteuid() == 0:
        uid = os.environ.get("PKEXEC_UID")
        os.umask(0o022)
        os.environ.clear()
        os.environ.update({"PATH": "/usr/sbin:/usr/bin", "LC_ALL": "C.UTF-8"})
        if via_pkexec:
            os.environ["PKEXEC_UID"] = uid
    units = {"boot": B.boot, "shutdown": B.shutdown, "ok": B.ok, "held": B.held}
    try:
        if len(argv) == 1 and argv[0] in units:
            if via_pkexec:
                raise C.Error(tr("that is only run by the system"))
            B.locked(s, lambda: units[argv[0]](s))
        elif len(argv) == 2 and argv[0] == "etc":
            say(B.locked(s, lambda: C.etc_put(s, argv[1])))
        elif len(argv) == 2 and argv[0] == "system":
            say(B.locked(s, lambda: C.system_put(s, argv[1])))
            B.sync_menu(s)
        elif argv == ["undo"]:
            msg = B.locked(s, lambda: C.system_undo(s))
            if msg is None:
                raise C.Error(tr("it changed again since. run: sudo unstick undo"))
            say(msg)
            B.sync_menu(s)
        elif len(argv) == 2 and argv[0] == "auto" and argv[1] in ("on", "off"):
            B.locked(s, lambda: B.auto(s, argv[1] == "on"))
            say(tr("going back after two failed starts is %s.") % tr(argv[1]))
        else:
            raise C.Error("usage: unstick-helper etc FILE | system CHECKSUM | undo | auto on|off | boot | shutdown | ok | held")
    except Exception as e:  # noqa: one line, never a trace with file contents
        sys.stderr.write("unstick-helper: %s\n" % e)
        return 1
    return 0
