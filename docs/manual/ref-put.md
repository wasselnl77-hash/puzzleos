# put

`put` takes read-only snapshots of the home folders and brings old versions of your files back. This page lists every
command, option, JSON field, time format, retention rule, exit code, file and system part of Put. The guide for
everyday use is [Getting files back with Put](put.md); the window is described there too.

Put protects against mistakes. It is not a backup: the snapshots are on the same disk as the originals (see
[Backups](backups.md)).

## Parts

| Part | Path | Runs as | Job |
|---|---|---|---|
| Command | `/usr/bin/put` | you | Reads snapshots, puts files back, asks the helper for the rest. |
| Library | `/usr/lib/put/putlib.py` | (used by the others) | All logic. Python standard library only. |
| Helper | `/usr/libexec/put/put-helper` | root | Takes, pins, renames, deletes and prunes snapshots. |
| Window | `/usr/bin/put-gui`, `/usr/share/put/` | you | The time-slider window (PyQt6 and QML). |
| Hourly job | `put-auto.timer`, `put-auto.service` | root | One snapshot per hour, then cleaning. |
| Update job | `put-update.path`, `put-update.service` | root | One snapshot before a staged system update. |
| Policy | `/usr/share/polkit-1/actions/org.puzzleos.put.policy` | | Who may ask the helper for what. |
| Dolphin | `/usr/share/kio/servicemenus/put*.desktop` | you | "Older versions..." and "Show deleted files here". |

