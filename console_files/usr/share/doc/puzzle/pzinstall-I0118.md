# pzinstall-I0118(7): build storage is not on a disk file system

## MEANING

/var/lib/containers is not a mount of a disk file system (btrfs, ext4 or xfs).

## STEP

`pzmk`, `pzdd`.

## RATIONALE

The console runs from memory. Pulling and building several gigabytes there fills it and stops the machine. The build goes into the disk you install to.

## STATE

The program reads: findmnt -M /var/lib/containers.

Any of btrfs, ext4 and xfs is accepted here; `pzdd` accepts only a subvolume of the target's btrfs (I0119).

## RESOLUTION

Mount a subvolume of the target's file system there: `mount --mkdir -o subvol=scratch /dev/mapper/root /var/lib/containers`.

## VERIFICATION

`findmnt -M /var/lib/containers` prints one line with a disk file system.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
