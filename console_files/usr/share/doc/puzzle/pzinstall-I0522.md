# pzinstall-I0522(7): the image is not a bootable bootc image

## MEANING

The deployed tree has no kernel or no bootc.

## STEP

`pzck`.

## RATIONALE

Such a system does not start or cannot be updated.

## STATE

The program reads: /usr of the deployment.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).

## VERIFICATION

`bootc container lint` passes in the build.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
