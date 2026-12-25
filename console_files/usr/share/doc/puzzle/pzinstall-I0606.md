# pzinstall-I0606(7): modules of the kernel are not signed and Secure Boot is on

## MEANING

Secure Boot is on and module files of a kernel of your own end without a signature. Only a sample of the files is read.

## STEP

`pzck`.

## RATIONALE

A locked down kernel loads no unsigned module.

## STATE

The program reads: the end of a sample of module files.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 6 (Build and sign).

## VERIFICATION

`modinfo -F signer` names a signer and `pzck` prints no I0606.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
