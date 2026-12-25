#!/usr/bin/env python3
"""Tests of `puzzle install manual`: the mode (policy swap and back), the refusals, what pzck demands of a system made
by hand, and pzup building it again from the Containerfile. No disk is touched. TEST_LIB (puzzlelib) and TEST_PZ (pz
tools) let negative-control-hell.sh test mutated copies. SPDX-License-Identifier: Apache-2.0"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import test_manual as M  # noqa: E402  (World: a directory that plays the target, a fake runner)
from kernel_world import stock_kernel  # noqa: E402
from puzzlelib import cli, hell, inst, mode  # noqa: E402

PZ = os.environ.get("TEST_PZ") or M.PZ
while M.PZ in sys.path:
    sys.path.remove(M.PZ)
sys.path.insert(0, PZ)
for name in [n for n in sys.modules if n == "pzlib" or n.startswith("pzlib.")]:
    del sys.modules[name]
inst.PZ_LIB = PZ
from pzlib import cli as pzcli, hand, host as pzhost  # noqa: E402

ROOT, KEY, FS, LUKS, BOOTC = M.ROOT, M.KEY, M.FS, M.LUKS, M.BOOTC
PUZZLE, UBLUE = "ghcr.io/wasselnl77-hash/puzzleos:latest", "ghcr.io/ublue-os/base-main:latest"
ORIGIN = "[origin]\ncontainer-image-reference=ostree-image-signed:containers-storage:localhost/puzzleos-custom:current\n"
GOOD = {"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/puzzleos.pub"}
UB = {"type": "sigstoreSigned", "keyPaths": ["/etc/pki/containers/ublue-os.pub"]}
ANY = [{"type": "insecureAcceptAnything"}]
POLICY = {"default": [{"type": "reject"}], "transports": {
    "docker": {"ghcr.io/wasselnl77-hash/puzzleos": [GOOD], "ghcr.io/ublue-os": [UB]}, "containers-storage": {"": ANY}}}
FILE = """FROM ghcr.io/wasselnl77-hash/puzzleos:latest AS puzzleos
FROM ghcr.io/ublue-os/base-main:latest
COPY --from=puzzleos /usr/lib/puzzle /usr/lib/puzzle
COPY policy.json /etc/containers/policy.json
COPY keys/ /etc/pki/containers/
RUN dnf5 install -y \\
    labwc waybar
