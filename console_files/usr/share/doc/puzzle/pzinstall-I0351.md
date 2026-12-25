# pzinstall-I0351(7): fstab entry does not resolve

## MEANING

A UUID= line of the new system's fstab names a file system that does not exist.

## STEP

`pzck`.

## RATIONALE

The system would wait for it at every start and then fall into emergency mode.

## STATE

The program reads: fstab of the new system, blkid and btrfs subvolume list.

## RESOLUTION

Correct the UUID (see `blkid`) with `vi` on /mnt/ostree/deploy/default/deploy/*/etc/fstab, or inside `pzroot`.

## VERIFICATION

`blkid -U UUID` prints a device.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
