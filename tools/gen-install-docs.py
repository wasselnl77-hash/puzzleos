#!/usr/bin/python3
"""Generates the documentation of the manual installation from ONE source (this file + the catalog in icodes.py):
   console_files/usr/share/man/man7/pzinstall.7, pzinstall-errors.7, pzinstall-I0xxx.7
   console_files/usr/share/doc/puzzle/pzinstall.md, pzinstall-errors.md, pzinstall-I0xxx.md
Same block model and renderers as tools/gen-pry-docs.py. `--check` fails when a committed file differs.
Run:  python3 tools/gen-install-docs.py [--check]      SPDX-License-Identifier: Apache-2.0"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("genpry", os.path.join(ROOT, "tools", "gen-pry-docs.py"))
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
sys.path.insert(0, os.environ.get("PUZZLE_LIB_FOR_DOCS", os.path.join(ROOT, "console_files", "usr", "lib", "puzzle")))
from puzzlelib import icodes  # noqa: E402

MAN = os.path.join(ROOT, "console_files", "usr", "share", "man", "man7")
DOC = os.path.join(ROOT, "console_files", "usr", "share", "doc", "puzzle")
MANUAL = "PuzzleOS installation"

MAIN = """## DESCRIPTION

`puzzle install` installs PuzzleOS by hand, in the way Arch and Gentoo are installed. Nothing is done for you: you
partition, format and mount the disk with the ordinary tools, write a recipe with the pz commands, build the system
from it, write it to the disk, step into it, and finish it. Every step is a program with one job and a real reason.

The system that results is the same kind of system as the one `puzzle install base` makes: a bootc and ostree system
that updates from its image. The differences are that you chose every piece and that nothing runs that you did not
turn on.

## STEPS

- Network: `wlctl dev`, `wlctl scan DEVICE`, `wlctl ls DEVICE`, `wlctl assoc DEVICE SSID`, then `ping -c 3 ghcr.io`. A cable needs nothing.
- Disk: `lsdk`, `fdisk`, optionally `cryptsetup luksFormat` and `cryptsetup open`, `mkfs.fat`, `mkfs.ext4`, `mkfs.btrfs`.
- Mount, in this order:

    mount /dev/mapper/root /mnt
    btrfs subvolume create /mnt/root /mnt/scratch
    umount /mnt
    mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt
    mount --mkdir /dev/vda2 /mnt/boot
    mount --mkdir /dev/vda1 /mnt/boot/efi
    mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers

- Recipe: `pzinit`, `pzls`, `pzcat NAME`, `pzadd NAME`, `pzrm NAME`, `pzdump`.
- Build: `pzmk`. It builds into /var/lib/containers, which is the disk, because the console runs from memory.
- Write: `pzdd /mnt`. If there is a second EFI partition (another system), it installs the boot loader only to yours, adds a firmware entry named PuzzleOS and removes none.
- Inside: `pzroot /mnt`.
- Last steps, each with its own diagnostic when it is wrong: `pzkey -f`, `pzarg "ARGUMENTS"`, `efibootmgr`, `useradd`, `passwd`, `usermod -aG wheel`, `visudo`, `systemctl enable`, `systemd-firstboot`, `pzck`, `pzseal`.

## THE LAST STEPS

- `pzkey -f` asks for the fingerprint of the PuzzleOS signing key, which is published outside the image. It is compared with the key that the new system's signature policy demands. Purpose: the image is the one you meant.
- `pzarg "root=UUID=... rw rootflags=subvol=root,compress=zstd:1"` sets the kernel command line of the new system. Purpose: you know how the system finds its root. `pzdd` leaves out exactly what it cannot know. `pzarg` edits the `options` line of the boot entry that ostree wrote.
- `efibootmgr -v` shows the firmware boot entries. `pzdd` has already added one (named PuzzleOS, it starts the shim on your EFI partition); `efibootmgr --create ...` is for a firmware that refused or lost it. Purpose: you know what the firmware starts.
- `useradd`, `passwd`, `usermod -aG wheel`, `visudo` inside `pzroot`. A new user has no administrator rights. Purpose: nothing has rights you did not give.
- `systemctl enable` inside `pzroot`. After `pzdd` the services are off, the network included (boot loader updates stay on). Purpose: only what you chose runs.
- `systemd-firstboot` inside `pzroot` sets language, keyboard and time zone. Purpose: nothing is decided for you.
- `pzck` runs every check and lists every failed diagnostic. `pzseal` works only within 5 minutes after a passing `pzck`, only if nothing changed since, and then releases the disk.

