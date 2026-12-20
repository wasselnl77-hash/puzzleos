# pzinstall-I0119(7): build storage and target are on different file systems

## MEANING

/var/lib/containers and the target are on different file systems.

## STEP

`pzdd`.

## RATIONALE

After the install the system mounts that subvolume again at /var/lib/containers and finds the image it follows for updates there. That works only if it is on the file system of the system.

## STATE

The program reads: findmnt -M /var/lib/containers and TARGET.

## RESOLUTION

Mount a subvolume of the target's btrfs at /var/lib/containers.

## VERIFICATION

`findmnt -o UUID -M /var/lib/containers` and `findmnt -o UUID -M /mnt` print the same UUID.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
