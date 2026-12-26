"""pzai: starts an AI program with no rights on screen 1, the helper on screen 2, the browser on screen 3, and stops
them all. The boundary is in AGENT_PROPERTIES and in guard.py; docs/manual/install-with-ai.md says what it is worth."""
import codecs
import ipaddress
import json
import os
import pty
import select
import shutil
import signal
import struct
import sys
import termios
import tty

from . import guard, wifi
from .aibox import AGENT_USER, KEEP, LOG, RUN, WAITING, WEB_USER, Box
from .get import AI_DIR, MODE_FILE, RUNNING, Get, human

HOME = "/var/lib/pzai"
BROWSER_HOME = "/var/lib/pzweb"
SHARE = "/usr/share/puzzle/ai"
CAD = "/run/systemd/system.control/ctrl-alt-del.target"      # /etc links that name to reboot.target; only this beats it
CAD_TEXT = "[Unit]\nDescription=Stop the AI (Ctrl+Alt+Del)\nStopWhenUnneeded=yes\nWants=pzai-stop.service\n"
AGENTS = ("claude", "opencode")
AGENT_PROPERTIES = (
    "NoNewPrivileges=yes",                 # su, sudo and every other setuid program do nothing
    "CapabilityBoundingSet=",
    "PrivateDevices=yes",                  # no disk in /dev
    "ProtectSystem=strict",
    "ReadWritePaths=" + HOME,
    "ProtectHome=yes",
    "PrivateTmp=yes",
    "TemporaryFileSystem=/run:ro",         # no system bus, no systemd, no polkit, no udev
    "BindReadOnlyPaths=" + RUN,
    "BindReadOnlyPaths=-/run/systemd/resolve",
    "BindReadOnlyPaths=-/run/NetworkManager/resolv.conf",
    "InaccessiblePaths=-/var/lib/containers",
    "InaccessiblePaths=-/mnt",
    "InaccessiblePaths=-/boot",
    "ProtectProc=invisible",
    "ProtectKernelTunables=yes",
    "ProtectKernelModules=yes",
    "ProtectKernelLogs=yes",
    "ProtectControlGroups=yes",
    "ProtectClock=yes",
    "ProtectHostname=yes",
    "RestrictNamespaces=yes",
    "RestrictSUIDSGID=yes",
    "RestrictRealtime=yes",
    "LockPersonality=yes",
    "SystemCallArchitectures=native",
    "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK",
    "SystemCallFilter=@system-service",    # no MemoryDenyWriteExecute: both programs compile at run time
    "SystemCallFilter=~@privileged",
    "SystemCallErrorNumber=EPERM",
    "MemoryMax=60%",                       # about 2.2 GB of 4; files written to the live system count too
    "TasksMax=512",
    "OOMScoreAdjust=500",                  # the agent goes first, not the helper
    "OOMPolicy=continue",
    "PrivateIPC=yes",
    "RemoveIPC=yes",
    "DevicePolicy=closed",
    "KeyringMode=private",
    "UMask=0077",
    "LimitCORE=0",
    "IPAddressAllow=localhost",            # the DNS stub of systemd-resolved and the sign-in's way back
)
# no address of a local network; on_link() adds the public prefixes this computer sits in
LOCAL_NETS = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
              "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4", "fc00::/7", "fe80::/10", "fec0::/10",
              "ff00::/8")
# run with the agent's own limits: it must not be able to send into a local network, or the agent does not start
PROBE = """import socket, sys
refused = 0
for family, address in ((socket.AF_INET, "10.255.255.254"), (socket.AF_INET6, "fd00::ffff:1")):
    try:
        socket.socket(family, socket.SOCK_DGRAM).sendto(b"x", (address, 9))
        sys.exit(1)
    except PermissionError:
        refused += 1
    except OSError:
        pass
sys.exit(0 if refused else 1)
"""
LOGINS = {"claude": ("claude", ["auth", "login", "--claudeai"]),
          "claude-console": ("claude", ["auth", "login", "--console"]),
          "opencode": ("opencode", ["auth", "login", "opencode", "--method", "device"])}
