# pzinstall-I0530(7): files of the new system carry wrong SELinux labels

## MEANING

`setfiles -n -v` with the new system's own rules would change labels in /etc, /var/home or /var/lib/containers.

## STEP

`pzck`.

## RATIONALE

SELinux enforces the labels. A wrong one on the password file stops every login.

## STATE

The program reads: setfiles -n -v with the policy of the new system.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 12 (Labels).

## VERIFICATION

`setfiles -n -v` as in that section prints nothing.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
