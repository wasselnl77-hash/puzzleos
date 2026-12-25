# Install by hand: reference

The commands of [Install by hand](install-by-hand.md), their arguments, their exit codes, the files they use and every
diagnostic. They exist on the console stick only, and not on the 0.4 ISO of the releases page: build a console ISO
from the current source ([Building PuzzleOS yourself](build.md)). The tools `pzinit`, `pzls`, `pzcat`, `pzadd`,
`pzrm`, `pzdump` and `pzmk` are the ones described in [the pieces reference](ref-pieces.md); this page says what is
different on the stick.

## Commands

| Command | What it does | Root |
|---|---|---|
| `puzzle install` | Prints the steps in order and does nothing else. | no |
| `lsdk` | Lists the disks. Says why a disk would not be offered by the guided installer (the stick, mounted). | no |
| `wlctl dev` | Lists Wi-Fi devices. | no |
| `wlctl scan DEVICE` | Asks the card to scan. | yes |
| `wlctl ls DEVICE` | Lists the networks found, strongest first. | no |
| `wlctl assoc DEVICE SSID` | Asks for the passphrase and connects. A wrong passphrase leaves nothing behind. | yes |
| `pzmk` | Builds the image. On the stick it refuses unless `/var/lib/containers` is a disk mount (`I0118`). | yes |
| `pzdd TARGET` | Writes the built image to the mounted target and prepares the new system. | yes |
| `pzroot TARGET [COMMAND ...]` | Enters the new system with `chroot` and the usual mounts. Without a command: a login shell. | yes |
| `pzkey -f [FINGERPRINT]` | Compares a typed fingerprint with the signing key of the new system. | yes |
| `pzarg "ARGUMENT ..."` | Sets kernel arguments of the new system after checking them against the disk. | yes |
| `pzck [TARGET]` | Checks everything and lists every failed diagnostic. | yes |
| `pzseal` | Seals the new system and releases the disk. | yes |

Every command exits with 0 on success and 1 on a diagnostic. `pzroot` exits with the status of the command it ran.
`pzck` uses `/mnt` unless you give a `TARGET`. `pzkey` and `pzarg` always work on `/mnt`. `pzseal` uses the target of
the last passing `pzck`.

### pzdd

Checks, in this order: root user, `TARGET` is a mount point, it is btrfs, `TARGET/boot` is ext4, `TARGET/boot/efi` is
vfat, `/var/lib/containers` is a mount of a disk file system on the same file system as the target, the target holds
nothing but the mount points, `pzmk` built and checked an image, the recipe is the one it was built from, the stick
was started with UEFI (`I0126`), the EFI partition holds no files and can be identified (`I0125`). Only then it runs:

```
podman run --rm --privileged --pid=host --net=host --security-opt label=disable -v /dev:/dev
  -v /var/lib/containers:/var/lib/containers -v TARGET:/target localhost/puzzleos-custom:current
  bootc install to-filesystem --target-transport containers-storage
  --target-imgref localhost/puzzleos-custom:current --enforce-container-sigpolicy --skip-finalize
  --root-mount-spec UUID=... --bootloader none --karg systemd.gpt_auto=0 /target
```

and then, in the same kind of container, `bootupctl backend install --write-uuid /target`, which writes the boot loader
to the mounted EFI partition only. `systemd.gpt_auto=0` keeps systemd from using the swap or `/home` of another Linux
on the same disk; swap of your own belongs into `/etc/fstab`.

Afterwards it writes into the new system: `/etc/puzzle/recipe`, `/var/lib/puzzle/state.json` (the build state with a
`switched` entry, so that `pzup` works) and `/var/lib/puzzle/build/`, a line in `/etc/fstab` for the build storage, a
line
in `/etc/crypttab` if the root is encrypted. It turns off every enabled service except units whose names begin with
`systemd-`, `dbus`, `getty`, `autovt`, `console-getty`, `serial-getty`, `ostree-`, `plymouth`, `auditd`, `selinux-`;
units that the image enables by a link below `/usr` are masked. It sets the security labels (`setfiles` with the
policy of the new system) on `/etc`, `/var/lib/puzzle` and `/var/lib/containers`. If there is
another EFI partition, `/boot/efi` is added to the new system's fstab and the boot loader is updated only while it is
mounted. Last, `efibootmgr --create` adds the firmware entry PuzzleOS; if the firmware refuses it, `pzdd` says so and
finishes all the same. The log is
`/var/log/puzzle-install.log`.

### pzroot

