# pzinstall-I0524(7): the login screen starts a program that is not there

## MEANING

greetd is enabled and a program it is told to start is not in the new system or has no execute bit.

## STEP

`pzck`.

## RATIONALE

The login screen would fail or loop.

## STATE

The program reads: /etc/greetd of the new system.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 6 (The Containerfile).

## VERIFICATION

`pzck` prints no I0524.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
