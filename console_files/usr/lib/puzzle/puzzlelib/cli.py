"""Command line of `puzzle`."""
import ctypes
import getpass
import json
import os
import subprocess
import sys
import time

from . import beside, engine, inst, mode, validate, wifi
from .icodes import Diag, render
from .l10n import tr
from .wrap import fit

HELP = """puzzle - the PuzzleOS console tools

  puzzle install base     the ready-made desktop: a few questions, done in 15 to 40 minutes
  puzzle install          build your own system by hand, piece by piece
  puzzle install manual   the same with nothing done for you: a Containerfile, podman, bootc
  puzzle wifi             connect to a Wi-Fi network
  puzzle help             this text

  pzai --help             let an AI program do the install (new, tried once)

Start with `puzzle install base`. It asks everything it needs and changes nothing
before the last question. It can erase a disk (you type its name) or use only the
unallocated space of one, next to another system.
"""
MANUAL = """\
puzzle install: nothing is done for you. The steps, in order (man pzinstall has them with their reasons):

  network       wlctl  ping
  disk          lsdk  fdisk  cryptsetup  mkfs.fat  mkfs.ext4  mkfs.btrfs  btrfs  mount
  recipe        pzinit  pzls  pzcat  pzadd  pzrm  pzdump
  build         pzmk
  write         pzdd
  inside        pzroot
  last steps    pzkey  pzarg  efibootmgr  useradd  passwd  usermod  visudo  systemctl  systemd-firstboot  pzck  pzseal

Every diagnostic has a page: man pzinstall-I0217 (and so on).
The ready-made desktop with a few questions instead: puzzle install base
No menus and no helpers at all: puzzle install manual"""
LOGO = "/usr/share/puzzleos/fastfetch-logo.txt"


def policy_requires_signature(image, policy_path="/etc/containers/policy.json"):
    """True if the container policy only accepts this image with a signature (sigstoreSigned)."""
    try:
        with open(policy_path) as f:
            pol = json.load(f)
    except (OSError, ValueError):
        return False
    repo, _, tag = image.rpartition(":")
    entries = pol.get("transports", {}).get("docker", {})
    rules = entries.get(image) or entries.get(repo) or []
    return bool(rules) and all(r.get("type") == "sigstoreSigned" for r in rules)


class FakeRunner:
    """--dry-run: pretends every step works. Nothing is executed."""

    def __init__(self, delay=0.02):
        self.delay = delay

    def run(self, step, on_line=None):
        time.sleep(self.delay)
        if on_line and not step.secret:
            on_line("(dry run) " + " ".join(step.argv)[:150])
        out = {"FS_UUID": "11111111-2222-3333-4444-555555555555", "LUKS_UUID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
               "PWHASH": "$6$dry$run"}.get(step.capture, "")
        return 0, out


def console():
    env = inst.Env.from_env()
    env.out = sys.stdout
    return env


def cmd_install(args):
    env = console()
    try:
        if args[:1] == ["manual"]:
            if len(args) > 1:
                print(fit("Unknown option: %s" % args[1], sys.stderr), file=sys.stderr)
                return 2
            return mode.enter(env)
        if not args:
            if mode.live(env):
                mode.restore(env)
            print(fit(MANUAL, sys.stdout))
            return 0
    except Diag as d:
        sys.stderr.write(fit(render("puzzle", d), sys.stderr))
        return 1
    if args[0] != "base":
        print("Unknown: puzzle install %s\nTry `puzzle install base`." % args[0], file=sys.stderr)
        return 2
    image, custom, dry = engine.OFFICIAL_IMAGE, False, False
    rest = args[1:]
    while rest:
        a = rest.pop(0)
        if a == "--image" and rest:
            image, custom = validate.check_image_ref(rest.pop(0)), True
        elif a == "--dry-run":
            dry = True
        else:
            print("Unknown option: %s" % a, file=sys.stderr)
            return 2
    if os.geteuid() != 0 and not dry:
        print(fit(tr("Please run this as root (you are root on the PuzzleOS console)."), sys.stderr), file=sys.stderr)
        return 1
    if not dry and mode.live(env):
        try:
            mode.restore(env)
        except Diag as d:
            sys.stderr.write(fit(render("puzzle", d), sys.stderr))
            return 1
    if custom:
        warning = tr("WARNING: --image is for testing. %s is NOT checked against the PuzzleOS signature.") % image
        print(fit(warning, sys.stdout))
        print(fit(tr("The installed system will update from this image, not from the official one."), sys.stdout))
        time.sleep(0 if dry else 4)
    elif not dry and not policy_requires_signature(image, env.p("/etc/containers/policy.json")):
        refused = tr("Refusing to install: this console image has no signature rule for %s.\n"
                     "That means it was built without the PuzzleOS key. Nothing was changed.") % image
        print(fit(refused, sys.stderr), file=sys.stderr)
        return 1
    from . import tui
    lsblk = None
    if dry and os.environ.get("PUZZLE_LSBLK_JSON"):
        with open(os.environ["PUZZLE_LSBLK_JSON"]) as f:
            data = json.load(f)
        lsblk = lambda: data
    runner = (lambda: FakeRunner()) if dry else (lambda: engine.RealRunner(engine.LOGFILE))
    reboot = (lambda: None) if dry else restarter()
    analyze = (lambda path, node: beside.Analysis()) if dry else None  # a dry run reads no disk
    tui.run((image, custom), runner, lsblk, reboot, analyze)
    return 0


def restarter():
    """Enter on the last screen. The stick is pulled by then and no program can be read from it: ask the kernel."""
    libc = ctypes.CDLL(None)
    libc.mlockall(1)  # MCL_CURRENT: a page of this process that is dropped later cannot be read again

    def restart():
        os.sync()
        libc.reboot(0x01234567)  # RB_AUTOBOOT
        subprocess.run(["systemctl", "reboot"])  # only reached if the kernel refused
    return restart


def cmd_wifi(args):
    if wifi.is_online():
        print("You are already online.")
    dev, nets = wifi.scan()
    if not dev:
        print("No Wi-Fi card found.")
        return 1
    if not nets:
        print("No networks found.")
        return 1
    for i, n in enumerate(nets, 1):
        print("%2d  %-32s %3d%%  %s" % (i, n["ssid"], n["signal"], n["security"] or "open"))
    try:
        n = nets[int(input("Number of your network: ")) - 1]
    except (ValueError, IndexError, EOFError):
        print("Cancelled.")
        return 1
    pw = getpass.getpass("Password (nothing is shown): ") if n["security"] not in ("", "--") else ""
    ok, msg = wifi.connect(dev, n["ssid"], pw, n["security"])
    print(fit(msg, sys.stdout))
    return 0 if ok else 1


def main(argv):
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(fit(HELP, sys.stdout))
        return 0
    if argv[0] == "install":
        return cmd_install(argv[1:])
    if argv[0] == "wifi":
        return cmd_wifi(argv[1:])
    print("puzzle: unknown command '%s'. Try `puzzle help`." % argv[0], file=sys.stderr)
    return 2
