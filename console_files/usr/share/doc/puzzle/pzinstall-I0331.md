# pzinstall-I0331(7): no principal can elevate

## MEANING

Nobody on the new system can become administrator.

## STEP

`pzck`.

## RATIONALE

A user you create has no rights beyond their own files. If nobody can elevate, nothing on the system can be changed afterwards, updates included.

## STATE

The program reads: passwd, shadow, group and sudoers of the new system.

Satisfied when root has a password hash, or a member of the group wheel (or a user named in sudoers) has one and sudoers has an active rule for it. `%wheel ALL=(ALL) ALL` is active in the image.

## RESOLUTION

Inside `pzroot`: `usermod -aG wheel NAME` and `passwd NAME`; `visudo` shows the rules.

## VERIFICATION

`pzck` prints no I0331.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
