# pzinstall-I0603(7): the kernel was built without something this system starts with

## MEANING

The `config` file beside a kernel of your own does not set an option that this system needs to start, or the file is not there. A kernel with a Fedora version number is not judged.

## STEP

`pzck`.

## RATIONALE

Without these options the kernel stops before the login screen.

## STATE

The program reads: the config beside a kernel of your own.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 4 (The configuration), and the table in `ref-kernel-by-hand.md`.

## VERIFICATION

`pzck` prints no I0603.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
