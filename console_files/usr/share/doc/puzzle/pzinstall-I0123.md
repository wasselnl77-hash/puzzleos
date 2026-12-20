# pzinstall-I0123(7): /boot/efi of the target is not a FAT file system

## MEANING

/boot/efi of the target is not a mount of a FAT file system.

## STEP

`pzdd`.

## RATIONALE

UEFI reads its boot loader from a FAT partition, the EFI system partition.

## STATE

The program reads: findmnt -M TARGET/boot/efi.

## RESOLUTION

`mkfs.fat -F32` on a partition of type EFI System and `mount --mkdir DEVICE /mnt/boot/efi`.

## VERIFICATION

`findmnt -no FSTYPE -M /mnt/boot/efi` prints vfat.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
