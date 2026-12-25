# pzinstall-I0333(7): no ordinary account can log in

## MEANING

No account with a user id of 1000 or above has a password, a shell that exists and a home folder of its own.

## STEP

`pzck`.

## RATIONALE

A system whose only account is root, or whose user has no home or shell, cannot be used.

## STATE

The program reads: passwd and shadow of the new system, its shells and home folders.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 10 (Inside).

## VERIFICATION

`pzck` prints no I0333.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
