# pzinstall-I0513(7): a signature rule names no public key

## MEANING

A signature rule names a key file that is not there or is not a public key.

## STEP

`pzck`.

## RATIONALE

A rule without its key rejects everything, so nothing can be pulled.

## STATE

The program reads: the key files that policy.json names.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).

## VERIFICATION

`openssl pkey -pubin -in FILE` reads the key.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
