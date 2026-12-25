# pzinstall-I0502(7): another account could rewrite the Containerfile

## MEANING

The Containerfile, a file beside it or /etc/puzzle belongs to another account, or group or others may write it.

## STEP

`pzck`.

## RATIONALE

pzup builds from it as root and installs the result. Whoever writes it owns the computer.

## STATE

The program reads: owner and mode of /etc/puzzle and all below hand/.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 11 (The Containerfile in the new system).

## VERIFICATION

`pzck` prints no I0502.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
