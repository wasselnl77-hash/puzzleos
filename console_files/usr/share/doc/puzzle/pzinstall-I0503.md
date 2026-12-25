# pzinstall-I0503(7): the Containerfile copies files that are not beside it

## MEANING

A COPY or ADD line names a source that is not in the folder of the kept Containerfile.

## STEP

`pzck`.

## RATIONALE

The next build would fail, so the system would never update.

## STATE

The program reads: COPY and ADD of the kept Containerfile.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).

## VERIFICATION

`pzck` prints no I0503.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
