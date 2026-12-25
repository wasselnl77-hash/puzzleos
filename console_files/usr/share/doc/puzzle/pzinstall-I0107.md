# pzinstall-I0107(7): nothing writes the command line for you

## MEANING

`pzarg` was run in the manual mode.

## STEP

`pzarg`.

## RATIONALE

The kernel command line is part of the `bootc install` you type. `puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk). `puzzle install` leaves the mode.

## VERIFICATION

`pzck` prints no I0217.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
