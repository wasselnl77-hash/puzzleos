# pzinstall-I0110(7): the console could not change mode

## MEANING

The console could not enter or leave the manual mode. The note says which part failed.

## STEP

`puzzle install`.

## RATIONALE

A console that is half in the mode would build or install under a policy nobody chose.

## STATE

The program reads: the signature policy of the console and systemctl.

## RESOLUTION

Restart the console: it starts with its own policy.

## VERIFICATION

`puzzle install` prints its list of steps.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
