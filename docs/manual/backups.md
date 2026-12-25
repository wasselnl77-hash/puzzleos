# Backups

This page says what PuzzleOS protects and what it does not, what to copy, and how to make a copy with the tools that
are on the system. PuzzleOS has no backup program of its own.

> **Careful:** A rollback protects the system, not your files. Put protects against deleting or overwriting a file, not
> against a broken disk, theft or a mistake in the disk setup. Only a copy on **another disk** covers those.

## What protects what

| Event | System rollback | Put | Copy on another disk |
|---|---|---|---|
| a bad system update | yes | no need | no need |
| you delete or overwrite a file | no | yes, while a snapshot holds it | yes |
| you reinstall and erase the disk | no | no | yes |
| the disk fails | no | no | yes |
| the computer is stolen or burns | no | no | yes, if the copy is elsewhere |

See [Updates and going back](updates.md) and [Getting files back with Put](put.md).

## What to copy

Everything that you made lives under your home folder (`/var/home/anna`, shown as `~`).

| Where | What | Copy it? |
|---|---|---|
| `~/Documents`, `~/Pictures`, `~/Music` and so on | your files | yes |
| `~/.config`, `~/.local/share` | settings and data of programs | yes, mostly |
| `~/.var/app/APP-ID` | data of Flatpak apps (browser profiles, chat history) | yes |
| `~/.ssh`, `~/.gnupg` | keys. Keep these copies private. | yes, encrypted |
| `~/.local/share/containers` | the containers behind `flpkg` and Distrobox | no, they are big and can be made again |
| `~/.cache` | temporary files | no |

The list of Flatpak apps can be saved with `flatpak list --app --columns=application` and installed again later.
The system itself and the programs in the image do not need a backup: they come back with the install.

## A copy with rsync

`rsync` is a copy program that is part of the system. You need an external disk formatted with a Linux file system
(ext4 or btrfs), because FAT and exFAT, which most disks come with, cannot keep file permissions.

> **Careful:** Formatting a disk erases everything on it, and Windows cannot read ext4 or btrfs. To format one, use
> **KDE Partition Manager** and check twice that you chose the external disk.

1. Plug in the disk and click it in the left column of Dolphin. It now appears under `/run/media/anna/NAME`, where
   NAME is the disk's name. Below, the name is `BACKUP`; use yours.
2. Open a terminal and type this as one line:

   ```
   rsync -a --info=progress2 --exclude=.cache --exclude=.local/share/containers ~/ /run/media/anna/BACKUP/anna-home/
   ```

3. A line shows how much is copied. When the prompt comes back with no error above it, the copy is done. Then eject the
   disk in Dolphin before you unplug it.

If you get `No such file or directory`, the disk is not mounted or its name is different: look in `/run/media/anna/`,
and put the path in quotes if the name has spaces. If you get `No space left on device`, the disk is too small and the
copy is not complete. A `Permission denied` line means that this one file or folder was not copied.

The trailing slash on `~/` matters: it copies the contents of the folder. Running the same command again copies only
what changed. The command does not delete anything on the disk (there is no `--delete`).

For a copy that does not change while it runs, copy from a Put snapshot instead of from the live folder. The newest one
is listed by `put list`. Take a fresh one with `put snap "backup"`, then use `/var/home/.put/N/anna/` as the source,
where N is its number. This is the same data in a frozen state. It was not tested end to end.

## Encrypting the copy

An external disk is not encrypted unless you encrypt it. If the disk can be lost, set up encryption on it before the
first copy: KDE Partition Manager can format a disk with LUKS (Linux disk encryption). This erases the disk. A lost
encrypted disk shows nothing without its passphrase, and neither can you if you forget it.

## Other tools

Backup programs with a graphical interface are available from Flathub (search for them in Discover). PuzzleOS does not
test or recommend one. Look for one that can keep several versions and can encrypt.

## How often

There is no schedule on PuzzleOS for external copies. A reminder in your calendar is enough: for a laptop used every
day, once a week.

## Restoring

1. Install PuzzleOS ([Install PuzzleOS, screen by screen](install.md)). Use the same user name, so file ownership fits.
2. Plug in the disk and copy the folder back:

   ```
   rsync -a --info=progress2 /run/media/anna/BACKUP/anna-home/ ~/
   ```

   A file with the same name in your home folder is replaced by the one from the disk. Then log out and in again.
3. Reinstall your Flatpak apps (`flpkg install NAME` or Discover). Their data returns with `~/.var/app`.

## Related

- [Getting files back with Put](put.md)
- [Memory, swap and battery](memory-and-battery.md)
