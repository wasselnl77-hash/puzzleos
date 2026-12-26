# By hand, next to another system

This page adds what [Install by hand](install-by-hand.md) and [Install manual](install-manual.md) need when another
system stays on the disk. **Version 0.6, not released; tested only with played programs, never on a real disk.**

> **Careful:** One wrong partition number destroys the other system. Make the backup and, for Windows, do the steps
> [1 to 4 of Install next to Windows](next-to-windows.md#1-full-backup) first.

## The rules

- In `fdisk`, never press `g` (it makes a new, empty table) and never delete or resize a partition that is not yours.
- Make your partitions only in unallocated space. Accept the start sector `fdisk` suggests.
- Make **your own EFI partition**, also if there is one already. Never format or mount the other one.
- Run `mkfs` only on partitions you made just now. Check the number with `p` in `fdisk` and with `lsdk`.

## Partitions

Save the old table first, and copy the file to another stick or photograph it:

```
sfdisk --dump /dev/nvme0n1 > /root/old-table.sfdisk
```

If something goes wrong, `sfdisk --wipe never --wipe-partitions never /dev/nvme0n1 < old-table.sfdisk` puts it back.
Without the two `never` words it may erase the start of file systems.

```
fdisk /dev/nvme0n1
```

Press `p` and note the numbers that are there. With `n` make three new ones: `+600M` (then `t`, type 1, EFI System),
`+2G`, and the rest of the free space. Press `p` again: the old lines must be unchanged. Only then `w`.

Format and mount the three new ones as on the other pages, with their numbers (here 5, 6 and 7):

```
mkfs.fat -F32 /dev/nvme0n1p5
mkfs.ext4 /dev/nvme0n1p6
mkfs.btrfs /dev/nvme0n1p7
```

## With puzzle install

`pzdd /mnt` installs the boot loader only to the partition mounted at `/mnt/boot/efi` and adds a firmware entry named
PuzzleOS without removing any. It refuses an EFI partition that is not empty (`I0125`): it could be another system's.
If it notices a second EFI partition, it also adds `/boot/efi` to the new system's fstab, lets the boot loader update
only while that is mounted, and keeps the new system from using another Linux's swap and home (`systemd.gpt_auto=0`).
`pzck` accepts a disk with other partitions on it.

There is no Windows entry in the boot menu after an install by hand: use the firmware's boot menu.

## With puzzle install manual

The commands on [Install manual](install-manual.md#8-write-it-to-the-disk) already write the boot loader only to the EFI
partition you mounted. One thing is missing next to another Linux: add `--karg=systemd.gpt_auto=0` to the
`bootc install to-filesystem` command, before `/target`. Without it the new system uses every swap partition on the
disk (a hibernated Linux loses what was open) and may mount another Linux's home.

> **Careful:** Do not leave out `--bootloader none`, and do not add `--device` or `--update-firmware` to `bootupctl`.
> Each of these can write to the **first** EFI partition of the disk, the other system's, or remove its start entry.

Then make the firmware entry, with the number of your EFI partition:

```
efibootmgr --create --disk /dev/nvme0n1 --part 5 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'
```

Before you leave, add your EFI partition to the new system's `etc/fstab`, with the PARTUUID that
`blkid /dev/nvme0n1p5` shows:

```
PARTUUID=... /boot/efi vfat umask=0077,shortname=winnt 0 0
```

and make `etc/systemd/system/bootloader-update.service.d/50-puzzle-own-esp.conf` with:

```
[Unit]
RequiresMountsFor=/boot/efi
ConditionPathIsMountPoint=/boot/efi
```

Without these two, a later boot loader update writes to the other system's EFI partition.