Mounts, in this order, below the deployment directory: `/var` (the state of the system), `/proc`, `/sys`, `/dev`, a
fresh
`/run`, `/boot` (with the EFI partition). Then `chroot`. At the end it unmounts them in reverse order, also after an
error, and sets the labels of `/etc` and `/var/home`. The network of the stick is not available inside.

### pzkey

The fingerprint is the first 40 hexadecimal digits of the SHA-256 of the DER form of the public key. Spaces and
colons in
what you type are ignored. The key is the file that `transports.docker["ghcr.io/wasselnl77-hash/puzzleos:latest"]` of
the
new system's `/etc/containers/policy.json` names. It must also be the key that the console itself carries (`I0106`).
The pass is recorded in `/run/puzzle/key.json` and is part of what
`pzseal` checks.

### pzck and pzseal

`pzck` checks: the key (`I0104`), the kernel arguments of the boot entry that ostree wrote (`I0217`), the entry and the
files it names (`I0223`), the firmware entry (`I0226`), who can administer (`I0331`), who can log in (`I0332`), the
UUIDs in `fstab` (`I0351`), `/var/home` for Put (`I0360`), the recipe (`I0151`). A pass is written to
`/run/puzzle/ck.json` with the boot time and a SHA-256 over the files named in `pzinstall-I0492`.

`pzseal` needs that file, not older than 300 seconds of boot time, and the same hash now. It writes
`/etc/puzzle/sealed` into the new system, runs `sync`, unmounts the target and `/var/lib/containers`, closes the
encrypted
device and prints `gg.` as the last line. If anything fails it prints a diagnostic and no `gg.`

## Files

| File | What |
|---|---|
| `/etc/puzzle/live` | Marks the console stick. Its presence turns on the disk check of `pzmk`. |
| `/etc/puzzle/recipe` | The recipe, on the stick (memory) and in the new system. |
| `/var/lib/containers` | Image storage of the build. On the stick it must be a disk mount. |
| `/var/lib/containers/pz-tmp` | Where `podman` unpacks downloads on the stick (`TMPDIR`). |
| `/run/puzzle/key.json`, `/run/puzzle/ck.json` | The records of `pzkey` and `pzck`. In memory, gone after a restart. |
| `/var/log/puzzle-install.log` | What `pzdd` ran and its output. |

## The diagnostics

Dry, one line of what is wrong, a place, notes with facts. No hints. Each code has a page on the stick:
`man pzinstall-CODE` and `/usr/share/doc/puzzle/pzinstall-CODE.md`. `man pzinstall-errors` lists them.

| Code | Title | Step |
|---|---|---|
| `I0001` | malformed invocation | any |
| `I0002` | not running as root | any |
| `I0010` | no wireless device | wlctl |
| `I0011` | network not in the scan results | wlctl |
| `I0012` | association failed | wlctl |
| `I0104` | trust anchor not established | pzkey |
| `I0106` | signing key of the console differs from the key of the new system | pzkey |
| `I0111` | target is not a mount point | pzdd, pzroot, pzarg, pzck, pzseal |
| `I0112` | no built image | pzdd |
| `I0113` | recipe changed since the build | pzdd |
| `I0118` | build storage is not on a disk file system | pzmk, pzdd |
| `I0119` | build storage and target are on different file systems | pzdd |
| `I0121` | root file system of the target is not btrfs | pzdd |
| `I0122` | /boot of the target is not a separate ext4 file system | pzdd |
| `I0123` | /boot/efi of the target is not a FAT file system | pzdd |
| `I0124` | target is not empty | pzdd |
| `I0125` | the EFI partition of the target cannot be used | pzdd |
| `I0126` | the console was not started in UEFI mode | pzdd |
| `I0130` | bootc install failed | pzdd |
| `I0140` | no deployment found at the target | pzroot, pzarg, pzck |
| `I0151` | recipe of the new system differs from the recipe that was built | pzck |
| `I0217` | kernel command line does not resolve a root | pzarg, pzck |
| `I0223` | no bootable entry references the deployed kernel | pzck |
| `I0226` | no firmware boot entry loads the boot loader | pzck |
| `I0331` | no principal can elevate | pzck |
| `I0332` | no account has a usable password | pzck |
| `I0351` | fstab entry does not resolve | pzck |
| `I0360` | put is in the recipe, /var/home is not a subvolume | pzck |
| `I0490` | verification stale (seal window elapsed) | pzseal |
| `I0491` | no passing verification | pzseal |
| `I0492` | state changed since verification | pzseal |
| `I0495` | target could not be released | pzseal |
