# pzinstall-I0521(7): the new system does not follow the image it was built from

## MEANING

The deployment does not follow containers-storage:localhost/puzzleos-custom:current with the signature policy enforced.

## STEP

`pzck`.

## RATIONALE

`pzup` builds that name and switches to it. A system that follows another one does not update, or updates from somewhere else.

## STATE

The program reads: the .origin file of the deployment.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 8 (Write it to the disk).

## VERIFICATION

`cat /mnt/ostree/deploy/default/deploy/*.origin` shows ostree-image-signed:containers-storage:localhost/puzzleos-custom:current.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
