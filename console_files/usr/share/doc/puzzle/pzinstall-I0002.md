# pzinstall-I0002(7): not running as root

## MEANING

The program was not started by root.

## STEP

`any`.

## RATIONALE

Every step writes to disks, mounts or the new system's files.

## STATE

The program reads: geteuid(2).

## RESOLUTION

Run it as root. The console logs in as root by itself.

## VERIFICATION

`id -u` prints 0.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
