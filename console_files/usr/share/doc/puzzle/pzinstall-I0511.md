# pzinstall-I0511(7): an image was pulled without a signature rule

## MEANING

An image in the store of the console, or one named after FROM, is judged by a rule that demands no signature.

## STEP

`pzck`.

## RATIONALE

What you installed is what you pulled. A policy that accepts anything proves nothing about it.

## STATE

The program reads: policy.json of the console, podman images and FROM of the Containerfile.

The policy.json that podman reads on the console, the output of `podman images`, and FROM and `--from=` of the Containerfile.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).

## VERIFICATION

`pzck` prints no I0511.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
