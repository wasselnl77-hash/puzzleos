# pzinstall(7): install PuzzleOS by hand

## DESCRIPTION

`puzzle install` installs PuzzleOS by hand, in the way Arch and Gentoo are installed. Nothing is done for you: you partition, format and mount the disk with the ordinary tools, write a recipe with the pz commands, build the system from it, write it to the disk, step into it, and finish it. Every step is a program with one job and a real reason.

The system that results is the same kind of system as the one `puzzle install base` makes: a bootc and ostree system that updates from its image. The differences are that you chose every piece and that nothing runs that you did not turn on.

## STEPS

- Network: `wlctl dev`, `wlctl scan DEVICE`, `wlctl ls DEVICE`, `wlctl assoc DEVICE SSID`, then `ping -c 3 ghcr.io`. A cable needs nothing.
- Disk: `lsdk`, `fdisk`, optionally `cryptsetup luksFormat` and `cryptsetup open`, `mkfs.fat`, `mkfs.ext4`, `mkfs.btrfs`.
- Mount, in this order:

```
mount /dev/mapper/root /mnt
btrfs subvolume create /mnt/root /mnt/scratch
umount /mnt
mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt
mount --mkdir /dev/vda2 /mnt/boot
mount --mkdir /dev/vda1 /mnt/boot/efi
mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers
```

- Recipe: `pzinit`, `pzls`, `pzcat NAME`, `pzadd NAME`, `pzrm NAME`, `pzdump`.
- Build: `pzmk`. It builds into /var/lib/containers, which is the disk, because the console runs from memory.
- Write: `pzdd /mnt`. If there is a second EFI partition (another system), it installs the boot loader only to yours, adds a firmware entry named PuzzleOS and removes none.
- Inside: `pzroot /mnt`.
- Last steps, each with its own diagnostic when it is wrong: `pzkey -f`, `pzarg "ARGUMENTS"`, `efibootmgr`, `useradd`, `passwd`, `usermod -aG wheel`, `visudo`, `systemctl enable`, `systemd-firstboot`, `pzck`, `pzseal`.

## THE LAST STEPS

- `pzkey -f` asks for the fingerprint of the PuzzleOS signing key, which is published outside the image. It is compared with the key that the new system's signature policy demands. Purpose: the image is the one you meant.
- `pzarg "root=UUID=... rw rootflags=subvol=root,compress=zstd:1"` sets the kernel command line of the new system. Purpose: you know how the system finds its root. `pzdd` leaves out exactly what it cannot know. `pzarg` edits the `options` line of the boot entry that ostree wrote.
- `efibootmgr -v` shows the firmware boot entries. `pzdd` has already added one (named PuzzleOS, it starts the shim on your EFI partition); `efibootmgr --create ...` is for a firmware that refused or lost it. Purpose: you know what the firmware starts.
- `useradd`, `passwd`, `usermod -aG wheel`, `visudo` inside `pzroot`. A new user has no administrator rights. Purpose: nothing has rights you did not give.
- `systemctl enable` inside `pzroot`. After `pzdd` the services are off, the network included (boot loader updates stay on). Purpose: only what you chose runs.
- `systemd-firstboot` inside `pzroot` sets language, keyboard and time zone. Purpose: nothing is decided for you.
- `pzck` runs every check and lists every failed diagnostic. `pzseal` works only within 5 minutes after a passing `pzck`, only if nothing changed since, and then releases the disk.

The very last output line of `pzseal` is `gg.`

## MANUAL MODE

`puzzle install manual` swaps in a signature policy that rejects every image and stops NetworkManager. `pzinit`, `pzadd`, `pzrm`, `pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse there. The system is a Containerfile that you write, built with `podman`, installed with `bootc install to-filesystem` and finished by hand. `pzck` checks the result. The handbook is /usr/share/doc/puzzle/install-manual.md. `puzzle install` leaves the mode. In that mode the RESOLUTION sections of the pages that name a refused program do not apply.

## THE BOOT ENTRY

ostree writes the boot entries again at every update, from the deployments it knows. A file written by hand in /boot/loader/entries is not one of them: ostree takes it for a deployment, and /boot is read-only on a running system. What lasts is the kernel command line (ostree keeps the arguments of the booted deployment for the next one: `pzarg`) and the firmware entry (`efibootmgr`), which no update touches. In the test, a file copied by hand into /boot/loader/entries was counted by ostree as a second deployment of the same system and renamed with the next update, and a new deployment carried the arguments of the booted entry. `pzck` therefore checks the entry that ostree wrote (I0223) and the firmware entry (I0226).

## DIAGNOSTICS

Style: dry, compiler-like, no hints. One page per code: `man pzinstall-I0217`, and /usr/share/doc/puzzle/pzinstall-I0217.md. The list is in `pzinstall-errors`(7).

## SEE ALSO

`pzinstall-errors`(7), `bootc-install-to-filesystem`(8), `ostree-admin-kargs`(1), `efibootmgr`(8), `cryptsetup`(8), `fdisk`(8).
