# pzinstall-I0122(7): /boot of the target is not a separate ext4 file system

## MEANING

/boot of the target is not a mount of a separate ext4 file system.

## STEP

`pzdd`.

## RATIONALE

The boot loader reads the kernel and the boot entries from there; PuzzleOS keeps them on ext4, apart from the root.

## STATE

The program reads: findmnt -M TARGET/boot.

## RESOLUTION

`mkfs.ext4` on a 2 GiB partition and `mount --mkdir DEVICE /mnt/boot`.

## VERIFICATION

`findmnt -no FSTYPE -M /mnt/boot` prints ext4.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