Put needs `/var/home` to be its own btrfs subvolume. The installer makes one. `put status` tells you if it is not
(see [What Put needs](#what-put-needs)).

## Synopsis

```
put [-h] COMMAND ...
put list     [--json]
put status   [--json]
put back     [--json] [--from N|TIME] FILE
put undo     [--json]
put changed  [--json] [--in FOLDER] A [B]
put deleted  [--json] [FOLDER]
put snap     [--json] [NOTE]
put pin      [--json] N [NAME]
put unpin    [--json] N
put rename   [--json] N NAME
put delete   [--json] N
put skip     [--json] [--yes] FOLDER
put skip     [--json] --list
put unskip   [--json] [--yes] FOLDER
put help
```

`put`, `put help`, `put -h` and `put --help` print the help and exit with 0. `--json` can be given to every command
except `help`.

## Commands

### list

Lists all snapshots, oldest first. Text output, one line each: number, date and time, kind, then the name (if any)
and the reason, then `[pinned]`.

```
   1  2026-12-19 05:01  hourly  hourly
   2  2026-12-19 05:37  manual  before I tidy the photos [pinned]
   3  2026-12-19 08:00  hourly  hourly
   4  2026-12-19 08:12  update  before update to testing.20261219-6386a15
```

With no snapshots: `No snapshots yet.` The JSON output is an array of [snapshot objects](#snapshot-object).

### status

Says whether Put works here and how it is doing.

```
Put is working. 17 snapshots, 76.1% of the disk free.
Newest: Sat 19 Dec 17:21 (before update to testing.20261219-6386a15)
```

If Put cannot be used, the first line is `Put cannot be used here.` and the next lines say why. The exit code is 0 in
both cases. JSON:

| Field | Type | Meaning |
|---|---|---|
| `supported` | bool | Put can work on this system. |
| `reason` | string | Empty if supported, else the reason in plain words. |
| `subvolume` | string | The subvolume Put watches (`/var/home`). |
| `snapshots` | number | How many snapshots exist. |
| `newest` | object or null | The newest [snapshot object](#snapshot-object). |
| `free_percent` | number or null | Free space of the disk, one decimal. |

### back

```
put back [--from N|TIME] FILE
```

Copies an old version of FILE next to the current one. It never overwrites and never deletes.

- FILE must be a regular file inside your home folder. Folders and links are refused.
- Without `--from`, the version is the newest snapshot in which the file exists and differs from the current file
  (different size or modification time), or in which the file exists although it is gone now.
- With `--from`, the version of that snapshot or point in time is used (see [Time formats](#time-formats)). `now`
  is refused.
- The copy is named `NAME (Day HH:MM).ext`, with the weekday and time of the snapshot, for example
  `report (Tue 14:00).odt`. If that name exists, ` 2`, ` 3` ... follow the bracket. `.tar.gz`-style endings stay
  together: `backup (Tue 14:00).tar.gz`. A copy made in the window has the weekday in your language; a copy made with
  `put back` has the English short name (`Mon`, `Tue`).
- The copy keeps the permissions and times of the old file. It is written with `O_EXCL`, so an existing file is never
  replaced. If copying fails halfway, the half copy is removed.
- Files below `~/.cache`, `~/.local/share/Trash` and `~/.put` are not kept; Put refuses them.

Text output:

```
Put back as: /var/home/anna/Documents/report (Tue 14:00).odt
(from Tue 15 Dec 14:00 (hourly))
```

JSON: `restored` (full path of the copy), `from_snapshot` (number), `snapshot_label`, `source` (path relative to home).
Every put-back is logged (see [Files](#files)).

### undo

Moves the last copy made by `put back` to the trash. It never deletes. It uses `gio trash`, or else `kioclient6`,
`kioclient5` or `kioclient`. Each call undoes one more put-back, newest first.

```
Moved to the trash: /var/home/anna/Documents/report (Tue 14:00).odt
```

JSON: `trashed`. Errors: `There is nothing to undo.`, `That restored copy is already gone.` (and it is marked as
undone), `I need gio or kioclient to move it to the trash; I never delete files.`

### changed

```
put changed [--in FOLDER] A [B]
```

Shows what is new, changed or deleted between point A and point B. B defaults to `now`. A must be in the past.
`--in FOLDER` looks only below that folder (default: all of your home). A file counts as changed if its size or
modification time differs. Folders full of churn are left out (`.cache`, `.local/share/Trash`, `.put`).

```
Between Mon 14 Dec 09:00 (hourly) and now:
New (1):
  Documents/plan.txt
Changed (1):
  Documents/report.odt
Deleted (0):
```

JSON: `folder`, `new`, `changed`, `deleted`, `left_out` (arrays of paths relative to home), `from` (snapshot number of
A) and `to` (snapshot number of B, `0` for now).

### deleted

```
put deleted [FOLDER]
```

Lists files that exist in some snapshot but not any more, below FOLDER (default: all of home). If a file is in
several snapshots, the newest one is named. Text: `PATH  (snapshot N, SIZE)` per line, sizes in kB-style units
(1 KB = 1000 bytes); `No deleted files found.` if none. JSON: `folder`, `left_out` and `files`, an array of objects
with `path`, `snapshot`, `size` (bytes) and `mtime` (seconds since 1970).

### snap

```
put snap [NOTE]
```

Takes a snapshot now, kind `manual`. NOTE becomes the reason; without it the reason is `manual`. NOTE must be one
printable line of at most 80 characters. This asks the helper through `pkexec`; you are not asked for a password.
Output: `Snapshot N taken.` JSON: the [snapshot object](#snapshot-object).

### pin, unpin

```
put pin N [NAME]
put unpin N
```

A pinned snapshot is never deleted by the cleaning, not even when the disk is nearly full. `pin` can give it a name
at the same time (80 characters at most). Output: `Snapshot N is pinned.` and `Snapshot N is no longer pinned.`
JSON: the snapshot object.

### rename

```
put rename N NAME
```

Gives snapshot N a name. Output: `Snapshot N is now called "NAME".` JSON: the snapshot object.

### delete

```
put delete N
```

Deletes snapshot N for good. This is the only command that asks for the administrator password. Output:
`Snapshot N deleted.` JSON: `{"deleted": N}`. There is no undo.

### skip

```
put skip [--yes] FOLDER
put skip --list
```

Makes FOLDER a btrfs subvolume of its own, so that later snapshots do not hold it. It asks first; `--yes` skips the
question, and `--json` needs `--yes`. Run it as yourself, never with `sudo`. See [Leave a folder
out](put.md#leave-a-folder-out) for what it refuses and what happens when it is interrupted.

`--list` looks through your home folder for subvolumes, so it is right after a folder was renamed or moved, and it
also lists subvolumes made by other programs. It names the leftovers of an interrupted run. It does not look into other
disks. JSON: `folders` (`.` means your whole home folder) and `leftovers`, paths relative to home.

JSON of `skip` and `unskip`: `folder` (full path), `done`, `files`, `bytes`, `cleanup` (the half copy of an earlier run
that was removed, or null).

### unskip

```
put unskip [--yes] FOLDER
```

The reverse: makes a left-out folder an ordinary folder again, with the same copy, compare and switch. Name the folder
itself, not one inside it.

### What the other commands say about a left-out folder

- `back` still finds versions in snapshots from before, and adds a note. Without an older version it says that the
  folder is left out. `--from` a later snapshot says that the snapshot does not hold the file. JSON: `left_out`, the
  folder or null.
- `changed` and `deleted` do not compare or list what one side does not hold. They name it in the text and in the JSON
  array `left_out`.

## Snapshot object

This is what `list`, `snap`, `pin`, `unpin`, `rename` and `status` (`newest`) print as JSON, and what is stored in
`N.json`:

| Field | Type | Meaning |
|---|---|---|
| `number` | number | The snapshot number. Never reused, even after a crash. At most 9 digits. |
| `epoch` | number | Time of the snapshot, seconds since 1970 (UTC). |
| `date` | string | The same time as ISO 8601 with offset, to the second. |
| `reason` | string | Why: `hourly`, `manual`, your note, or `before update to VERSION`. |
| `kind` | string | `hourly`, `daily`, `weekly`, `manual` or `update`. |
| `pinned` | bool | Kept for good. |
| `name` | string | Your name for it, or empty. |
| `keep_until` | number or null | For `update` snapshots: when they may be deleted (epoch). Else null. |

## Time formats

Wherever a TIME is wanted (`back --from`, `changed A B`), these are accepted. Case does not matter, except in dates.
The answer is always the newest snapshot taken at or before that moment.

| Format | Meaning |
|---|---|
| `N` (digits) | Snapshot number N. Up to 9 digits, so `20261210` is a snapshot number, not a date. |
| `now` | The files as they are. Allowed only as B of `changed`. |
| `before update` | The newest snapshot of kind `update`. |
| `2h ago`, `30m ago`, `30min ago`, `3d ago`, `1w ago` | That long ago. Units: `m`, `min`, `h`, `d`, `w`. |
| `yesterday` | The end of yesterday (the last second before today began). |
| `2026-12-10` | The end of that day. |
| `2026-12-10T14:30` or `2026-12-10 14:30` | That moment, in your time zone unless an offset is given. |

A space may sit between the number and the unit. Dates and times are read by Python's `datetime.fromisoformat`.
Quote words with spaces: `put back report.odt --from "2h ago"`.

Errors: `There are no snapshots yet.`, `There is no snapshot that old. The oldest is from ...`,
`There is no snapshot from before an update.`, `There is no snapshot number N.`, `--from needs a time in the past,
not now.`, `I do not understand the time "X". Use a snapshot number, yesterday, 2h ago, 3d ago, before update or a date
like 2026-12-10.`

## Retention rules

The hourly job takes a snapshot, then cleans. The numbers are compiled into `putlib.py`.

| Rule | Value |
|---|---|
| Newest automatic snapshots kept | 24 (counted by number, whatever their age) |
| Daily: the first automatic snapshot of each of the last | 7 days (today and the six before) |
| Weekly: the first automatic snapshot of each of the last | 4 weeks (this one and 3 before; weeks start Monday) |
| Update snapshots | kept 14 days (1 209 600 seconds) after they were taken |
| Low space | below 10 % free, the oldest unprotected snapshots are deleted until 10 % is free again |

"Automatic" means the kinds `hourly`, `daily` and `weekly`. A snapshot that is no longer among the 24 newest but is
the first of its day (within 7 days) becomes `daily`; if it is the first of its week (within 4 weeks), `weekly`.
Everything else automatic is deleted.

Never deleted by cleaning, whatever the rule:

- pinned snapshots,
- the newest snapshot,
- update snapshots younger than 14 days (`keep_until` in the future).

`manual` snapshots are removed only by the low-space rule, and only after all automatic ones that can go. Cleaning
runs even if taking the snapshot failed, so a full disk can recover itself.

## Update snapshots

`put-update.path` watches `/run/ostree/staged-deployment`. When a system update is staged, `put-update.service` runs
`put-helper update`. It reads the staged version from `bootc status --json` and takes a snapshot of kind `update` with
the reason `before update to VERSION` (characters other than letters, digits and `._+~-` are dropped, 40 at most;
`a new version` if the version is unknown). If an update snapshot with that exact reason was taken in the last 24
hours, nothing is taken (the helper prints `"skipped": "already taken"`). The file is in `/run`, so it is gone after
the restart that applies the update.

## What Put needs

`put status` and the other commands refuse with one of these messages if Put cannot work:

| Message | Fix |
|---|---|
| This system has no /var/home folder ... | Put is made for PuzzleOS. |
| Your home folders are not on a btrfs disk ... | Put needs btrfs. |
| Your home folders (/var/home) are not a separate btrfs subvolume ... | Reinstall; the installer makes the subvolume. |
| The btrfs tools are missing from this system. | `/usr/bin/btrfs` is part of the image. |
| Your home folder (...) is not inside /var/home ... | Put only sees homes below `/var/home`. |

`list`, `status`, `snap`, `pin`, `unpin`, `rename` and `delete` work on the whole subvolume. `back`, `undo`,
`changed` and `deleted` also need your home folder to be inside it.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, or help, or `status` (even when Put is not usable). |
| 1 | Put could not do it (see below for where the reason goes). |
| 2 | Wrong command line (unknown command, missing argument, number expected). Printed by the argument parser. |

With exit code 1 the reason is printed to standard error as `put: REASON`. With `--json`, `{"error": "REASON"}`
goes to standard output instead.

The helper (`put-helper`) exits with 0, with 2 and a message on standard error if a rule was broken (bad argument,
unknown snapshot), or with 1 on a system error. If `pkexec` reports that you cancelled or are not allowed (126 or
127) and the helper said nothing, `put` shows `Permission was not given.`

## Files

| File | Owner | Purpose |
|---|---|---|
| `/var/home/.put/` | root, mode 0755 | All snapshots (see the note below the table). |
| `/var/home/.put/N/` | root | Snapshot N: a read-only btrfs snapshot of all of `/var/home`. |
| `/var/home/.put/N.json` | root | The [snapshot object](#snapshot-object) of N. |
| `/var/home/.put/.last` | root | The last number given out (written before the snapshot). |
| `/var/home/.put/.lock` | root, 0600 | Lock so that two jobs do not run at once. |
| `~/.local/state/put/restores.jsonl` | you | Log of every put-back and undo (see below). |
| `.NAME.put-skip` next to a folder | you | The copy `skip` or `unskip` works with. It stays only after an interruption. |

Notes on the files:

- Put refuses to use `/var/home/.put/` if it is not owned by root or if others can write to it.
- A `N.json` without its folder `N` is ignored. Numbers are never reused, even after a crash.
- `restores.jsonl` has one JSON object per line: `time`, `snapshot`, `source`, `dest` for a put-back and `time`,
  `undo` for an undo. It follows `XDG_STATE_HOME`.

Snapshots hold all users' homes, but you only see your own home through Put. Only root can read the others.

## Polkit actions

`pkexec` chooses the action from the program path and its first argument.

| Action | Command | Logged-in local user at the computer | Remote or inactive session |
|---|---|---|---|
| `org.puzzleos.put.snap` | `put snap` | no password | administrator password |
| `org.puzzleos.put.pin` | `put pin` | no password | administrator password |
| `org.puzzleos.put.unpin` | `put unpin` | no password | administrator password |
| `org.puzzleos.put.rename` | `put rename` | no password | administrator password |
| `org.puzzleos.put.delete` | `put delete` | administrator password | administrator password |

The helper also has two commands for the system only: `auto` and `update`. They match none of the actions above, and
the helper refuses them when started through `pkexec`.

## The helper's safeguards

- It takes no path from its caller. The subvolume, the `btrfs` program and the `.put` folder are compiled in.
- When it runs as root it throws away the environment (only `PATH=/usr/bin:/bin` and `LC_ALL=C` stay).
- Snapshot numbers must be digits only (at most 9). Names, notes and reasons are one printable line, at most
  80 characters.
- Test settings (`PUT_MOCK` and friends) are ignored for root and under `pkexec`.

## Services

| Unit | Enabled | What it does |
|---|---|---|
| `put-auto.timer` | yes | `OnCalendar=hourly`, `Persistent=true`, `RandomizedDelaySec=120`. |
| `put-auto.service` | by the timer | `put-helper auto`, `Nice=19`, idle I/O. Only if `/var/home` exists. |
| `put-update.path` | yes | Watches `/run/ostree/staged-deployment`. |
| `put-update.service` | by the path | `put-helper update`. Only if the staged file and `/var/home` exist. |

`Persistent=true` means a missed hour is made up at the next start. More in [Services and timers](ref-services.md).

## The window and Dolphin

`put-gui` opens the window. `put-gui --file PATH` opens it on one file's versions; `put-gui --folder PATH` opens it
on a folder; adding `--ghost` shows files that were deleted from that folder. The menu entry **Put** and the two
Dolphin entries (**Older versions...** on a file, **Show deleted files here** on a folder) start it with these
options. The window uses the same library and the same helper.

## Environment variables for tests

`PUT_MOCK=DIR` makes `DIR/home` play the home subvolume and plain folders play the snapshots. `PUT_LIB`,
`PUT_LIBEXEC`, `PUT_NOW` and `PUT_MOCK_VERSION` move the library, the helper, the clock and the staged version. All of
them are ignored for root and under `pkexec`. They exist for `tests/put/` (see [Testing](testing.md)); do not set them
for daily use.
