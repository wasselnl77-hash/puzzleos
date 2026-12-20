# pzinstall-I0106(7): signing key of the console differs from the key of the new system

## MEANING

The key the console used to verify the download is not the key the new system trusts.

## STEP

`pzkey`.

## RATIONALE

The signature of the download was checked with the console's key. If the new system trusts another one, its first update would be judged by a different anchor than the install was.

## STATE

The program reads: /etc/pki/containers/puzzleos.pub of the console and of the new system.

## RESOLUTION

Use a console and an image of the same release.

## VERIFICATION

Both fingerprints in the note are equal.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
