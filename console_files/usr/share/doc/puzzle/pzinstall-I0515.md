# pzinstall-I0515(7): the new system rejects its own image store

## MEANING

The new system's policy gives containers-storage no rule that accepts it.

## STEP

`pzck`.

## RATIONALE

The system follows an image in its own store, which has no signature.

## STATE

The program reads: transports.containers-storage of its policy.json.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).

## VERIFICATION

`pzck` prints no I0515.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
