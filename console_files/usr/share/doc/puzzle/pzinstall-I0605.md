# pzinstall-I0605(7): this computer does not trust the signature of the kernel

## MEANING

Secure Boot is on, the kernel of your own is signed, and no certificate in that signature is enrolled or waiting to be enrolled.

## STEP

`pzck`.

## RATIONALE

The boot loader refuses a kernel signed by a key that the computer does not know.

## STATE

The program reads: the vmlinuz file, MokListRT, MokNew and db.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 8 (Enroll your key).

## VERIFICATION

`mokutil --test-key` on your certificate and `pzck` prints no I0605.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
