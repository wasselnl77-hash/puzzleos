"""`puzzle install manual`: the console stops doing things. The policy that rejects every image, no network service, and
the programs that would write for you refuse (inst.py, pzlib/cli.py). `puzzle install` and `install base` undo it."""
import glob
import os

from .icodes import Diag
from .inst import MODE_FILE, need_root, read, write_atomic

POLICY = "/etc/containers/policy.json"
USER_POLICY = "/root/.config/containers/policy.json"      # podman prefers it over the one in /etc
PRISTINE = "/usr/share/puzzle/console-policy.json"         # written when the console image is built
KEPT = "/etc/puzzle/policy.kept.json"
LIVE = "/etc/puzzle/live"
REJECT = '{\n  "default": [\n    {\n      "type": "reject"\n    }\n  ]\n}\n'
SCREEN = """\
puzzle install manual. The console trusts no image and configures no network. Nothing is done for you.

  handbook:  less /usr/share/doc/puzzle/install-manual.md
  commands:  less /usr/share/doc/puzzle/ref-install-manual.md
  leave:     puzzle install
"""


def on(env):
    return os.path.exists(env.p(MODE_FILE))


def live(env):
    return os.path.exists(env.p(LIVE))


def devices(env):
    """Real network interfaces (the ones with hardware behind them)."""
    return sorted(os.path.basename(os.path.dirname(d)) for d in glob.glob(env.p("/sys/class/net/*/device")))


def aside(env, path):
    if os.path.lexists(env.p(path)):
        os.replace(env.p(path), env.p(path) + ".aside")


def enter(env):
    need_root(env)
    if not live(env):
        raise Diag("I0109", loc=LIVE, notes=["this is not the PuzzleOS console; nothing was changed"])
    if not on(env):
        if not os.path.exists(env.p(KEPT)):
            good = read(env.p(POLICY))
            if good is None:
                raise Diag("I0110", loc=POLICY, notes=["the policy of the console cannot be read; nothing was changed"])
            write_atomic(env.p(KEPT), good)
        rc, out = env.run(["systemctl", "mask", "--runtime", "--now", "NetworkManager.service"])
        if rc != 0:
            raise Diag("I0110", loc="NetworkManager.service", notes=["systemctl mask --runtime --now: exit %d" % rc])
        for unit in ("wpa_supplicant.service", "chronyd.service"):
            env.run(["systemctl", "stop", unit])
        for dev in devices(env):
            env.run(["ip", "addr", "flush", "dev", dev])
            env.run(["ip", "link", "set", "dev", dev, "down"])
        write_atomic(env.p(POLICY), REJECT)
        aside(env, USER_POLICY)
        write_atomic(env.p(MODE_FILE), "manual\n")
    env.say(SCREEN)
    return 0


def restore(env):
    """The console's own policy back (never one somebody wrote), and the network service if the mode had stopped it."""
    was = on(env) or os.path.exists(env.p(KEPT))
    good = next((p for p in (PRISTINE, KEPT) if os.path.exists(env.p(p))), None)
    if not good and not was:
        return
    need_root(env)
    if not good:
        raise Diag("I0110", loc=KEPT, notes=["neither %s nor %s exists; restart the console" % (PRISTINE, KEPT)])
    write_atomic(env.p(POLICY), read(env.p(good)))
    aside(env, USER_POLICY)
    if was:
        for name in ("wpa_supplicant", "dhcpcd"):
            env.run(["pkill", "-x", name])
        env.run(["systemctl", "unmask", "--runtime", "NetworkManager.service"])
        rc, _ = env.run(["systemctl", "start", "NetworkManager.service"])
        env.run(["systemctl", "start", "chronyd.service"])
        if rc != 0:
            env.say("NetworkManager did not start: systemctl status NetworkManager")
        for p in (MODE_FILE, KEPT):
            try:
                os.unlink(env.p(p))
            except OSError:
                pass
        env.say("puzzle install manual is left: the console's policy and NetworkManager are back.")
