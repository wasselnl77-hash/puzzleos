# A kernel of your own: reference

The options, checks and files of [A kernel of your own](kernel-by-hand.md). That chapter is not tested yet.

## Options the system needs

"Seen" says what was found on a running PuzzleOS 45 (kernel 7.3.9): in `/usr/lib/modules/*/config`, `lsmod`,
`findmnt` and the files of `dracut` and `ostree`. All names without `CONFIG_`.

| Options | Why | Seen |
|---|---|---|
| `BTRFS_FS` | the root, `/var` and your home are btrfs | `findmnt /sysroot` |
| `EXT4_FS` | `/boot` | mounted as ext4 |
| `VFAT_FS`, `FAT_FS`, `NLS_CODEPAGE_437`, `NLS_ASCII` | the EFI partition and its mount options | `codepage=437,iocharset=ascii` |
| `EFI`, `EFI_STUB`, `EFIVAR_FS`, `EFI_PARTITION` | start by UEFI firmware, read its variables, GPT | `=y` |
| `BLK_DEV_DM`, `DM_CRYPT` | the encrypted disk | `DM_CRYPT=m` |
| `CRYPTO_XTS`, `CRYPTO_AES`, `CRYPTO_AES_NI_INTEL` | the default cipher of LUKS, and its fast version | `=y` |
| `CRYPTO_SHA256`, `CRYPTO_SHA512`, `CRYPTO_USER_API_HASH`, `CRYPTO_USER_API_SKCIPHER` | `cryptsetup` | `=y` |
| `CRYPTO_ADIANTUM` | only if you chose that cipher | `=m` |
| `EROFS_FS`, `EROFS_FS_XATTR`, `EROFS_FS_SECURITY`, `EROFS_FS_POSIX_ACL` | the image of the root (*composefs*) with its labels | `erofs` loaded |
| `EROFS_FS_BACKED_BY_FILE` | that image is mounted from a file, without a loop device | `=y`, `loop` not loaded |
| `OVERLAY_FS` | the root is an overlay over the image and the object store | `overlay composefs`, `composefs.enabled = yes` |
| `FS_VERITY` | checks file contents; this system does not demand it (`yes`, not `verity`) | `=y`, objects not protected |
| `BLK_DEV_LOOP` | not needed for the root; keep it for other tools that mount image files | `=m` |
| `SECURITY`, `SECURITY_SELINUX`, `SECURITY_SELINUX_BOOTPARAM`, `DEFAULT_SECURITY_SELINUX`, `AUDIT` | SELinux | enforcing labels |
| `BLK_DEV_NVME` | NVMe disks | `=m` |
| `SATA_AHCI`, `ATA`, `BLK_DEV_SD` | SATA disks | `=y` |
| `VIRTIO_BLK`, `VIRTIO_PCI` | the disk of a virtual machine | `=y` |
| `MMC_BLOCK` | eMMC disks and card readers | not looked at |
| `USB_XHCI_HCD`, `USB_STORAGE`, `USB_UAS` | USB, sticks and disks | `=y`, `=m` |
| `USB_HID`, `HID_GENERIC`, `KEYBOARD_ATKBD`, `SERIO_I8042`, `I2C_HID_ACPI` | the keyboard that types the passphrase | `i2c_hid_acpi` loaded |
| `SYSFB_SIMPLEFB`, `DRM_SIMPLEDRM`, your graphics driver | a picture while the passphrase is asked | `=y`, `amdgpu=m` |
| `TCG_TPM`, `TCG_CRB`, `TCG_TIS` | the TPM chip; the initramfs carries its tools | `20-atomic-tpm-luks.conf` |
| `BLK_DEV_INITRD`, `RD_ZSTD` | the initramfs, compressed with zstd | `10-compression.conf` |
| `DEVTMPFS`, `TMPFS`, `TMPFS_XATTR`, `CGROUPS`, `BPF_SYSCALL`, `CGROUP_BPF`, `SECCOMP_FILTER` | `systemd` | `=y` |
| `NAMESPACES`, `USER_NS`, `AUTOFS_FS`, `FHANDLE`, `TIMERFD`, `SIGNALFD`, `EPOLL`, `INOTIFY_USER`, `UNIX` | `systemd`, `podman` | `=y` |
| `ZRAM`, `ZSMALLOC`, `ZRAM_BACKEND_ZSTD` | compressed swap in memory | swap is `/dev/zram0` |
| `MODULE_SIG`, `MODULE_SIG_ALL` | signed modules | `=y` |
| `SECURITY_LOCKDOWN_LSM`, `LOCK_DOWN_KERNEL_FORCE_INTEGRITY` | lockdown, see below | Fedora uses its own option |

