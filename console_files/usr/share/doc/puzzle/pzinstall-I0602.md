# pzinstall-I0602(7): a kernel is without its modules

## MEANING

`modules.dep` of a kernel is not there, is empty, or lists files that are not there.

## STEP

`pzck`.

## RATIONALE

The initramfs is made from the modules. Without them the disk, the keyboard or the file system has no driver at start.

## STATE

The program reads: modules.dep and the files it lists.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 7 (Into your system).

## VERIFICATION

`pzck` prints no I0602.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
