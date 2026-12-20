# pzinstall-I0491(7): no passing verification

## MEANING

There is no record of a passing `pzck` in this boot.

## STEP

`pzseal`.

## RATIONALE

Sealing without a check would seal an unknown state.

## STATE

The program reads: /run/puzzle/ck.json (written by pzck).

## RESOLUTION

Run `pzck` until it prints `pzck: 0 diagnostics`.

## VERIFICATION

/run/puzzle/ck.json exists.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
