# Getting files back

Deleted a file by mistake? Saved over something you needed? **Put** keeps old versions of your files, so you can
put them back.

PuzzleOS quietly takes a snapshot of your home folder every hour, and one before every system update. You do not
have to do anything for that.

## Put a file back

1. Open **Put** from the menu. (Or right-click a file in Dolphin and choose **Older versions…**.)
2. **Drag the slider back** in time. The folder below shows your files as they were at that moment.
3. Find the file, **right-click** it and choose **Put back**.

The old version appears **next to the current one**, with the time in its name, like `report (Tue 14:00).odt`.
Nothing is overwritten and nothing is deleted. If you do not want the copy after all, `put undo` in a terminal moves
it to the trash.

## A file you deleted

Right-click the folder in Dolphin and choose **Show deleted files here**. Deleted files appear faded; double-click
one to put it back. In Put itself, switch on **Ghost files**.

## What changed?

Press **What changed?** to see which files are new, changed or deleted between two moments.

## Keeping a moment for good

Snapshots are cleaned up over time: the latest 24 are kept, then one a day for a week and one a week for four weeks. To keep one
for good, **right-click its place on the slider** and choose **Pin**. With **Rename…** in the same menu you can give it
a name, like "before the move".

## Leave a big folder out

Games and virtual machine disks can fill the disk, because snapshots keep their old data. In a terminal,
`put skip ~/Games` leaves that folder out. After that there is **no way back** through Put for files in it. Older
snapshots still hold the old files until they are deleted. `put skip --list` shows what is left out, and
`put unskip ~/Games` takes it in again.

## Good to know

- Put protects against mistakes. It is **not a backup**: it lives on the same disk, so a broken disk takes it along.
  Keep a copy of what matters on an external disk too.
- If Put says it cannot work on your computer, nothing is wrong with your files. It needs the home folders on a
  btrfs disk, which is how PuzzleOS is normally installed.
- In a terminal: `put list`, `put back FILE`, `put undo`, `put changed yesterday`, `put deleted`, `put snap "note"`.
  Add `--json` to any of them for scripts.
