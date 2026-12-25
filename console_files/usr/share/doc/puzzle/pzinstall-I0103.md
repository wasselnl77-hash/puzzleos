# pzinstall-I0103(7): nothing is written for you

## MEANING

`pzdd` was run in the manual mode.

## STEP

`pzdd`.

## RATIONALE

`puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk). `puzzle install` leaves the mode.

## VERIFICATION

`ls /mnt/ostree/deploy/default/deploy` lists one directory.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
