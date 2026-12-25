# pzinstall-I0125(7): the EFI partition of the target cannot be used

## MEANING

The partition at /boot/efi of the target holds boot files already, or lsblk, /sys or blkid cannot tell which partition it is.

## STEP

`pzdd`.

## RATIONALE

Another system may start from those files. PuzzleOS needs an empty EFI partition of its own.

## STATE

The program reads: listing of TARGET/boot/efi/EFI and lsblk.

Refused: any file below TARGET/boot/efi/EFI, and any folder there other than BOOT and fedora. After a failed `pzdd` files of that try can be there: format your EFI partition again.

## RESOLUTION

Mount your own, empty EFI partition at /mnt/boot/efi. `mkfs.fat -F32` empties a partition: whatever starts from it is gone, so be sure it is yours.

## VERIFICATION

`find /mnt/boot/efi -type f` prints nothing before `pzdd`.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
