# Before you install

This page lists what you need, what the installer will do to your disk, and what has and has not been tested, so that
you can decide before anything is erased.

> **Careful:** The installer erases the whole disk you choose. It cannot keep another system next to PuzzleOS and it
> cannot keep your files on that disk. If Windows is on it, Windows is erased too, with all its programs and the
> passwords saved in its browsers.

Do this first:

1. Copy your files to a second drive or an online storage. The install stick cannot hold them, it is erased as well.
2. Make sure you can sign in to your accounts from another device, for example your phone.
3. If you may want Windows back, make a Windows install stick now (Microsoft offers a tool for it) on another stick.
   PuzzleOS cannot bring Windows back.
4. Open this handbook on your phone or on another computer. You cannot read it on the computer you are installing on.

## What you need

| Thing | Requirement |
|---|---|
| Computer | 64-bit PC (x86-64) that starts in UEFI mode. Old BIOS-only machines are not supported. |
| Disk | A disk of at least 24 GB. The installer does not list smaller ones. |
| Internet | Needed during the install: the system is downloaded then, about 3.5 GB. Cable or Wi-Fi. |
| USB stick | Any stick that holds the ISO (1.2 GB). It is erased when you write the ISO to it. |
| Time | About 15 minutes in a virtual machine on a fast connection. A real computer and a slow line take longer. |
| Memory | 4 GB or more. It started in a virtual machine with 2.4 GB, but a browser needs room too. Used so far with 7 GB. |

To check a computer that runs Windows: press the Windows key and R, type `msinfo32` and press Enter. "System Type"
must say x64, and "BIOS Mode" must say UEFI.

How the numbers were found:

- The ISO is 1.2 GB. The download during the install is about 3.5 GB (the installer reads the exact size from the
  server and shows it).
- An install in a virtual machine took about 15 minutes.
- The 24 GB limit is in the installer (`MIN_DISK_GIB = 24`, counted in GiB, so about 25.8 GB).
- Nobody has used it on a real computer with less memory than 7 GB yet, so 4 GB is an estimate: the desktop alone uses
  1.3 to 1.4 GB. See [Memory, swap and battery](memory-and-battery.md).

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

1. Open the releases page: https://github.com/wasselnl77-hash/puzzleos/releases . Under the newest release, download
   the file that ends in `.iso`.
2. Write it to a USB stick. **This erases the stick.** On Windows and macOS, use Fedora Media Writer
   (https://github.com/FedoraQt/MediaWriter/releases): choose the option to use a file you already have, pick the ISO,
   pick your stick, start writing. Copying the file like a normal document does not work. The exception is a stick that
   has Ventoy, with the Secure Boot limits above.
3. If the computer has Windows with BitLocker or device encryption and you want to look around before you erase it, save
   the recovery key first. Windows can ask for it after a change in the firmware settings.
4. Unplug every other USB drive, so that you cannot choose the wrong disk later.
5. Start the computer from the stick. From Windows: hold Shift while you click Restart, then choose "Use a device" and
   the stick. If that choice is missing, switch the computer off, switch it on and press the boot menu key again and
   again; it depends on the maker, often F9, F12 or Esc.

Then go on with [Install PuzzleOS, screen by screen](install.md).

## If you already run another Fedora atomic system

You do not need the ISO. See [Updates and going back](updates.md#switching-from-another-fedora-atomic-system).
