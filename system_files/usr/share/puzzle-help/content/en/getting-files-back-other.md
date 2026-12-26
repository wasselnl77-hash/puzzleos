# Getting files back

Deleted a file by mistake? Saved over something you needed? **Put** keeps old versions of your files, so you can
put them back.

A system built from pieces only takes these snapshots if it has the `put` piece. `put list` in a terminal shows what
there is. To add the piece: `sudo pzadd put`, then `sudo pzmk`, then `sudo pzsw`, then restart.

On this desktop Put is used in a terminal (its window is part of PuzzleOS Base):

- `put back FILE` brings back an older version. It appears **next to the current one**, with the time in its name, so
  nothing is overwritten.
- `put undo` moves that copy to the trash again.
- `put deleted` lists files you deleted, `put changed yesterday` what changed.
- `put snap "before the move"` keeps a moment with a name.
- `put help` shows all commands.

Put protects against mistakes. It is **not a backup**: it lives on the same disk, so a broken disk takes it along.
