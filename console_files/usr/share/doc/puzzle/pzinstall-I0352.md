# pzinstall-I0352(7): the image store is not mounted in the new system

## MEANING

The new system's fstab does not mount the store in which you built the image at /var/lib/containers.

## STEP

`pzck`.

## RATIONALE

The installed system follows that local image. Without the mount it finds an empty folder.

## STATE

The program reads: fstab of the new system and findmnt -M /var/lib/containers.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 9 (Tables).

## VERIFICATION

`pzck` prints no I0352.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
