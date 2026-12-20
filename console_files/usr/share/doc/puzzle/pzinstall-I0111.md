# pzinstall-I0111(7): target is not a mount point

## MEANING

The path is not a mount point.

## STEP

`pzdd`, `pzroot`, `pzarg`, `pzck`, `pzseal`.

## RATIONALE

Every step works on the file systems you mounted. A directory that only looks like one would be written to the memory of the console.

## STATE

The program reads: findmnt -M TARGET.

## RESOLUTION

Mount the target (see `pzinstall`(7)).

## VERIFICATION

`findmnt -M /mnt` prints one line.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
