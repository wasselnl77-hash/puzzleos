# pzinstall-I0226(7): no firmware boot entry loads the boot loader

## MEANING

The firmware has no boot entry that starts a file which exists on the EFI system partition of the target.

## STEP

`pzck`.

## RATIONALE

`pzdd` adds a firmware entry named PuzzleOS (with `puzzle install manual` you add it yourself). A firmware may have refused or lost it, or the disk may have been moved to another machine, and then nothing tells the firmware what to start.

## STATE

The program reads: efibootmgr -v and TARGET/boot/efi.

`efibootmgr -v` is read. An entry counts if its file path (`File(...)` or the path after the device) exists on the ESP (case-insensitive) and, when the entry carries a partition UUID, that UUID is the ESP's.

## RESOLUTION

`efibootmgr -v` shows what the firmware has. `efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'` with your disk and partition. `ls /mnt/boot/efi/EFI` shows what is there.

## VERIFICATION

`efibootmgr -v` lists the entry and `pzck` prints no I0226.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