The very last output line of `pzseal` is `gg.`

## MANUAL MODE

`puzzle install manual` swaps in a signature policy that rejects every image and stops NetworkManager. `pzinit`,
`pzadd`, `pzrm`, `pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse there. The system is a Containerfile that you
write, built with `podman`, installed with `bootc install to-filesystem` and finished by hand. `pzck` checks the
result. The handbook is /usr/share/doc/puzzle/install-manual.md. `puzzle install` leaves the mode. In that mode the
RESOLUTION sections of the pages that name a refused program do not apply.

## THE BOOT ENTRY

ostree writes the boot entries again at every update, from the deployments it knows. A file written by hand in
/boot/loader/entries is not one of them: ostree takes it for a deployment, and /boot is read-only on a running system. What lasts is the kernel command line
(ostree keeps the arguments of the booted deployment for the next one: `pzarg`) and the firmware entry (`efibootmgr`),
which no update touches. In the test, a file copied by hand into /boot/loader/entries was counted by ostree as a second deployment of the same system and renamed with the next update, and a new deployment carried the arguments of the booted entry. `pzck` therefore checks the entry that ostree wrote (I0223) and the firmware entry (I0226).

## DIAGNOSTICS

Style: dry, compiler-like, no hints. One page per code: `man pzinstall-I0217`, and /usr/share/doc/puzzle/pzinstall-I0217.md.
The list is in `pzinstall-errors`(7).

## SEE ALSO

`pzinstall-errors`(7), `bootc-install-to-filesystem`(8), `ostree-admin-kargs`(1), `efibootmgr`(8), `cryptsetup`(8), `fdisk`(8).
"""

ERRORS_INTRO = """Every diagnostic of the manual installation has a code, a page and a place in the sequence of steps."""

PROSE = {
    "I0001": dict(
        MEANING="The command line is not one the program understands: an argument is missing, there are too many, or one contains characters the program does not accept.",
        RATIONALE="The programs run as root on a disk. They take a small closed set of arguments and refuse to guess.",
        RESOLUTION="Use the usage line printed in the note.",
        VERIFICATION="The usage line is printed again by running the program without arguments."),
    "I0002": dict(
        MEANING="The program was not started by root.",
        RATIONALE="Every step writes to disks, mounts or the new system's files.",
        RESOLUTION="Run it as root. The console logs in as root by itself.",
        VERIFICATION="`id -u` prints 0."),
    "I0010": dict(
        MEANING="`wlctl` found no Wi-Fi device, or NetworkManager did not accept the device name.",
        RATIONALE="No device, no scan. The console ships firmware for common cards only.",
        RESOLUTION="Check that the card is supported (`dmesg`, `ip link`). A cable needs no Wi-Fi.",
        VERIFICATION="`nmcli device` lists a device of type wifi."),
    "I0011": dict(
        MEANING="The network named in `wlctl assoc` is not in the last scan.",
        RATIONALE="A passphrase is only asked for a network that exists, so nothing is stored for a typing error.",
        RESOLUTION="Run `wlctl scan DEVICE`, then `wlctl ls DEVICE`, and type the name as listed.",
        VERIFICATION="`wlctl ls DEVICE` shows the name."),
    "I0012": dict(
        MEANING="NetworkManager did not bring the connection up. Usually the passphrase is wrong.",
        RATIONALE="The connection file is removed again, so a wrong passphrase leaves nothing behind.",
        RESOLUTION="Run `wlctl assoc DEVICE SSID` again.",
        VERIFICATION="`ping -c 3 ghcr.io` answers."),
    "I0104": dict(
        MEANING="The fingerprint you typed is not the fingerprint of the signing key that the new system's signature policy demands for the PuzzleOS image, or the new system names no such key, or `pzck` finds that `pzkey` has not passed for this key file.",
        RATIONALE="The signature check protects updates only if the key is the right one. The key file travels in the image, so the image cannot vouch for it. You compare it with a value published somewhere else (the PuzzleOS web site and the handbook).",
        STATE_EXTRA="The fingerprint is the first 40 hexadecimal digits of the SHA-256 of the DER form of the public key; all 64 digits are accepted too. The key file is found through `transports.docker[\"ghcr.io/wasselnl77-hash/puzzleos:latest\"][0].keyPath` in /etc/containers/policy.json of the new system. A pass is recorded in /run/puzzle/key.json together with the SHA-256 of the file.",
        RESOLUTION="Type the published fingerprint again: `pzkey -f`. If it does not match, the image is not the one you meant: stop.",
        VERIFICATION="`pzkey -f` prints the fingerprint and the file name."),
    "I0106": dict(
        MEANING="The key the console used to verify the download is not the key the new system trusts.",
        RATIONALE="The signature of the download was checked with the console's key. If the new system trusts another one, its first update would be judged by a different anchor than the install was.",
        RESOLUTION="Use a console and an image of the same release.",
        VERIFICATION="Both fingerprints in the note are equal."),
    "I0111": dict(
        MEANING="The path is not a mount point.",
        RATIONALE="Every step works on the file systems you mounted. A directory that only looks like one would be written to the memory of the console.",
        RESOLUTION="Mount the target (see `pzinstall`(7)).",
        VERIFICATION="`findmnt -M /mnt` prints one line."),
    "I0112": dict(
        MEANING="There is no image that `pzmk` built and checked, or it is not in the image storage any more.",
        RATIONALE="`pzdd` writes the image that `pzmk` built, never an image from anywhere else.",
        RESOLUTION="Run `pzmk` again.",
        VERIFICATION="`podman image exists localhost/puzzleos-custom:current` exits with 0."),
    "I0113": dict(
        MEANING="The recipe is not the one the image was built from.",
        RATIONALE="The system you install must be the system you wrote down.",
        RESOLUTION="Run `pzmk` again.",
        VERIFICATION="`pzdump` says the last build matches the recipe."),
    "I0118": dict(
        MEANING="/var/lib/containers is not a mount of a disk file system (btrfs, ext4 or xfs).",
        RATIONALE="The console runs from memory. Pulling and building several gigabytes there fills it and stops the machine. The build goes into the disk you install to.",
        STATE_EXTRA="Any of btrfs, ext4 and xfs is accepted here; `pzdd` accepts only a subvolume of the target's btrfs (I0119).",
        RESOLUTION="Mount a subvolume of the target's file system there: `mount --mkdir -o subvol=scratch /dev/mapper/root /var/lib/containers`.",
        VERIFICATION="`findmnt -M /var/lib/containers` prints one line with a disk file system."),
    "I0119": dict(
        MEANING="/var/lib/containers and the target are on different file systems.",
        RATIONALE="After the install the system mounts that subvolume again at /var/lib/containers and finds the image it follows for updates there. That works only if it is on the file system of the system.",
        RESOLUTION="Mount a subvolume of the target's btrfs at /var/lib/containers.",
        VERIFICATION="`findmnt -o UUID -M /var/lib/containers` and `findmnt -o UUID -M /mnt` print the same UUID."),
    "I0121": dict(
        MEANING="The root of the target is not btrfs.",
        RATIONALE="PuzzleOS is installed to btrfs: Put needs it and the image declares it. ext4 and xfs are not offered because they have not been installed and booted by anyone here.",
        RESOLUTION="`mkfs.btrfs` on the root partition (or on /dev/mapper/NAME).",
        VERIFICATION="`findmnt -no FSTYPE -M /mnt` prints btrfs."),
    "I0122": dict(
        MEANING="/boot of the target is not a mount of a separate ext4 file system.",
        RATIONALE="The boot loader reads the kernel and the boot entries from there; PuzzleOS keeps them on ext4, apart from the root.",
        RESOLUTION="`mkfs.ext4` on a 2 GiB partition and `mount --mkdir DEVICE /mnt/boot`.",
        VERIFICATION="`findmnt -no FSTYPE -M /mnt/boot` prints ext4."),
    "I0123": dict(
        MEANING="/boot/efi of the target is not a mount of a FAT file system.",
        RATIONALE="UEFI reads its boot loader from a FAT partition, the EFI system partition.",
        RESOLUTION="`mkfs.fat -F32` on a partition of type EFI System and `mount --mkdir DEVICE /mnt/boot/efi`.",
        VERIFICATION="`findmnt -no FSTYPE -M /mnt/boot/efi` prints vfat."),
    "I0124": dict(
        MEANING="The target holds something else than the empty mount points.",
        RATIONALE="`bootc install to-filesystem` expects an empty file system. What is there would be mixed into the new system.",
        STATE_EXTRA="Allowed: lost+found, boot, and below boot only lost+found and efi.",
        RESOLUTION="Mount the right subvolume, or empty it.",
        VERIFICATION="`ls -A /mnt` prints only `boot` (and lost+found)."),
    "I0125": dict(
        MEANING="The partition at /boot/efi of the target holds boot files already, or lsblk, /sys or blkid cannot tell which partition it is.",
        RATIONALE="Another system may start from those files. PuzzleOS needs an empty EFI partition of its own.",
        STATE_EXTRA="Refused: any file below TARGET/boot/efi/EFI, and any folder there other than BOOT and fedora. After a failed `pzdd` files of that try can be there: format your EFI partition again.",
        RESOLUTION="Mount your own, empty EFI partition at /mnt/boot/efi. `mkfs.fat -F32` empties a partition: whatever starts from it is gone, so be sure it is yours.",
        VERIFICATION="`find /mnt/boot/efi -type f` prints nothing before `pzdd`."),
    "I0126": dict(
        MEANING="The console was started in the old BIOS mode, not with UEFI.",
        RATIONALE="PuzzleOS starts with UEFI only. In BIOS mode no start entry can be made and the system would not start.",
        RESOLUTION="Set the firmware to UEFI mode (often: turn off \"Legacy\" or \"CSM\") and start the stick again.",
        VERIFICATION="`ls /sys/firmware/efi` lists files."),
    "I0130": dict(
        MEANING="`bootc install to-filesystem`, or the boot loader step after it, exited with an error. The last lines of its output are in the note.",
        RATIONALE="pzdd does not guess what a failed install left behind.",
        STATE_EXTRA="The command is `podman run --rm --privileged --pid=host --net=host --security-opt label=disable -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v TARGET:/target localhost/puzzleos-custom:current bootc install to-filesystem --target-transport containers-storage --target-imgref localhost/puzzleos-custom:current --enforce-container-sigpolicy --skip-finalize --root-mount-spec UUID=... --bootloader none --karg systemd.gpt_auto=0 /target`. Then, in the same kind of container: `bootupctl backend install --write-uuid /target`, which writes only to the EFI partition mounted at TARGET/boot/efi.",
        RESOLUTION="Read the output in /var/log/puzzle-install.log. Format the three partitions of the target and mount them again before the next `pzdd`.",
        VERIFICATION="The log ends with exit 0 after the next run."),
    "I0140": dict(
        MEANING="The target holds no deployment, or more than one.",
        RATIONALE="Everything after `pzdd` works on the one deployment that `pzdd` wrote.",
        STATE_EXTRA="A deployment is a directory /mnt/ostree/deploy/default/deploy/CHECKSUM.N.",
        RESOLUTION="Run `pzdd /mnt`.",
        VERIFICATION="`ls /mnt/ostree/deploy/default/deploy` lists one directory."),
    "I0151": dict(
        MEANING="The recipe in the new system is not the recipe the image was built from.",
        RATIONALE="A system whose recipe disagrees with its image would be rebuilt into something else at the next `pzup`.",
        RESOLUTION="Do not edit /etc/puzzle/recipe in the new system. Run `pzmk` and `pzdd` again.",
        VERIFICATION="`cmp /etc/puzzle/recipe /mnt/ostree/deploy/default/deploy/*/etc/puzzle/recipe` prints nothing."),
    "I0217": dict(
        MEANING="The kernel command line of the boot entry does not lead to the root file system of the target. The snippet shows the line and the part that is wrong.",
        RATIONALE="The kernel has no idea where the root is until the command line says so. `pzdd` writes the entry from what bootc knows and leaves the rest to you, because the rest is the part that differs between disks: the subvolume that is the root, the encrypted device that must be opened first, the keyboard that types the passphrase.",
        STATE_EXTRA="Checked against the target: exactly one `root=`, which is `UUID=` of the file system of /mnt (or its /dev path); `rw`; if /mnt is a btrfs subvolume, `rootflags=` with `subvol=NAME`; if /mnt is on an encrypted device, `rd.luks.uuid=` with the UUID of the device underneath (blkid). `pzarg` replaces the arguments of the same name and keeps the rest, then rewrites the `options` line of the entry that ostree wrote. ostree copies that line to the next deployment. `ostree admin kargs edit-in-place` in this version can only append, so it cannot replace an argument.",
        RESOLUTION="Read the UUIDs with `blkid`, the subvolume with `findmnt /mnt`, then run `pzarg \"root=UUID=... rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=...\"`.",
        VERIFICATION="`pzck` prints no I0217. After the first update, `cat /proc/cmdline` of the new system shows the same arguments."),
    "I0223": dict(
        MEANING="No boot entry that ostree wrote names the deployment, or the kernel or initramfs it names is missing from /boot.",
        RATIONALE="An entry that points nowhere starts nothing. The entry is checked, not written, because ostree writes it again at every update and drops entries it did not write.",
        STATE_EXTRA="Entries are /mnt/boot/loader/entries/*.conf. The one that counts has `ostree=` in its options and that path resolves to the deployment directory. Its `linux` and `initrd` files must exist below /mnt/boot.",
        RESOLUTION="Run `pzdd /mnt` again on a clean target.",
        VERIFICATION="`cat /mnt/boot/loader/entries/*.conf` shows `linux` and `initrd`, and `ls /mnt/boot` shows those files."),
    "I0226": dict(
        MEANING="The firmware has no boot entry that starts a file which exists on the EFI system partition of the target.",
        RATIONALE="`pzdd` adds a firmware entry named PuzzleOS (with `puzzle install manual` you add it yourself). A firmware may have refused or lost it, or the disk may have been moved to another machine, and then nothing tells the firmware what to start.",
        STATE_EXTRA="`efibootmgr -v` is read. An entry counts if its file path (`File(...)` or the path after the device) exists on the ESP (case-insensitive) and, when the entry carries a partition UUID, that UUID is the ESP's.",
        RESOLUTION="`efibootmgr -v` shows what the firmware has. `efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\\EFI\\fedora\\shimx64.efi'` with your disk and partition. `ls /mnt/boot/efi/EFI` shows what is there.",
        VERIFICATION="`efibootmgr -v` lists the entry and `pzck` prints no I0226."),
    "I0331": dict(
        MEANING="Nobody on the new system can become administrator.",
        RATIONALE="A user you create has no rights beyond their own files. If nobody can elevate, nothing on the system can be changed afterwards, updates included.",
        STATE_EXTRA="Satisfied when root has a password hash, or a member of the group wheel (or a user named in sudoers) has one and sudoers has an active rule for it. `%wheel ALL=(ALL) ALL` is active in the image.",
        RESOLUTION="Inside `pzroot`: `usermod -aG wheel NAME` and `passwd NAME`; `visudo` shows the rules.",
        VERIFICATION="`pzck` prints no I0331."),
    "I0332": dict(
        MEANING="No account of the new system has a usable password.",
        RATIONALE="Without one, nobody can log in at the console.",
        RESOLUTION="Inside `pzroot`: `useradd -m NAME` and `passwd NAME`.",
        VERIFICATION="The second field of the line in /etc/shadow starts with `$`."),
    "I0351": dict(
        MEANING="A UUID= line of the new system's fstab names a file system that does not exist.",
        RATIONALE="The system would wait for it at every start and then fall into emergency mode.",
        RESOLUTION="Correct the UUID (see `blkid`) with `vi` on /mnt/ostree/deploy/default/deploy/*/etc/fstab, or inside `pzroot`.",
        VERIFICATION="`blkid -U UUID` prints a device."),
    "I0360": dict(
        MEANING="The recipe has the piece put, and /var/home is not a btrfs subvolume of its own.",
        RATIONALE="Put makes read-only snapshots of /var/home. It can only do that to a subvolume.",
        RESOLUTION="Create a subvolume `home` next to `root` and `scratch`, and add a line `UUID=... /var/home btrfs subvol=home,compress=zstd:1 0 0` to the new system's /etc/fstab. Or remove the piece with `pzrm put` and build again.",
        VERIFICATION="`pzck` prints no I0360."),
    "I0490": dict(
        MEANING="More than 5 minutes have passed since the last passing `pzck`.",
        RATIONALE="A seal says: this state was checked and is the state that goes live. Minutes later nobody knows what changed in between.",
        STATE_EXTRA="The age is CLOCK_BOOTTIME now minus the value `pzck` stored in /run/puzzle/ck.json. The wall clock plays no part.",
        RESOLUTION="Run `pzck`, then `pzseal` within 5 minutes.",
        VERIFICATION="`pzseal` ends with `gg.`"),
    "I0491": dict(
        MEANING="There is no record of a passing `pzck` in this boot.",
        RATIONALE="Sealing without a check would seal an unknown state.",
        RESOLUTION="Run `pzck` until it prints `pzck: 0 diagnostics`.",
        VERIFICATION="/run/puzzle/ck.json exists."),
    "I0492": dict(
        MEANING="Something that `pzck` looked at has changed since it passed.",
        RATIONALE="A seal is against the state that was checked, not the state of a minute ago.",
        STATE_EXTRA="SHA-256 over: passwd, group, shadow, sudoers and sudoers.d, fstab, crypttab, the recipe, containers/policy.json of the new system, the boot entry, every link and file below /etc/systemd/system, and the record of `pzkey`.",
        RESOLUTION="Run `pzck` again, then `pzseal`.",
        VERIFICATION="`pzseal` ends with `gg.`"),
    "I0495": dict(
        MEANING="Something still uses the target, or `umount` or `cryptsetup close` failed. The note names the program or the command.",
        RATIONALE="The disk must be released before the computer restarts, or the last writes may not have reached it.",
        RESOLUTION="The note names a program that stands in the target or holds a file there: nothing was sealed or released yet. `cd /` in that shell (or end the program), then `pzseal` again. If `umount` itself failed: leave `pzroot`, then `umount -R /mnt`, `umount /var/lib/containers`, `cryptsetup close NAME`. `fuser -vm /mnt` shows who holds it.",
        VERIFICATION="`findmnt /mnt` prints nothing."),
    'I0100': dict(
        MEANING='`pzinit` was run in the manual mode.',
        RATIONALE='`puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='There is no menu to get back inside the mode. Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile). `puzzle install` leaves the mode.',
        VERIFICATION='`ls /run/puzzle/mode` says there is no such file.'),
    'I0101': dict(
        MEANING='`pzadd` or `pzrm` was run in the manual mode.',
        RATIONALE='The system is described by your Containerfile, not by a recipe. `puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile). `puzzle install` leaves the mode.',
        VERIFICATION='`podman build` takes your file.'),
    'I0102': dict(
        MEANING='`pzmk` was run in the manual mode.',
        RATIONALE='`puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 7 (Build). `puzzle install` leaves the mode.',
        VERIFICATION='`podman images` lists localhost/puzzleos-custom.'),
    'I0103': dict(
        MEANING='`pzdd` was run in the manual mode.',
        RATIONALE='`puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk). `puzzle install` leaves the mode.',
        VERIFICATION='`ls /mnt/ostree/deploy/default/deploy` lists one directory.'),
    'I0105': dict(
        MEANING='`pzroot` was run in the manual mode.',
        RATIONALE='`puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 10 (Inside). `puzzle install` leaves the mode.',
        VERIFICATION='You are in the new system.'),
    'I0107': dict(
        MEANING='`pzarg` was run in the manual mode.',
        RATIONALE='The kernel command line is part of the `bootc install` you type. `puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk). `puzzle install` leaves the mode.',
        VERIFICATION='`pzck` prints no I0217.'),
    'I0108': dict(
        MEANING='`wlctl` was run in the manual mode.',
        RATIONALE='NetworkManager is stopped in this mode. `puzzle install manual` is on: the steps are yours, with the Linux tools.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 2 (Network). `puzzle install` leaves the mode.',
        VERIFICATION='`ping -c 3 ghcr.io` answers.'),
    'I0109': dict(
        MEANING='`puzzle install manual` was run on a computer that is not the console stick.',
        RATIONALE='The mode replaces the signature policy and stops the network service. On an installed system that would break updates.',
        RESOLUTION='Start the console stick.',
        VERIFICATION='`ls /etc/puzzle/live` finds the file.'),
    'I0110': dict(
        MEANING='The console could not enter or leave the manual mode. The note says which part failed.',
        RATIONALE='A console that is half in the mode would build or install under a policy nobody chose.',
        RESOLUTION='Restart the console: it starts with its own policy.',
        VERIFICATION='`puzzle install` prints its list of steps.'),
    'I0333': dict(
        MEANING='No account with a user id of 1000 or above has a password, a shell that exists and a home folder of its own.',
        RATIONALE='A system whose only account is root, or whose user has no home or shell, cannot be used.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 10 (Inside).',
        VERIFICATION='`pzck` prints no I0333.'),
    'I0352': dict(
        MEANING="The new system's fstab does not mount the store in which you built the image at /var/lib/containers.",
        RATIONALE='The installed system follows that local image. Without the mount it finds an empty folder.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 9 (Tables).',
        VERIFICATION='`pzck` prints no I0352.'),
    'I0354': dict(
        MEANING='The root is encrypted and /etc/crypttab of the new system does not name the device, or a line of it names a device that does not exist.',
        RATIONALE='The kernel command line opens the disk at start. crypttab is what the running system knows about it, `discard` included. A line with a wrong UUID makes the start wait for a device that never comes.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 9 (Tables).',
        VERIFICATION='`pzck` prints no I0354.'),
    'I0501': dict(
        MEANING='There is no /etc/puzzle/hand/Containerfile in the new system.',
        RATIONALE='It is the only description of this system. Without it there are no updates.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).',
        VERIFICATION='`pzck` prints no I0501.'),
    'I0502': dict(
        MEANING='The Containerfile, a file beside it or /etc/puzzle belongs to another account, or group or others may write it.',
        RATIONALE='pzup builds from it as root and installs the result. Whoever writes it owns the computer.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).',
        VERIFICATION='`pzck` prints no I0502.'),
    'I0503': dict(
        MEANING='A COPY or ADD line names a source that is not in the folder of the kept Containerfile.',
        RATIONALE='The next build would fail, so the system would never update.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).',
        VERIFICATION='`pzck` prints no I0503.'),
    'I0504': dict(
        MEANING='FROM, COPY --from or a RUN --mount names an image with a variable that no ARG line gives a default.',
        RATIONALE='pzup could not tell whether that image has a newer version, so the system would stay on an old one.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).',
        VERIFICATION='`pzck` prints no I0504.'),
    'I0511': dict(
        MEANING='An image in the store of the console, or one named after FROM, is judged by a rule that demands no signature.',
        RATIONALE='What you installed is what you pulled. A policy that accepts anything proves nothing about it.',
        STATE_EXTRA='The policy.json that podman reads on the console, the output of `podman images`, and FROM and `--from=` of the Containerfile.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).',
        VERIFICATION='`pzck` prints no I0511.'),
    'I0512': dict(
        MEANING="The new system's policy does not reject by default, or does not demand a signature for an image your Containerfile starts from.",
        RATIONALE='That system would take an unsigned image at its next update.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust). And section 6, the lines that copy the policy.',
        VERIFICATION='`pzck` prints no I0512.'),
    'I0513': dict(
        MEANING='A signature rule names a key file that is not there or is not a public key.',
        RATIONALE='A rule without its key rejects everything, so nothing can be pulled.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).',
        VERIFICATION='`openssl pkey -pubin -in FILE` reads the key.'),
    'I0514': dict(
        MEANING='No file in /etc/containers/registries.d of the new system says `use-sigstore-attachments: true` for an image it starts from.',
        RATIONALE='Without it the signature is never fetched and every signed image is refused.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).',
        VERIFICATION='`pzck` prints no I0514.'),
    'I0515': dict(
        MEANING="The new system's policy gives containers-storage no rule that accepts it.",
        RATIONALE='The system follows an image in its own store, which has no signature.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).',
        VERIFICATION='`pzck` prints no I0515.'),
    'I0521': dict(
        MEANING='The deployment does not follow containers-storage:localhost/puzzleos-custom:current with the signature policy enforced.',
        RATIONALE='`pzup` builds that name and switches to it. A system that follows another one does not update, or updates from somewhere else.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk).',
        VERIFICATION='`cat /mnt/ostree/deploy/default/deploy/*.origin` shows ostree-image-signed:containers-storage:localhost/puzzleos-custom:current.'),
    'I0522': dict(
        MEANING='The deployed tree has no kernel or no bootc.',
        RATIONALE='Such a system does not start or cannot be updated.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).',
        VERIFICATION='`bootc container lint` passes in the build.'),
    'I0523': dict(
        MEANING='The new system lacks pzup, the unit that runs it, or the enabled timer.',
        RATIONALE='A system that cannot rebuild itself gets no security fixes.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).',
        VERIFICATION='`pzck` prints no I0523.'),
    'I0524': dict(
        MEANING='greetd is enabled and a program it is told to start is not in the new system or has no execute bit.',
        RATIONALE='The login screen would fail or loop.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).',
        VERIFICATION='`pzck` prints no I0524.'),
    'I0530': dict(
        MEANING="`setfiles -n -v` with the new system's own rules would change labels in /etc, /var/home or /var/lib/containers.",
        RATIONALE='SELinux enforces the labels. A wrong one on the password file stops every login.',
        RESOLUTION='Read /usr/share/doc/puzzle/install-manual.md, section 12 (Labels).',
        VERIFICATION='`setfiles -n -v` as in that section prints nothing.'),
}

