"""For namespace.sh: runs inside the built tree and makes a real ostree sysroot with two versions.
SPDX-License-Identifier: Apache-2.0"""
import os, subprocess, sys, ctypes, shutil
env = {"PATH": "/usr/bin", "LC_ALL": "C.UTF-8", "OSTREE_SYSROOT_DEBUG": "mutable-deployments,no-xattrs"}
def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True, env=env)
    if r.returncode: sys.exit("%s: %s%s" % (a, r.stdout, r.stderr))
    return r.stdout
def w(p, t, mode=0o644):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(t); os.chmod(p, mode)
S = "/root/target"
os.makedirs(S)
sh("ostree", "admin", "init-fs", "--modern", S)
sh("ostree", "admin", "--sysroot=" + S, "os-init", "default")
sh("ostree", "--repo=%s/ostree/repo" % S, "config", "set", "sysroot.bootloader", "none")
sys.path.insert(0, "/usr/lib/flshbos")
import auth
h = auth.crypt(b"correct horse", b"$y$j9T$F5Jx5fExrKuPp53xLKQ..1$").decode()
for n, ver in ((1, "45.1"), (2, "45.2")):
    t = "/root/tree%d" % n
    w(t + "/usr/lib/modules/7.0.0/vmlinuz", "k%d" % n)
    w(t + "/usr/lib/modules/7.0.0/initramfs.img", "i")
    w(t + "/usr/lib/os-release", 'PRETTY_NAME="T %s"\nID=t\nVERSION_ID=%s\n' % (ver, ver))
    w(t + "/usr/etc/passwd", "root:x:0:0::/root:/bin/sh\nanna:x:1000:1000::/var/home/anna:/bin/bash\nben:x:1001:1001::/var/home/ben:/bin/bash\n")
    w(t + "/usr/etc/shadow", "root:!:1::::::\nanna:%s:1::::::\nben:%s:1::::::\n" % (h, h), 0o600)
    w(t + "/usr/etc/group", "wheel:x:10:anna\nanna:x:1000:\nben:x:1001:\n")
    w(t + "/usr/etc/os-release", "ID=t\n")
    w(t + "/usr/etc/hostname", "box%d\n" % n)
    meta = '--add-metadata-string=version=%s' % ver
    sh("ostree", "--repo=%s/ostree/repo" % S, "commit", "--branch=v%d" % n, "--no-xattrs", "--tree=dir=" + t, meta,
       '--timestamp=2026-12-%d 10:00:00 +0000' % (10 * n))
    sh("ostree", "admin", "--sysroot=" + S, "deploy", "--os=default", "--karg=root=UUID=x", "v%d" % n)
var = S + "/ostree/deploy/default/var"
for u, uid in (("anna", 1000), ("ben", 1001)):
    home = var + "/home/" + u
    os.makedirs(home + "/Documents", exist_ok=True)
    w(home + "/Documents/note-%s.txt" % u, "hello\n", 0o600)
    for p in (home, home + "/Documents", home + "/Documents/note-%s.txt" % u):
        os.chown(p, uid, uid)
    os.chmod(home, 0o700)
os.makedirs(S + "/boot/grub2", exist_ok=True)
sh("grub2-editenv", S + "/boot/grub2/grubenv", "create")
sh("grub2-editenv", S + "/boot/grub2/grubenv", "set", "unstick_try=spare")
print(sh("ostree", "admin", "--sysroot=" + S, "status"))