RUN systemctl enable greetd.service puzzle-up.timer
"""
YAML = "docker:\n  ghcr.io/wasselnl77-hash/puzzleos:\n    use-sigstore-attachments: true\n  ghcr.io/ublue-os:\n    use-sigstore-attachments: true\n"
REAL = '{"default":[{"type":"insecureAcceptAnything"}],"console":true}\n'


def put(base, rel, text, perm=None):
    p = os.path.join(base, rel.lstrip("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)
    os.chmod(p, perm or 0o644)
    return p


def exe(base, rel):
    put(base, rel, "#!/bin/sh\n", 0o755)


class Hand(M.World):
    """A target that passes every check of the manual mode, on a console that is in the mode."""

    def __init__(self, test):
        M.World.__init__(self, test)
        old = os.umask(0o022)
        test.addCleanup(os.umask, old)
        for d, dirs, _ in os.walk(self.tmp):
            for n in dirs:
                p = os.path.join(d, n)
                if not os.path.islink(p):
                    os.chmod(p, 0o755)
        d, r = self.dep, self.R
        self.var = os.path.join(self.T, "ostree/deploy/default/var")
        os.unlink(os.path.join(d, "etc/puzzle/recipe"))
        put(d, "etc/containers/policy.json", json.dumps(POLICY))
        put(d, "etc/containers/registries.d/all.yaml", YAML)
        for n in ("puzzleos.pub", "ublue-os.pub"):
            put(d, "etc/pki/containers/" + n, KEY)
            put(r, "etc/pki/containers/" + n, KEY)
        put(r, "etc/containers/policy.json", json.dumps(POLICY))
        put(r, "etc/puzzle/live", "")
        put(r, "run/puzzle/mode", "manual\n")
        put(d, "etc/puzzle/hand/Containerfile", FILE)
        put(d, "etc/puzzle/hand/policy.json", json.dumps(POLICY))
        put(d, "etc/puzzle/hand/keys/puzzleos.pub", KEY)
        for n in ("etc/puzzle", "etc/puzzle/hand", "etc/puzzle/hand/keys"):
            os.chmod(os.path.join(d, n), 0o755)
        put(d, "usr/lib/modules/6.1/vmlinuz", "k")
        stock_kernel(d, "6.1")
        for n in ("usr/bin/bootc", "usr/bin/pzup", "usr/bin/bash", "usr/bin/cage", "usr/bin/puzzle-tiny"):
            exe(d, n)
        os.symlink("usr/bin", os.path.join(d, "bin"))
        put(d, "usr/lib/puzzle/pz/pzlib/hand.py", "")
        put(d, "usr/lib/systemd/system/puzzle-up.service", "[Unit]\nConditionPathExists=|/etc/puzzle/hand/Containerfile\n")
        os.makedirs(os.path.join(d, "etc/systemd/system/timers.target.wants"))
        os.symlink("/usr/lib/systemd/system/puzzle-up.timer", os.path.join(d, "etc/systemd/system/timers.target.wants/puzzle-up.timer"))
        os.symlink("/usr/lib/systemd/system/greetd.service", os.path.join(d, "etc/systemd/system/multi-user.target.wants/greetd.service"))
        put(d, "etc/greetd/config.toml", '[default_session]\ncommand = "cage -s -- gtkgreet"\n')
        put(d, "etc/greetd/environments", "puzzle-tiny\n")
        with open(self.dep + ".origin", "w") as f:
            f.write(ORIGIN)
        os.makedirs(os.path.join(self.var, "home/alex"))
        self.w("etc/passwd", "root:x:0:0::/root:/bin/bash\nalex:x:1000:1000::/home/alex:/bin/bash\n")
        self.w("etc/fstab", "UUID=%s /var/lib/containers btrfs subvol=scratch,compress=zstd:1 0 0\n" % FS)
        self.w("etc/crypttab", "luks-%s UUID=%s none discard\n" % (LUKS, LUKS))
        put(d, "etc/selinux/targeted/contexts/files/file_contexts", "x")
        t = self.m.table
        t[("btrfs", "subvolume", "list")] = (0, "ID 256 gen 1 top level 5 path root\nID 257 gen 1 top level 5 path scratch\n")
        t[("podman", "images")] = (0, "%s\n%s\nlocalhost/puzzleos-custom:current\n" % (PUZZLE, UBLUE))

    def check(self):
        self.run("pzkey", "-f", M.FP)
        return self.run("pzck")

    def codes(self):
        import re
        rc, out, err = self.check()
        return sorted(set(re.findall(r"error\[(I\d{4})\]", err)))

    def pol(self, base, change):
        p = json.loads(json.dumps(POLICY))
        change(p)
        put(base, "etc/containers/policy.json", json.dumps(p))


def docker(p):
    return p["transports"]["docker"]


class Mode(unittest.TestCase):
    def setUp(self):
        self.w = M.World(self)
        r = self.R = self.w.R
        put(r, "etc/puzzle/live", "")
        put(r, "etc/containers/policy.json", REAL)
        put(r, "usr/share/puzzle/console-policy.json", REAL)
        os.makedirs(os.path.join(r, "sys/class/net/enp0s2/device"))
        os.makedirs(os.path.join(r, "sys/class/net/lo"))

    def read(self, rel):
        return inst.read(os.path.join(self.R, rel.lstrip("/")))

    def test_enter_rejects_everything_and_stops_the_network(self):
        self.assertEqual(mode.enter(self.w.env), 0)
        self.assertEqual(json.loads(self.read("etc/containers/policy.json")), {"default": [{"type": "reject"}]})
        self.assertEqual(self.read("etc/puzzle/policy.kept.json"), REAL)
        self.assertTrue(mode.on(self.w.env))
        c = self.w.m.calls
        self.assertIn(["systemctl", "mask", "--runtime", "--now", "NetworkManager.service"], c)
        self.assertIn(["systemctl", "stop", "wpa_supplicant.service"], c)
        self.assertIn(["ip", "link", "set", "dev", "enp0s2", "down"], c)
        self.assertIn(["ip", "addr", "flush", "dev", "enp0s2"], c)
        self.assertFalse([x for x in c if "lo" in x])
        self.assertIn("install-manual.md", self.w.out.getvalue())

    def test_entering_twice_keeps_the_good_policy(self):
        mode.enter(self.w.env)
        put(self.R, "etc/containers/policy.json", '{"default":[{"type":"insecureAcceptAnything"}],"mine":1}')
        mode.enter(self.w.env)
        self.assertEqual(self.read("etc/puzzle/policy.kept.json"), REAL)
        self.assertIn("mine", self.read("etc/containers/policy.json"))

    def test_a_kept_policy_is_never_overwritten(self):
        put(self.R, "etc/puzzle/policy.kept.json", REAL)
        put(self.R, "etc/containers/policy.json", '{"mine":1}')
        mode.enter(self.w.env)
        self.assertEqual(self.read("etc/puzzle/policy.kept.json"), REAL)

    def test_user_policy_is_put_aside(self):
        put(self.R, "root/.config/containers/policy.json", "{}")
        mode.enter(self.w.env)
        self.assertIsNone(self.read("root/.config/containers/policy.json"))

    def test_leave_brings_policy_and_network_back(self):
        mode.enter(self.w.env)
        put(self.R, "etc/containers/policy.json", '{"mine":1}')
        put(self.R, "root/.config/containers/policy.json", "{}")
        self.w.m.calls.clear()
        mode.restore(self.w.env)
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)
        self.assertIsNone(self.read("root/.config/containers/policy.json"))
        self.assertFalse(mode.on(self.w.env))
        c = self.w.m.calls
        self.assertIn(["pkill", "-x", "wpa_supplicant"], c)
        self.assertIn(["systemctl", "unmask", "--runtime", "NetworkManager.service"], c)
        self.assertIn(["systemctl", "start", "NetworkManager.service"], c)

    def test_without_a_pristine_copy_the_kept_one_comes_back(self):
        os.unlink(os.path.join(self.R, "usr/share/puzzle/console-policy.json"))
        mode.enter(self.w.env)
        mode.restore(self.w.env)
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)

    def test_a_policy_written_outside_the_mode_is_replaced_too(self):
        put(self.R, "etc/containers/policy.json", '{"mine":1}')
        mode.restore(self.w.env)
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)
        self.assertEqual(self.w.m.calls, [])

    def test_not_on_an_installed_system(self):
        os.unlink(os.path.join(self.R, "etc/puzzle/live"))
        with self.assertRaises(M.icodes.Diag) as e:
            mode.enter(self.w.env)
        self.assertEqual(e.exception.code, "I0109")
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)

    def test_network_that_cannot_be_stopped(self):
        self.w.m.table[("systemctl", "mask")] = (1, "")
        with self.assertRaises(M.icodes.Diag) as e:
            mode.enter(self.w.env)
        self.assertEqual(e.exception.code, "I0110")
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)

    def command(self, *argv):
        old = cli.console
        cli.console = lambda: self.w.env
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return cli.main(list(argv))
        finally:
            cli.console = old

    def test_the_commands(self):
        self.assertEqual(self.command("install", "manual"), 0)
        self.assertTrue(mode.on(self.w.env))
        self.assertEqual(self.command("install"), 0)
        self.assertFalse(mode.on(self.w.env))
        self.assertEqual(self.read("etc/containers/policy.json"), REAL)
        self.assertEqual(self.command("install", "manual", "x"), 2)

    def test_base_never_runs_with_the_rejecting_or_a_written_policy(self):
        from puzzlelib import tui
        good = json.dumps({"default": [{"type": "insecureAcceptAnything"}], "transports": {"docker": {PUZZLE: [GOOD]}}})
        put(self.R, "usr/share/puzzle/console-policy.json", good)
        seen, old = [], tui.run
        tui.run = lambda *a: seen.append(self.read("etc/containers/policy.json"))
        self.addCleanup(setattr, tui, "run", old)
        euid = os.geteuid
        os.geteuid = lambda: 0
        self.addCleanup(setattr, os, "geteuid", euid)
        mode.enter(self.w.env)
        self.assertEqual(self.command("install", "base"), 0)
        self.assertEqual(seen, [good])
        put(self.R, "etc/containers/policy.json", '{"default":[{"type":"insecureAcceptAnything"}]}')
        self.assertEqual(self.command("install", "base"), 0)
        self.assertEqual(seen, [good, good])


class Refusals(unittest.TestCase):
    def test_the_programs_that_write_refuse(self):
        w = Hand(self)
        for name, code in (("pzdd", "I0103"), ("pzroot", "I0105"), ("pzarg", "I0107"), ("wlctl", "I0108")):
            w.m.calls.clear()
            rc, out, err = w.run(name, "/mnt")
            self.assertEqual(rc, 1, name)
            self.assertIn("error[%s]: %s" % (code, M.icodes.CODES[code].title), err)
            self.assertEqual(w.m.calls, [], name)

    def test_without_the_mode_they_do_not(self):
        w = Hand(self)
        os.unlink(os.path.join(w.R, "run/puzzle/mode"))
        self.assertNotIn("I0103", w.run("pzdd", w.T)[2])

    def pz(self, name, root, *argv):
        h = pzhost.Host(root=root, is_root=False, rootless=True, out=io.StringIO(), runner=Fake())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = pzcli.main(name, list(argv), h)
        return rc, h.out.getvalue(), err.getvalue(), h

    def test_the_pz_tools_refuse(self):
        w = Hand(self)
        for name, code in (("pzinit", "I0100"), ("pzadd", "I0101"), ("pzrm", "I0101"), ("pzmk", "I0102")):
            rc, out, err, _ = self.pz(name, w.R, "x")
            self.assertEqual(rc, 1)
            self.assertTrue(err.startswith("%s: error[%s]: %s\n" % (name, code, M.icodes.CODES[code].title)), err)
        self.assertEqual(M.icodes.CODES["I0100"].title, "there is no menu")

    def test_looking_still_works(self):
        w = Hand(self)
        shutil.copytree(os.path.join(ROOT, "system_files/usr/share/puzzle"), os.path.join(w.R, "usr/share/puzzle"))
        for d, dirs, files in os.walk(os.path.join(w.R, "usr/share/puzzle")):
            for n in dirs + files:
                p = os.path.join(d, n)
                os.chmod(p, os.stat(p).st_mode & ~0o022)
            os.chmod(d, 0o755)
        h = lambda n, *a: self.pz(n, w.R, *a)
        rc, out, err, _ = h("pzcat", "tiny")
        self.assertEqual(rc, 0, err)
        for part in ("base image: " + UBLUE, "needs: lean", "packages: labwc", "files: (here: ", "tiny/files, copied to /",
                     "login session: puzzle-tiny", "/usr/bin/puzzle-tiny"):
            self.assertIn(part, out)
        self.assertIn("services: greetd.service", h("pzcat", "lean")[1])
        self.assertIn("build.sh (runs as root while the image is built; here: ", h("pzcat", "none")[1])
        self.assertEqual(h("pzls")[0], 0)

    def test_pzdump_shows_the_containerfile(self):
        w = Hand(self)
        os.unlink(os.path.join(w.R, "etc/puzzle/recipe"))
        put(w.R, "mnt/ostree/deploy/default/deploy/x.0/etc/puzzle/hand/Containerfile", "FROM scratch\n")
        rc, out, err, _ = self.pz("pzdump", w.R)
        self.assertEqual((rc, "FROM scratch" in out), (0, True), err)


class Fake:
    def __init__(self):
        self.calls = []

    def run(self, argv, **kw):
        self.calls.append(list(argv))
        return pzhost.Result(1, "", "")


class Check(unittest.TestCase):
    def setUp(self):
        self.w = Hand(self)

    def has(self, code):
        got = self.w.codes()
        self.assertIn(code, got)
        return got

    def test_a_good_system_passes(self):
        rc, out, err = self.w.check()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("0 diagnostics", out)
        self.assertEqual(self.w.run("pzseal")[1], "gg.\n")

    def test_judged_by_hand_even_after_a_restart(self):
        os.unlink(os.path.join(self.w.R, "run/puzzle/mode"))
        self.assertEqual(self.w.codes(), [])

    def test_console_policy_accepts_anything(self):
        self.w.pol(self.w.R, lambda p: docker(p).update({"ghcr.io/ublue-os": ANY}))
        self.assertEqual(self.w.codes(), ["I0511"])

    def test_console_policy_is_the_rejecting_one(self):
        put(self.w.R, "etc/containers/policy.json", mode.REJECT)
        self.assertEqual(self.w.codes(), ["I0511"])

    def test_the_users_own_policy_counts_on_the_console(self):
        put(self.w.R, "root/.config/containers/policy.json", json.dumps({"default": ANY}))
        self.assertEqual(self.w.codes(), ["I0511"])

    def test_something_else_was_pulled(self):
        self.w.m.table[("podman", "images")] = (0, "docker.io/library/alpine:latest\n")
        self.assertEqual(self.w.codes(), ["I0511"])

    def test_a_more_specific_rule_wins(self):
        self.w.pol(self.w.R, lambda p: docker(p).update({"ghcr.io/ublue-os/base-main": ANY}))
        self.assertEqual(self.w.codes(), ["I0511"])

    def test_console_key_is_no_key(self):
        put(self.w.R, "etc/pki/containers/ublue-os.pub", "nothing")
        self.assertEqual(self.w.codes(), ["I0513"])

    def test_new_system_accepts_unsigned_by_default(self):
        self.w.pol(self.w.dep, lambda p: p.update(default=ANY))
        self.assertIn("I0512", self.w.codes())

    def test_new_system_has_no_rule_for_the_base(self):
        self.w.pol(self.w.dep, lambda p: docker(p).pop("ghcr.io/ublue-os"))
        self.assertIn("I0512", self.w.codes())

    def test_new_system_has_no_key(self):
        os.unlink(os.path.join(self.w.dep, "etc/pki/containers/ublue-os.pub"))
        self.assertEqual(self.w.codes(), ["I0513"])

    def test_no_signature_lookup(self):
        put(self.w.dep, "etc/containers/registries.d/all.yaml", YAML.replace("true", "false"))
        self.assertEqual(self.w.codes(), ["I0514"])

    def test_the_store_is_rejected(self):
        self.w.pol(self.w.dep, lambda p: p["transports"].pop("containers-storage"))
        self.assertEqual(self.w.codes(), ["I0515"])

    def test_no_containerfile(self):
        os.unlink(os.path.join(self.w.dep, "etc/puzzle/hand/Containerfile"))
        self.has("I0501")

    def test_containerfile_writable_by_others(self):
        for rel in ("etc/puzzle/hand/Containerfile", "etc/puzzle/hand/policy.json", "etc/puzzle/hand", "etc/puzzle"):
            p = os.path.join(self.w.dep, rel)
            was = os.stat(p).st_mode & 0o777
            os.chmod(p, was | 0o020)
            self.assertEqual(self.w.codes(), ["I0502"], rel)
            os.chmod(p, was)
        self.assertEqual(self.w.codes(), [])

    def test_containerfile_of_another_owner(self):
        self.assertEqual(hand.untrusted(self.w.dep, os.getuid()), [])
        self.assertIn("/etc/puzzle/hand/Containerfile", hand.untrusted(self.w.dep, os.getuid() + 1))

    def test_a_copied_file_is_missing(self):
        os.unlink(os.path.join(self.w.dep, "etc/puzzle/hand/policy.json"))
        self.assertEqual(self.w.codes(), ["I0503"])

    def test_a_base_that_cannot_be_named(self):
        path = os.path.join(self.w.dep, "etc/puzzle/hand/Containerfile")
        with open(path) as f:
            text = f.read()
        with open(path, "w") as f:
            f.write(text + "COPY --from=quay.io/x:$NONE /a /a\n")
        self.assertIn("I0504", self.w.codes())

    def test_wrong_origin(self):
        with open(self.w.dep + ".origin", "w") as f:
            f.write(ORIGIN.replace("ostree-image-signed:", "ostree-unverified-image:"))
        self.assertEqual(self.w.codes(), ["I0521"])

    def test_no_kernel(self):
        os.unlink(os.path.join(self.w.dep, "usr/lib/modules/6.1/vmlinuz"))
        self.assertEqual(self.w.codes(), ["I0522"])

    def test_cannot_rebuild(self):
        for rel in ("usr/bin/pzup", "usr/lib/puzzle/pz/pzlib/hand.py", "etc/systemd/system/timers.target.wants/puzzle-up.timer",
                    "usr/lib/systemd/system/puzzle-up.service"):
            p = os.path.join(self.w.dep, rel)
            os.rename(p, p + ".x")
            self.assertEqual(self.w.codes(), ["I0523"], rel)
            os.rename(p + ".x", p)

    def test_login_screen_program_missing_or_not_executable(self):
        p = os.path.join(self.w.dep, "usr/bin/puzzle-tiny")
        os.chmod(p, 0o644)
        self.assertEqual(self.w.codes(), ["I0524"])
        os.unlink(p)
        self.assertEqual(self.w.codes(), ["I0524"])

    def test_no_login_screen_is_fine(self):
        os.unlink(os.path.join(self.w.dep, "etc/systemd/system/multi-user.target.wants/greetd.service"))
        os.unlink(os.path.join(self.w.dep, "usr/bin/puzzle-tiny"))
        self.assertEqual(self.w.codes(), [])

    def test_only_root_can_log_in(self):
        os.mkdir(os.path.join(self.w.dep, "root"))
        self.w.w("etc/shadow", "root:$6$a$b:1::::::\nalex:!:1::::::\n")
        self.assertEqual(self.w.codes(), ["I0333"])

    def test_no_home_or_no_shell(self):
        os.rmdir(os.path.join(self.w.var, "home/alex"))
        self.assertEqual(self.w.codes(), ["I0333"])
        os.mkdir(os.path.join(self.w.var, "home/alex"))
        self.w.w("etc/passwd", "root:x:0:0::/root:/bin/bash\nalex:x:1000:1000::/home/alex:/usr/bin/fish\n")
        self.assertEqual(self.w.codes(), ["I0333"])

    def test_store_not_in_fstab(self):
        self.w.w("etc/fstab", "")
        self.assertEqual(self.w.codes(), ["I0352"])
        self.w.w("etc/fstab", "UUID=%s /var/lib/containers btrfs subvol=root 0 0\n" % FS)
        self.assertEqual(self.w.codes(), ["I0352"])

    def test_store_not_mounted_on_the_console(self):
        del self.w.m.mounts["/var/lib/containers"]
        self.has("I0118")

    def test_subvolume_that_is_not_there(self):
        self.w.w("etc/fstab", inst.read(os.path.join(self.w.dep, "etc/fstab"))
                 + "UUID=%s /var/home btrfs subvol=home 0 0\n" % FS)
        self.assertEqual(self.w.codes(), ["I0351"])

    def test_crypttab(self):
        self.w.w("etc/crypttab", "")
        self.assertEqual(self.w.codes(), ["I0354"])
        self.w.m.table[("blkid", "-U")] = (2, "")
        self.w.w("etc/crypttab", "a UUID=%s none\nb UUID=dead none\n" % LUKS)
        self.assertIn("I0354", self.w.codes())

    def test_put_without_a_home_subvolume(self):
        os.symlink("/usr/lib/systemd/system/put-auto.timer", os.path.join(self.w.dep, "etc/systemd/system/timers.target.wants/put-auto.timer"))
        self.assertEqual(self.w.codes(), ["I0360"])

    def test_wrong_labels(self):
        self.w.m.table[("setfiles",)] = (0, "Would relabel %s/etc/shadow from a to b\n" % self.w.dep)
        rc, out, err = self.w.check()
        self.assertIn("error[I0530]", err)
        self.assertIn("/etc/shadow", err)
        calls = [c for c in self.w.m.calls if c[0] == "setfiles"]
        self.assertEqual(len(calls), 3)
        self.assertTrue(all("-n" in c for c in calls), "pzck must not write a label")

    def test_several_codes_at_once_without_advice(self):
        self.w.w("etc/fstab", "")
        self.w.w("etc/crypttab", "")
        self.w.pol(self.w.dep, lambda p: p.update(default=ANY))
        rc, out, err = self.w.check()
        self.assertEqual(rc, 1)
        self.assertIn("3 diagnostics (I0352, I0354, I0512)", err)
        self.assertNotIn("help", err)
        for word in ("vi ", "setfiles", "cp -a", "chown"):
            self.assertNotIn(word, err)

    def test_a_change_after_pzck_breaks_the_seal(self):
        for rel in ("etc/puzzle/hand/Containerfile", "etc/containers/registries.d/all.yaml"):
            self.assertEqual(self.w.codes(), [])
            with open(os.path.join(self.w.dep, rel), "a") as f:
                f.write("# x\n")
            self.assertIn("I0492", self.w.run("pzseal")[2], rel)

    def test_seal_releases_the_unpacking_directory_too(self):
        self.w.m.mounts["/var/tmp"] = dict(self.w.m.mounts["/var/lib/containers"])
        self.w.codes()
        self.w.m.calls.clear()
        self.assertEqual(self.w.run("pzseal")[1], "gg.\n")
        rel = [c for c in self.w.m.calls if c[0] == "umount"]
        self.assertEqual(rel, [["umount", "-R", self.w.T], ["umount", "/var/tmp"], ["umount", "-R", "/var/lib/containers"]])


class Parse(unittest.TestCase):
    def test_images_and_sources(self):
        images, sources = hand.read_uses(
            "# FROM no/comment\nFROM docker://ghcr.io/a/b:1 AS one\nFROM --platform=linux/amd64 quay.io/c/d\n"
            "COPY --from=one /x /y\nCOPY --from=0 /x /y\nCOPY --from=ghcr.io/e/f /x /y\nCOPY a b/ /dst/\n"
            'COPY ["sp ace", "/d"]\nRUN --mount=type=bind,from=ghcr.io/g/h,source=/,target=/m true\n'
            "# a comment that ends in a backslash \\\nFROM ghcr.io/i/j\n"
            "RUN <<EOT\nFROM not/this\nCOPY nor /this\nEOT\nFROM one\nCOPY --chmod=755 \\\n  c /d\n")
        self.assertEqual(images, ["ghcr.io/a/b:1", "quay.io/c/d", "ghcr.io/e/f", "ghcr.io/g/h", "ghcr.io/i/j"])
        self.assertEqual(sources, ["a", "b/", "sp ace", "c"])


    def test_a_here_string_is_not_a_heredoc(self):
        text = ('FROM quay.io/a/b\nRUN cat <<<"hi"\nRUN cat <<< x; echo $((1<<2)) "a <<y"\nCOPY a /a\n'
                'FROM ghcr.io/c/d\nRUN cat <<-"E" >/x\nFROM not/this\n\tE\nFROM ghcr.io/e/f\n')
        self.assertEqual(hand.read_uses(text), (["quay.io/a/b", "ghcr.io/c/d", "ghcr.io/e/f"], ["a"]))

    def test_arg_defaults_name_the_image(self):
        text = ('ARG V=43 R="quay.io/x"\nARG T=${V}-slim\nARG L=localhost/mine\nFROM $R/a:$V\nFROM $R/b:${T}\n'
                'FROM ${NONE:-quay.io/y}:1\nFROM $L AS m\nARG S=ghcr.io/s/s\nCOPY --from=$S /a /a\nFROM $S\nFROM quay.io/z:$NONE\n')
        self.assertEqual(hand.read_uses(text)[0], ["quay.io/x/a:43", "quay.io/x/b:43-slim", "quay.io/y:1", "ghcr.io/s/s",
                                                   "$S", "quay.io/z:$NONE"])


class Images:
    """podman, bootc and ostree for pzup."""

    def __init__(self):
        self.calls, self.fail, self.digest = [], set(), "sha256:" + "1" * 64
        self.built = "sha256:" + "b" * 64
        self.during = None
        self.staged = None
        self.image = None
        self.ref = "localhost/puzzleos-custom:current"

    def run(self, argv, **kw):
        a = list(argv)
        self.calls.append(a)
        R = pzhost.Result
        verb = a[1] if len(a) > 1 else ""
        if a[0].endswith("podman"):
            if verb == "build" and "build" not in self.fail:
                with open(a[a.index("--iidfile") + 1], "w") as f:
                    f.write(self.built)
                if self.during:
                    self.during()
            if verb in self.fail or (verb == "run" and "check" in self.fail):
                return R(1, "", "failed")
            if verb == "image" and a[2] == "mount":
                return R(0, self.image + "\n")
            if verb == "image" and a[2] == "inspect":
                f = a[a.index("--format") + 1]
                return R(0, (self.built if "puzzleos-custom" in a[-1] else self.digest) if "Digest" in f else "1000", "")
            return R(0)
        if a[0].endswith("bootc"):
            if verb == "status":
                d = {"spec": {"image": {"image": self.ref, "transport": "containers-storage"}}, "status": {}}
                if self.staged:
                    d["status"]["staged"] = {"image": {"imageDigest": self.staged, "image": {"image": self.ref}}}
                return R(0, json.dumps(d))
            self.staged = self.built
            return R(0)
        return R(1)

    def of(self, verb):
        return [c for c in self.calls if c[0].endswith("podman") and c[1] == verb]


class Up(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pzhand-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        os.chmod(self.tmp, 0o755)
        put(self.tmp, "etc/puzzle/hand/Containerfile", FILE)
        put(self.tmp, "etc/puzzle/hand/policy.json", "{}")
        for n in ("etc", "etc/puzzle", "etc/puzzle/hand"):
            os.chmod(os.path.join(self.tmp, n), 0o755)
        self.m = Images()
        self.m.image = os.path.join(self.tmp, "built")
        put(self.m.image, "usr/lib/modules/7.0.0-1.fc45.x86_64/vmlinuz", "k")

    def up(self, *argv, name="pzup"):
        h = pzhost.Host(runner=self.m, root=self.tmp, is_root=False, rootless=True, out=io.StringIO(), free=lambda p: 1 << 40)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = pzcli.main(name, list(argv), h)
        return rc, h.out.getvalue(), err.getvalue()

    def state(self):
        return json.loads(inst.read(os.path.join(self.tmp, "var/lib/puzzle/state.json")) or "{}")

    def untouched(self):
        self.assertFalse([c for c in self.m.of("tag")])
        self.assertFalse([c for c in self.m.calls if c[0].endswith("bootc") and c[1] in ("upgrade", "switch")])
        self.assertNotIn("hand", self.state())

    def test_a_second_run_says_so_and_touches_nothing(self):
        seen = []

        def second():
            self.m.during = None
            n = len(self.m.calls)
            for name, argv in (("pzup", []), ("pzmk", ["--yes"]), ("pzsw", []), ("pzback", []), ("pzdrop", ["x", "--yes"])):
                rc, out, err = self.up(*argv, name=name)
                seen.append((name, rc, "is working right now" in err, len(self.m.calls) - n))
        self.m.during = second
        self.assertEqual(self.up()[0], 0)
        self.assertEqual(seen, [(n, 1, True, 0) for n in ("pzup", "pzmk", "pzsw", "pzback", "pzdrop")])
        self.assertEqual(self.up()[0], 0)

    def test_checked_and_named_by_the_id_of_the_built_image(self):
        self.assertEqual(self.up()[0], 0)
        iid = "b" * 64
        self.assertEqual({c[4] for c in self.m.of("run")}, {iid})
        self.assertIn([iid, "localhost/puzzleos-custom:current"], [c[2:] for c in self.m.of("tag")])

    def test_no_id_no_switch(self):
        self.m.built = "nonsense"
        rc, out, err = self.up()
        self.assertEqual((rc, self.m.of("run")), (4, []), err)
        self.untouched()

    def test_a_base_that_cannot_be_named_is_not_a_success(self):
        put(self.tmp, "etc/puzzle/hand/Containerfile", "FROM quay.io/x:$NONE\n")
        rc, out, err = self.up()
        self.assertEqual((rc, self.m.of("build"), self.m.of("pull")), (4, [], []), err)
        self.assertIn("cannot tell which image quay.io/x:$NONE is", err)
        self.untouched()

    def test_an_arg_default_is_pulled_so_a_newer_base_is_seen(self):
        put(self.tmp, "etc/puzzle/hand/Containerfile", "ARG V=43\nFROM quay.io/x:$V\n")
        self.assertEqual(self.up()[0], 0)
        self.assertEqual([c[-1] for c in self.m.of("pull")], ["quay.io/x:43"])
        self.m.digest = "sha256:" + "2" * 64
        self.assertEqual(self.up("--check")[0], 10)

    def test_first_update_builds_from_the_containerfile_and_switches(self):
        rc, out, err = self.up()
        self.assertEqual(rc, 0, err)
        pulls = [c[-1] for c in self.m.of("pull")]
        self.assertEqual(pulls, [PUZZLE, UBLUE])
        build = self.m.of("build")[0]
        self.assertEqual(build[build.index("--file") + 1], self.tmp + "/etc/puzzle/hand/Containerfile")
        self.assertEqual(build[-1], self.tmp + "/etc/puzzle/hand")
        self.assertIn("localhost/puzzleos-custom:next", build)
        self.assertEqual(len(self.m.of("run")), len(hand.CHECKS))
        self.assertIn(["/usr/bin/bootc", "upgrade"], self.m.calls)
        self.assertIn(PUZZLE, self.state()["hand"]["lock"]["images"])

    def test_nothing_changed_then_a_file_or_a_base_changes(self):
        self.up()
        self.m.calls.clear()
        rc, out, err = self.up()
        self.assertEqual((rc, self.m.of("build")), (0, []), err)
        self.assertIn("nothing to do", out)
        self.assertEqual(self.up("--check")[0], 0)
        put(self.tmp, "etc/puzzle/hand/policy.json", "{ }")
        self.assertEqual(self.up("--check")[0], 10)
        self.assertEqual(self.m.of("build"), [])
        self.up()
        self.m.digest = "sha256:" + "2" * 64
        self.assertEqual(self.up("--check")[0], 10)

    def test_a_failed_build_leaves_everything(self):
        self.m.fail = {"build"}
        rc, out, err = self.up()
        self.assertEqual(rc, 4)
        self.assertIn("unchanged", err)
        self.untouched()

    def test_an_image_that_fails_its_checks_is_thrown_away(self):
        self.m.fail = {"check"}
        rc, out, err = self.up()
        self.assertEqual(rc, 4, err)
        self.assertIn(["/usr/bin/podman", "rmi", "--ignore", "localhost/puzzleos-custom:next"], self.m.calls)
        self.untouched()

    def test_an_image_the_policy_refuses(self):
        self.m.fail = {"pull"}
        self.assertEqual(self.up()[0], 4)
        self.assertEqual(self.m.of("build"), [])

    def test_refused_if_others_may_write(self):
        for rel in ("etc/puzzle/hand/Containerfile", "etc/puzzle/hand/policy.json", "etc/puzzle/hand", "etc/puzzle"):
            p = os.path.join(self.tmp, rel)
            was = os.stat(p).st_mode & 0o777
            os.chmod(p, was | 0o002)
            rc, out, err = self.up()
            self.assertEqual((rc, self.m.of("build"), self.m.of("pull")), (1, [], []), rel)
            self.assertIn("belong to root", err)
            os.chmod(p, was)

    def test_refused_if_the_containerfile_is_a_link(self):
        f = os.path.join(self.tmp, "etc/puzzle/hand/Containerfile")
        os.rename(f, f + ".real")
        os.symlink(f + ".real", f)
        self.assertEqual((self.up()[0], self.m.of("build")), (1, []))

    def test_refused_if_the_folder_is_a_link(self):
        d = os.path.join(self.tmp, "etc/puzzle/hand")
        os.rename(d, d + ".real")
        os.symlink(d + ".real", d)
        self.assertEqual((self.up()[0], self.m.of("build")), (1, []))

    def test_pzsw_does_not_put_a_recipe_in_its_place(self):
        rc, out, err = self.up(name="pzsw")
        self.assertEqual(rc, 1)
        self.assertIn("built by hand", err)

    def test_not_by_hand_after_going_back_to_the_official_image(self):
        self.m.ref = "ghcr.io/wasselnl77-hash/puzzleos:latest"
        rc, out, err = self.up()
        self.assertIn("not switched with pzsw", err)
        self.assertEqual(self.m.of("build"), [])

    def test_shown_as_by_hand(self):
        self.assertIn("this system: by hand", self.up(name="pzls")[1])
        self.m.calls.clear()
        h = pzhost.Host(runner=self.m, root=self.tmp, is_root=True, rootless=True, out=io.StringIO())
        from pzlib import cmds, puzzles
        old = puzzles.deployments
        puzzles.deployments = lambda host: [{"role": "booted", "ref": hand.REF, "transport": "containers-storage", "time": None,
                                             "pinned": False, "index": 0, "checksum": "x", "digest": None}]
        self.addCleanup(setattr, puzzles, "deployments", old)
        cmds.pzmenu(h, [])
        self.assertIn("by hand", h.out.getvalue())


if __name__ == "__main__":
    unittest.main()
