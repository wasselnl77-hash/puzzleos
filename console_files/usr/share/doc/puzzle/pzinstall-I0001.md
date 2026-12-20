# pzinstall-I0001(7): malformed invocation

## MEANING

The command line is not one the program understands: an argument is missing, there are too many, or one contains characters the program does not accept.

## STEP

`any`.

## RATIONALE

The programs run as root on a disk. They take a small closed set of arguments and refuse to guess.

## STATE

The program reads: argument vector of the process.

## RESOLUTION

Use the usage line printed in the note.

## VERIFICATION

The usage line is printed again by running the program without arguments.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
