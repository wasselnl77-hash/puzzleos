#!/usr/bin/env python3
"""Tests of the manual installation (pzdd, pzroot, pzkey, pzarg, pzck, pzseal, lsdk, wlctl and the diagnostics). No disk is
touched: a directory plays the target and the console, a fake runner plays the programs. TEST_LIB=<dir with puzzlelib>
lets negative-control.sh test mutated copies. SPDX-License-Identifier: Apache-2.0"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LIB = os.environ.get("TEST_LIB") or os.path.join(ROOT, "console_files", "usr", "lib", "puzzle")
PZ = os.path.join(ROOT, "system_files", "usr", "lib", "puzzle", "pz")
sys.path.insert(0, PZ)
sys.path.insert(0, LIB)
sys.dont_write_bytecode = True
from puzzlelib import disks, icodes, inst  # noqa: E402

inst.PZ_LIB = PZ
from pzlib import recipe as R  # noqa: E402

KEY = open(os.path.join(ROOT, "system_files/etc/pki/containers/puzzleos.pub")).read()
FP = inst.fingerprint(KEY)
FS, LUKS, ROOTDEV = "11111111-2222-3333-4444-555555555555", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "/dev/mapper/root"
CSUM, BOOTC = "c" * 64, "b" * 64
RECIPE = "recipe 1\ndesktop tiny\nshell bash\n"
RDIGEST = R.digest(R.parse(RECIPE.encode()))
GOOD_OPTS = "root=UUID=%s rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=%s ostree=/ostree/boot.1/default/%s/0" % (FS, LUKS, BOOTC)
EFI = "BootCurrent: 0001\nBoot0001* PuzzleOS\tHD(1,GPT,abcd1234-0000-0000-0000-000000000000,0x800,0x12c000)/File(\\EFI\\fedora\\shimx64.efi)\n"


class Machine:
    """Plays every program. `table` maps an argv prefix to (rc, output); the longest prefix wins. Records all calls."""

    def __init__(self):
        self.calls = []
        self.table = {}
        self.mounts = {}

    def run(self, step, on_line=None):
        self.calls.append(list(step.argv))
        a = step.argv
        if a[:2] == ["findmnt", "-J"]:
            m = self.mounts.get(a[-1])
            if not m:
                return 1, ""
            return 0, json.dumps({"filesystems": [dict(target=a[-1], **m)]})
        best = None
        for k, v in self.table.items():
            if tuple(a[:len(k)]) == k and (best is None or len(k) > len(best)):
                best = k
        if best:
            rc, out = self.table[best]
            if on_line and out:
                for l in out.splitlines():
                    on_line(l)
            return rc, out
        return 0, ""


def esp(name, **kw):
    return dict({"name": name, "path": "/dev/" + name, "type": "part", "fstype": "vfat",
                 "parttype": "C12A7328-F81F-11D2-BA4B-00A0C93EC93B"}, **kw)


def lsblk_of(*disks_):
    return json.dumps({"blockdevices": [{"name": p[0]["name"][:3], "path": "/dev/" + p[0]["name"][:3], "type": "disk",
                                         "children": p} for p in disks_]})


class World:
    def __init__(self, test, luks=True):
        self.tmp = tempfile.mkdtemp(prefix="pzman-")
        test.addCleanup(shutil.rmtree, self.tmp, True)
        self.T, self.R = os.path.join(self.tmp, "mnt"), os.path.join(self.tmp, "iso")
        self.m = Machine()
        T = self.T
        self.dep = os.path.join(T, "ostree/deploy/default/deploy/%s.0" % CSUM)
        for d in ("etc/containers", "etc/pki/containers", "etc/puzzle", "etc/systemd/system/multi-user.target.wants", "etc/selinux/targeted/contexts/files"):
            os.makedirs(os.path.join(self.dep, d))
        os.makedirs(os.path.join(T, "boot/loader/entries"))
        os.makedirs(os.path.join(T, "boot/efi/EFI/fedora"))
        os.makedirs(os.path.join(T, "boot/ostree/default-x"))
        os.makedirs(os.path.join(T, "ostree/boot.1/default", BOOTC))
        os.symlink("../../../deploy/default/deploy/%s.0" % CSUM, os.path.join(T, "ostree/boot.1/default", BOOTC, "0"))
        os.makedirs(os.path.join(T, "ostree/deploy/default/var/lib/puzzle"))
        json.dump({"built": {"image": "localhost/puzzleos-custom:current", "recipe_sha256": RDIGEST}, "checked": True},
                  open(os.path.join(T, "ostree/deploy/default/var/lib/puzzle/state.json"), "w"))
        for n in ("vmlinuz", "initramfs"):
            open(os.path.join(T, "boot/ostree/default-x", n), "w").write("x")
        open(os.path.join(T, "boot/efi/EFI/fedora/shimx64.efi"), "w").write("x")
        self.w("boot/loader/entries/ostree-1.conf", "title PuzzleOS\nversion 1\nlinux /ostree/default-x/vmlinuz\ninitrd /ostree/default-x/initramfs\noptions %s\n" % GOOD_OPTS, T)
        self.w("etc/containers/policy.json", json.dumps({"transports": {"docker": {"ghcr.io/wasselnl77-hash/puzzleos:latest": [
            {"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/puzzleos.pub"}]}}}))
        self.w("etc/pki/containers/puzzleos.pub", KEY)
        self.w("etc/passwd", "root:x:0:0::/root:/bin/bash\nalex:x:1000:1000::/home/alex:/bin/bash\n")
        self.w("etc/group", "root:x:0:\nwheel:x:10:alex\nalex:x:1000:\n")
        self.w("etc/shadow", "root:*:1::::::\nalex:$6$x$y:1::::::\n")
        self.w("etc/sudoers", "Defaults env_reset\n%wheel\tALL=(ALL)\tALL\n")
        self.w("etc/fstab", "UUID=%s /var/lib/containers btrfs subvol=scratch 0 0\n" % FS)
        self.w("etc/puzzle/recipe", RECIPE)
        os.makedirs(os.path.join(self.R, "etc/pki/containers"))
        os.makedirs(os.path.join(self.R, "etc/puzzle"))
        os.makedirs(os.path.join(self.R, "var/lib/puzzle"))
        os.makedirs(os.path.join(self.R, "run"))
        os.makedirs(os.path.join(self.R, "sys/firmware/efi"))
        os.makedirs(os.path.join(self.R, "sys/class/block/vda1"))
        open(os.path.join(self.R, "sys/class/block/vda1/partition"), "w").write("1\n")
        open(os.path.join(self.R, "etc/pki/containers/puzzleos.pub"), "w").write(KEY)
        open(os.path.join(self.R, "etc/puzzle/recipe"), "w").write(RECIPE)
        json.dump({"built": {"image": "localhost/puzzleos-custom:current", "recipe_sha256": RDIGEST}, "checked": True},
                  open(os.path.join(self.R, "var/lib/puzzle/state.json"), "w"))
        opt = "rw,relatime,compress=zstd:1,subvolid=256,subvol=/root"
        self.m.mounts[T] = {"source": "%s[/root]" % ROOTDEV if luks else "/dev/vda3[/root]", "fstype": "btrfs", "options": opt, "uuid": FS}
        self.m.mounts[T + "/boot"] = {"source": "/dev/vda2", "fstype": "ext4", "options": "rw", "uuid": "bootuuid"}
        self.m.mounts[T + "/boot/efi"] = {"source": "/dev/vda1", "fstype": "vfat", "options": "rw", "uuid": "ABCD-1234"}
        self.m.mounts["/var/lib/containers"] = {"source": "%s[/scratch]" % ROOTDEV, "fstype": "btrfs", "options": "rw,compress=zstd:1,subvol=/scratch", "uuid": FS}
        t = self.m.table
        t[("cryptsetup", "status")] = (0, "/dev/mapper/root is active.\n  type:    LUKS2\n  device:  /dev/vda3\n")
        t[("blkid", "-s", "UUID", "-o", "value", "/dev/vda3")] = (0, LUKS + "\n")
        t[("blkid", "-s", "PARTUUID", "-o", "value")] = (0, "abcd1234-0000-0000-0000-000000000000\n")
        t[("blkid", "-U")] = (0, "/dev/vda3\n")
        t[("efibootmgr", "-v")] = (0, EFI)
        t[("lsblk",)] = (0, lsblk_of([esp("vda1")]))
        t[("ostree", "admin", "kargs")] = (0, "")
        t[("podman", "image", "exists")] = (0, "")
        t[("systemctl", "--root=" + self.dep, "list-unit-files")] = (0, "")
        if not luks:
            self.m.mounts[T]["source"] = "/dev/vda3[/root]"
        self.t = test
        inst.DEFAULT_TARGET = T
        self.out, self.err = io.StringIO(), io.StringIO()
        self.t_boot = [100.0]
        self.env = inst.Env(root=self.R, runner=self.m, boottime=lambda: self.t_boot[0], out=self.out, err=self.err,
                            inp=io.StringIO(""), is_root=True)

    def w(self, rel, text, base=None):
        p = os.path.join(base or self.dep, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)

    def entry(self, options):
        self.w("boot/loader/entries/ostree-1.conf", "title x\nlinux /ostree/default-x/vmlinuz\ninitrd /ostree/default-x/initramfs\noptions %s\n" % options, self.T)

    def run(self, name, *argv):
        self.out.seek(0), self.out.truncate(), self.err.seek(0), self.err.truncate()
        rc = inst.main(name, list(argv), self.env)
        return rc, self.out.getvalue(), self.err.getvalue()

    def pzkey_ok(self):
        self.env.inp = io.StringIO("")
        return self.run("pzkey", "-f", FP)

    def codes(self):
        return sorted(set(re.findall(r"error\[(I\d{4})\]", self.err.getvalue())))


class Diagnostics(unittest.TestCase):
    def test_every_code_used_is_in_the_catalog_and_has_pages(self):
        src = "".join(open(os.path.join(LIB, "puzzlelib", f)).read() for f in ("inst.py", "hell.py", "mode.py"))
        src += "".join(open(os.path.join(PZ, "pzlib", f)).read() for f in ("live.py", "cli.py", "kernel.py"))
        used = set(re.findall(r'"(I\d{4})"', src)) | set(re.findall(r"error\[(I\d{4})\]", src))
        self.assertTrue(used)
        self.assertEqual(sorted(used - set(icodes.CODES)), [])
        self.assertEqual(sorted(set(icodes.CODES) - used), [], "catalog entries nobody raises")
        docs = os.path.join(ROOT, "console_files/usr/share")
        for c in icodes.CODES:
            self.assertTrue(os.path.exists(os.path.join(docs, "man/man7/pzinstall-%s.7" % c)), c)
            self.assertTrue(os.path.exists(os.path.join(docs, "doc/puzzle/pzinstall-%s.md" % c)), c)

    def test_render_shape(self):
        d = icodes.Diag("I0217", loc="/mnt/x", snippet=[("root=UUID=a rw", "UUID=a", "expected")], notes=["n"])
        t = icodes.render("pzarg", d)
        self.assertTrue(t.startswith("pzarg: error[I0217]: kernel command line does not resolve a root\n  --> /mnt/x\n"))
        self.assertIn("   |      ^^^^^^ expected", t)
        self.assertTrue(t.endswith("error: aborting (I0217 is fatal)\n"))
        self.assertNotIn("help:", t)

    def test_docs_are_generated_from_the_catalog(self):
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", "gen-install-docs.py"), "--check"], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, env=dict(os.environ, PUZZLE_LIB_FOR_DOCS=LIB))
        self.assertEqual(r.returncode, 0, r.stdout)


class Key(unittest.TestCase):
    def test_fingerprint_is_sha256_of_the_der_key(self):
        der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=KEY.encode(), stdout=subprocess.PIPE, check=True).stdout
        self.assertEqual(FP, hashlib.sha256(der).hexdigest()[:40])
        self.assertEqual(len(FP), 40)

    def test_right_fingerprint_passes_and_is_recorded(self):
        w = World(self)
        rc, out, err = w.run("pzkey", "-f", FP.upper())
        self.assertEqual((rc, err), (0, ""))
        rec = json.load(open(os.path.join(w.R, "run/puzzle/key.json")))
        self.assertEqual(rec["fp"], FP)

    def test_typed_with_spaces_and_colons(self):
        w = World(self)
        w.env.inp = io.StringIO(" : ".join([FP[i:i + 4] for i in range(0, 40, 4)]) + "\n")
        self.assertEqual(w.run("pzkey", "-f")[0], 0)

    def test_the_whole_sha256_passes_too(self):
        full = inst.fingerprint(KEY, True)
        self.assertEqual((len(full), full[:40]), (64, FP))
        w = World(self)
        self.assertEqual(w.run("pzkey", "-f", full)[0], 0)
        self.assertEqual(json.load(open(os.path.join(w.R, "run/puzzle/key.json")))["fp"], FP)
        for bad in (full[:-1] + ("0" if full[-1] != "0" else "1"), full[:63], full + "0", FP + "0" * 24):
            w = World(self)
            self.assertEqual((w.run("pzkey", "-f", bad)[0], w.codes()), (1, ["I0104"]), bad)

    def test_wrong_fingerprint(self):
        for bad in ("0" * 40, FP[:-1] + ("0" if FP[-1] != "0" else "1"), FP[:20], "zz" + FP[2:], ""):
            w = World(self)
            rc, _, err = w.run("pzkey", "-f", bad)
            self.assertEqual((rc, w.codes()), (1, ["I0104"]), bad)
            self.assertFalse(os.path.exists(os.path.join(w.R, "run/puzzle/key.json")))

    def test_no_key_in_policy(self):
        w = World(self)
        w.w("etc/containers/policy.json", "{}")
        self.assertEqual(w.run("pzkey", "-f", FP)[0], 1)
        self.assertEqual(w.codes(), ["I0104"])

    def test_console_and_new_system_keys_differ(self):
        w = World(self)
        open(os.path.join(w.R, "etc/pki/containers/puzzleos.pub"), "w").write(KEY.replace("MFkw", "MFkx", 1))
        w.run("pzkey", "-f", FP)
        self.assertEqual(w.codes(), ["I0106"])

    def test_usage(self):
        w = World(self)
        self.assertEqual(w.run("pzkey")[0], 1)
        self.assertEqual(w.codes(), ["I0001"])


class Cmdline(unittest.TestCase):
    def setUp(self):
        self.w = World(self)
        self.t = inst.probe(self.w.env, self.w.T, "x")

    def chk(self, opts):
        d = inst.check_cmdline(self.w.env, self.t, opts.split(), "loc")
        return d.code if d else None

    def test_good(self):
        self.assertIsNone(self.chk(GOOD_OPTS))

    def test_wrong_root_uuid(self):
        self.assertEqual(self.chk(GOOD_OPTS.replace(FS, "0" * 8)), "I0217")

    def test_no_root_or_two(self):
        self.assertEqual(self.chk(GOOD_OPTS.replace("root=UUID=%s " % FS, "")), "I0217")
        self.assertEqual(self.chk(GOOD_OPTS + " root=UUID=" + FS), "I0217")

    def test_read_only(self):
        self.assertEqual(self.chk(GOOD_OPTS.replace(" rw ", " ro ")), "I0217")
        self.assertEqual(self.chk(GOOD_OPTS.replace(" rw ", " ")), "I0217")

    def test_subvolume_missing_or_wrong(self):
        self.assertEqual(self.chk(GOOD_OPTS.replace("rootflags=subvol=root,compress=zstd:1 ", "")), "I0217")
        self.assertEqual(self.chk(GOOD_OPTS.replace("subvol=root", "subvol=other")), "I0217")
        self.assertIsNone(self.chk(GOOD_OPTS.replace("subvol=root", "subvol=/root")))

    def test_luks_missing_or_wrong(self):
        self.assertEqual(self.chk(GOOD_OPTS.replace(" rd.luks.uuid=%s" % LUKS, "")), "I0217")
        self.assertEqual(self.chk(GOOD_OPTS.replace(LUKS, "0" * 8)), "I0217")
        self.assertIsNone(self.chk(GOOD_OPTS.replace("uuid=" + LUKS, "uuid=luks-" + LUKS)))

    def test_no_luks_needs_no_luks_argument(self):
        w = World(self, luks=False)
        t = inst.probe(w.env, w.T, "x")
        self.assertIsNone(inst.check_cmdline(w.env, t, GOOD_OPTS.replace(" rd.luks.uuid=%s" % LUKS, "").split(), "l"))

    def test_snippet_points_at_the_wrong_part(self):
        d = inst.check_cmdline(self.w.env, self.t, GOOD_OPTS.replace(FS, "0" * 8).split(), "loc")
        self.assertEqual(d.snippet[0][1], "root=UUID=" + "0" * 8)
        self.assertIn(FS, d.snippet[0][2])


class Arg(unittest.TestCase):
    def test_merge_replaces_same_key_keeps_ostree(self):
        cur = ["root=UUID=a", "rw", "ostree=/x", "quiet"]
        self.assertEqual(inst.merge_args(cur, ["root=UUID=b", "rootflags=subvol=root"]), ["rw", "ostree=/x", "quiet", "root=UUID=b", "rootflags=subvol=root"])

    def options(self, w):
        return re.search(r"^options (.*)$", open(os.path.join(w.T, "boot/loader/entries/ostree-1.conf")).read(), re.M).group(1)

    def test_writes_the_options_line_of_the_entry_ostree_wrote(self):
        w = World(self)
        w.entry("root=UUID=%s rw ostree=/ostree/boot.1/default/%s/0 quiet" % (FS, BOOTC))
        rc, out, err = w.run("pzarg", "rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=" + LUKS)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.options(w), "root=UUID=%s rw ostree=/ostree/boot.1/default/%s/0 quiet rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=%s" % (FS, BOOTC, LUKS))
        text = open(os.path.join(w.T, "boot/loader/entries/ostree-1.conf")).read()
        self.assertTrue(text.startswith("title x\nlinux /ostree/default-x/vmlinuz\ninitrd /ostree/default-x/initramfs\n"))

    def test_wrong_line_is_refused_and_nothing_is_written(self):
        w = World(self)
        w.entry("root=UUID=%s rw ostree=/ostree/boot.1/default/%s/0" % (FS, BOOTC))
        before = self.options(w)
        rc, _, err = w.run("pzarg", "root=UUID=nothing rw")
        self.assertEqual((rc, w.codes()), (1, ["I0217"]))
        self.assertEqual(self.options(w), before)

    def test_old_value_of_the_same_argument_is_replaced(self):
        w = World(self)
        w.entry("root=UUID=%s rw rootflags=subvol=old rd.luks.uuid=%s ostree=/ostree/boot.1/default/%s/0" % (FS, LUKS, BOOTC))
        w.run("pzarg", "rootflags=subvol=root")
        self.assertNotIn("subvol=old", self.options(w))
        self.assertEqual(self.options(w).count("rootflags="), 1)
        self.assertIn("ostree=/ostree/boot.1/default/%s/0" % BOOTC, self.options(w))

    def test_ostree_argument_cannot_be_written(self):
        w = World(self)
        for bad in ("ostree=/x", "-x", "a;b", "a b$"):
            self.assertEqual(w.run("pzarg", bad)[0], 1, bad)
            self.assertIn("I0001", w.codes())

    def test_no_entry_for_the_deployment(self):
        w = World(self)
        w.entry("root=UUID=%s rw ostree=/ostree/boot.1/default/%s/0" % (FS, "0" * 64))
        w.run("pzarg", "rw")
        self.assertEqual(w.codes(), ["I0223"])


class Check(unittest.TestCase):
    def good(self):
        w = World(self)
        self.assertEqual(w.pzkey_ok()[0], 0)
        return w

    def ck(self, w):
        rc, out, err = w.run("pzck")
        return rc, w.codes()

    def test_all_good(self):
        w = self.good()
        self.assertEqual(self.ck(w), (0, []))
        self.assertIn("0 diagnostics", w.out.getvalue())
        self.assertTrue(os.path.exists(os.path.join(w.R, "run/puzzle/ck.json")))

    def test_key_not_verified(self):
        w = World(self)
        self.assertEqual(self.ck(w), (1, ["I0104"]))

    def test_key_file_changed_after_pzkey(self):
        w = self.good()
        w.w("etc/pki/containers/puzzleos.pub", KEY.replace("MFkw", "MFkx", 1))
        self.assertEqual(self.ck(w), (1, ["I0104"]))

    def test_cmdline(self):
        w = self.good()
        w.entry(GOOD_OPTS.replace("rootflags=subvol=root,compress=zstd:1 ", ""))
        self.assertEqual(self.ck(w), (1, ["I0217"]))

    def test_entry_missing_kernel(self):
        w = self.good()
        os.unlink(os.path.join(w.T, "boot/ostree/default-x/vmlinuz"))
        self.assertEqual(self.ck(w), (1, ["I0223"]))

    def test_entry_for_another_deployment(self):
        w = self.good()
        w.entry(GOOD_OPTS.replace(BOOTC, "0" * 64))
        self.assertEqual(self.ck(w)[0], 1)
        self.assertIn("I0223", w.codes())

    def test_hand_written_entry_does_not_count(self):
        w = self.good()
        os.unlink(os.path.join(w.T, "boot/loader/entries/ostree-1.conf"))
        w.w("boot/loader/entries/puzzleos.conf", "title x\nlinux /ostree/default-x/vmlinuz\ninitrd /ostree/default-x/initramfs\noptions root=UUID=%s rw\n" % FS, w.T)
        self.assertIn("I0223", self.ck(w)[1])

    def test_no_firmware_entry(self):
        w = self.good()
        w.m.table[("efibootmgr", "-v")] = (0, "BootCurrent: 0001\nBoot0001* UiApp\tFvVol(x)/FvFile(y)\n")
        self.assertEqual(self.ck(w), (1, ["I0226"]))

    def test_firmware_entry_names_a_missing_file(self):
        w = self.good()
        w.m.table[("efibootmgr", "-v")] = (0, EFI.replace("shimx64", "gone"))
        self.assertEqual(self.ck(w), (1, ["I0226"]))

    def test_firmware_entry_without_the_file_wrapper(self):
        w = self.good()
        w.m.table[("efibootmgr", "-v")] = (0, EFI.replace("File(\\EFI\\fedora\\shimx64.efi)", "\\EFI\\fedora\\shimx64.efi"))
        self.assertEqual(self.ck(w)[0], 0)

    def test_firmware_entry_on_another_partition(self):
        w = self.good()
        w.m.table[("efibootmgr", "-v")] = (0, EFI.replace("abcd1234", "ffff9999"))
        self.assertEqual(self.ck(w), (1, ["I0226"]))

    def test_no_efi_variables(self):
        w = self.good()
        w.m.table[("efibootmgr", "-v")] = (2, "EFI variables are not supported on this system.")
        self.assertEqual(self.ck(w), (1, ["I0226"]))

    def test_nobody_can_elevate(self):
        w = self.good()
        w.w("etc/group", "root:x:0:\nwheel:x:10:\nalex:x:1000:\n")
        self.assertEqual(self.ck(w), (1, ["I0331"]))

    def test_wheel_without_a_rule(self):
        w = self.good()
        w.w("etc/sudoers", "Defaults env_reset\n# %wheel ALL=(ALL) ALL\n")
        self.assertEqual(self.ck(w), (1, ["I0331"]))

    def test_named_in_sudoers_can_elevate(self):
        w = self.good()
        w.w("etc/group", "root:x:0:\nwheel:x:10:\nalex:x:1000:\n")
        w.w("etc/sudoers.d/alex", "alex ALL=(ALL) ALL\n")
        self.assertEqual(self.ck(w), (0, []))

    def test_root_with_password_can_elevate(self):
        w = self.good()
        w.w("etc/group", "root:x:0:\nwheel:x:10:\nalex:x:1000:\n")
        w.w("etc/shadow", "root:$6$a$b:1::::::\nalex:!:1::::::\n")
        self.assertEqual(self.ck(w), (0, []))

    def test_locked_wheel_member_does_not_count(self):
        w = self.good()
        w.w("etc/shadow", "root:*:1::::::\nalex:!$6$x$y:1::::::\n")
        self.assertEqual(self.ck(w), (1, ["I0331", "I0332"]))

    def test_no_password_at_all(self):
        w = self.good()
        w.w("etc/shadow", "root:*:1::::::\nalex::1::::::\n")
        self.assertIn("I0332", self.ck(w)[1])

    def test_fstab_uuid_missing(self):
        w = self.good()
        w.m.table[("blkid", "-U")] = (2, "")
        self.assertEqual(self.ck(w), (1, ["I0351"]))

    def test_put_needs_a_home_subvolume(self):
        w = self.good()
        w.w("etc/puzzle/recipe", RECIPE + "piece put\n")
        sp = os.path.join(w.T, "ostree/deploy/default/var/lib/puzzle/state.json")
        st = json.load(open(sp))
        st["built"]["recipe_sha256"] = R.digest(R.parse((RECIPE + "piece put\n").encode()))
        json.dump(st, open(sp, "w"))
        self.assertEqual(self.ck(w), (1, ["I0360"]))
        w.w("etc/fstab", "UUID=%s /var/home btrfs subvol=home,compress=zstd:1 0 0\n" % FS)
        self.assertEqual(self.ck(w), (0, []))

    def test_recipe_differs_from_the_build(self):
        w = self.good()
        w.w("etc/puzzle/recipe", RECIPE + "piece put\n")
        self.assertEqual(self.ck(w)[0], 1)
        self.assertIn("I0151", w.codes())

    def test_pzck_needs_nothing_from_the_console_after_a_restart(self):
        w = self.good()
        os.unlink(os.path.join(w.R, "etc/puzzle/recipe"))
        os.unlink(os.path.join(w.R, "var/lib/puzzle/state.json"))
        self.assertEqual(self.ck(w), (0, []))

    def test_every_failure_is_listed_not_only_the_first(self):
        w = World(self)
        w.entry("root=UUID=x")
        w.m.table[("efibootmgr", "-v")] = (0, "")
        w.w("etc/group", "root:x:0:\nwheel:x:10:\n")
        rc, out, err = w.run("pzck")
        self.assertEqual(rc, 1)
        self.assertGreaterEqual(len(w.codes()), 4)
        self.assertIn("error: aborting; ", err)

    def test_failed_check_removes_an_earlier_pass(self):
        w = self.good()
        self.assertEqual(self.ck(w), (0, []))
        w.w("etc/group", "root:x:0:\nwheel:x:10:\n")
        self.assertEqual(self.ck(w)[0], 1)
        self.assertFalse(os.path.exists(os.path.join(w.R, "run/puzzle/ck.json")))

    def test_no_deployment(self):
        w = self.good()
        shutil.rmtree(os.path.join(w.T, "ostree/deploy"))
        w.run("pzck")
        self.assertEqual(w.codes(), ["I0140"])

    def test_not_mounted(self):
        w = self.good()
        del w.m.mounts[w.T]
        w.run("pzck")
        self.assertEqual(w.codes(), ["I0111"])


class Seal(unittest.TestCase):
    def passed(self):
        w = World(self)
        w.pzkey_ok()
        self.assertEqual(w.run("pzck")[0], 0)
        return w

    def test_last_line_is_gg(self):
        w = self.passed()
        w.t_boot[0] += 299
        rc, out, err = w.run("pzseal")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.splitlines()[-1], "gg.")
        self.assertTrue(out.endswith("gg.\n"))
        umounts = [c for c in w.m.calls if c[0] == "umount" or c[:2] == ["cryptsetup", "close"]]
        self.assertEqual(umounts, [["umount", "-R", w.T], ["umount", "/var/lib/containers"], ["cryptsetup", "close", "root"]])
        self.assertIn("sealed", open(os.path.join(w.dep, "etc/puzzle/sealed")).read())

    def test_after_five_minutes_it_refuses(self):
        w = self.passed()
        w.t_boot[0] += 301
        rc, out, err = w.run("pzseal")
        self.assertEqual((rc, w.codes()), (1, ["I0490"]))
        self.assertNotIn("gg.", out + err)
        self.assertFalse([c for c in w.m.calls if c[0] == "umount"])

    def test_without_pzck(self):
        w = World(self)
        w.run("pzseal")
        self.assertEqual(w.codes(), ["I0491"])

    def test_state_changed_after_pzck(self):
        w = self.passed()
        w.w("etc/passwd", "root:x:0:0::/root:/bin/bash\nalex:x:1000:1000::/home/alex:/bin/bash\nmallory:x:1001:1001::/h:/bin/sh\n")
        rc, out, err = w.run("pzseal")
        self.assertEqual((rc, w.codes()), (1, ["I0492"]))
        self.assertNotIn("gg.", out + err)

    def test_entry_changed_after_pzck(self):
        w = self.passed()
        w.entry(GOOD_OPTS + " quiet")
        w.run("pzseal")
        self.assertEqual(w.codes(), ["I0492"])

    def test_service_enabled_after_pzck_is_a_change(self):
        w = self.passed()
        os.symlink("/usr/lib/systemd/system/sshd.service", os.path.join(w.dep, "etc/systemd/system/multi-user.target.wants/sshd.service"))
        w.run("pzseal")
        self.assertEqual(w.codes(), ["I0492"])

    def test_release_fails(self):
        w = self.passed()
        w.m.table[("umount", "-R")] = (32, "target is busy")
        rc, out, err = w.run("pzseal")
        self.assertEqual((rc, w.codes()), (1, ["I0495"]))
        self.assertNotIn("gg.", out)

    def test_busy_disk_is_found_before_anything_is_released(self):
        w = self.passed()
        d = w.env.p("/proc/4242") if hasattr(w, "env") else os.path.join(w.root, "proc/4242")
        os.makedirs(d + "/fd")
        with open(d + "/comm", "w") as f:
            f.write("bash\n")
        os.symlink("/var/lib/containers/hand", d + "/cwd")
        rc, out, err = w.run("pzseal")
        self.assertEqual((rc, w.codes()), (1, ["I0495"]))
        self.assertIn("bash (pid 4242) stands in /var/lib/containers/hand", out + err)
        self.assertFalse([c for c in w.m.calls if c[0] == "umount"])
        self.assertFalse(os.path.exists(os.path.join(w.dep, "etc/puzzle/sealed")))
        os.unlink(d + "/cwd")
        os.symlink("/root", d + "/cwd")
        self.assertEqual(w.run("pzseal")[0], 0)

    def test_no_luks_no_close(self):
        w = World(self, luks=False)
        w.entry(GOOD_OPTS.replace(" rd.luks.uuid=%s" % LUKS, ""))
        w.pzkey_ok()
        self.assertEqual(w.run("pzck")[0], 0)
        w.run("pzseal")
        self.assertFalse([c for c in w.m.calls if c[0] == "cryptsetup" and c[1] == "close"])


class Write(unittest.TestCase):
    def clean(self, w):
        for n in os.listdir(w.T):
            if n != "boot":
                shutil.rmtree(os.path.join(w.T, n))
        shutil.rmtree(os.path.join(w.T, "boot/loader"))
        shutil.rmtree(os.path.join(w.T, "boot/ostree"))
        shutil.rmtree(os.path.join(w.T, "boot/efi/EFI"))

    def world(self):
        w = World(self)
        self.clean(w)
        return w

    def install(self, w):
        class Fake:
            def run(self, step, on_line=None):
                if step.argv[:2] == ["podman", "run"]:
                    w.m.calls.append(list(step.argv))
                    os.makedirs(os.path.join(w.T, "ostree/deploy/default/deploy/%s.0/etc" % CSUM), exist_ok=True)
                    os.makedirs(os.path.join(w.T, "ostree/deploy/default/var"), exist_ok=True)
                    return 0, "installed"
                return w.m.run(step, on_line)
        return Fake()

    def test_checks_in_order(self):
        for what, mutate, code in (
                ("not mounted", lambda w: w.m.mounts.pop(w.T), "I0111"),
                ("ext4 root", lambda w: w.m.mounts[w.T].update(fstype="ext4"), "I0121"),
                ("no boot", lambda w: w.m.mounts.pop(w.T + "/boot"), "I0122"),
                ("boot is btrfs", lambda w: w.m.mounts[w.T + "/boot"].update(fstype="btrfs"), "I0122"),
                ("no efi", lambda w: w.m.mounts.pop(w.T + "/boot/efi"), "I0123"),
                ("efi is ext4", lambda w: w.m.mounts[w.T + "/boot/efi"].update(fstype="ext4"), "I0123"),
                ("no storage mount", lambda w: w.m.mounts.pop("/var/lib/containers"), "I0118"),
                ("storage in RAM", lambda w: w.m.mounts["/var/lib/containers"].update(fstype="tmpfs"), "I0118"),
                ("storage elsewhere", lambda w: w.m.mounts["/var/lib/containers"].update(uuid="other"), "I0119"),
                ("not empty", lambda w: open(os.path.join(w.T, "junk"), "w").close(), "I0124"),
                ("boot not empty", lambda w: open(os.path.join(w.T, "boot/junk"), "w").close(), "I0124"),
                ("no state", lambda w: os.unlink(os.path.join(w.R, "var/lib/puzzle/state.json")), "I0112"),
                ("image gone", lambda w: w.m.table.update({("podman", "image", "exists"): (1, "")}), "I0112"),
                ("recipe changed", lambda w: open(os.path.join(w.R, "etc/puzzle/recipe"), "w").write(RECIPE + "piece put\n"), "I0113")):
            w = self.world()
            mutate(w)
            rc, out, err = w.run("pzdd", w.T)
            self.assertEqual((rc, w.codes()), (1, [code]), what)
            self.assertFalse([c for c in w.m.calls if c[:2] == ["podman", "run"]], what + ": the install ran anyway")

    def test_not_root(self):
        w = self.world()
        w.env.is_root = False
        self.assertEqual(w.run("pzdd", w.T)[0], 1)
        self.assertEqual(w.codes(), ["I0002"])

    def test_the_install_command(self):
        w = self.world()
        w.env.runner = self.install(w)
        rc, out, err = w.run("pzdd", w.T)
        self.assertEqual((rc, err), (0, ""))
        run = [c for c in w.m.calls if c[:2] == ["podman", "run"]][0]
        for want in ("--privileged", "label=disable", "--enforce-container-sigpolicy", "--skip-finalize"):
            self.assertIn(want, run)
        i = run.index("bootc")
        self.assertEqual(run[i:i + 3], ["bootc", "install", "to-filesystem"])
        self.assertEqual(run[run.index("--target-transport") + 1], "containers-storage")
        self.assertEqual(run[run.index("--target-imgref") + 1], "localhost/puzzleos-custom:current")
        self.assertIn("UUID=" + FS, run)
        self.assertEqual(run[-1], "/target")
        self.assertEqual(run[run.index("--bootloader") + 1], "none")
        calls = w.m.calls
        i = calls.index(["mount", "--bind", "/var/lib/containers/pz-tmp", "/var/tmp"])
        self.assertLess(i, calls.index(run))
        loader = calls[calls.index(run) + 1]
        self.assertEqual(loader[:-5], run[:run.index("bootc")])
        self.assertEqual(loader[-5:], ["bootupctl", "backend", "install", "--write-uuid", "/target"])
        self.assertEqual(calls[calls.index(run) + 2], ["umount", "/var/tmp"])
        self.assertEqual([c for c in calls if c[0] == "efibootmgr"], [[
            "efibootmgr", "--create", "--disk", "/dev/vda", "--part", "1", "--loader", "\\EFI\\fedora\\shimx64.efi",
            "--label", "PuzzleOS"]])
        self.assertIn("start entry PuzzleOS added", out)
        self.assertNotIn("/boot/efi vfat", open(inst.deployment(w.T)["dir"] + "/etc/fstab").read())
        self.assertNotIn("rootflags", " ".join(run))
        self.assertEqual([run[i + 1] for i, a in enumerate(run) if a == "--karg"], ["systemd.gpt_auto=0"])

    def test_what_is_written_into_the_new_system(self):
        w = self.world()
        w.env.runner = self.install(w)
        w.run("pzdd", w.T)
        dep = inst.deployment(w.T)
        self.assertEqual(open(os.path.join(dep["dir"], "etc/puzzle/recipe")).read(), RECIPE)
        st = json.load(open(os.path.join(dep["var"], "lib/puzzle/state.json")))
        self.assertEqual(st["switched"]["image"], "localhost/puzzleos-custom:current")
        self.assertTrue(st["checked"])
        fstab = open(os.path.join(dep["dir"], "etc/fstab")).read()
        self.assertIn("UUID=%s /var/lib/containers btrfs subvol=scratch,compress=zstd:1 0 0" % FS, fstab)
        self.assertIn("luks-%s UUID=%s none discard" % (LUKS, LUKS), open(os.path.join(dep["dir"], "etc/crypttab")).read())
        self.assertTrue(os.path.isdir(os.path.join(dep["var"], "lib/containers")))

    def test_services_off_keeps_only_what_boot_needs(self):
        w = World(self)
        w.m.table[("systemctl", "--root=" + w.dep, "list-unit-files")] = (0, "\n".join(
            "%s enabled enabled" % n for n in ("NetworkManager.service", "sshd.service", "getty@.service", "systemd-resolved.service",
                                               "dbus-broker.service", "greetd.service", "fstrim.timer", "ostree-remount.service",
                                               "kmsconvt@.service", "bootloader-update.service")))   # kmsconvt: Ctrl+Alt+F2 and on (autovt@)
        n_off, n_mask = inst.services_off(w.env, {"dir": w.dep})
        dis = [c[-1] for c in w.m.calls if c[:3] == ["systemctl", "--root=" + w.dep, "disable"]]
        self.assertEqual(sorted(dis), ["NetworkManager.service", "fstrim.timer", "greetd.service", "sshd.service"])
        self.assertEqual(n_off, 4)
        masked = [c[-1] for c in w.m.calls if c[:3] == ["systemctl", "--root=" + w.dep, "mask"]]
        self.assertEqual(sorted(masked), ["NetworkManager.service", "fstrim.timer", "greetd.service", "sshd.service"])
        self.assertNotIn("bootloader-update.service", dis + masked, "boot loader fixes reach the new system")

    def test_install_failure_shows_the_end_of_the_output(self):
        w = self.world()
        w.m.table[("podman", "run")] = (1, "a\nb\nerror: boom")
        rc, out, err = w.run("pzdd", w.T)
        self.assertEqual((rc, w.codes()), (1, ["I0130"]))
        self.assertIn("boom", err)
        self.assertEqual(w.m.calls[-1], ["umount", "/var/tmp"], "the temporary directory is released after a failure too")


class EfiPartition(unittest.TestCase):
    """pzdd writes its boot loader to the mounted EFI partition only, and only if nothing is in it."""

    def world(self):
        w = Write.world(self)
        w.env.runner = Write.install(self, w)
        return w

    def clean(self, w):
        Write.clean(self, w)

    def assert_refused(self, w, code, what=None):
        rc, out, err = w.run("pzdd", w.T)
        self.assertEqual((rc, w.codes()), (1, [code]), what)
        self.assertFalse([c for c in w.m.calls if c[:2] == ["podman", "run"] or c[0] == "efibootmgr"], what)

    def test_files_of_another_system_are_refused(self):
        for name in ("Microsoft/", "ubuntu/", "fedora/grub.cfg", "fedora/x/y", "BOOT/BOOTX64.EFI", "shell.efi"):
            w = self.world()
            p = os.path.join(w.T, "boot/efi/EFI", name)
            os.makedirs(os.path.dirname(p))
            if not name.endswith("/"):
                open(p, "w").close()
            self.assert_refused(w, "I0125", name)

    def test_empty_folders_are_accepted(self):
        w = self.world()
        os.makedirs(os.path.join(w.T, "boot/efi/EFI/fedora"))
        os.makedirs(os.path.join(w.T, "boot/efi/efi/BOOT"), exist_ok=True)
        self.assertEqual(w.run("pzdd", w.T)[0], 0)

    def test_unknown_partition_is_refused(self):
        for what, change in (("lsblk fails", lambda w: w.m.table.update({("lsblk",): (1, "")})),
                             ("not listed", lambda w: w.m.table.update({("lsblk",): (0, lsblk_of([esp("sdb1")]))})),
                             ("no number", lambda w: os.unlink(os.path.join(w.R, "sys/class/block/vda1/partition"))),
                             ("no partuuid", lambda w: w.m.table.update({("blkid", "-s", "PARTUUID", "-o", "value"): (2, "")}))):
            w = self.world()
            change(w)
            self.assert_refused(w, "I0125", what)

    def test_without_uefi_nothing_is_written(self):
        w = self.world()
        os.rmdir(os.path.join(w.R, "sys/firmware/efi"))
        self.assert_refused(w, "I0126")

    def test_another_efi_partition_keeps_ours_mounted(self):
        for where in (([esp("vda1"), esp("vda5")],), ([esp("vda1")], [esp("sdb1")])):
            w = self.world()
            w.m.table[("lsblk",)] = (0, lsblk_of(*where))
            self.assertEqual(w.run("pzdd", w.T)[0], 0)
            dep = inst.deployment(w.T)["dir"]
            fstab = open(dep + "/etc/fstab").read()
            self.assertIn("\nPARTUUID=abcd1234-0000-0000-0000-000000000000 /boot/efi vfat", fstab)
            self.assertIn("/var/lib/containers btrfs", fstab)
            drop = open(dep + "/etc/systemd/system/bootloader-update.service.d/50-puzzle-own-esp.conf").read()
            self.assertIn("ConditionPathIsMountPoint=/boot/efi", drop)

    def test_the_stick_is_not_another_efi_partition(self):
        w = self.world()
        w.m.table[("lsblk",)] = (0, lsblk_of([esp("vda1")], [esp("sdb2"), esp("sdb1", fstype="iso9660", parttype="x")]))
        self.assertEqual(w.run("pzdd", w.T)[0], 0)
        self.assertNotIn("/boot/efi vfat", open(inst.deployment(w.T)["dir"] + "/etc/fstab").read())

    def test_pzck_accepts_the_entries_of_other_systems(self):
        w = World(self)
        w.pzkey_ok()
        others = ("Boot0000* Windows Boot Manager\tHD(1,GPT,ffff)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n"
                  "Boot0009* Fedora\tHD(1,GPT,eeee)/File(\\EFI\\fedora\\shimx64.efi)\n")
        w.m.table[("efibootmgr", "-v")] = (0, others + EFI)
        rc, out, err = w.run("pzck", w.T)
        self.assertEqual((rc, out.strip().splitlines()[-1]), (0, "pzck: 0 diagnostics"), err)

    def test_boot_loader_failure(self):
        w = self.world()
        inner = w.env.runner

        class Fake:
            def run(self, step, on_line=None):
                if "bootupctl" in step.argv:
                    return 1, "boom"
                return inner.run(step, on_line)
        w.env.runner = Fake()
        rc, out, err = w.run("pzdd", w.T)
        self.assertEqual((rc, w.codes()), (1, ["I0130"]))
        self.assertIn("bootupctl", err)
        self.assertFalse([c for c in w.m.calls if c[0] == "efibootmgr"])

    def test_a_refused_start_entry_does_not_stop_the_rest(self):
        w = self.world()
        w.m.table[("efibootmgr", "--create")] = (1, "Could not prepare Boot variable: No space left on device")
        rc, out, err = w.run("pzdd", w.T)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("No space left", out)
        self.assertIn("efibootmgr --create --disk /dev/vda --part 1 --loader '\\EFI\\fedora\\shimx64.efi'", out)
        self.assertNotIn("entry PuzzleOS added", out)
        self.assertTrue(out.strip().endswith("pzdd: done"))
        self.assertTrue([c for c in w.m.calls if c[0] == "setfiles" or c[0] == "sync"])

    def test_on_a_terminal_no_line_is_wider_than_80(self):
        class Tty(io.StringIO):
            def isatty(self):
                return True
        env = inst.Env(out=Tty(), runner=object(), is_root=True)
        env.say("pzdd: /etc/fstab: UUID=%s /var/lib/containers btrfs subvol=containers,compress=zstd:1 0 0" % ("1" * 36))
        self.assertEqual(max(map(len, env.out.getvalue().split("\n"))) <= 80, True)
        self.assertEqual(env.out.getvalue().count("\n"), 2)


class Root(unittest.TestCase):
    def test_binds_in_order_and_released_in_reverse_even_after_a_failure(self):
        w = World(self)
        called = []
        orig = subprocess.call
        subprocess.call = lambda argv, env=None: (called.append(argv), 3)[1]
        self.addCleanup(setattr, subprocess, "call", orig)
        rc, out, err = w.run("pzroot", w.T)
        self.assertEqual(rc, 3)
        self.assertEqual(called[0][:2], ["chroot", w.dep])
        mounts = [c for c in w.m.calls if c[0] == "mount"]
        self.assertEqual([c[-1] for c in mounts], [w.dep + "/" + x for x in ("var", "proc", "sys", "dev", "run", "boot")])
        um = [c[-1] for c in w.m.calls if c[:2] == ["umount", "-R"]]
        self.assertEqual(um, [w.dep + "/" + x for x in ("boot", "run", "dev", "sys", "proc", "var")])
        self.assertEqual(w.env.namespaces, 1, "the binds live in a private mount namespace, not in the shared one")

    def test_a_failed_bind_releases_what_was_bound(self):
        w = World(self)
        w.m.table[("mount", "-t", "proc")] = (1, "denied")
        rc, out, err = w.run("pzroot", w.T)
        self.assertEqual(rc, 1)
        self.assertEqual([c[-1] for c in w.m.calls if c[:2] == ["umount", "-R"]], [w.dep + "/var"])

    def test_labels_are_set_with_the_policy_of_the_new_system(self):
        w = World(self)
        open(os.path.join(w.dep, "etc/selinux/targeted/contexts/files/file_contexts"), "w").write("x")
        os.makedirs(os.path.join(w.dep, "etc/selinux/targeted/policy"))
        open(os.path.join(w.dep, "etc/selinux/targeted/policy/policy.35"), "w").write("x")
        orig = subprocess.call
        subprocess.call = lambda argv, env=None: 0
        self.addCleanup(setattr, subprocess, "call", orig)
        w.run("pzroot", w.T)
        sf = [c for c in w.m.calls if c[0] == "setfiles"]
        self.assertEqual(sf[0][:3], ["setfiles", "-F", "-c"])
        self.assertTrue(sf[0][3].endswith("etc/selinux/targeted/policy/policy.35"))
        self.assertEqual(sf[0][4:6], ["-r", w.dep])
        self.assertTrue(sf[0][6].endswith("etc/selinux/targeted/contexts/files/file_contexts"))

    def test_no_deployment(self):
        w = World(self)
        shutil.rmtree(os.path.join(w.T, "ostree/deploy"))
        w.run("pzroot", w.T)
        self.assertEqual(w.codes(), ["I0140"])

    def test_two_deployments_are_not_guessed_between(self):
        w = World(self)
        os.makedirs(os.path.join(w.T, "ostree/deploy/default/deploy/%s.1" % ("d" * 64)))
        w.run("pzroot", w.T)
        self.assertEqual(w.codes(), ["I0140"])


class Tools(unittest.TestCase):
    def test_lsdk_marks_the_stick_and_mounted_disks(self):
        w = World(self)
        data = {"blockdevices": [
            {"name": "vda", "path": "/dev/vda", "size": 60 * 1024 ** 3, "type": "disk", "ro": False, "vendor": "", "model": "QEMU",
             "children": [{"name": "vda1", "size": 1, "fstype": None, "mountpoints": [None]}]},
            {"name": "sr0", "path": "/dev/sr0", "size": 1, "type": "rom"},
            {"name": "sda", "path": "/dev/sda", "size": 8 * 1024 ** 3, "type": "disk", "ro": False, "model": "Stick",
             "children": [{"name": "sda1", "size": 1, "fstype": "iso9660", "label": "PuzzleOS-Console", "mountpoints": ["/run/initramfs/live"]}]},
            {"name": "sdb", "path": "/dev/sdb", "size": 8 * 1024 ** 3, "type": "disk", "ro": False, "model": "Stick2",
             "children": [{"name": "sdb1", "size": 1, "fstype": "iso9660", "label": "OTHER", "mountpoints": [None]}]}]}
        orig = disks.lsblk_json
        disks.lsblk_json = lambda: data
        self.addCleanup(setattr, disks, "lsblk_json", orig)
        rc, out, err = w.run("lsdk")
        self.assertEqual(rc, 0)
        self.assertIn("/dev/vda", out)
        self.assertNotIn("sr0", out)
        sda = [l for l in out.splitlines() if l.startswith("/dev/sda")][0]
        self.assertIn("running from", sda)
        self.assertNotIn("(", [l for l in out.splitlines() if l.startswith("/dev/vda")][0])
        self.assertIn("running from", [l for l in out.splitlines() if l.startswith("/dev/sdb")][0])

    def test_wlctl_usage_and_no_device(self):
        w = World(self)
        self.assertEqual(w.run("wlctl")[0], 1)
        self.assertEqual(w.codes(), ["I0001"])
        self.assertEqual(w.run("wlctl", "scan", "wl;an0")[0], 1)
        self.assertEqual(w.codes(), ["I0001"])
        from puzzlelib import wifi
        orig = wifi._nmcli
        wifi._nmcli = lambda *a, **k: type("R", (), {"stdout": "eth0:ethernet:connected\n", "returncode": 0})()
        self.addCleanup(setattr, wifi, "_nmcli", orig)
        w.run("wlctl", "dev")
        self.assertEqual(w.codes(), ["I0010"])

    def test_wlctl_assoc_unknown_network(self):
        w = World(self)
        from puzzlelib import wifi
        orig = wifi._nmcli
        wifi._nmcli = lambda *a, **k: type("R", (), {"stdout": "Home:80:WPA2\n", "returncode": 0})()
        self.addCleanup(setattr, wifi, "_nmcli", orig)
        w.run("wlctl", "assoc", "wlan0", "Other")
        self.assertEqual(w.codes(), ["I0011"])

    def test_the_commands_have_launchers(self):
        for n in inst.COMMANDS:
            p = os.path.join(ROOT, "console_files/usr/bin", n)
            self.assertTrue(os.access(p, os.X_OK), n)
            self.assertIn('inst.main("%s"' % n, open(p).read())


if __name__ == "__main__":
    unittest.main(verbosity=1)
