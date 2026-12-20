# pzinstall-I0223(7): no bootable entry references the deployed kernel

## MEANING

No boot entry that ostree wrote names the deployment, or the kernel or initramfs it names is missing from /boot.

## STEP

`pzck`.

## RATIONALE

An entry that points nowhere starts nothing. The entry is checked, not written, because ostree writes it again at every update and drops entries it did not write.

## STATE

The program reads: TARGET/boot/loader/entries/*.conf and the files they name.

Entries are /mnt/boot/loader/entries/*.conf. The one that counts has `ostree=` in its options and that path resolves to the deployment directory. Its `linux` and `initrd` files must exist below /mnt/boot.

## RESOLUTION

Run `pzdd /mnt` again on a clean target.

## VERIFICATION

`cat /mnt/boot/loader/entries/*.conf` shows `linux` and `initrd`, and `ls /mnt/boot` shows those files.

## SEE ALSO

`pzinstall`(7), `pzinstall-errors`(7).
