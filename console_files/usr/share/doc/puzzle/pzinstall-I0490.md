# pzinstall-I0490(7): verification stale (seal window elapsed)

## MEANING

More than 5 minutes have passed since the last passing `pzck`.

## STEP

`pzseal`.

## RATIONALE

A seal says: this state was checked and is the state that goes live. Minutes later nobody knows what changed in between.

## STATE

The program reads: CLOCK_BOOTTIME against /run/puzzle/ck.json.

The age is CLOCK_BOOTTIME now minus the value `pzck` stored in /run/puzzle/ck.json. The wall clock plays no part.

## RESOLUTION

Run `pzck`, then `pzseal` within 5 minutes.

## VERIFICATION

`pzseal` ends with `gg.`

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
