# pzinstall-I0601(7): the image holds more than one kernel

## MEANING

`/usr/lib/modules` of the new system has more than one directory, one for each kernel version.

## STEP

`pzck`.

## RATIONALE

A bootc image holds exactly one kernel. With two, nothing says which one starts.

## STATE

The program reads: the directories in /usr/lib/modules of the new system.

## RESOLUTION

Read the handbook page `kernel-by-hand.md`, section 7 (Into your system).

## VERIFICATION

`bootc container lint` passes and `pzck` prints no I0601.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
