"""The puzzle screens in the person's language, with /usr/lib/puzzle/pzl10n.py. The pz commands themselves speak English."""
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
try:
    from pzl10n import N_, num, tr, use
except ImportError:  # no catalog tool: English
    def N_(text):
        return text

    def tr(text):
        return text

    def num(x):
        return "%.1f" % x

    use = None


def start():
    """pkexec empties the environment: take the language of the system then."""
    if use is None or any(os.environ.get(k) for k in ("LC_ALL", "LC_MESSAGES", "LANG")):
        return
    try:
        with open("/etc/locale.conf", encoding="utf-8") as f:
            for line in f:
                if line.startswith("LANG="):
                    use(line[5:].strip().strip("\"'"))
    except (OSError, UnicodeDecodeError):
        pass
