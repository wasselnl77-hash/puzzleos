# pzinstall-I0604(7): the kernel is not signed and Secure Boot is on

## MEANING

Secure Boot is on and the kernel file carries no signature at all.

## STEP

`pzck`.

## RATIONALE

The boot loader refuses to start such a kernel.

## STATE

The program reads: the vmlinuz file and the SecureBoot variable of the firmware.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 6 (Build and sign).

## VERIFICATION

`sbverify --list` on the file shows a signature and `pzck` prints no I0604.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
