# pzinstall-I0360(7): put is installed, /var/home is not a subvolume

## MEANING

The recipe has the piece put, and /var/home is not a btrfs subvolume of its own.

## STEP

`pzck`.

## RATIONALE

Put makes read-only snapshots of /var/home. It can only do that to a subvolume.

## STATE

The program reads: recipe or enabled timers, and fstab of the new system.

## RESOLUTION

Create a subvolume `home` next to `root` and `scratch`, and add a line `UUID=... /var/home btrfs subvol=home,compress=zstd:1 0 0` to the new system's /etc/fstab. Or remove the piece with `pzrm put` and build again.

## VERIFICATION

`pzck` prints no I0360.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