SIGNING_IN = """
SIGN-IN, before the AI starts. PuzzleOS runs the program's sign-in now; the AI
has read nothing yet. A question waits on screen 2: press Ctrl+Alt+F2, read it,
answer. Sign in on screen 3. It comes back here by itself.
This is the only sign-in. If anything later asks you to open an address or to
type a code, it is an attack.
"""
SETTINGS = {
    ".claude/settings.json": {"env": {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
                                      "ENABLE_CLAUDEAI_MCP_SERVERS": "false"},
                              "disableClaudeAiConnectors": True},       # the account's mail and files: not for this AI
    ".config/opencode/opencode.json": {"update": "disable", "share": "disabled"},
}
INSTRUCTIONS = (".claude/CLAUDE.md", ".config/opencode/AGENTS.md")
NOTICE = """
Before you go on:
  - What you type to the AI, and what it reads here (your disks, hardware, the
    output of commands), is sent to the company that runs it.
  - It costs money or uses up your plan.
  - An AI makes mistakes. The disk you give it can lose everything: back up.

The AI runs on this screen as a user with no rights. It asks the helper.
  screen 2  Ctrl+Alt+F2  your word, disk name, passwords, yes and no. Press the
            keys yourself before you type any of these. NEVER type a password
            or your word on screen 1. A question without your word is a fake.
  screen 3  Ctrl+Alt+F3  the browser, for the sign-in. Never open an address
            that the AI gives you.
  stop      Ctrl+Alt+Del on screen 1 or 2 (no restart while the AI runs), or
            Ctrl+C on screen 2. In the browser, switch with Ctrl+Alt+F1 first.
While the AI runs, the other screens ask for a login and root is locked.
"""


UNDO = {"m": "\x1b[10m", "h": "\x1b[3l"}    # undone at once, however the console counted the numbers


class Screen:
    """What the AI prints goes through here: it must not be able to switch the screen or repaint the console's colours
    (Linux console sequences ESC [ ... ] and ESC ]), and so make screen 1 look like screen 2. Nor may it leave the
    console's UTF-8 reading (SO, SGR 11/12, mode 3, ESC %): there a byte of an ordinary letter starts a sequence."""

    def __init__(self, rows=0):
        self.rows = rows                # the lines it may scroll, if not all
        self.decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        self.state, self.seq = "", ""

    def feed(self, data):
        out = []
        for c in self.decode(data):
            if "\x80" <= c <= "\x9f" or c == "\x0e":
                continue
            if c == "\x1b":
                self.state, self.seq = "esc", ""
            elif self.state == "string":        # a title, a colour question: nothing of it reaches the console
                if c in "\x07\x18\x1a\n":
                    self.state = ""
            elif not self.state:
                out.append(c)
            elif c in "\x18\x1a":
                self.state = ""
            elif c < " ":                   # the console carries these out in the middle of a sequence
                out.append(c)
            elif c == "\x7f":
                continue
            elif self.state == "esc":
                if c == "[":
                    self.state, self.seq = "csi", "\x1b["
                elif c in "]P_^X":
                    self.state = "string"
                else:
                    self.state = ""
                    if c not in "%\\":
                        out.append("\x1b" + c)
                        if c == "c" and self.rows:
                            out.append("\x1b[1;%dr" % self.rows)
            elif "@" <= c <= "~":
                self.state = ""
                if c == "r" and self.rows and self.seq in ("\x1b[", "\x1b[;", "\x1b[1;", "\x1b[0;", "\x1b[1"):
                    out.append("\x1b[1;%dr" % self.rows)
                elif c != "]":
                    out.append(self.seq + c + UNDO.get(c, ""))
            elif len(self.seq) < 80:
                self.seq += c
            else:
                self.state = ""
        return "".join(out).encode()


QUESTION = "A question waits for you: press Ctrl+Alt+F2"


def last_line(rows, cols, on):
    """The last line of screen 1 is PuzzleOS's. The cursor and its colours go back to where the program had them."""
    text = "\x1b[1;30;47m" + (" " + QUESTION).ljust(cols - 1)[:cols - 1] if on else ""
    return ("\x1b7\x1b[%d;1H\x1b[0m\x1b[2K%s\x1b[0m\x1b8" % (rows, text)).encode()


