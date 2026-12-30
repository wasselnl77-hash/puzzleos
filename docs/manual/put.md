# Getting files back with Put

Put keeps old versions of the files in your home folder (your Documents, Pictures, Downloads and so on), so that you
can get back a file you deleted or saved over. It works by itself. This page covers the window, the Dolphin menus,
what is kept and for how long, the limits, and the terminal use. The complete command list is in [put](ref-put.md).

![Put with the slider moved back: a deleted file is there again](img/put.png)

> **Careful:** Put protects against mistakes, not against a broken disk. Its snapshots are on the same disk as your
> files. For anything you cannot lose, keep a copy somewhere else. See [Backups](backups.md).

## Get a file back

1. Open **Put** from the application menu (the puzzle piece, type `put`).
2. Click through the list to the folder where the file was.
3. Drag the slider at the top to a time when the file was as you want it. A file that was deleted shows up again in the
   list. (Or turn on **Ghost files** at the right: it lists deleted files, marked `(deleted)`.)
4. Right-click the file and choose **Put back**. For a ghost file, a double-click does the same.

You should see `Your old version is next to the current one:` and a name. The old version is now a new file in the same
folder; nothing of yours was replaced. It is named after the time of the snapshot, with the short weekday, for example
`report (Tue 14:00).odt`. A second copy of the same time becomes `report (Tue 14:00) 2.odt`. Double endings stay
whole: `backup (Tue 14:00).tar.gz`.

If the file is at no point on the slider, it was made and lost between two snapshots, or it is older than the oldest
snapshot Put still has. Put cannot get it back; look in the Trash and in your [backup](backups.md).

If the slider is on **Now**, Put back takes the newest older version that differs from the current file. If the current
file is gone, it takes the newest version that exists.

Only files can be put back. For a folder, the entry is greyed out; open the folder and put back its files, or use
ghost files.

## How it works in one paragraph

A **snapshot** is a kept copy of how your files were at one moment. Your home folders are stored so that a snapshot
takes an instant: btrfs, the file system (the way the disk is organised), shares unchanged data between the copy and
the original, and only changed data takes extra space. (The home folders are in their own btrfs subvolume,
`/var/home`.) Put takes a read-only snapshot every hour and before each system update, and keeps them by a fixed
schedule. To get a file back, Put copies its old version out of a snapshot into your folder, **next to the current
file**. It never overwrites and never deletes anything of yours.

## When Put works

Put needs two things: `/var/home` is on btrfs, and it is a separate subvolume. The installer makes it so. To check,
type this in a terminal (the kitty icon in the panel):

```
put status
```

When it works you read `Put is working.`, the number of snapshots, the free disk space in percent, and the newest
snapshot. For example:

```
Put is working. 17 snapshots, 76.1% of the disk free.
Newest: Sat 19 Dec 17:21 (before update to testing.20261219-6386a15)
```

## When Put says it cannot be used

The window and `put status` give one of these reasons, in plain words:

- **This system has no /var/home folder**. Reason: not a layout Put knows.
- **Your home folders are not on a btrfs disk**. Reason: wrong file system.
- **Your home folders (/var/home) are not a separate btrfs subvolume**. Reason: the installer or you did not make a
  `home` subvolume.
- **The btrfs tools are missing**. Reason: `btrfs` is not installed.
- **Your home folder (..) is not inside /var/home**. Reason: your home is somewhere else.

The window adds that nothing is wrong with your files: they are only not covered by Put.

## The window

- **The slider** at the top is the timeline. Each notch is one snapshot, the oldest at the left and **Now** at the right
  end. Pinned snapshots have a taller purple notch.
- **The line under the slider** says when: for example `Sat 19 Dec 2026, 15:00  -  hourly`, plus the name if the
  snapshot
  has one, plus `(pinned)`. Without any snapshots it says `No snapshots yet. Put takes one every hour, so the first
  appears soon.`
- **The path bar** shows `Home / folder / folder`. Click a part to go there.
- **The list** shows the files and folders as they were at the time on the slider: name, size, last change. Folders
  come first. Double-click a folder to open it.
- **Ghost files** (switch at the right): also shows files that exist in older snapshots but not now, faded and marked
  `(deleted)`.
- **What changed?** opens a dialog (below).

### What changed?

The dialog has two lists, **From** and **to**, filled with the snapshots plus **Now**. It shows the files that are new,
changed or deleted between the two times, for the folder you were in (or "your home folder"). Up to 2000 lines are
shown.
A right-click on a file or folder, then **Show what changed here**, opens the dialog for that folder.

### Pin, rename

Right-click on the slider near a notch:

| Item | Does |
|---|---|
| Pin | keeps this snapshot for good |
| Rename... | gives it a name (up to 80 characters), for example "before the move" |
| Unpin | lets it be cleaned up again |

These need no password for the user who is logged in at the computer. Deleting a snapshot needs the administrator
password and is only available in the terminal (`put delete N`).

## In Dolphin

