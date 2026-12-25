# pzinstall-I0102(7): nothing builds for you

## MEANING

`pzmk` was run in the manual mode.

## STEP

`pzmk`.

## RATIONALE

`puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 7 (Build). `puzzle install` leaves the mode.

## VERIFICATION

`podman images` lists localhost/puzzleos-custom.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
