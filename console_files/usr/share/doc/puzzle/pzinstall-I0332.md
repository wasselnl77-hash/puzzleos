# pzinstall-I0332(7): no account has a usable password

## MEANING

No account of the new system has a usable password.

## STEP

`pzck`.

## RATIONALE

Without one, nobody can log in at the console.

## STATE

The program reads: passwd and shadow of the new system.

## RESOLUTION

Inside `pzroot`: `useradd -m NAME` and `passwd NAME`.

## VERIFICATION

The second field of the line in /etc/shadow starts with `$`.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