| | What happens |
|---|---|
| **right-click a file**. Menu entry: **Older versions..** | opens Put on that file's folder with the file selected, at the newest older version that differs |
| **right-click a folder**. Menu entry: **Show deleted files here** | opens Put in that folder with Ghost files on |

If there is no older version of the file, the window opens at Now and says `I found no older version of this file.`
The menu entries need the file to be inside your home folder.

## What is kept, and for how long

Every hour, on the hour (plus up to 2 minutes), a timer takes a snapshot and then cleans up. If the computer was off at
the hour, one snapshot is taken at the next start instead of none.

| Kind | Rule |
|---|---|
| hourly | the **latest 24** automatic snapshots (not 24 hours: the 24 most recent) |
| daily | the first snapshot of each of the last **7 days** |
| weekly | the first snapshot of each of the last **4 weeks** (weeks start on Monday, this one included) |
| update | the snapshot taken when a system update was staged: **14 days**, then deleted |
| manual | taken with `put snap`: kept until the disk is short of space |
| pinned | kept until you unpin it |

Always kept: pinned snapshots and the newest snapshot. A snapshot that falls out of the hourly 24 can turn into a daily
or weekly one, and then shows that kind.

**When the disk is nearly full.** If less than 10 percent of the disk is free after the clean-up, Put deletes the oldest
snapshots that are not pinned, automatic ones first, manual ones last, until 10 percent is free again. The newest is
never deleted.

## What it costs on disk

