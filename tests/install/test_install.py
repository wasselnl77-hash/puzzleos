#!/usr/bin/env python3
"""Unit tests of the PuzzleOS console installer (engine, disk filter, input checks, secrets). No disk is touched:
every command goes to a fake runner. TEST_LIB=<dir containing puzzlelib> lets the negative control test mutated copies."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get("TEST_LIB") or os.path.join(HERE, "..", "..", "console_files", "usr", "lib", "puzzle")
sys.path.insert(0, LIB)
sys.dont_write_bytecode = True
from puzzlelib import cli, data, disks, engine, tui, validate, wifi  # noqa: E402

PW = "Sup3r-Geheim-Pass"
LPW = "Disk-Passphrase-77"


class Fake:
    def __init__(self):
        self.calls = []

    def run(self, step, on_line=None):
        self.calls.append(step)
        out = {"FS_UUID": "FSUUID-1", "LUKS_UUID": "LUKSUUID-2", "PWHASH": "$6$salt$HASHVALUE"}.get(step.capture, "")
        return 0, out


def cfg(**kw):
    base = dict(disk="/dev/vda", user="anna", password=PW, hostname="annas-pc", keymap="de", x11_layout="de",
                timezone="Europe/Berlin", locale="de_DE.UTF-8")
    base.update(kw)
    return engine.Config(**base)


def run(c):
    f = Fake()
    engine.run_plan(engine.build_plan(c), f)
    return f.calls


class PlanTest(unittest.TestCase):
    def test_exact_commands(self):
        argvs = [s.argv for s in run(cfg())]
        pm = ["podman"]
        T, P = "/mnt/puzzle-target", "/mnt/puzzle-top"
        exp = [
            ["test", "-d", "/sys/firmware/efi"],
            ["/usr/lib/puzzle/check-image.sh", "ghcr.io/wasselnl77-hash/puzzleos:latest", "signed"],
            ["lsblk", "-J", "-o", "NAME,PATH,TYPE,PARTUUID,PARTTYPE"],
            ["efibootmgr", "-v"],
            ["wipefs", "--all", "--force", "/dev/vda"],
            ["sgdisk", "--zap-all", "--clear", "--new=1:0:+600M", "--typecode=1:ef00", "--change-name=1:EFI",
             "--new=2:0:+2G", "--typecode=2:8300", "--change-name=2:boot", "--new=3:0:0", "--typecode=3:8300",
             "--change-name=3:root", "/dev/vda"],
            ["partprobe", "/dev/vda"],
            ["udevadm", "settle", "--timeout=30"],
            ["wipefs", "--all", "--force", "/dev/vda1", "/dev/vda2", "/dev/vda3"],
            ["mkfs.fat", "-F", "32", "-n", "EFI", "/dev/vda1"],
            ["mkfs.ext4", "-F", "-q", "-L", "boot", "/dev/vda2"],
            ["lsblk", "-J", "-o", "NAME,PATH,TYPE,PARTUUID,PARTTYPE"],
            ["efibootmgr", "-v"],
            ["mkfs.btrfs", "--force", "--label", "puzzleos", "/dev/vda3"],
            ["blkid", "-s", "UUID", "-o", "value", "/dev/vda3"],
            ["mkdir", "-p", P, T],
            ["mount", "-o", "compress=zstd:1", "/dev/vda3", P],
            ["btrfs", "subvolume", "create", P + "/root"],
            ["btrfs", "subvolume", "create", P + "/home"],
            ["btrfs", "subvolume", "create", P + "/_installtmp"],
            ["mount", "-o", "subvol=root,compress=zstd:1", "/dev/vda3", T],
            ["mkdir", "-p", T + "/boot"],
            ["mount", "/dev/vda2", T + "/boot"],
            ["mkdir", "-p", T + "/boot/efi"],
            ["mount", "/dev/vda1", T + "/boot/efi"],
            ["mkdir", "-p", P + "/_installtmp/containers", P + "/_installtmp/tmp", "/var/lib/containers"],
            ["mount", "--bind", P + "/_installtmp/containers", "/var/lib/containers"],
            pm + ["pull", "docker://ghcr.io/wasselnl77-hash/puzzleos:latest"],
            ["mount", "--bind", P + "/_installtmp/tmp", "/var/tmp"],
            pm + ["run", "--rm", "--privileged", "--pid=host", "--net=host", "--security-opt", "label=disable",
                  "-v", "/dev:/dev", "-v", "/var/lib/containers:/var/lib/containers", "-v", T + ":/target",
                  "ghcr.io/wasselnl77-hash/puzzleos:latest", "bootc", "install", "to-filesystem", "--target-imgref",
                  "ghcr.io/wasselnl77-hash/puzzleos:latest", "--enforce-container-sigpolicy", "--skip-finalize", "--root-mount-spec",
                  "UUID=FSUUID-1", "--karg", "rootflags=subvol=root,compress=zstd:1", "--karg", "vconsole.keymap=de", "--karg", "vconsole.xkb_layout=de",
                  "--bootloader", "none", "/target"],
            ["umount", "/var/tmp"],
            pm + ["run", "--rm", "--privileged", "--pid=host", "--net=host", "--security-opt", "label=disable",
                  "-v", "/dev:/dev", "-v", "/var/lib/containers:/var/lib/containers", "-v", T + ":/target",
                  "ghcr.io/wasselnl77-hash/puzzleos:latest", "bootupctl", "backend", "install", "--write-uuid", "/target"],
            ["/usr/lib/puzzle/beside", "loader"],
            ["mkdir", "-p", T + "/ostree/deploy/default/var/home"],
            ["mount", "-o", "subvol=home,compress=zstd:1", "/dev/vda3", T + "/ostree/deploy/default/var/home"],
            ["openssl", "passwd", "-6", "-stdin"],
            pm + ["run", "--rm", "-i", "--privileged", "--net=none", "--security-opt", "label=disable",
                  "-v", "/var/lib/containers:/var/lib/containers", "-v", T + ":/target",
                  "-v", "/usr/lib/puzzle/post-install.sh:/post-install.sh:ro", "ghcr.io/wasselnl77-hash/puzzleos:latest",
                  "/bin/sh", "/post-install.sh", "anna", "annas-pc", "de_DE.UTF-8", "de", "de", "-", "Europe/Berlin",
                  "FSUUID-1", "-"],
            ["sync"],
            ["umount", "/var/lib/containers"],
            ["btrfs", "subvolume", "delete", "--commit-after", P + "/_installtmp"],
            ["umount", "--recursive", T],
            ["umount", P],
            ["/usr/lib/puzzle/beside", "entry"],
        ]
        self.assertEqual(argvs, exp)

    def test_nvme_partition_names(self):
        self.assertEqual(engine.part("/dev/nvme0n1", 3), "/dev/nvme0n1p3")
        self.assertEqual(engine.part("/dev/sda", 1), "/dev/sda1")

    def test_luks(self):
        calls = run(cfg(luks=True, luks_passphrase=LPW))
        names = [" ".join(c.argv[:2]) for c in calls]
        self.assertIn("cryptsetup luksFormat", names)
        fmt = [c for c in calls if c.argv[:2] == ["cryptsetup", "luksFormat"]][0]
        self.assertIn("luks2", fmt.argv)
        self.assertEqual(fmt.stdin, LPW)
        self.assertIn("/dev/mapper/puzzleroot", [c.argv[-1] for c in calls if c.argv[:1] == ["mkfs.btrfs"]])
        boot = [c for c in calls if "to-filesystem" in c.argv][0]
        self.assertIn("rd.luks.uuid=LUKSUUID-2", boot.argv)
        self.assertEqual(calls[-2].argv, ["cryptsetup", "close", "puzzleroot"])

    def test_signature_enforced_for_official_image(self):
        boot = [c for c in run(cfg()) if "to-filesystem" in c.argv][0]
        self.assertIn("--enforce-container-sigpolicy", boot.argv)
        self.assertEqual(boot.argv[boot.argv.index("--target-imgref") + 1], engine.OFFICIAL_IMAGE)

    def test_custom_image_follows_itself(self):
        ref = "ghcr.io/wasselnl77-hash/puzzleos:testing-6606754"
        boot = [c for c in run(cfg(image=ref, custom_image=True)) if "to-filesystem" in c.argv][0]
        self.assertNotIn("--enforce-container-sigpolicy", boot.argv)
        self.assertEqual(boot.argv[boot.argv.index("--target-imgref") + 1], ref)

    def test_untagged_flag_cannot_redirect_updates(self):
        # an image other than the official one without custom_image=True must still end up following the official one
        boot = [c for c in run(cfg(image="ghcr.io/wasselnl77-hash/puzzleos:other")) if "to-filesystem" in c.argv][0]
        self.assertEqual(boot.argv[boot.argv.index("--target-imgref") + 1], engine.OFFICIAL_IMAGE)

    def test_image_is_stored_on_the_new_disk_not_in_ram(self):
        for s in run(cfg()):
            if "pull" in s.argv:
                self.assertEqual(s.env, {"TMPDIR": "/mnt/puzzle-top/_installtmp/tmp"})  # blobs unpack on the disk too
                self.assertNotIn("--root", s.argv)   # podman's own root, which is the bind mount of the scratch subvolume
        # the scratch place is created on the btrfs and removed afterwards
        argvs = [s.argv for s in run(cfg())]
        self.assertIn(["btrfs", "subvolume", "create", "/mnt/puzzle-top/_installtmp"], argvs)

    def test_layers_are_unpacked_on_the_new_disk_while_bootc_installs(self):
        argvs = [s.argv for s in run(cfg())]
        i = next(n for n, a in enumerate(argvs) if "to-filesystem" in a)
        self.assertEqual(argvs[i - 1], ["mount", "--bind", "/mnt/puzzle-top/_installtmp/tmp", "/var/tmp"])
        self.assertEqual(argvs[i + 1], ["umount", "/var/tmp"])

    def test_home_is_its_own_subvolume(self):
        calls = run(cfg())
        self.assertTrue(any(c.argv[:4] == ["btrfs", "subvolume", "create", "/mnt/puzzle-top/home"] for c in calls))
        self.assertTrue(any("subvol=home" in " ".join(c.argv) and c.argv[0] == "mount" for c in calls))
        sh = open(os.path.join(LIB, "post-install.sh")).read()
        self.assertIn("/var/home btrfs subvol=home", sh)

    def test_first_run_wizard_is_skipped(self):
        # found in the first VM boot: without this file Plasma asks for a new user although we made one
        self.assertIn('touch "$D/etc/plasma-setup-done"', open(os.path.join(LIB, "post-install.sh")).read())

    def test_placeholders_are_all_resolved(self):
        for s in run(cfg(luks=True, luks_passphrase=LPW)):
            self.assertNotIn("@", " ".join(s.argv))
            self.assertNotIn("@", s.stdin or "")


class SecretsTest(unittest.TestCase):
    def test_password_never_in_argv(self):
        for c in (cfg(), cfg(luks=True, luks_passphrase=LPW)):
            for s in run(c):
                for a in s.argv:
                    self.assertNotIn(PW, a)
                    self.assertNotIn(LPW, a)
                    self.assertNotIn("$6$salt", a)

    def test_password_only_on_stdin_of_secret_steps(self):
        calls = run(cfg(luks=True, luks_passphrase=LPW))
        with_stdin = [s for s in calls if s.stdin is not None and s.argv[0] != "/usr/lib/puzzle/beside"]
        self.assertEqual({s.stdin for s in calls if s.argv[0] == "/usr/lib/puzzle/beside"}, {'{"disk": "/dev/vda"}'})
        self.assertEqual(sorted(s.argv[0] for s in with_stdin), ["cryptsetup", "cryptsetup", "openssl", "podman"])
        for s in with_stdin:
            self.assertTrue(s.secret, s.argv)
        pod = [s for s in with_stdin if s.argv[0] == "podman"][0]
        self.assertEqual(pod.stdin, "anna:$6$salt$HASHVALUE\n")   # a hash, not the password
        self.assertNotIn(PW, pod.stdin)

    def test_real_runner_log_and_env(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "log")
            r = engine.RealRunner(log)
            rc, out = r.run(engine.Step("x", ["cat"], stdin=PW, secret=True))
            self.assertEqual((rc, out), (0, PW))     # the secret did reach the command
            r.run(engine.Step("y", ["sh", "-c", "env"]))
            r.run(engine.Step("z", ["echo", "hello"]))
            text = open(log).read()
            self.assertNotIn(PW, text)
            self.assertIn("hello", text)
            self.assertEqual(oct(os.stat(log).st_mode & 0o777), "0o600")
            _, env = r.run(engine.Step("e", ["sh", "-c", "env"]))
            self.assertNotIn("PASS", env.upper().replace("PASSWD", ""))

    def test_secret_env_not_inherited(self):
        os.environ["PUZZLE_TEST_SECRET"] = "leak-me"
        try:
            _, env = engine.RealRunner().run(engine.Step("e", ["sh", "-c", "env"]))
        finally:
            del os.environ["PUZZLE_TEST_SECRET"]
        self.assertNotIn("leak-me", env)

    def test_failure_tail_hides_secret_output(self):
        class Bad(Fake):
            def run(self, step, on_line=None):
                return (1, PW) if step.secret else (0, "")
        with self.assertRaises(engine.StepFailed) as cm:
            engine.run_plan([engine.Step("s", ["false"], stdin=PW, secret=True)], Bad())
        self.assertNotIn(PW, cm.exception.tail + str(cm.exception))

    def test_wifi_password_never_on_a_command_line(self):
        src = open(os.path.join(LIB, "puzzlelib", "wifi.py")).read()
        self.assertNotIn('"password"', src)
        kf = wifi.keyfile_text("Home", "pw123456", "WPA2", "wlan0")
        self.assertIn("psk=pw123456", kf)


class DownloadTest(unittest.TestCase):
    NET = ("Inter-|   Receive                                                |  Transmit\n"
           " face |bytes    packets errs\n    lo: 999 1 0\nwlan0: 1000 5 0\n  eth0:2000 5 0\n")

    def test_received_bytes_skip_loopback(self):
        self.assertEqual(engine.received_bytes(self.NET), 3000)

    def test_progress(self):
        d = engine.Download(3_500_000_000, 1000, 100.0)
        self.assertEqual(d.state(1000, 100.0)[0], 0.0)
        f, t = d.state(1000 + 1_750_000_000, 400.0)
        self.assertAlmostEqual(f, 0.5)
        self.assertEqual(t, "1.8 of 3.5 GB, about 5 minutes left")
        self.assertEqual(d.state(1000 + 9_000_000_000, 900.0), (0.99, "3.5 of 3.5 GB, unpacking"))
        self.assertEqual(engine.Download(0, 0, 0).state(2_000_000_000, 60), (0.0, "2.0 GB so far"))


class CopyingTest(unittest.TestCase):
    def test_counts_finished_layers(self):
        with tempfile.TemporaryDirectory() as d:
            c = engine.Copying(128, 0.0, 1000, os.path.join(d, "blob"))
            self.assertEqual(c.state(5), (0.0, "part 0 of 128"))     # the folder is not there yet
            os.makedirs(os.path.join(d, "blob", "sha256"))
            for i in range(64):
                open(os.path.join(d, "blob", "sha256", str(i)), "w").close()
            f, t = c.state(300, 5000)
            self.assertAlmostEqual(f, 0.3)
            self.assertEqual(t, "part 64 of 128, about 12 minutes left")
            for i in range(64, 130):
                open(os.path.join(d, "blob", "sha256", str(i)), "w").close()
            seen = [c.state(600 + i, 11000 + i * 1000)[0] for i in range(9)]
            self.assertEqual(seen, sorted(seen))                     # it goes on moving after the last layer
            self.assertAlmostEqual(seen[0], 0.6)
            self.assertAlmostEqual(seen[-1], 0.99)
            self.assertAlmostEqual(engine.Copying(1, 0, 0, d + "/blob").state(1, 0)[0], 0.6)   # no numbers from the disk

    def test_bar_never_goes_back_and_fits_the_time(self):
        for plan in (engine.build_plan(cfg()), engine.build_plan(cfg(luks_passphrase="Another-Pass-1"))):
            total, copy, load = sum(s.weight for s in plan), engine.W_COPY, engine.W_DOWNLOAD
            before = 0
            for s in plan:
                if s.weight == load:
                    self.assertLess(before / total, 0.06)            # the short steps are only a short piece
                if s.weight == copy:
                    self.assertGreater((before + copy) / total, 0.9)
                before += s.weight


class ProgressScreenTest(unittest.TestCase):
    """Really draws the install screen. It once took the bytes on the disk for the width of the window."""
    def draw(self, shared, written):
        lines, ui = [], tui.UI.__new__(tui.UI)
        win, worker = mock.Mock(), mock.Mock()
        win.addstr.side_effect = lambda y, x, text, *a: lines.append(text)
        ui.scr, ui.frame = mock.Mock(), lambda title, foot: (win, 22, 76)
        worker.is_alive.side_effect = [True, False]
        with mock.patch.object(engine, "written_bytes", return_value=written):
            ui.progress(shared, worker)
        for text in lines:
            self.assertLessEqual(len(text), 76 - 6, text[:90])
        return lines

    def test_every_part_fits(self):
        shared = {"stage": "Installing PuzzleOS", "frac": 0.4, "line": "x", "layers": 128, "disk": "/dev/x", "copy_share": 0.58}
        got = self.draw(shared, 100000)
        self.assertIn("part 0 of 128", got[2])
        self.assertTrue(got[1].endswith(" 40%"), got[1])
        self.assertIn("100%", self.draw(dict(shared, frac=1.7), 0)[1])
        self.draw({"stage": "Downloading PuzzleOS", "frac": 0.01, "size": 3 << 30, "download_share": 0.4}, 0)
        self.draw({"stage": "Starting", "line": "y" * 500}, 0)


class EscTest(unittest.TestCase):
    def test_esc_passes_a_step_that_asks_nothing(self):
        seen = []
        w = tui.Wizard(ScreenUI(), (engine.OFFICIAL_IMAGE, False), None, lambda: {"blockdevices": []})

        def step(name, *answers):
            answers = list(answers)

            def run():
                seen.append(name)
                a = answers.pop(0) if answers else None
                if a == "esc":
                    raise tui.Back()
                return a
            return run
        w.s_lang, w.s_welcome, w.s_keyboard = step("lang"), step("welcome"), step("keyboard", None, "esc")
        w.s_network = lambda: tui.SKIPPED
        w.s_disk = step("disk", "esc")
        w.s_encrypt = w.s_tz = w.s_account = w.s_summary = w.s_install = lambda: None
        w.run()
        self.assertEqual(seen, ["lang", "welcome", "keyboard", "disk", "keyboard", "welcome", "keyboard", "disk"])


class StallTest(unittest.TestCase):
    def runner(self, act):
        r = engine.RealRunner()
        r.activity, r.pause, r.poll = act, 0, 0.02
        return r

    def test_stalled_download_is_started_again_and_finishes(self):
        d = tempfile.mkdtemp()
        seen = []
        sh = "echo x >> %s/n; [ $(wc -l < %s/n) -ge 3 ] && echo done || exec sleep 30" % (d, d)
        rc, out = self.runner(lambda: 5).run(engine.Step("p", ["sh", "-c", sh], tries=6, stall=0.1), seen.append)
        self.assertEqual((rc, out), (0, "done"))
        self.assertEqual([s for s in seen if s.startswith("try-again")], ["try-again 2 6", "try-again 3 6"])

    def test_slow_but_moving_is_left_alone(self):
        n = iter(range(0, 10**12, 3_000_000))
        rc, out = self.runner(lambda: next(n)).run(engine.Step("p", ["sh", "-c", "sleep 0.6; echo ok"], tries=2, stall=0.1), None)
        self.assertEqual((rc, out), (0, "ok"))

    def test_gives_up_after_the_last_try(self):
        rc, _ = self.runner(lambda: 5).run(engine.Step("p", ["false"], tries=3, stall=5), None)
        self.assertNotEqual(rc, 0)

    def test_only_the_download_is_repeated(self):
        self.assertEqual([s.argv[1] for s in engine.build_plan(cfg()) if s.tries > 1 or s.stall], ["pull"])


class OrderTest(unittest.TestCase):
    def test_language_suggests_but_never_overrides(self):
        for lab, loc, kb, tz in data.LANGUAGES:
            self.assertLess(kb, len(data.KEYBOARDS))
            region, _, city = tz.partition("/")
            self.assertIn(city, data.time_zones().get(region, [city]))

    def test_offered_disks_are_accepted_by_the_engine(self):
        for n in ("sda", "nvme0n1", "pmem0", "nbd0", "mmcblk0boot0"):
            d = {"name": n, "path": "/dev/" + n, "type": "disk", "size": 99 << 30}
            if disks.refusal(d) is None:
                validate.check_disk_path(d["path"])

    def test_keyboard_comes_before_every_password(self):
        src = open(os.path.join(LIB, "puzzlelib", "tui.py")).read()
        steps = src[src.index("steps = ["):]
        pos = {n: steps.index('("%s"' % n) for n in ("keyboard", "network", "encrypt", "account")}
        self.assertEqual(min(pos, key=pos.get), "keyboard")


class FailureTest(unittest.TestCase):
    def test_nothing_is_erased_if_the_image_cannot_be_installed(self):
        class Offline(Fake):
            def run(self, step, on_line=None):
                super().run(step)
                return (1, "PuzzleOS could not be reached") if "check-image" in step.argv[0] else (0, "x")
        for c in (cfg(), cfg(luks=True, luks_passphrase=LPW), cfg(image="ghcr.io/x/y:testing", custom_image=True)):
            f = Offline()
            with self.assertRaises(engine.StepFailed):
                engine.run_plan(engine.build_plan(c), f)
            self.assertEqual(len(f.calls), 2)

    def test_signature_is_asked_for_only_for_the_official_image(self):
        self.assertEqual(run(cfg())[1].argv[-1], "signed")
        self.assertEqual(run(cfg(image="ghcr.io/x/y:testing", custom_image=True))[1].argv[-1], "any")

    def test_cleanup_lets_go_of_the_disk(self):
        f = Fake()
        engine.cleanup(cfg(luks=True, luks_passphrase=LPW), f)
        self.assertEqual([c.argv for c in f.calls], [
            ["umount", "/var/tmp"], ["umount", engine.LIBCONT], ["umount", "--recursive", engine.TARGET], ["umount", "--recursive", engine.TOP],
            ["cryptsetup", "close", engine.MAPPER]])

    def test_old_headers_on_the_new_partitions_are_wiped_before_formatting(self):
        argvs = [s.argv for s in run(cfg(disk="/dev/nvme0n1"))]
        wipe = argvs.index(["wipefs", "--all", "--force", "/dev/nvme0n1p1", "/dev/nvme0n1p2", "/dev/nvme0n1p3"])
        self.assertLess(next(n for n, a in enumerate(argvs) if a[0] == "sgdisk"), wipe)
        self.assertLess(wipe, min(n for n, a in enumerate(argvs) if a[0].startswith("mkfs")))

    def test_the_disk_is_compared_only_before_the_first_write(self):
        seen = []
        f = Fake()
        engine.run_plan(engine.build_plan(cfg()), f, unchanged=lambda: not seen.append(len(f.calls)))
        self.assertEqual(seen, [4])   # after the checks and the two reads, before anything is wiped

    def test_fatal_step_stops_the_plan(self):
        class FailOnPull(Fake):
            def run(self, step, on_line=None):
                super().run(step)
                return (1, "boom") if "pull" in step.argv else (0, "x")
        f = FailOnPull()
        with self.assertRaises(engine.StepFailed):
            engine.run_plan(engine.build_plan(cfg()), f)
        self.assertFalse(any("to-filesystem" in c.argv for c in f.calls))

    def test_non_fatal_step_continues(self):
        class FailPartprobe(Fake):
            def run(self, step, on_line=None):
                super().run(step)
                return (1, "") if step.argv[0] == "partprobe" else (0, "u")
        f = FailPartprobe()
        engine.run_plan(engine.build_plan(cfg()), f)
        self.assertEqual(f.calls[-1].argv, ["/usr/lib/puzzle/beside", "entry"])


def disk(name, size_gb=100, **kw):
    d = {"name": name, "path": "/dev/" + name, "size": size_gb * 10 ** 9, "type": "disk", "ro": False, "model": "M", "vendor": "V",
         "mountpoints": [None], "children": []}
    d.update(kw)
    return d


ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
DATA = "0fc63daf-8483-4772-8e79-3d69d8477de4"


def guid(n):
    return "%08x-1111-2222-3333-444444444444" % n


def lsblk(disks):
    """disks: {"/dev/sda": [(partition id, type), ..]}; every partition is labelled alike"""
    out = []
    for path, parts in disks.items():
        kids = [{"name": path[5:] + str(n), "path": "%s%s%d" % (path, "p" if path[-1].isdigit() else "", n),
                 "type": "part", "partuuid": ident, "parttype": kind} for n, (ident, kind) in enumerate(parts, 1)]
        out.append({"name": path[5:], "path": path, "type": "disk", "partuuid": None, "parttype": None, "children": kids})
    return json.dumps({"blockdevices": out})


def on(ident, number=1, file="\\EFI\\fedora\\shimx64.efi"):
    return "HD(%d,GPT,%s,0x800,0x12c000)/%s" % (number, ident, file)


class Machine(Fake):
    """A computer with disks and a firmware: lsblk and efibootmgr answer, sgdisk gives the disk new partitions."""

    def __init__(self, disks, nvram, target="/dev/sda", current="0009"):
        super().__init__()
        self.disks, self.nvram, self.target, self.current = dict(disks), dict(nvram), target, current
        self.nvram.setdefault("0009", ("USB stick", "PciRoot(0x0)/Pci(0x14,0x0)/USB(1,0)"))
        self.fail, self.text, self.after_erase = {}, {}, None
        self.erased = False

    def listing(self):
        lines = ["BootCurrent: %s" % self.current, "Timeout: 1 seconds", "BootOrder: " + ",".join(sorted(self.nvram))]
        for number, (label, path) in sorted(self.nvram.items()):
            lines += ["Boot%s* %s\t%s" % (number, label, path), "      dp: 04 01 2a 00 / 7f ff 04 00"]
        return "\n".join(lines + ["version 18"])

    def run(self, step, on_line=None):
        rc, out = super().run(step, on_line)
        a = step.argv
        when = "after" if self.erased else "before"
        if a[0] == "lsblk":
            return self.fail.get(("lsblk", when), 0), self.text.get(("lsblk", when), lsblk(self.disks))
        if a == ["efibootmgr", "-v"]:
            return self.fail.get(("list", when), 0), self.text.get(("list", when), self.listing())
        if a[:3] == ["efibootmgr", "--delete-bootnum", "--bootnum"]:
            if "delete" in self.fail:
                return 1, "Could not delete variable"
            del self.nvram[a[3]]
        if a[0] == "sgdisk":
            self.erased = True
            self.disks[self.target] = [(guid(901), ESP), (guid(902), DATA), (guid(903), DATA)]
            if self.after_erase:
                self.after_erase()
        if a[:2] == ["/usr/lib/puzzle/beside", "entry"]:
            self.nvram["000F"] = ("PuzzleOS", on(guid(901)))
        return rc, out


class StartListTest(unittest.TestCase):
    """Entries of the erased disk go; 0.4 removed those of other systems too, so every doubt keeps an entry."""
    OLD = [(guid(1), ESP), (guid(2), DATA)]
    OTHER = [(guid(11), ESP), (guid(12), DATA)]

    def machine(self, disks=None, nvram=None, **kw):
        if nvram is None:
            nvram = {"0000": ("Windows Boot Manager", on(guid(11), file="\\EFI\\Microsoft\\Boot\\bootmgfw.efi57494e444f5753")),
                     "0001": ("PuzzleOS", on(guid(1))), "0002": ("Fedora", on(guid(11))), "0003": ("PuzzleOS", on(guid(1)))}
        return Machine(disks or {"/dev/sda": list(self.OLD), "/dev/sdb": list(self.OTHER)}, nvram, **kw)

    def install(self, m, disk="/dev/sda", **kw):
        engine.run_plan(engine.build_plan(cfg(disk=disk, **kw)), m)
        return sorted(m.nvram)

    def deleted(self, m):
        return [c.argv[3] for c in m.calls if c.argv[:2] == ["efibootmgr", "--delete-bootnum"]]

    ALL = ["0000", "0001", "0002", "0003", "0009", "000F"]

    def test_the_entries_of_the_erased_disk_go_and_no_others(self):
        m = self.machine()
        self.assertEqual(self.install(m), ["0000", "0002", "0009", "000F"])
        self.assertEqual(self.deleted(m), ["0001", "0003"])

    def test_read_before_erasing_removed_after_before_the_new_one(self):
        m = self.machine()
        self.install(m)
        names = [c.argv[0] for c in m.calls]
        self.assertLess(names.index("lsblk"), names.index("wipefs"))
        self.assertLess(names.index("efibootmgr"), names.index("wipefs"))
        args = [c.argv[:2] for c in m.calls]
        self.assertLess(args.index(["efibootmgr", "--delete-bootnum"]), args.index(["/usr/lib/puzzle/beside", "entry"]))
        self.assertGreater(args.index(["efibootmgr", "--delete-bootnum"]), [c.argv[0] for c in m.calls].index("mkfs.fat"))

    def test_nvme_names(self):
        m = self.machine({"/dev/nvme0n1": list(self.OLD), "/dev/sdb": list(self.OTHER)}, target="/dev/nvme0n1")
        self.assertEqual(self.install(m, "/dev/nvme0n1"), ["0000", "0002", "0009", "000F"])

    def test_windows_on_the_erased_disk_is_gone_with_it(self):
        m = self.machine(target="/dev/sdb")
        self.assertEqual(self.install(m, "/dev/sdb"), ["0001", "0003", "0009", "000F"])

    def test_two_disks_with_the_same_labels(self):
        label = "PuzzleOS"
        m = self.machine(nvram={"0001": (label, on(guid(1))), "0002": (label, on(guid(11)))})
        self.assertEqual(self.install(m), ["0002", "0009", "000F"])

    def keeps_all(self, m, what):
        self.install(m)
        self.assertEqual((self.deleted(m), sorted(m.nvram)), ([], self.ALL), what)
        self.assertEqual(m.calls[-1].argv[:2], ["/usr/lib/puzzle/beside", "entry"], what)

    def test_a_copied_disk_has_the_same_ids(self):
        self.keeps_all(self.machine({"/dev/sda": list(self.OLD), "/dev/sdb": list(self.OLD)}), "copy")

    def test_a_usb_stick_with_the_same_id(self):
        self.keeps_all(self.machine({"/dev/sda": list(self.OLD), "/dev/sdb": list(self.OTHER), "/dev/sdc": [(guid(1), DATA)]}), "stick")

    def test_the_copy_is_plugged_in_during_the_install(self):
        m = self.machine()
        m.after_erase = lambda: m.disks.update({"/dev/sdc": list(self.OLD)})
        self.keeps_all(m, "plugged in")

    def test_the_copy_is_unplugged_during_the_install(self):
        m = self.machine({"/dev/sda": list(self.OLD), "/dev/sdb": list(self.OTHER), "/dev/sdc": list(self.OLD)})
        m.after_erase = lambda: m.disks.pop("/dev/sdc")
        self.keeps_all(m, "unplugged")

    def test_another_disk_unplugged_during_the_install(self):
        m = self.machine()
        m.after_erase = lambda: m.disks.pop("/dev/sdb")
        self.install(m)
        self.assertEqual(self.deleted(m), ["0001", "0003"])

    def test_missing_id(self):
        for ident in (None, "", "1234abcd-01"):
            self.keeps_all(self.machine({"/dev/sda": [(ident, ESP), (guid(2), DATA)], "/dev/sdb": list(self.OTHER)}), ident)

    def test_not_an_efi_partition(self):
        self.keeps_all(self.machine({"/dev/sda": [(guid(1), DATA)], "/dev/sdb": list(self.OTHER)}), "data partition")

    def test_unreadable_output_keeps_everything(self):
        good = self.machine().listing()
        for key, text in ((("lsblk", "before"), ""), (("lsblk", "before"), "lsblk: warning\n{}"), (("lsblk", "before"), "[1]"),
                          (("lsblk", "before"), '{"blockdevices": [1]}'), (("lsblk", "after"), "nonsense"),
                          (("lsblk", "after"), '{"blockdevices": []}'), (("list", "before"), "EFI variables are not supported"),
                          (("list", "after"), "\x00\ufffd garbage"), (("list", "after"), good.replace("BootCurrent", "Boot?")),
                          (("list", "before"), good.replace("\t", " ")), (("list", "after"), good.replace("\t", " ")),
                          (("lsblk", "after"), lsblk({"/dev/sdb": self.OTHER}))):
            m = self.machine()
            m.text[key] = text
            self.keeps_all(m, (key, text[:30]))

    def test_a_failed_command_is_not_believed(self):
        for key in (("lsblk", "before"), ("lsblk", "after"), ("list", "before"), ("list", "after")):
            m = self.machine()
            m.fail[key] = 1          # with output that would otherwise do
            self.keeps_all(m, key)

    def test_without_uefi_nothing_is_read_or_removed(self):
        class NoUefi(Machine):
            def run(self, step, on_line=None):
                super().run(step, on_line)
                return (1, "") if step.argv == engine.CHECK_UEFI else (0, "")
        m = NoUefi({"/dev/sda": list(self.OLD)}, {"0001": ("PuzzleOS", on(guid(1)))})
        with self.assertRaises(engine.StepFailed):
            self.install(m)
        self.assertEqual([c.argv for c in m.calls], [engine.CHECK_UEFI])

    def test_unusual_entries_stay(self):
        for path in ("PciRoot(0x0)/Pci(0x2,0x2)/NVMe(0x1)/" + on(guid(1))[:-len("/\\EFI\\fedora\\shimx64.efi")],
                     "PciRoot(0x0)/Pci(0x2,0x2)/" + on(guid(1)),           # the firmware's own long form
                     on(guid(1), number=2),                                  # not that partition's number
                     on(guid(1)).split("/")[0],                              # no file
                     on(guid(1)).replace("GPT," + guid(1), "MBR,0x1234abcd"),
                     on(guid(11)) + "," + on(guid(1)),
                     on(guid(1)) + "\t" + on(guid(11)),                       # a label with a tab in it
                     "VenHw(99e275e7)", ""):
            m = self.machine(nvram={"0001": ("x", path)})
            self.install(m)
            self.assertEqual(self.deleted(m), [], path)

    def test_a_number_listed_twice_stays(self):
        m = self.machine(nvram={"0001": ("x", on(guid(1)))})
        m.text[("list", "after")] = m.text[("list", "before")] = m.listing() + "\nBoot0001* other\t" + on(guid(1))
        self.install(m)
        self.assertEqual(self.deleted(m), [])

    def test_the_other_forms_of_the_same_entry(self):
        for path in (on(guid(1).upper()), on(guid(1), file="File(\\EFI\\x.efi)")):
            m = self.machine(nvram={"0001": ("x", path)})
            self.install(m)
            self.assertEqual(self.deleted(m), ["0001"], path)

    def test_a_number_that_changed_hands_stays(self):
        m = self.machine()
        m.after_erase = lambda: m.nvram.update({"0001": ("Other system", on(guid(1)))})
        self.install(m)
        self.assertEqual(self.deleted(m), ["0003"])

    def test_the_entry_this_computer_started_from_stays(self):
        m = self.machine(current="0001")
        self.install(m)
        self.assertEqual(self.deleted(m), ["0003"])

    def test_a_refused_removal_does_not_stop_the_install(self):
        m = self.machine()
        m.fail["delete"] = True
        self.assertEqual(self.install(m), self.ALL)
        self.assertEqual(m.calls[-1].argv[:2], ["/usr/lib/puzzle/beside", "entry"])


class ScreenUI:
    def __init__(self):
        self.seen = []

    def message(self, title, text, footer="", back=False, warn=False):
        self.seen.append((title, text))

    def progress(self, shared, worker):
        worker.join()


class InstallScreenTest(unittest.TestCase):
    def install(self, now=None, fail=None):
        chosen = disk("vda", 100, serial="A")
        ran, ui = [], ScreenUI()

        class R:
            def run(self, step, on_line=None):
                ran.append(step.argv)
                return (1, "no room") if fail and step.argv[:len(fail)] == fail else (0, "x")
        w = tui.Wizard(ui, (engine.OFFICIAL_IMAGE, False), R, lambda: {"blockdevices": [now or chosen]})
        w.a.update(disk=disks.installable_disks({"blockdevices": [chosen]})[0], user="anna", pw=PW, host="box")
        try:
            w.s_install()
            code = None
        except SystemExit as e:
            code = e.code
        return ran, ui.seen[0], code

    def test_the_same_disk_is_installed(self):
        ran, seen, _ = self.install()
        self.assertEqual(seen[0], "PuzzleOS is installed")
        self.assertEqual(ran[-1], ["/usr/lib/puzzle/beside", "entry"])

    def test_nothing_is_written_to_a_disk_that_changed(self):
        for now in (disk("vda", 200, serial="A"), disk("vda", 100, serial="B"), disk("vdb", 100, serial="A"),
                    disk("vda", 100, serial="A", children=[{"name": "vda1", "type": "part", "fstype": "ntfs"}])):
            ran, seen, code = self.install(now=now)
            self.assertEqual((seen[0], code), ("Nothing was installed", 1))
            self.assertIn("not as it was", seen[1])
            self.assertEqual([a[0] for a in ran if a[0] not in ("umount", "cryptsetup")],
                             ["test", "/usr/lib/puzzle/check-image.sh", "lsblk", "efibootmgr"])

    def test_a_computer_without_uefi_is_left_alone(self):
        ran, seen, code = self.install(fail=["test", "-d"])
        self.assertEqual((seen[0], code), ("Nothing was installed", 1))
        self.assertIn("UEFI", seen[1])
        self.assertNotIn("wipefs", [a[0] for a in ran])

    def test_a_refused_start_entry_is_told_as_what_it_is(self):
        ran, seen, code = self.install(fail=["/usr/lib/puzzle/beside", "entry"])
        self.assertEqual((seen[0], code), ("Installed, without a start entry", 0))
        self.assertIn("no room", seen[1])
        self.assertIn("Type: reboot\nTake the USB stick out", seen[1])  # pulled first, reboot cannot be read

    def test_a_missing_boot_file_is_a_broken_install(self):
        ran, seen, code = self.install(fail=["/usr/lib/puzzle/beside", "loader"])
        self.assertEqual((seen[0], code), ("The installation stopped", 1))
        self.assertNotIn(["/usr/lib/puzzle/beside", "entry"], ran)


class DiskTest(unittest.TestCase):
    def names(self, devs):
        return [d["name"] for d in disks.installable_disks({"blockdevices": devs})]

    def test_filter(self):
        stick = disk("sda", 16, children=[
            {"name": "sda1", "type": "part", "size": 3 * 10 ** 9, "fstype": "iso9660", "label": "PuzzleOS-Console",
             "mountpoints": ["/run/initramfs/live"]},
            {"name": "sda2", "type": "part", "size": 10 ** 7, "fstype": "vfat", "mountpoints": [None]}])
        stick_unmounted_but_iso = disk("sdb", 16, children=[{"name": "sdb1", "type": "part", "fstype": "iso9660", "mountpoints": [None]}])
        ventoy = disk("sdc", 64, children=[{"name": "sdc1", "type": "part", "fstype": "exfat", "label": "Ventoy",
                                            "mountpoints": [None], "children": [{"name": "dm-0", "type": "dm", "mountpoints": ["/run/initramfs/live"]}]}])
        plain_stick = disk("sdg", 16, children=[{"name": "sdg1", "type": "part", "fstype": "ext4", "label": "x",
                                                 "mountpoints": ["/run/initramfs/live"]}])
        weird_loop = disk("xyz9", 50, type="loop")
        devs = [plain_stick, weird_loop, stick, stick_unmounted_but_iso, ventoy, disk("nvme0n1", 512), disk("loop0", type="loop"),
                disk("zram0"), disk("sr0", type="rom"), disk("sdd", 8), disk("sde", 200, ro=True),
                disk("sdf", 200, children=[{"name": "sdf1", "type": "part", "mountpoints": ["/run/media/x"]}]),
                disk("vda", 30)]
        self.assertEqual(self.names(devs), ["nvme0n1", "vda"])
        self.assertIn("stick", disks.refusal(plain_stick))

    def test_refusal_reasons(self):
        self.assertIn("stick", disks.refusal(disk("sda", children=[{"name": "sda1", "fstype": "iso9660", "mountpoints": [None]}])))
        self.assertIn("too small", disks.refusal(disk("sdd", 8)))
        self.assertIn("in use", disks.refusal(disk("sdf", children=[{"name": "sdf1", "mountpoints": ["/mnt/x"]}])))

    def test_contents_listed(self):
        d = disk("nvme0n1", 512, children=[{"name": "nvme0n1p1", "type": "part", "size": 512 * 10 ** 6, "fstype": "ntfs", "label": "Windows"}])
        c = disks.describe(d)["content"]
        self.assertIn("ntfs", c[0])
        self.assertIn("Windows", c[0])
        self.assertEqual(disks.describe(disk("vda"))["content"], ["empty (no partitions)"])

    def test_a_file_system_on_the_whole_disk_is_not_called_empty(self):
        self.assertEqual(disks.contents(disk("sdb", fstype="ext4", label="photos")), ["the whole disk holds ext4  'photos'"])
        self.assertEqual(disks.contents(disk("sdb", fstype="crypto_LUKS")), ["the whole disk holds crypto_LUKS"])

    def test_the_identity_of_a_disk_is_asked_for(self):
        for col in ("SERIAL", "WWN", "PTUUID", "FSTYPE"):
            self.assertIn(col, disks.LSBLK_COLS.split(","))

    def test_engine_refuses_partitions_and_odd_paths(self):
        for bad in ("/dev/sda1", "/dev/nvme0n1p2", "/run/media/x/disk", "/dev/sda; rm -rf /", "sda", "/dev/../dev/sda", "/dev/loop0"):
            with self.assertRaises(validate.InputError, msg=bad):
                engine.build_plan(cfg(disk=bad))
        for ok in ("/dev/sda", "/dev/nvme0n1", "/dev/vda", "/dev/mmcblk0"):
            engine.build_plan(cfg(disk=ok))


class ValidateTest(unittest.TestCase):
    def test_user_names(self):
        for ok in ("anna", "a", "_x", "tom-2", "u" * 32):
            validate.check_user_name(ok)
        for bad in ("", "Anna", "1abc", "a b", "a:b", "a/b", "-x", "root", "wheel", "u" * 33, "ann\na", "an$a", "ä"):
            with self.assertRaises(validate.InputError, msg=repr(bad)):
                validate.check_user_name(bad)

    def test_host_names(self):
        for ok in ("puzzleos", "a", "annas-pc", "pc1", "a" * 63):
            validate.check_host_name(ok)
        for bad in ("", "-a", "a-", "A", "a_b", "a.b", "a b", "a" * 64, "a\nb", "pc;reboot"):
            with self.assertRaises(validate.InputError, msg=repr(bad)):
                validate.check_host_name(bad)

    def test_passwords(self):
        validate.check_password("abcd")
        validate.check_password("with space and : colon")
        for bad in ("", "abc", "abcd\nefgh", "abcd\0"):
            with self.assertRaises(validate.InputError):
                validate.check_password(bad)

    def test_other_inputs(self):
        validate.check_time_zone("Europe/Berlin")
        validate.check_time_zone("America/Argentina/Buenos_Aires")
        for bad in ("../etc/passwd", "Europe/../x", "", "a b", "Europe/Berlin;x", "/etc/passwd"):
            with self.assertRaises(validate.InputError, msg=bad):
                validate.check_time_zone(bad)
        validate.check_locale("de_DE.UTF-8")
        for bad in ("de_DE", "de_DE.UTF-8; x", "../x"):
            with self.assertRaises(validate.InputError):
                validate.check_locale(bad)
        for bad in ("-evil", "has space", "a;b", "", "UPPER/x:t", "ghcr.io/x/y:ta g"):
            with self.assertRaises(validate.InputError, msg=bad):
                validate.check_image_ref(bad)
        validate.check_image_ref("ghcr.io/wasselnl77-hash/puzzleos:testing-6606754")

    def test_every_keyboard_and_language_is_valid(self):
        for label, km, xl, xv in data.KEYBOARDS:
            validate.check_keymap(km)
            validate.check_x11(xl, xv)
        for label, loc, kb, tz in data.LANGUAGES:
            validate.check_locale(loc)
            validate.check_time_zone(tz)
            self.assertLess(kb, len(data.KEYBOARDS))
        self.assertEqual(data.KEYBOARDS[0][0], "German (QWERTZ)")  # easy pick: first in the list

    def test_wifi_parse(self):
        txt = "Home\\:Net:80:WPA2\nHome\\:Net:50:WPA2\n:30:\nCafe:90:--\n"
        n = wifi.parse_networks(txt)
        self.assertEqual([x["ssid"] for x in n], ["Cafe", "Home:Net"])
        self.assertEqual(n[1]["signal"], 80)


class PolicyTest(unittest.TestCase):
    def test_policy_check(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "policy.json")
            img = engine.OFFICIAL_IMAGE
            json.dump({"default": [{"type": "reject"}]}, open(p, "w"))
            self.assertFalse(cli.policy_requires_signature(img, p))
            json.dump({"default": [{"type": "reject"}], "transports": {"docker": {
                img: [{"type": "sigstoreSigned", "keyPath": "/k"}]}}}, open(p, "w"))
            self.assertTrue(cli.policy_requires_signature(img, p))
            json.dump({"transports": {"docker": {img: [{"type": "insecureAcceptAnything"}]}}}, open(p, "w"))
            self.assertFalse(cli.policy_requires_signature(img, p))
            self.assertFalse(cli.policy_requires_signature(img, os.path.join(d, "missing")))

    @unittest.skipUnless(shutil.which("jq"), "jq not installed")
    def test_repo_jq_rule_gives_a_policy_we_accept(self):
        root = os.path.join(HERE, "..", "..")
        with tempfile.TemporaryDirectory() as d:
            base = os.path.join(d, "base.json")
            json.dump({"default": [{"type": "reject"}], "transports": {"docker": {"": [{"type": "insecureAcceptAnything"}]}}}, open(base, "w"))
            out = subprocess.run(["jq", "--arg", "s", "ghcr.io/wasselnl77-hash/puzzleos", "--arg", "k", "/k.pub", "-f",
                                  os.path.join(root, "build_files", "signing-policy.jq"), base], stdout=subprocess.PIPE, check=True).stdout
            p = os.path.join(d, "p.json")
            open(p, "wb").write(out)
            self.assertTrue(cli.policy_requires_signature(engine.OFFICIAL_IMAGE, p))

    def test_the_restart_needs_no_program_from_the_pulled_stick(self):
        with mock.patch.object(cli.ctypes, "CDLL") as libc, mock.patch.object(cli.os, "sync") as sync, \
                mock.patch.object(cli.subprocess, "run") as run_, mock.patch.object(cli.subprocess, "Popen") as popen:
            restart = cli.restarter()
            libc.return_value.mlockall.assert_called_once_with(1)   # in memory before the stick goes
            libc.return_value.reboot.assert_not_called()
            libc.return_value.reboot.side_effect = SystemExit   # the real one does not come back
            self.assertRaises(SystemExit, restart)
            sync.assert_called_once_with()
            libc.return_value.reboot.assert_called_once_with(0x01234567)
            run_.assert_not_called()
            popen.assert_not_called()
            libc.return_value.reboot.side_effect = None
            restart()
            run_.assert_called_once_with(["systemctl", "reboot"])   # the kernel refused

    def test_post_install_script_syntax(self):
        subprocess.run(["sh", "-n", os.path.join(LIB, "post-install.sh")], check=True)

    def test_install_without_args_lists_the_manual_steps(self):
        import io
        import contextlib
        b = io.StringIO()
        with contextlib.redirect_stdout(b):
            self.assertEqual(cli.cmd_install([]), 0)
        self.assertIn("nothing is done for you", b.getvalue())
        self.assertIn("pzseal", b.getvalue())
        self.assertIn("puzzle install base", b.getvalue())

    def typed(self, data, **kw):
        keys, win, shown = list(data.encode()), mock.Mock(), []
        win.addstr.side_effect = lambda y, x, t, *a: shown.append(t)
        ui = tui.UI.__new__(tui.UI)
        ui.scr, ui.color, ui.step_text = mock.Mock(), False, ""
        ui.scr.getch.side_effect = lambda: keys.pop(0)
        ui.frame = lambda t, f: (win, 22, 76)
        return ui.text("t", "p", **kw), shown

    def test_a_password_never_loses_a_key_silently(self):
        got, shown = self.typed("l\u00e4ztest12\nlaeztest12\n", secret=True)
        self.assertEqual(got, "laeztest12")          # the first Enter took nothing
        self.assertTrue(any("nothing was taken" in x for x in shown))
        self.assertEqual(self.typed("\u00e4\x15abc\n", secret=True)[0], "abc")   # ctrl-u starts over
        self.assertEqual(self.typed("abc\n", secret=True)[0], "abc")


if __name__ == "__main__":
    unittest.main(verbosity=1)
