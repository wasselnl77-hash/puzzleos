# pzinstall-I0217(7): kernel command line does not resolve a root

## MEANING

The kernel command line of the boot entry does not lead to the root file system of the target. The snippet shows the line and the part that is wrong.

## STEP

`pzarg`, `pzck`.

## RATIONALE

The kernel has no idea where the root is until the command line says so. `pzdd` writes the entry from what bootc knows and leaves the rest to you, because the rest is the part that differs between disks: the subvolume that is the root, the encrypted device that must be opened first, the keyboard that types the passphrase.

## STATE

The program reads: the options line of the boot entry, blkid, findmnt -M TARGET, cryptsetup status.

Checked against the target: exactly one `root=`, which is `UUID=` of the file system of /mnt (or its /dev path); `rw`; if /mnt is a btrfs subvolume, `rootflags=` with `subvol=NAME`; if /mnt is on an encrypted device, `rd.luks.uuid=` with the UUID of the device underneath (blkid). `pzarg` replaces the arguments of the same name and keeps the rest, then rewrites the `options` line of the entry that ostree wrote. ostree copies that line to the next deployment. `ostree admin kargs edit-in-place` in this version can only append, so it cannot replace an argument.

## RESOLUTION

Read the UUIDs with `blkid`, the subvolume with `findmnt /mnt`, then run `pzarg "root=UUID=... rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=..."`.

## VERIFICATION

`pzck` prints no I0217. After the first update, `cat /proc/cmdline` of the new system shows the same arguments.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
