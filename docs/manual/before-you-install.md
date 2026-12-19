# Before you install

This page lists what you need, what the installer will do to your disk, and what has and has not been tested, so that
you can decide before anything is erased.

> **Careful:** The installer erases the whole disk you choose. It cannot keep another system next to PuzzleOS and it
> cannot keep your files on that disk. Copy what you need to another disk first.

## What you need

| Thing | Requirement |
|---|---|
| Computer | 64-bit PC (x86-64) that starts in UEFI mode. Old BIOS-only machines are not supported. |
| Disk | A disk of at least 24 GB. The installer does not list smaller ones. |
| Internet | Needed during the install: the system is downloaded then, about 3.5 GB. Cable or Wi-Fi. |
| USB stick | Any stick that holds the ISO (1.2 GB). It is erased when you write the ISO to it. |
| Time | About 15 minutes in a virtual machine on a fast connection. A real computer and a slow line take longer. |
| Memory | Not established. The desktop uses 1.3 to 1.4 GB with nothing open on the laptop it was measured on (7 GB). |

How the numbers were found:

- The ISO is 1.2 GB. The download during the install is about 3.5 GB (the installer reads the exact size from the
  server and shows it).
- An install in a virtual machine took about 15 minutes.
- The 24 GB limit is in the installer (`MIN_DISK_GIB = 24`, counted in GiB, so about 25.8 GB).
- Nobody has installed on a computer with less memory than 7 GB yet, so a minimum is not stated. See
  [Memory, swap and battery](memory-and-battery.md).

## What the installer does to the disk

It always uses the whole disk and always makes the same layout:

| Partition | Size | File system | Purpose |
|---|---|---|---|
| 1, "EFI" | 600 MiB | FAT32 | boot files for UEFI |
| 2, "boot" | 2 GiB | ext4 | kernel and boot menu |
| 3, "root" or "luks" | the rest | btrfs (inside LUKS2 if you choose encryption) | the system and your files |

On the btrfs partition it makes two subvolumes: `root` (the system) and `home` (your files, mounted at `/var/home`).
Put needs that separate `home` subvolume. See [Getting files back with Put](put.md).

If you choose encryption, only the third partition is encrypted. The 2 GiB boot partition and the EFI partition stay
readable, because the computer must read the kernel before it can ask for the passphrase.

## What is not offered

- Choosing partitions yourself, keeping a second system, or keeping the old home folder.
- A recovery key for the disk passphrase. If you forget it, the files are gone.
- Choosing a different desktop or a different set of programs. There is one system, PuzzleOS Base.

## What has been tested

| Thing | State |
|---|---|
| Installed system on a real laptop (HP) | Works. That laptop was installed with an earlier graphical installer. |
| The console installer in virtual machines | Works, also with disk encryption. |
| The console installer on a real computer | Not tested yet. |
| Wi-Fi inside the installer on real hardware | Not tested yet. |
| Secure Boot with the installed system | Works on one HP laptop. |
| Secure Boot with the ISO | Works in a virtual machine. |
| Ventoy sticks | Work only with Secure Boot off, or after you approve Ventoy's own key. |
| NVIDIA graphics with Secure Boot | Not tested. |

If your case is in the "not tested" rows, expect to find problems and report them.

## Choosing and writing the ISO

1. Download the ISO from the releases page: https://github.com/wasselnl77-hash/puzzleos/releases
2. Write it to a USB stick with a tool that copies the image as it is (Fedora Media Writer, or `dd`). Copying the
   file onto a stick that has Ventoy also works, with the Secure Boot limits above.
3. Start the computer from the stick. How to choose the boot device depends on the maker; usually a function key such
   as F9, F12 or Esc right after switching on.

Then go on with [Install PuzzleOS, screen by screen](install.md).

## If you already run another Fedora atomic system

You do not need the ISO. See [Updates and going back](updates.md#switching-from-another-fedora-atomic-system).
