# pzinstall-I0112(7): no built image

## MEANING

There is no image that `pzmk` built and checked, or it is not in the image storage any more.

## STEP

`pzdd`.

## RATIONALE

`pzdd` writes the image that `pzmk` built, never an image from anywhere else.

## STATE

The program reads: /var/lib/puzzle/state.json and podman image exists.

## RESOLUTION

Run `pzmk` again.

## VERIFICATION

`podman image exists localhost/puzzleos-custom:current` exits with 0.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