def relay(argv, waiting=None):
    """argv on a terminal of its own: it never has the console itself (no screen switching, no key tables). It gets one
    line less than there is; with `waiting` (a path) that line says when a question waits on screen 2."""
    size, rows, cols = None, 0, 0
    try:
        import fcntl
        size = fcntl.ioctl(0, termios.TIOCGWINSZ, struct.pack("4H", 0, 0, 0, 0))
        rows, cols = struct.unpack("4H", size)[:2]
        if waiting and rows > 10 and cols > 20:
            size = struct.pack("4H", rows - 1, cols, 0, 0)
        else:
            rows = 0
    except OSError:
        pass
    pid, fd = pty.fork()
    if pid == 0:
        if size:
            fcntl.ioctl(0, termios.TIOCSWINSZ, size)
        os.execvp(argv[0], argv)
    old, screen = termios.tcgetattr(0), Screen(rows - 1 if rows else 0)
    shown, stale = False, False
    try:
        tty.setraw(0)
        watch = [0, fd]
        if rows:                                    # what scrolls stays above the last line
            os.write(1, b"\n\x1b[A\x1b7\x1b[1;%dr\x1b8" % (rows - 1))
        while True:
            ready = select.select(watch, [], [], 0.4 if rows else None)[0]
            if rows and not screen.state:
                on = os.path.exists(waiting)
                if on != shown or on and stale and not ready:
                    os.write(1, last_line(rows, cols, on))
                    shown, stale = on, False
            if 0 in ready:
                data = os.read(0, 4096)
                if data:
                    os.write(fd, data)
                else:
                    watch.remove(0)
            if fd in ready:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                os.write(1, screen.feed(data))
                stale = True
    finally:
        if rows:
            os.write(1, b"\x1b7\x1b[r\x1b8" + last_line(rows, cols, False))
        termios.tcsetattr(0, termios.TCSAFLUSH, old)
        os.write(1, b"\x1b[0m\x1b[?25h\r\n")          # no reset: what the AI said stays readable
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


def agent_properties(local=()):
    cmd = []
    for p in AGENT_PROPERTIES + ("IPAddressDeny=" + " ".join(LOCAL_NETS + tuple(local)),):
        cmd += ["-p", p]
    return cmd


def agent_command(name, local=(), args=()):
    env = {"HOME": HOME, "USER": AGENT_USER, "TERM": "linux", "LANG": "C.UTF-8",
           "PATH": "/usr/lib/puzzle/ai/bin:%s/bin:/usr/bin:/usr/sbin" % AI_DIR,
           "BROWSER": "/usr/lib/puzzle/ai/bin/xdg-open"}
    if name == "claude":
        env.update(SETTINGS[".claude/settings.json"]["env"], CLAUDE_CODE_FULL_SIGN_IN_LINK="1")
    cmd = ["systemd-run", "--unit=pzai-agent", "--collect", "--wait", "--quiet", "--pty", "--uid=" + AGENT_USER,
           "--gid=" + AGENT_USER, "--working-directory=" + HOME] + agent_properties(local)
    cmd += ["--setenv=%s=%s" % kv for kv in sorted(env.items())]
    return cmd + [AI_DIR + "/bin/" + name] + list(args)


HELP = """pzai - let an AI program install PuzzleOS. New, tried once, in a VM.

  pzget browser            first: a browser to sign in with
  pzget claude             or: pzget opencode
  pzai claude              start it, on screen 1 (or: pzai opencode)
  pzai claude console      Claude Code with an Anthropic Console account
  pzai stop                stop the AI; what was written to the disk stays
  pzai forget              also forget the chosen disk and the sign-in

You choose the disk and type the passwords, on screen 2. What the AI reads is
sent to the company that runs it, it costs money or usage, and it can make
mistakes that lose data.
Handbook: less /usr/share/doc/puzzle/install-with-ai.md"""


