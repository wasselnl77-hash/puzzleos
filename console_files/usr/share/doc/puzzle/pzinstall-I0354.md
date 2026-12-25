# pzinstall-I0354(7): crypttab does not describe the encrypted root

## MEANING

The root is encrypted and /etc/crypttab of the new system does not name the device, or a line of it names a device that does not exist.

## STEP

`pzck`.

## RATIONALE

The kernel command line opens the disk at start. crypttab is what the running system knows about it, `discard` included. A line with a wrong UUID makes the start wait for a device that never comes.

## STATE

The program reads: crypttab of the new system, cryptsetup status and blkid.

## RESOLUTION

Read /usr/share/doc/puzzle/install-manual.md, section 9 (Tables).

## VERIFICATION

`pzck` prints no I0354.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
