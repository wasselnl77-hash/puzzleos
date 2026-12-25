# pzinstall-I0100(7): there is no menu

## MEANING

`pzinit` was run in the manual mode.

## STEP

`pzinit`.

## RATIONALE

`puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

There is no menu to get back inside the mode. Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile). `puzzle install` leaves the mode.

## VERIFICATION

`ls /run/puzzle/mode` says there is no such file.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
