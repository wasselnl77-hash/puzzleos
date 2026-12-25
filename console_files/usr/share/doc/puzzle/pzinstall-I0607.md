# pzinstall-I0607(7): a private signing key is inside the image

## MEANING

A file of the new system holds a private key: either a file in the folder of the Containerfile, or the key that signed the kernel.

## STEP

`pzck`.

## RATIONALE

Whoever can read the image can sign a kernel that your computer then starts. A key that was in an image stays in its layers and on every copy of it.

## STATE

The program reads: key files of the new system and the signature of its kernel.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 5 (Your signing key). A key that was in an image is no longer secret.

## VERIFICATION

`pzck` prints no I0607.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
