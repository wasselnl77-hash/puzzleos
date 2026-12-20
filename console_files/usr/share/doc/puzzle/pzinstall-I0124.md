# pzinstall-I0124(7): target is not empty

## MEANING

The target holds something else than the empty mount points.

## STEP

`pzdd`.

## RATIONALE

`bootc install to-filesystem` expects an empty file system. What is there would be mixed into the new system.

## STATE

The program reads: directory listing of TARGET.

Allowed: lost+found, boot, and below boot only lost+found and efi.

## RESOLUTION

Mount the right subvolume, or empty it.

## VERIFICATION

`ls -A /mnt` prints only `boot` (and lost+found).

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
