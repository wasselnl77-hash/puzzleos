# pzinstall-I0113(7): recipe changed since the build

## MEANING

The recipe is not the one the image was built from.

## STEP

`pzdd`.

## RATIONALE

The system you install must be the system you wrote down.

## STATE

The program reads: sha256 of /etc/puzzle/recipe against state.json.

## RESOLUTION

Run `pzmk` again.

## VERIFICATION

`pzdump` says the last build matches the recipe.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
