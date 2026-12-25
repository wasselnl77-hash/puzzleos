# pzinstall-I0523(7): the new system cannot rebuild itself

## MEANING

The new system lacks pzup, the unit that runs it, or the enabled timer.

## STEP

`pzck`.

## RATIONALE

A system that cannot rebuild itself gets no security fixes.

## STATE

The program reads: pzup, puzzle-up.service and puzzle-up.timer of the new system.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).

## VERIFICATION

`pzck` prints no I0523.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