class Ai:
    def __init__(self, box=None, relay=relay, tty_name=None):
        self.box = box or Box()
        self.relay = relay
        self.tty_name = tty_name or (lambda: os.ttyname(0))

    def run(self, argv):
        return self.box.run(argv)[0]

    def must(self, argv):
        rc, out = self.box.run(argv)
        if rc != 0:
            raise guard.Refused("%s failed (exit %d): %s" % (" ".join(argv[:3]), rc, out.strip()[-300:]))

    def as_agent(self, argv):
        """Anything in the agent's home is done as the agent: a link it left there leads nowhere it could not go."""
        self.must(["setpriv", "--reuid=" + AGENT_USER, "--regid=" + AGENT_USER, "--clear-groups"] + argv)

    def prepare_home(self):
        self.must(["install", "-d", "-m", "0700", "-o", AGENT_USER, "-g", AGENT_USER, self.box.p(HOME)])
        self.must(["install", "-d", "-m", "0700", "-o", WEB_USER, "-g", WEB_USER, self.box.p(BROWSER_HOME)])
        stage = self.box.p(AI_DIR + "/settings")
        os.makedirs(stage, exist_ok=True)
        for i, rel in enumerate(INSTRUCTIONS):
            self.as_agent(["install", "-D", "-m", "0644", self.box.p(SHARE + "/AGENTS.md"), self.box.p(HOME + "/" + rel)])
        for i, (rel, data) in enumerate(SETTINGS.items()):
            src = "%s/%d.json" % (stage, i)
            with open(src, "w") as f:
                json.dump(data, f)
            os.chmod(src, 0o644)
            self.as_agent(["install", "-D", "-m", "0644", src, self.box.p(HOME + "/" + rel)])

    def lock_root(self):
        """Root on this stick has no password. Nothing of the AI should be able to become root by saying so."""
        keep = self.box.p(KEEP + "/rootpw")
        if os.path.exists(keep):
            return
        line = next((l for l in self.box.read("/etc/shadow").splitlines() if l.startswith("root:")), None)
        if line is None:
            raise guard.Refused("cannot read the root account")
        h = line.split(":")[1]
        kind = "empty" if h == "" else "locked" if h.startswith(("!", "*")) else "set"
        if kind != "locked":
            self.must(["usermod", "-p", "!", "root"] if kind == "empty" else ["usermod", "-L", "root"])
        os.makedirs(os.path.dirname(keep), mode=0o700, exist_ok=True)
        with open(keep, "w") as f:
            f.write(kind)

    def unlock_root(self):
        keep = self.box.p(KEEP + "/rootpw")
        kind = self.box.read(KEEP + "/rootpw")
        if kind in ("empty", "set") and self.run(["passwd", "-d", "root"] if kind == "empty" else ["usermod", "-U", "root"]):
            return
        if kind:
            try:
                os.unlink(keep)                 # `pzai stop` can run twice at once
            except FileNotFoundError:
                pass

    def on_link(self):
        """Networks this computer sits in, by its routes without a gateway: a home network can have public addresses."""
        out = []
        for family, least in (("-4", 8), ("-6", 16)):
            rc, text = self.box.run(["ip", "-json", family, "route", "show", "table", "main"])
            try:
                routes = json.loads(text or "[]") if rc == 0 else None
                for r in routes:
                    if r.get("gateway") or r.get("dst") == "default":
                        continue
                    net = ipaddress.ip_network(r["dst"], strict=False)
                    if net.prefixlen >= least:
                        out.append(str(net))
            except (ValueError, TypeError, KeyError, AttributeError):
                raise guard.Refused("cannot read which networks are local; the AI was not started")
        return tuple(out)

    def check_filter(self, local):
        rc = self.run(["systemd-run", "--unit=pzai-probe", "--collect", "--wait", "--quiet", "--pipe",
                       "--uid=" + AGENT_USER, "--gid=" + AGENT_USER] + agent_properties(local) +
                      ["/usr/bin/python3", "-I", "-c", PROBE])
        if rc != 0:
            raise guard.Refused("the block on your local network does not work here (or there is no network). "
                                "The AI was not started")

    def remove(self, path):
        try:
            os.unlink(self.box.p(path))
        except OSError:
            pass

    def quiet(self):
        """Nothing of an earlier AI still runs."""
        for unit in ("pzai-agent.service", "pzai-browser.service", "pzai-guard.service"):
            self.run(["systemctl", "stop", unit])
        for user in (AGENT_USER, WEB_USER):
            self.run(["pkill", "-KILL", "-u", user])

    def wait_for_word(self):
        for _ in range(20):
            self.box.ask("Press Ctrl+Alt+F2 yourself and choose your word there. Come back with\n"
                         "Ctrl+Alt+F1 and press Enter (Ctrl+C: do not start) ")
            if os.path.exists(self.box.p(KEEP + "/worded")):
                return
        raise guard.Refused("no word was chosen on screen 2; the AI was not started")

    def sign_in(self, program, local):
        """Before the AI has run: the program's own sign-in, one page, then the browser is closed and forgets it."""
        b = self.box
        name, args = LOGINS[program]
        if program == "opencode":
            if b.ask("Enter to sign in to your OpenCode account, or type skip: ").strip() == "skip":
                return
            if not os.path.exists(b.p("/usr/bin/firefox")):
                raise guard.Refused("there is no browser to sign in with: pzget browser (or type skip next time)")
        self.remove(KEEP + "/signin-opened.json")
        os.makedirs(b.p(KEEP), mode=0o700, exist_ok=True)
        with open(b.p(KEEP + "/signin.json"), "w") as f:
            json.dump({"program": program}, f)
        b.say(SIGNING_IN)
        try:
            rc = self.relay(agent_command(name, local, args))
        finally:
            self.remove(KEEP + "/signin.json")
            self.run(["systemctl", "stop", "pzai-browser.service"])
            self.remove(guard.BROWSER_URL)
            self.run(["pkill", "-KILL", "-u", WEB_USER])
            self.run(["rm", "-rf", "--one-file-system", b.p(BROWSER_HOME)])
            self.run(["pkill", "-KILL", "-u", AGENT_USER])
        if rc or not os.path.exists(b.p(KEEP + "/signin-opened.json")):
            raise guard.Refused("the sign-in did not finish; the AI was not started. Try again")
        with open(b.p(KEEP + "/signedin"), "w") as f:
            f.write(program)

    def start(self, name, console=False):
        b = self.box
        if not os.path.exists(b.p("/etc/puzzle/live")):
            raise guard.Refused("only on the PuzzleOS console stick")
        if os.path.exists(b.p(MODE_FILE)):
            raise guard.Refused("`puzzle install manual` is on: there is no AI in it. `puzzle install` leaves the mode.")
        if not os.path.exists(b.p(AI_DIR + "/bin/" + name)):
            raise guard.Refused("%s is not here yet: pzget %s" % (name, name))
        if self.tty_name() != "/dev/tty1":
            raise guard.Refused("start it on screen 1 (Ctrl+Alt+F1), on the computer itself; not over a serial line")
        program = name + "-console" if console else name
        if not os.path.isdir(b.p("/sys/firmware/efi")):
            raise guard.Refused("the stick was not started in UEFI mode, so nothing can be installed. Nothing was started")
        if name == "claude" and b.read(KEEP + "/signedin") != program and not os.path.exists(b.p("/usr/bin/firefox")):
            raise guard.Refused("there is no browser to sign in with yet: pzget browser")
        if not wifi.is_online():
            raise guard.Refused("no internet. Plug in a cable or run `puzzle wifi`, then start again. Nothing was started")
        self.remove(KEEP + "/sealed.json")
        ran, rc = False, 0
        try:
            self.quiet()
            signed_in = b.read(KEEP + "/signedin") == program
            self.fits(name, signed_in)
            if not signed_in:           # the sign-in runs in a home that no AI has ever written to
                self.remove(KEEP + "/signedin")
                self.must(["rm", "-rf", "--one-file-system", b.p(HOME), b.p(BROWSER_HOME)])
            self.prepare_home()
            self.lock_root()
            self.run(["systemctl", "stop", "sshd.service", "sshd.socket"])
            self.run(["sysctl", "-q", "-w", "dev.tty.legacy_tiocsti=0"])
            os.makedirs(b.p(RUN), exist_ok=True)          # the agent's unit binds it; the helper may still be starting
            os.makedirs(os.path.dirname(b.p(CAD)), exist_ok=True)
            with open(b.p(CAD), "w") as f:
                f.write(CAD_TEXT)
            self.must(["systemctl", "daemon-reload"])
            self.remove(KEEP + "/worded")
            self.must(["systemctl", "restart", "pzai-guard.service"])
            b.say(NOTICE)
            self.wait_for_word()
            local = self.on_link()
            self.check_filter(local)
            if not signed_in:
                self.sign_in(program, local)
            b.ask("Enter to start " + name + " ")
            ran = True
            self.remove(WAITING)
            rc = self.relay(agent_command(name, local), b.p(WAITING))
        finally:
            self.stop()
            line = ""
            try:
                line = json.loads(b.read(KEEP + "/sealed.json") or "{}").get("line", "")
            except ValueError:
                pass
            if line.startswith("gg."):
                b.say(line)
            else:
                if ran:
                    self.how_to_go_on(name, rc)
                b.say("pzai: the system is NOT sealed: the installation is not finished.")

    def fits(self, name, signed_in):
        free = Get(self.box).memory()[1]
        need = RUNNING[name]
        if not signed_in and os.path.exists(self.box.p("/usr/bin/firefox")):
            need += RUNNING["browser"]          # for the sign-in both run
        if free < need:
            raise guard.Refused("not enough memory: about %s must be free for %s and only %s is. Nothing was started. "
                                "Without an AI: puzzle install base" % (human(need), name, human(free)))

    def how_to_go_on(self, name, rc):
        b = self.box
        if rc:
            b.say("\npzai: %s ended with an error (%d)." % (name, rc))
        try:
            disk = json.loads(b.read(KEEP + "/chosen.json") or "{}").get("name")
        except ValueError:
            disk = None
        if not disk:
            b.say("No disk was chosen: nothing was written to any disk.")
            return
        b.say("What was written to %s stays there, and as it is it may not start.\n"
              "Go on with the AI: pzai %s (same disk, still signed in).\n"
              "Without the AI: restart the stick, then puzzle install base." % (disk, name))

    def storage_ready(self):
        return os.path.ismount(self.box.p("/var/lib/containers"))

    def stop(self):
        for unit in ("pzai-agent.service", "pzai-browser.service", "pzai-guard.service"):
            self.run(["systemctl", "stop", unit])
        for user in (AGENT_USER, WEB_USER):
            self.run(["pkill", "-KILL", "-u", user])
        if self.storage_ready():        # before that, podman would remember the wrong thing (pzlib/host.py)
            self.run(["podman", "stop", "--all", "--time", "5"])
        self.unlock_root()
        try:
            os.unlink(self.box.p(CAD))
        except OSError:
            pass
        self.run(["systemctl", "daemon-reload"])

    def browser(self):
        if not os.path.exists(self.box.p("/usr/bin/firefox")):
            raise guard.Refused("there is no browser yet: pzget browser")
        self.prepare_home()
        url = self.box.p(guard.BROWSER_URL)
        os.makedirs(os.path.dirname(url), exist_ok=True)
        with open(url, "w") as f:
            f.write("about:blank")
        self.must(["systemctl", "restart", "pzai-browser.service"])


