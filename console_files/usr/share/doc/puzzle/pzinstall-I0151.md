# pzinstall-I0151(7): recipe of the new system differs from the recipe that was built

## MEANING

The recipe in the new system is not the recipe the image was built from.

## STEP

`pzck`.

## RATIONALE

A system whose recipe disagrees with its image would be rebuilt into something else at the next `pzup`.

## STATE

The program reads: sha256 of TARGET deployment /etc/puzzle/recipe against /var/lib/puzzle/state.json.

## RESOLUTION

Do not edit /etc/puzzle/recipe in the new system. Run `pzmk` and `pzdd` again.

## VERIFICATION

`cmp /etc/puzzle/recipe /mnt/ostree/deploy/default/deploy/*/etc/puzzle/recipe` prints nothing.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
