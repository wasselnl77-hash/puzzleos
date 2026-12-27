"""What the AI tools share: the machine (so tests can play it), paths, and text that is safe to show."""
import os
import subprocess
import sys

from .wrap import fit

RUN = "/run/puzzle/ai"                  # the only part of /run the agent sees: the helper's socket
KEEP = "/run/puzzle/aiguard"            # root only: the chosen disk, what was sealed
SOCKET = RUN + "/helper.sock"
WAITING = KEEP + "/waiting"             # there while a question waits on screen 2
LOG = "/var/log/puzzle/ai.log"
AGENT_USER, WEB_USER, FETCH_USER = "pzai", "pzweb", "pzfetch"
CLEAN = {"PATH": "/usr/sbin:/usr/bin", "LANG": "C", "TERM": "linux", "HOME": "/root"}
MAX_OUT = 200_000


def printable(s):
    """Nothing that moves the cursor or talks to the terminal."""
    return "".join(c if c in "\n\t" or " " <= c <= "~" or (c > "\xa0" and c.isprintable()) else "?" for c in s)


class Box:
    def __init__(self, root="", out=None, inp=None):
        self.root, self.out, self.inp = root, out or sys.stdout, inp or sys.stdin
        self.word = ""                  # the helper's: the person's word, shown with every question

    def p(self, path):
        return self.root + path

    def read(self, path, limit=1 << 20):
        try:
            with open(self.p(path), encoding="utf-8", errors="replace") as f:
                return f.read(limit)
        except OSError:
            return ""

    def say(self, s=""):
        try:
            self.out.write(fit(printable(s), self.out) + "\n")
            self.out.flush()
        except OSError:
            pass

    def waiting(self, on):
        """Only the helper's questions, which carry the word: screen 1 then says where to look."""
        if self.word:
            try:
                if on:
                    open(self.p(WAITING), "w").close()
                else:
                    os.unlink(self.p(WAITING))
            except OSError:
                pass

    def ask(self, prompt):
        try:
            import termios
            termios.tcflush(self.inp.fileno(), termios.TCIFLUSH)   # typed before the question was there: not an answer
        except Exception:
            pass
        if self.word:
            text = prompt.lstrip("\n")
            prompt = prompt[:len(prompt) - len(text)] + "[%s] %s" % (self.word, text)
        self.out.write("\a" + fit(printable(prompt), self.out))
        self.out.flush()
        self.waiting(True)
        try:
            return self.inp.readline().rstrip("\n")
        finally:
            self.waiting(False)

    def yes(self, prompt):
        return self.ask(prompt + " [y/N] ").strip().lower() in ("y", "yes")

    def log(self, line):
        try:
            os.makedirs(os.path.dirname(self.p(LOG)), exist_ok=True)
            with open(self.p(LOG), "a") as f:
                f.write(printable(line).replace("\n", " ") + "\n")
        except OSError:
            pass

    def run(self, argv, interactive=False, show=False, env=None):
        """interactive: the program talks to the person on this terminal and nothing of it is kept."""
        e = dict(CLEAN, **(env or {}))
        if interactive:
            self.waiting(True)
            try:
                return subprocess.call(argv, env=e), ""
            finally:
                self.waiting(False)
        try:
            p = subprocess.Popen(argv, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
        except OSError as x:
            return 127, str(x)
        out = ""
        for line in p.stdout:
            out = (out + line)[-MAX_OUT:]
            if show:
                self.say(line.rstrip("\n"))
        return p.wait(), out
