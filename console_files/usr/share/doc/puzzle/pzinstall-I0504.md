# pzinstall-I0504(7): an image of the Containerfile cannot be named

## MEANING

FROM, COPY --from or a RUN --mount names an image with a variable that no ARG line gives a default.

## STEP

`pzck`.

## RATIONALE

pzup could not tell whether that image has a newer version, so the system would stay on an old one.

## STATE

The program reads: FROM, COPY --from and ARG of the kept Containerfile.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).

## VERIFICATION

`pzck` prints no I0504.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
