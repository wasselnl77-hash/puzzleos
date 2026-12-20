"""Entry point of the launchers: main('pzls', argv)."""
import json
import os
import re
import sys

from . import cmds
from .errors import PzError
from .host import Host


def harden():
    """Root only: throw the environment away and fix PATH and umask. Nothing the caller controls becomes a path or a command."""
    if os.geteuid() == 0:
        keep = {k: os.environ[k] for k in ("TERM", "SUDO_USER") if re.fullmatch(r"[A-Za-z0-9._+-]{1,40}", os.environ.get(k, ""))}
        os.environ.clear()
        os.environ.update(keep)
        os.environ["PATH"] = "/usr/sbin:/usr/bin"
        os.umask(0o022)


def main(name, argv=None, host=None):
    harden()
    argv = list(sys.argv[1:] if argv is None else argv)
    host = host or Host.from_env()
    want_json = "--json" in argv
    try:
        return cmds.COMMANDS[name](host, argv)
    except PzError as e:
        if want_json:
            host.say(json.dumps({"ok": False, "error": str(e), "exit": e.code}))
        else:
            sys.stderr.write("%s: %s\n" % (name, e))
        return e.code
    except KeyboardInterrupt:
        sys.stderr.write("%s: stopped\n" % name)
        return 130
    except BrokenPipeError:
        return 0