A snapshot costs only the data that changed since. But deleted or replaced files stay on the disk as long as one
snapshot holds them: up to four weeks for the automatic snapshots, and longer if a manual or pinned snapshot holds them.
If you delete 20 GB of videos, the free space does **not** grow until the snapshots that contain them are gone. Put
frees space itself when less than 10 percent is free. To free space earlier, see
[Delete snapshots by hand](#delete-snapshots-by-hand).

> **Careful:** A deleted snapshot is gone, with every old version only it held.

Snapshots contain the whole of `/var/home`, so `~/.cache`, Flatpak data in `~/.var/app` and containers in
`~/.local/share/containers` are part of them. These folders are hidden from the Put window and from `put changed` and
`put deleted`: `.cache`, `.local/share/Trash` and `.put`. You cannot put back files in those.

### Delete snapshots by hand

Most of the time you do not have to: automatic snapshots go by themselves, and Put frees space when the disk is nearly
full. Do it by hand when you deleted something big and want the space now.

- **Why the space is not back.** The snapshots share the file with your home folder. Deleting the file in your home
  only removes your own hold on it. The space is free when the **last** snapshot that holds the file is gone, so
  deleting one of several often frees little or nothing.
- **Containers count too.** A container or container image you delete or update stays in the snapshots just like a big
  video. Stopping a container frees memory, not disk space.
- **Manual and pinned ones matter most.** They do not go after four weeks. One old manual snapshot can hold many
  gigabytes for months.

> **Careful:** Deleting a snapshot cannot be undone. Every old version of a file that only this snapshot held is gone,
> for all users of the computer. Your files as they are now are not touched. If you may still need an old version, get
> it back first (`put back FILE`). `put delete` does not ask "are you sure?", and it also deletes pinned snapshots.

1. See what there is:

```
put list
```

Each line has the number, the date and time, the kind (`hourly`, `daily`, `weekly`, `update`, `manual`) and the name.

2. Pick the ones made **after** the big file was saved and **before** you deleted it. Only those can hold it. Start with
   `manual` ones you no longer need. The automatic ones can also just be left to run out.

3. Delete them one at a time, with the number from the list. It asks for the administrator password:

```
put delete 96
```

You see `Snapshot 96 deleted.`

4. Look at the free space, `Avail` in the output:

```
df -h /var/home
```

`put delete` waits until the space is really free, so it can take a moment. If the number did not grow, another snapshot
still holds the file.

Big folders you do not need old versions of, such as games, are better [left out](#leave-a-folder-out) from the start.

## Leave a folder out

Games and virtual machine disks are big and change all the time. Each snapshot keeps the old data, so they can fill the
disk. You can leave such a folder out of Put.

> **Careful:** From then on there is **no way back through Put** for the files in that folder. What you delete or save
> over there is gone. Keep nothing in it that you cannot lose.

1. Close the programs that use the folder (the game, the virtual machine) and any terminal that is inside it.
2. In a terminal:

```
put skip ~/Games
```

3. Read the question and type `yes`.

You see `Copying`, `Comparing`, `Switching`, `Removing the old copy`, and then that the folder is left out. Comparing
reads every file once, so a big folder takes some minutes. The files stay where they are and take no extra space.

**The space does not come back at once.** Snapshots taken before still hold the old files until they are deleted:
automatic ones within four weeks, manual and pinned ones when you delete them (`put list`, `put delete N`). Until then
you can still get the old versions from them: `put back ~/Games/save.dat`.

```
put skip --list
put unskip ~/Games
```

`--list` shows what is left out, wherever you have moved it to. `unskip` takes a folder back in: it is kept again from
the next snapshot on. Nothing from the time it was left out can be got back.

What it does: the folder becomes a btrfs **subvolume** of its own, and snapshots stop at the border of a subvolume.
First a new one is made next to the folder and filled with copies that share the data. Names, contents, owners, times,
attributes, SELinux labels and hard links inside the folder are compared. Then the two swap names in one step, and only
after that the old one is removed. So the folder is never missing or half there.

It refuses, and changes nothing, if a program has a file of the folder open or stands in it; if the folder is a link,
your whole home folder, a mount point or not yours; if a file in it belongs to another user or is hard linked with a
file outside; if it holds another subvolume, a socket or a device file; or if the disk is nearly full.

**If it is interrupted** (power cut, closed terminal):

- before the switch: your folder is as it was. A hidden half copy named `.Games.put-skip` may stay next to it; the next
  `put skip` removes it. If it was stopped in the very first moment, that hidden folder is empty and `put skip` asks you
  to remove it yourself.
- after the switch: your folder is complete and left out. The old one stays as `.Games.put-skip`. `put skip ~/Games`
  and `put skip --list` tell you where it is; look, then remove it.

Things that are different in a left-out folder:

- Moving a file between it and the rest of your home copies the data instead of only renaming it.
- Some programs see it as another disk. Moving a file to the Trash from it may then work differently. This was not
  tried in Dolphin yet.
- A file a program opens in the middle of the switch keeps both folders: nothing is removed then, and you are told.

The window does not do this yet; use the terminal. `put deleted` and `put changed` say which folders they did not look
at. The window does not say it: in snapshots taken later, a left-out folder simply looks empty there.

## Limits

- Only your home folders are covered. The system, `/etc` and everything outside `/var/home` is not.
- Only regular files are put back, not folders or links.
- Files that changed between two snapshots are only seen at the snapshot times. A file that existed for 20 minutes
  between two hourly snapshots has no old version.
- Put needs a snapshot to exist. Right after the install there is none for up to an hour. `put snap` makes one at once.
- There is no search through time yet, and no side-by-side comparison.
- Several users on one computer share the same snapshots. Home folders are normally private to their owner, so you
  cannot read another user's files in them either.
- If you have not logged in at the computer itself (for example over SSH), the polkit rule that allows `put snap`
  without
  a password does not apply, and you are asked for the administrator password. Not tested.

## Terminal

All commands work without administrator rights, except those that change or delete snapshots (those ask through the
graphical password prompt, `pkexec`). Add `--json` for machine-readable output. See [put](ref-put.md) for every option.

| Command | What it does |
|---|---|
| `put list` | lists the snapshots: number, date, kind, reason |
| `put status` | state of Put |
| `put back FILE` | puts back the newest older version |
| `put back FILE --from yesterday` | puts back the version from a time |
| `put undo` | moves the last put-back copy to the trash |
| `put changed yesterday` | what is new, changed or deleted between yesterday and now |
| `put deleted FOLDER` | files that are in snapshots but gone now |
| `put snap "note"` | takes a snapshot now |
| `put pin 12 "name"`, `put unpin 12` | keep or release snapshot 12 |
| `put rename 12 "name"` | names a snapshot |
| `put delete 12` | deletes snapshot 12, asks for the administrator password |
| `put skip FOLDER` | leaves a folder out of the snapshots, asks first |
| `put skip --list` | shows what is left out |
| `put unskip FOLDER` | takes it in again, asks first |

Times you can use after `--from` and in `put changed`: a snapshot number, `now`, `yesterday` (the end of yesterday),
`2h ago`, `30m ago`, `3d ago`, `1w ago`, `before update` (the newest update snapshot), or a date like `2026-12-10`
(meaning the end of that day) or `2026-12-10T14:00`.

`put list` prints one line per snapshot. A shortened real result:

```
  13  2026-12-19 15:00  hourly  hourly
  14  2026-12-19 16:00  hourly  hourly
  15  2026-12-19 16:25  update  before update to testing.20261219-6386a15
  16  2026-12-19 17:05  hourly  hourly
```

After `put back` you read `Put back as:` and the full path of the new file, then `(from ...)`. Every put-back is logged
in `~/.local/state/put/restores.jsonl`, which `put undo` uses. `put undo` moves the copy to the trash; it never deletes.

Errors start with `put:`, exit code 1. Common ones: `I found no older version of this file.`, `There is no snapshot
that old. The oldest is from ...`, `Permission was not given.` (you declined the password prompt).

The snapshots are ordinary folders, readable by you for your own files: `/var/home/.put/N/YOUR-NAME/`. You can browse
them in Dolphin or copy from them by hand. They are read-only. This is also the most reliable source for a backup
copy (see [Backups](backups.md)).

## Related

- [Updates and going back](updates.md) for the update snapshot
- [Troubleshooting](troubleshooting.md#put-says-it-cannot-be-used)
- [How the system works](how-it-works.md)
