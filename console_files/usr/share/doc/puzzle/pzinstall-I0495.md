# pzinstall-I0495(7): target could not be released

## MEANING

`umount` or `cryptsetup close` failed after the seal was written. The note names the command.

## STEP

`pzseal`.

## RATIONALE

The disk must be released before the computer restarts, or the last writes may not have reached it.

## STATE

The program reads: exit status of umount and cryptsetup close.

## RESOLUTION

Leave `pzroot`, then `umount -R /mnt`, `umount /var/lib/containers`, `cryptsetup close NAME`. `fuser -vm /mnt` shows who holds it.

## VERIFICATION

`findmnt /mnt` prints nothing.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