Where Fedora's configuration differs from kernel.org:

- `LOCK_DOWN_IN_EFI_SECURE_BOOT` exists in Fedora's kernel only. `olddefconfig` drops it without a word.
- Fedora signs modules with `MODULE_SIG_KEY_TYPE_MLDSA_87`. A version that does not know it picks another kind.
- `RUST=y` is dropped if the build has no Rust compiler. The stages of the chapter install none.
- `MODULE_COMPRESS_ALL` is off in Fedora's file (Fedora compresses when it packages). You may turn it on.

## What is checked

The same checks run in two places:

- `pzup`, on the image it has just built, when that image holds a kernel that is not Fedora's, or more than one. It
  asks the running computer about Secure Boot, the trusted keys and the disk. A failed check stops the update: nothing
  is staged. With Fedora's kernel `pzup` only looks at the folder name.
- `pzck`, from the console stick, on a system made by hand, during an installation.

On the stick each code also has a page, `man pzinstall-CODE`. The installed system has no such pages: use this table.

| Code | Meaning | Judged for |
|---|---|---|
| `I0601` | The image holds more than one kernel. | any kernel |
| `I0602` | A kernel is without its modules. | any kernel |
| `I0603` | The kernel was built without something this system starts with. | yours |
| `I0604` | The kernel is not signed and Secure Boot is on. | any kernel |
| `I0605` | This computer does not trust the signature of the kernel. | yours |
| `I0606` | Modules of the kernel are not signed and Secure Boot is on. | yours |
| `I0607` | A private signing key is inside the image. | any kernel |

"Yours" means a version name without `.fc` and a number.

A certificate that is only waiting to be enrolled (`MokNew`) counts. `pzup` then says that you must confirm it at the
next start.

What the checks do not see:

- They do not verify a signature. They look whether there is one, and whether a trusted certificate is inside it.
- They read a sample of the modules, not all of them.
- They do not open the initramfs.
- They look for a key in the finished system, not in the older layers of an image. An encrypted key is only noticed
  beside the `Containerfile`.
- A few options only: the disk, the file systems, encryption, SELinux, the initramfs. A kernel without your Wi-Fi
  driver passes.
- `pzck` needs a disk with exactly one version, so it does not run after updates.

## Files and names

| Name | What it is |
|---|---|
| `/var/lib/containers/kernel/Containerfile.kernel` | how your kernel is built |
| `/var/lib/containers/kernel/config` | your configuration |
| `/var/lib/containers/kernel/MOK.pem` | the public certificate, for the build |
| `/var/roothome/kernel-key/MOK.key` | the private key. Never in an image. |
| `/var/roothome/kernel-key/MOK.der` | the certificate in the form `mokutil` reads |
| `localhost/kernel-tools` | the compiler and the source |
| `localhost/own-kernel:VERSION-own1` | the finished, signed kernel |
| `/usr/lib/modules/VERSION/` | in the system: `vmlinuz`, `initramfs.img`, `config`, the modules |

## Commands

| Command | What it is for |
|---|---|
| `gpg --locate-keys`, `--fingerprint`, `--verify` | get a key, show it, check the source |
| `make olddefconfig`, `localmodconfig`, `listnewconfig`, `menuconfig` | the configuration |
| `make -j N`, `modules_install`, `-s kernelrelease` | compile, install modules, print the version |
| `openssl req`, `openssl x509` | make the key, convert the certificate |
| `sbsign`, `sbverify` | sign the kernel, check the signature |
| `depmod -a`, `dracut` | module index, initramfs |
| `mokutil --import`, `--list-new`, `--test-key`, `--delete`, `--export` | the keys the computer trusts |
| `ostree admin pin`, `bootc rollback` | keep a version, start the previous one |

A certificate whose `extendedKeyUsage` is `1.3.6.1.4.1.2312.16.1.2` is for modules only: the boot loader refuses a
kernel signed with it.
