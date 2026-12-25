# pzinstall-I0126(7): the console was not started in UEFI mode

## MEANING

The console was started in the old BIOS mode, not with UEFI.

## STEP

`pzdd`.

## RATIONALE

PuzzleOS starts with UEFI only. In BIOS mode no start entry can be made and the system would not start.

## STATE

The program reads: directory /sys/firmware/efi.

## RESOLUTION

Set the firmware to UEFI mode (often: turn off "Legacy" or "CSM") and start the stick again.

## VERIFICATION

`ls /sys/firmware/efi` lists files.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
