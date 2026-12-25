# pzinstall-I0501(7): the Containerfile is not in the new system

## MEANING

There is no /etc/puzzle/hand/Containerfile in the new system.

## STEP

`pzck`.

## RATIONALE

It is the only description of this system. Without it there are no updates.

## STATE

The program reads: /etc/puzzle/hand/Containerfile of the new system.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).

## VERIFICATION

`pzck` prints no I0501.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
