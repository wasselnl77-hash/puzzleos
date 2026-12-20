# pzinstall-I0492(7): state changed since verification

## MEANING

Something that `pzck` looked at has changed since it passed.

## STEP

`pzseal`.

## RATIONALE

A seal is against the state that was checked, not the state of a minute ago.

## STATE

The program reads: sha256 over the state files named in pzseal(8).

SHA-256 over: passwd, group, shadow, sudoers and sudoers.d, fstab, crypttab, the recipe, containers/policy.json of the new system, the boot entry, every link and file below /etc/systemd/system, and the record of `pzkey`.

## RESOLUTION

Run `pzck` again, then `pzseal`.

## VERIFICATION

`pzseal` ends with `gg.`

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
