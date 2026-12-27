"""Entry point of the launchers: main('pzls', argv)."""
import json
import os
import re
import sys

from . import cmds
from . import live as L
from .errors import PzError
from .host import Host
from .wrap import fit


def harden():
    """Root only: throw the environment away and fix PATH and umask. Nothing the caller controls becomes a path or a command."""
    if os.geteuid() == 0:
        keep = {k: os.environ[k] for k in ("TERM", "SUDO_USER") if re.fullmatch(r"[A-Za-z0-9._+-]{1,40}", os.environ.get(k, ""))}
        os.environ.clear()
        os.environ.update(keep)
        os.environ["PATH"] = "/usr/sbin:/usr/bin"
        os.umask(0o022)


# in `puzzle install manual` nothing is made for you (pzls, pzcat, pzdump only look and keep working)
REFUSED = {"pzinit": ("I0100", "there is no menu"), "pzadd": ("I0101", "there is no recipe to edit"),
           "pzrm": ("I0101", "there is no recipe to edit"), "pzmk": ("I0102", "nothing builds for you")}


def main(name, argv=None, host=None):
    harden()
    argv = list(sys.argv[1:] if argv is None else argv)
    host = host or Host.from_env()
    want_json = "--json" in argv
    if name in REFUSED and L.is_live(host) and os.path.exists(host.path(L.MODE_FILE)):
        code, title = REFUSED[name]
        text = "%s: error[%s]: %s\nerror: aborting (%s is fatal)\n" % (name, code, title, code)
        sys.stderr.write(fit(text, sys.stderr))
        return 1
    try:
        return cmds.COMMANDS[name](host, argv)
    except PzError as e:
        if want_json:
            host.say(json.dumps({"ok": False, "error": str(e), "exit": e.code}))
        else:
            sys.stderr.write(fit("%s: %s\n" % (name, e), sys.stderr))
        return e.code
    except KeyboardInterrupt:
        sys.stderr.write("%s: stopped\n" % name)
        return 130
    except BrokenPipeError:
        return 0
