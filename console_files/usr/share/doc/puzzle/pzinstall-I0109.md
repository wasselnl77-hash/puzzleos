# pzinstall-I0109(7): this is not the console

## MEANING

`puzzle install manual` was run on a computer that is not the console stick.

## STEP

`puzzle install manual`.

## RATIONALE

The mode replaces the signature policy and stops the network service. On an installed system that would break updates.

## STATE

The program reads: /etc/puzzle/live.

## RESOLUTION

Start the console stick.

## VERIFICATION

`ls /etc/puzzle/live` finds the file.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
