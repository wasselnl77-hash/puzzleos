# pzinstall-I0495(7): target could not be released

## MEANING

Something still uses the target, or `umount` or `cryptsetup close` failed. The note names the program or the command.

## STEP

`pzseal`.

## RATIONALE

The disk must be released before the computer restarts, or the last writes may not have reached it.

## STATE

The program reads: exit status of umount and cryptsetup close.

## RESOLUTION

The note names a program that stands in the target or holds a file there: nothing was sealed or released yet. `cd /` in that shell (or end the program), then `pzseal` again. If `umount` itself failed: leave `pzroot`, then `umount -R /mnt`, `umount /var/lib/containers`, `cryptsetup close NAME`. `fuser -vm /mnt` shows who holds it.

## VERIFICATION

`findmnt /mnt` prints nothing.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