sys.path.insert(0, os.path.join(ROOT, "tools"))
from install_kernel_prose import PROSE as KERNEL_PROSE  # noqa: E402
PROSE.update(KERNEL_PROSE)


def code_page(c):
    pr = PROSE[c.code]
    sec = []

    def add(h, text):
        sec.append(("h", h))
        sec.extend(G.blocks(text))
    add("MEANING", pr["MEANING"])
    add("STEP", "`%s`." % c.step.replace(", ", "`, `"))
    add("RATIONALE", pr["RATIONALE"])
    extra = pr.get("STATE_EXTRA")
    add("STATE", "The program reads: %s." % c.state + ("\n\n" + extra if extra else ""))
    add("RESOLUTION", pr["RESOLUTION"])
    add("VERIFICATION", pr["VERIFICATION"])
    add("SEE ALSO", "`pzinstall`(7), `pzinstall-errors`(7).")
    return sec


def outputs():
    files = {}
    main = G.blocks(MAIN)
    files[("man7", "pzinstall.7")] = G.to_man("pzinstall", 7, "install PuzzleOS by hand", [], main, MANUAL)
    files[("doc", "pzinstall.md")] = G.to_md("pzinstall", 7, "install PuzzleOS by hand", [], main)
    e = [("h", "DESCRIPTION"), ("p", ERRORS_INTRO),
         ("ul", ["`%s`  %s (%s)" % (c.code, c.title, c.step) for c in icodes.CODES.values()]),
         ("p", "The page of a code is `pzinstall-CODE`(7), for example `pzinstall-I0217`(7), and /usr/share/doc/puzzle/pzinstall-CODE.md.")]
    files[("man7", "pzinstall-errors.7")] = G.to_man("pzinstall-errors", 7, "the diagnostics of the manual installation", [], e, MANUAL)
    files[("doc", "pzinstall-errors.md")] = G.to_md("pzinstall-errors", 7, "the diagnostics of the manual installation", [], e)
    for c in icodes.CODES.values():
        pg = code_page(c)
        nm = "pzinstall-" + c.code
        files[("man7", nm + ".7")] = G.to_man(nm, 7, c.title, [], pg, MANUAL)
        files[("doc", nm + ".md")] = G.to_md(nm, 7, c.title, [], pg)
    return files


def main():
    files = outputs()
    check = "--check" in sys.argv
    bad = 0
    for (kind, name), text in sorted(files.items()):
        p = os.path.join(MAN if kind == "man7" else DOC, name)
        if check:
            try:
                same = open(p, encoding="utf-8").read() == text
            except OSError:
                same = False
            if not same:
                print("OUT OF DATE or missing: " + os.path.relpath(p, ROOT))
                bad = 1
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
    known = {(k, n) for (k, n) in files}
    for kind, d, ext in (("man7", MAN, ".7"), ("doc", DOC, ".md")):
        if os.path.isdir(d):
            for n in os.listdir(d):
                if n.startswith("pzinstall") and (kind, n) not in known:
                    print("page without a code in the catalog: " + n)
                    bad = 1
    if check:
        print("install docs: %s" % ("DIFFER" if bad else "up to date (%d files)" % len(files)))
    return bad


if __name__ == "__main__":
    sys.exit(main())
