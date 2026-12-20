# pzinstall-I0121(7): root file system of the target is not btrfs

## MEANING

The root of the target is not btrfs.

## STEP

`pzdd`.

## RATIONALE

PuzzleOS is installed to btrfs: Put needs it and the image declares it. ext4 and xfs are not offered because they have not been installed and booted by anyone here.

## STATE

The program reads: findmnt -M TARGET.

## RESOLUTION

`mkfs.btrfs` on the root partition (or on /dev/mapper/NAME).

## VERIFICATION

`findmnt -no FSTYPE -M /mnt` prints btrfs.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
