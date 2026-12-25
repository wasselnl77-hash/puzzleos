# pzinstall-I0101(7): there is no recipe to edit

## MEANING

`pzadd` or `pzrm` was run in the manual mode.

## STEP

`pzadd`, `pzrm`.

## RATIONALE

The system is described by your Containerfile, not by a recipe. `puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile). `puzzle install` leaves the mode.

## VERIFICATION

`podman build` takes your file.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
