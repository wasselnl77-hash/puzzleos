# pzinstall-I0512(7): the new system would accept an unsigned image

## MEANING

The new system's policy does not reject by default, or does not demand a signature for an image your Containerfile starts from.

## STEP

`pzck`.

## RATIONALE

That system would take an unsigned image at its next update.

## STATE

The program reads: policy.json of the new system and the Containerfile.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust). And section 6, the lines that copy the policy.

## VERIFICATION

`pzck` prints no I0512.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
