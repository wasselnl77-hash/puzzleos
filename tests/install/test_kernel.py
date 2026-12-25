#!/usr/bin/env python3
"""Tests of the kernel checks (pzlib/kernel.py) in pzck and in pzup, and of the build files the handbook page
kernel-by-hand.md describes. No disk, no key and no build. TEST_LIB (puzzlelib) and TEST_PZ (pz tools) let
negative-control-kernel.sh test mutated copies.
SPDX-License-Identifier: Apache-2.0"""
import base64
import gzip
import io
import lzma
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import test_hell as H  # noqa: E402
import kernel_world as K  # noqa: E402
from pzlib import kernel  # noqa: E402

M, put = H.M, H.put


def der(tag, body):
    n = len(body)
    size = bytes([n]) if n < 128 else bytes([0x80 | (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag]) + size + body


def rsa_key(modulus, pkcs8=True):
    """Shaped like an RSA private key, and no key: only the fields up to the public exponent."""
    body = der(0x30, der(2, b"\0") + der(2, modulus) + der(2, b"\1\0\1"))
    label = "RSA PRIVATE KEY"
    if pkcs8:
        algorithm = der(0x30, der(6, b"*\x86H\x86\xf7\r\x01\x01\x01") + der(5, b""))
        body, label = der(0x30, der(2, b"\0") + algorithm + der(4, body)), "PRIVATE KEY"
    b64 = base64.encodebytes(body).decode()
    return "-----BEGIN %s-----\n%s-----END %s-----\n" % (label, b64, label)


MODULUS = b"\0\xc3" + b"m" * 255
CERT = b"0\x82certificate-with-" + der(2, MODULUS)
OTHER = b"0\x82certificate-of-somebody-else-0000000000"
SIG = b"pkcs7-begin " + CERT + b" pkcs7-end"
PRIVATE = rsa_key(MODULUS)
OWN = "6.12.1-own1"
VARS = {"MokListRT": "MokListRT-605dab50-e046-4300-abb6-3dd810dd8b23", "MokNew": "MokNew-605dab50-e046-4300-abb6-3dd810dd8b23",
        "db": "db-d719b2cb-3d3a-4596-a3bc-dad00e67656f"}


def siglist(*certs, kind=kernel.X509):
    out = b"\x07\0\0\0"
    for c in certs:
        out += kind + struct.pack("<III", 28 + 16 + len(c), 0, 16 + len(c)) + b"o" * 16 + c
    return out


class World(unittest.TestCase):
    """The system of test_hell with a kernel of its own, Secure Boot on and the key enrolled."""

    def setUp(self):
        self.w = H.Hand(self)
        self.dep = self.w.dep
        H.shutil.rmtree(os.path.join(self.dep, "usr/lib/modules"))
        K.stock_kernel(self.dep, OWN, K.pe(SIG))
        self.secure(1)
        self.enrolled("MokListRT", CERT)

    def file(self, rel, data):
        return K.write(self.dep, rel, data)

    def k(self, rel, data, version=OWN):
        return self.file("usr/lib/modules/%s/%s" % (version, rel), data)

    def efi(self, name, data):
        K.write(self.w.R, kernel.EFIVARS.lstrip("/") + name, data)

    def secure(self, on):
        self.efi(kernel.SECUREBOOT, b"\x06\0\0\0" + bytes([on]))

    def enrolled(self, which, *certs):
        self.efi(VARS[which], siglist(*certs))

    def forget(self, which):
        os.unlink(os.path.join(self.w.R, kernel.EFIVARS.lstrip("/") + VARS[which]))

    def rename(self, version):
        base = os.path.join(self.dep, "usr/lib/modules")
        os.rename(os.path.join(base, OWN), os.path.join(base, version))

    def codes(self):
        return self.w.codes()


class Kernel(World):
    def test_a_good_own_kernel_passes(self):
        rc, out, err = self.w.check()
        self.assertEqual((rc, err), (0, ""))

    def test_two_kernels(self):
        K.stock_kernel(self.dep, "6.13.0-own1", K.pe(SIG))
        self.assertEqual(self.codes(), ["I0601"])

    def test_a_directory_of_a_removed_kernel_counts(self):
        self.k("modules.dep", "", version="7.0.0-1.fc45.x86_64")
        self.assertEqual(self.codes(), ["I0601"])

    def test_modules(self):
        os.unlink(os.path.join(self.dep, "usr/lib/modules", OWN, "kernel/a.ko"))
        self.assertEqual(self.codes(), ["I0602"])
        self.k("modules.dep", "")
        self.k("config", K.config() + "CONFIG_X=m\n")
        self.assertEqual(self.codes(), ["I0602"])
        self.k("config", K.config())
        self.assertEqual(self.codes(), [])
        os.unlink(os.path.join(self.dep, "usr/lib/modules", OWN, "modules.dep"))
        self.assertEqual(self.codes(), ["I0602"])

    def test_every_needed_option(self):
        for s in K.SYMBOLS:
            self.k("config", K.config([x for x in K.SYMBOLS if x != s]) + "# CONFIG_%s is not set\n" % s)
            rc, out, err = self.w.check()
            self.assertIn("error[I0603]", err, s)
            self.assertIn("CONFIG_%s\n" % s, err, s)

    def test_options_as_modules_are_fine(self):
        self.k("config", K.config(value="m"))
        self.assertEqual(self.codes(), [])

    def test_no_config(self):
        os.unlink(os.path.join(self.dep, "usr/lib/modules", OWN, "config"))
        self.assertEqual(self.codes(), ["I0603"])

    def test_options_follow_the_disk(self):
        got = kernel.needed("ext4", False, "nvme0n1p3")
        self.assertIn("BLK_DEV_NVME", got)
        self.assertNotIn("DM_CRYPT", got)
        self.assertNotIn("BTRFS_FS", got)
        got = kernel.needed("btrfs", True, "sda3")
        for s in ("BLK_DEV_SD", "DM_CRYPT", "BLK_DEV_DM", "CRYPTO_XTS", "CRYPTO_AES"):
            self.assertIn(s, got)
        self.assertNotIn("BLK_DEV_NVME", got)

    def test_fedoras_kernel_is_not_judged_by_its_config(self):
        os.unlink(os.path.join(self.dep, "usr/lib/modules", OWN, "config"))
        self.k("vmlinuz", K.pe(b"fedora signature"))
        self.k("kernel/a.ko", "no signature")
        self.rename("7.3.9-300.fc45.x86_64")
        self.assertEqual(self.codes(), [])


class SecureBoot(World):
    def test_unsigned_kernel(self):
        self.k("vmlinuz", K.pe())
        self.assertEqual(self.codes(), ["I0604"])
        self.k("vmlinuz", "not a PE file")
        self.assertEqual(self.codes(), ["I0604"])

    def test_unsigned_is_fine_without_secure_boot(self):
        self.k("vmlinuz", K.pe())
        self.k("kernel/a.ko", "no signature")
        self.secure(0)
        self.assertEqual(self.codes(), [])

    def test_fedoras_kernel_unsigned(self):
        self.k("vmlinuz", K.pe())
        self.rename("7.3.9-300.fc45.x86_64")
        self.assertEqual(self.codes(), ["I0604"])

    def test_key_not_enrolled(self):
        self.enrolled("MokListRT", OTHER)
        self.assertEqual(self.codes(), ["I0605"])

    def test_waiting_to_be_enrolled_or_in_db(self):
        self.enrolled("MokListRT", OTHER)
        self.enrolled("MokNew", CERT)
        self.assertEqual(self.codes(), [])
        self.forget("MokNew")
        self.enrolled("db", OTHER, CERT)
        self.assertEqual(self.codes(), [])

    def test_nothing_known_about_keys(self):
        self.forget("MokListRT")
        self.assertEqual(self.codes(), [])

    def test_unsigned_modules(self):
        self.k("kernel/a.ko", "no signature")
        self.assertEqual(self.codes(), ["I0606"])

    def test_compressed_modules(self):
        base = os.path.join(self.dep, "usr/lib/modules", OWN)
        os.unlink(os.path.join(base, "kernel/a.ko"))
        for suffix, pack in ((".xz", lzma.compress), (".gz", gzip.compress)):
            name = "kernel/a.ko" + suffix
            self.k("modules.dep", name + ":\n")
            self.k(name, pack(K.SIGNED))
            self.assertEqual(self.codes(), [], suffix)
            self.k(name, pack(b"no signature"))
            self.assertEqual(self.codes(), ["I0606"], suffix)
            os.unlink(os.path.join(base, name))


class Keys(World):
    def test_a_key_beside_the_containerfile(self):
        for text in (PRIVATE, "-----BEGIN ENCRYPTED PRIVATE KEY-----\nMII=\n-----END ENCRYPTED PRIVATE KEY-----\n"):
            p = self.file("etc/puzzle/hand/anything", text)
            rc, out, err = self.w.check()
            self.assertIn("error[I0607]", err)
            self.assertIn("/etc/puzzle/hand/anything (beside the Containerfile)", err)
            os.unlink(p)

    def test_the_signing_key_anywhere(self):
        for rel in ("etc/pki/own/MOK.key", "usr/src/linux/certs/x.pem", "usr/lib/modules/%s/MOK.priv" % OWN):
            for pkcs8 in (True, False):
                p = self.file(rel, rsa_key(MODULUS, pkcs8))
                self.assertEqual(self.codes(), ["I0607"], (rel, pkcs8))
                os.unlink(p)

    def test_another_private_key_is_not_our_business(self):
        self.file("usr/share/x/test.key", rsa_key(b"\0\xd1" + b"n" * 255))
        self.file("usr/share/x/broken.key", "-----BEGIN PRIVATE KEY-----\nMII=\n-----END PRIVATE KEY-----\n")
        self.file("usr/share/x/locked.key", "-----BEGIN ENCRYPTED PRIVATE KEY-----\nMII=\n-----END ENCRYPTED PRIVATE KEY-----\n")
        self.assertEqual(self.codes(), [])

    def test_certificates_are_no_keys(self):
        self.file("etc/puzzle/hand/MOK.pem", "-----BEGIN CERTIFICATE-----\nMII=\n-----END CERTIFICATE-----\n")
        self.assertEqual(self.codes(), [])


class Pzup(unittest.TestCase):
    """pzup judges the image it built, before it is named or staged."""
    make, up, state, untouched = H.Up.setUp, H.Up.up, H.Up.state, H.Up.untouched

    def setUp(self):
        self.make()
        images, self.sys = self.m, self.tmp
        self.image = images.image
        H.shutil.rmtree(os.path.join(self.image, "usr/lib/modules"))
        K.stock_kernel(self.image, OWN, K.pe(SIG))
        self.var(kernel.SECUREBOOT, b"\x06\0\0\0\1")
        self.var(VARS["MokListRT"], siglist(CERT))
        self.disk("vda3")
        plain = images.run

        def run(argv, **kw):
            if argv[0] == "/usr/bin/findmnt":
                images.calls.append(list(argv))
                return H.pzhost.Result(0, "btrfs %s[/root]\n" % self.source, "")
            return plain(argv, **kw)
        images.run = run

    def var(self, name, data):
        K.write(self.sys, kernel.EFIVARS.lstrip("/") + name, data)

    def k(self, rel, data, version=OWN):
        return K.write(self.image, "usr/lib/modules/%s/%s" % (version, rel), data)

    def disk(self, part, encrypted=False):
        blocks = "sys/class/block/"
        self.source = "/dev/" + part
        K.write(self.sys, blocks + part + "/size", "1")
        if encrypted:
            self.source = "/dev/mapper/luks-x"
            K.write(self.sys, blocks + "dm-0/dm/name", "luks-x\n")
            K.write(self.sys, blocks + "dm-0/dm/uuid", "CRYPT-LUKS2-x\n")
            K.write(self.sys, blocks + "dm-0/slaves/%s/size" % part, "1")

    def refused(self, *codes):
        rc, out, err = self.up()
        self.assertEqual(rc, 4, out + err)
        for c in codes:
            self.assertIn("pzup: error[%s]: %s\n  --> /" % (c, kernel.TITLES[c]), out)
            self.assertIn(c, err)
        self.assertIn("handbook page ref-kernel-by-hand.md", out)
        self.assertIn("running system is unchanged", err)
        self.assertIn(kernel.PAGE, err)
        calls = self.m.calls
        gone = calls.index(["/usr/bin/podman", "rmi", "--ignore", "localhost/puzzleos-custom:next"])
        self.assertLess(calls.index(["/usr/bin/podman", "image", "unmount", "b" * 64]), gone)
        self.untouched()
        return out

    def passes(self):
        rc, out, err = self.up()
        self.assertEqual(rc, 0, out + err)
        self.assertIn(["/usr/bin/bootc", "upgrade"], self.m.calls)
        self.assertIn(["/usr/bin/podman", "image", "unmount", "b" * 64], self.m.calls)
        return out

    def test_a_good_own_kernel(self):
        out = self.passes()
        self.assertIn("[ok] the kernel", out)
        self.assertNotIn("MokNew", out)
        self.assertIn(["/usr/bin/podman", "image", "mount", "b" * 64], self.m.calls)

    def test_fedoras_kernel_is_left_alone(self):
        os.rename(os.path.join(self.image, "usr/lib/modules", OWN), os.path.join(self.image, "usr/lib/modules/7.0.0-1.fc45.x86_64"))
        self.k("vmlinuz", "k", "7.0.0-1.fc45.x86_64")
        put(self.sys, "etc/puzzle/hand/id.key", PRIVATE)
        out = self.passes()
        self.assertNotIn("checking the kernel", out)
        self.assertNotIn("[ok] the kernel\n", out)
        self.assertFalse([c for c in self.m.calls if c[0] == "/usr/bin/findmnt"])

    def test_two_kernels(self):
        K.stock_kernel(self.image, "7.0.0-1.fc45.x86_64", K.pe(SIG))
        self.refused("I0601")

    def test_no_modules(self):
        os.unlink(os.path.join(self.image, "usr/lib/modules", OWN, "modules.dep"))
        self.refused("I0602")

    def test_missing_option_follows_the_running_disk(self):
        self.k("config", K.config([s for s in K.SYMBOLS if s != "DM_CRYPT"]))
        self.assertNotIn("CONFIG_DM_CRYPT", self.up()[1])
        self.disk("nvme0n1p3", encrypted=True)
        put(self.sys, "etc/puzzle/hand/policy.json", "[]")
        self.m.calls.clear()
        rc, out, err = self.up()
        self.assertEqual(rc, 4, out + err)
        self.assertIn("not set: CONFIG_DM_CRYPT CONFIG_BLK_DEV_NVME\n", out)

    def test_unsigned_kernel_and_modules(self):
        self.k("vmlinuz", K.pe())
        self.k("kernel/a.ko", "no signature")
        self.refused("I0604", "I0606")

    def test_without_secure_boot_unsigned_is_fine(self):
        self.var(kernel.SECUREBOOT, b"\x06\0\0\0\0")
        self.k("vmlinuz", K.pe())
        self.passes()

    def test_key_the_computer_does_not_know(self):
        self.var(VARS["MokListRT"], siglist(b"0\x82somebody-else-0000000000"))
        self.refused("I0605")

    def test_key_still_waiting_counts_and_is_said(self):
        self.var(VARS["MokListRT"], siglist(b"0\x82somebody-else-0000000000"))
        self.var(VARS["MokNew"], siglist(CERT))
        out = self.passes()
        self.assertIn("waiting in MokNew. Confirm it in MokManager at the next start", out)

    def test_key_beside_the_containerfile_of_the_running_system(self):
        put(self.sys, "etc/puzzle/hand/MOK.key", PRIVATE)
        self.assertIn("/etc/puzzle/hand/MOK.key (beside the Containerfile)", self.refused("I0607"))

    def test_signing_key_in_the_image(self):
        K.write(self.image, "etc/pki/own/MOK.key", PRIVATE)
        self.refused("I0607")

    def test_an_image_that_cannot_be_mounted(self):
        self.m.image = ""
        rc, out, err = self.up()
        self.assertEqual(rc, 4, out + err)
        self.assertIn("could not mount", out)
        self.untouched()

    def test_the_texts_are_those_of_pzck(self):
        self.assertEqual(kernel.TITLES, {c: M.icodes.CODES[c].title for c in M.icodes.CODES if c.startswith("I06")})


class Parsers(unittest.TestCase):
    def test_pe(self):
        self.assertEqual(kernel.pe_signature(K.pe(b"abcdefgh"))[8:], b"abcdefgh")
        self.assertEqual(kernel.pe_signature(K.pe()), b"")
        self.assertIsNone(kernel.pe_signature(b"ELF"))
        self.assertIsNone(kernel.pe_signature(b"MZ" + b"\0" * 10))

    def test_modulus_of_both_key_forms(self):
        for pkcs8 in (True, False):
            self.assertEqual(kernel.rsa_modulus(rsa_key(MODULUS, pkcs8).encode()), der(2, MODULUS), pkcs8)
        self.assertIsNone(kernel.rsa_modulus(rsa_key(b"short").encode()))
        self.assertIsNone(kernel.rsa_modulus(b"-----BEGIN PRIVATE KEY-----\nMII=\n-----END PRIVATE KEY-----\n"))

    def test_signature_lists(self):
        data = siglist(b"A" * 20, b"B" * 30) + siglist(b"H" * 32, kind=b"h" * 16)[4:] + siglist(b"C" * 20)[4:]
        self.assertEqual(kernel.certificates(data), [b"A" * 20, b"B" * 30, b"C" * 20])
        self.assertEqual(kernel.certificates(data[:40]), [])
        self.assertEqual(kernel.certificates(b""), [])


class Handbook(unittest.TestCase):
    """The lines that the real test builds are the lines the page tells the reader to write."""

    def read(self, *rel):
        with open(os.path.join(*rel), encoding="utf-8") as f:
            return f.read()

    def test_every_line_of_the_build_files_is_in_the_page(self):
        page = [l.strip() for l in self.read(H.ROOT, "docs/manual/kernel-by-hand.md").splitlines()]
        for name in ("Containerfile.kernel", "Containerfile.system"):
            for line in self.read(HERE, "own-kernel", name).splitlines():
                if line.strip():
                    self.assertIn(line.strip(), page, name)

    def test_the_private_key_is_only_a_build_secret(self):
        text = self.read(HERE, "own-kernel", "Containerfile.kernel")
        self.assertNotIn("MOK.key", text)
        self.assertEqual(text.count("--mount=type=secret,id=mokkey"), 1)
        self.assertIn("certs/signing_key.pem", text.split("FROM build AS sign")[0])

    def test_pzup_does_not_pull_the_own_kernel(self):
        images, _ = H.hand.read_uses(self.read(HERE, "own-kernel", "Containerfile.system"))
        self.assertEqual(images, [])

    def test_the_reference_names_every_needed_option(self):
        ref = self.read(H.ROOT, "docs/manual/ref-kernel-by-hand.md")

        for s in kernel.needed("btrfs", True, "nvme0n1p3") + ["BLK_DEV_SD", "VIRTIO_BLK", "MMC_BLOCK"]:
            self.assertIn("`%s`" % s, ref, s)


if __name__ == "__main__":
    unittest.main()
