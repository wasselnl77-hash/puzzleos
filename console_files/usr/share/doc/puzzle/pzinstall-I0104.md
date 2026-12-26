# pzinstall-I0104(7): trust anchor not established

## MEANING

The fingerprint you typed is not the fingerprint of the signing key that the new system's signature policy demands for the PuzzleOS image, or the new system names no such key, or `pzck` finds that `pzkey` has not passed for this key file.

## STEP

`pzkey`.

## RATIONALE

The signature check protects updates only if the key is the right one. The key file travels in the image, so the image cannot vouch for it. You compare it with a value published somewhere else (the PuzzleOS web site and the handbook).

## STATE

The program reads: the key file named by the sigstoreSigned rule of the new system's policy.json, and /run/puzzle/key.json.

The fingerprint is the first 40 hexadecimal digits of the SHA-256 of the DER form of the public key; all 64 digits are accepted too. The key file is found through `transports.docker["ghcr.io/wasselnl77-hash/puzzleos:latest"][0].keyPath` in /etc/containers/policy.json of the new system. A pass is recorded in /run/puzzle/key.json together with the SHA-256 of the file.

## RESOLUTION

Type the published fingerprint again: `pzkey -f`. If it does not match, the image is not the one you meant: stop.

## VERIFICATION

`pzkey -f` prints the fingerprint and the file name.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
