# pzinstall-I0140(7): no deployment found at the target

## MEANING

The target holds no deployment, or more than one.

## STEP

`pzroot`, `pzarg`, `pzck`.

## RATIONALE

Everything after `pzdd` works on the one deployment that `pzdd` wrote.

## STATE

The program reads: TARGET/ostree/deploy/default/deploy/*.0.

A deployment is a directory /mnt/ostree/deploy/default/deploy/CHECKSUM.N.

## RESOLUTION

Run `pzdd /mnt`.

## VERIFICATION

`ls /mnt/ostree/deploy/default/deploy` lists one directory.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
