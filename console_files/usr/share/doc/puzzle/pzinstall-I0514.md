# pzinstall-I0514(7): the new system does not know where signatures are

## MEANING

No file in /etc/containers/registries.d of the new system says `use-sigstore-attachments: true` for an image it starts from.

## STEP

`pzck`.

## RATIONALE

Without it the signature is never fetched and every signed image is refused.

## STATE

The program reads: /etc/containers/registries.d of the new system.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 5 (Trust).

## VERIFICATION

`pzck` prints no I0514.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
