# pzinstall-I0108(7): nothing associates for you

## MEANING

`wlctl` was run in the manual mode.

## STEP

`wlctl`.

## RATIONALE

NetworkManager is stopped in this mode. `puzzle install manual` is on: the steps are yours, with the Linux tools.

## STATE

The program reads: /run/puzzle/mode.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 2 (Network). `puzzle install` leaves the mode.

## VERIFICATION

`ping -c 3 ghcr.io` answers.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