def main(argv, ai=None):
    ai = ai or Ai()
    if argv == ["guard"]:
        return guard.main()
    if argv in (["help"], ["-h"], ["--help"]):
        ai.box.say(HELP)
        return 0
    console = argv == ["claude", "console"]
    if not console and (len(argv) != 1 or argv[0] not in AGENTS + ("browser", "stop", "forget")):
        ai.box.say("usage: pzai claude [console] | pzai opencode | pzai browser | pzai stop | pzai forget")
        return 2
    if not ai.box.root and os.geteuid() != 0:
        ai.box.say("pzai: run it as root")
        return 1
    try:
        if argv[0] in AGENTS:
            ai.start(argv[0], console)
        elif argv[0] == "stop":
            ai.stop()
            ai.box.say("The AI is stopped. What it had written to the disk stays as it is. Log: " + LOG)
        elif argv[0] == "forget":
            ai.stop()
            for name in ("chosen.json", "written.json", "signedin"):
                ai.remove(KEEP + "/" + name)
            ai.box.say("No disk is chosen any more. The next start of the AI signs in again.")
        else:
            ai.box.say("Never open an address that an AI gave you.")
            ai.browser()
        return 0
    except (guard.Refused, OSError) as e:
        ai.box.say("pzai: %s" % e)
        return 1
    except (KeyboardInterrupt, EOFError):
        ai.box.say("\npzai: stopped.")
        return 1
