# Install by hand

This page installs PuzzleOS the way Arch and Gentoo are installed: with the ordinary Linux tools and a few commands of
our own, one step at a time. Nothing is done for you and the last steps are hard on purpose. If you want a finished
desktop in a few questions, use [the guided installer](install.md) instead.

> **Careful:** These commands are on the console ISO since version 0.5; older ones do not have them. The test behind
> this page used an older console image with the new programs copied into it, see
> [Testing](testing.md#the-virtual-machine-run). It has not been tried on a real computer.

To keep another system on the disk, read [By hand, next to another system](by-hand-next-to.md) first (0.6).

> **Careful:** These steps erase the disk you choose. `fdisk` and `mkfs` do not ask twice. Check the name with `lsdk`
> and think before you press Enter.

## What you need

- The console stick, started in UEFI mode, and a network connection (cable or Wi-Fi). The system is downloaded.
- A disk of at least 40 GB. The build needs about 19 GB free and the system about 7 GB (the figures `pzmk` printed for
  the tiny desktop). `pzmk` checks the free space and refuses before it builds anything.
- At least 2 GB of memory. The build itself runs on the disk, not in memory.
- Time. The test install of this page took about two hours on a 6 MB/s line, nearly all of it downloading.

You are root on the console and no password is asked. Every diagnostic that these commands print has a page:
`man pzinstall-I0217` for `error[I0217]`, and the same text in `/usr/share/doc/puzzle/`. The list is in
[the reference](ref-install-by-hand.md#the-diagnostics).

## 1. Network

A cable needs no steps. For Wi-Fi:

```
wlctl dev
wlctl scan wlan0
wlctl ls wlan0
wlctl assoc wlan0 MyWifi
```

`assoc` asks for the passphrase and does not show it. Then check:

```
ping -c 3 ghcr.io
```

Wi-Fi was not tested: the test machine had a cable only. The `wlctl` commands are a thin layer over NetworkManager and
are checked with a fake `nmcli` only.

## 2. The disk

`lsdk` lists the disks and says why it would not offer one (the stick, a mounted disk).

```
lsdk
```

Make three partitions with `fdisk`: an EFI system partition of 600 MiB (type `EFI System`), a 2 GiB partition for
`/boot`, and the rest for the root. Press `g` for a new GPT, then `n` three times, `t` once to set the type of the first
one, and `w` to write.

```
fdisk /dev/vda
```

Encryption is optional. If you want it, encrypt the third partition and open it. The name `root` is yours to choose.
The prompt for the passphrase at every start reads a US keyboard, whatever layout you set later in step 6.

```
cryptsetup luksFormat /dev/vda3
cryptsetup open /dev/vda3 root
```

Make the file systems. Use `/dev/vda3` instead of `/dev/mapper/root` if you did not encrypt.

```
mkfs.fat -F32 /dev/vda1
mkfs.ext4 /dev/vda2
mkfs.btrfs /dev/mapper/root
```

The root must be btrfs and `/boot` must be ext4. `pzdd` refuses anything else (`I0121`, `I0122`, `I0123`). ext4 or xfs
as the root are not offered: Put needs btrfs, and nobody has installed and booted the others.

Make two subvolumes, `root` for the system and `scratch` for the build:

```
mount /dev/mapper/root /mnt
btrfs subvolume create /mnt/root /mnt/scratch
umount /mnt
```

Mount everything. The order matters.

```
mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt
mount --mkdir /dev/vda2 /mnt/boot
mount --mkdir /dev/vda1 /mnt/boot/efi
mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers
```

The last line matters most. The console runs from memory. `pzmk` builds the system in `/var/lib/containers`, and
several gigabytes would fill the memory. With this mount the build lands on your disk. `pzmk` refuses to start if
`/var/lib/containers` is not a disk (`I0118`).

If you want Put, make a third subvolume `home` in the same way and write its line into the new system's `fstab` in
step 6. Without it Put cannot work, and `pzck` says so (`I0360`) if `put` is in your recipe.

## 3. The recipe

```
pzinit
```

`pzinit` asks for a desktop, a shell and extra pieces, and shows only pieces that exist. The first choice is the
recommended one. `pzls` lists the pieces with the memory each desktop used in our tests, `pzcat tiny` shows what a piece
contains, `pzadd` and `pzrm` change the recipe, `pzdump` shows what it leads to. The details are in
[Pieces](pieces.md) and [the pieces reference](ref-pieces.md).

## 4. Build

```
pzmk
```

`pzmk` shows the plan, asks, downloads the base images (signature checked) and builds the system into the image
storage on your disk. It takes the longest. It prints what it checked at the end. Nothing is written to the target yet.

## 5. Write it to the disk

```
pzdd /mnt
```

`pzdd` checks the mounts, then installs the image you built with `bootc install to-filesystem`, the same tool that
`puzzle install base` uses. It puts the boot loader only on the partition mounted at `/mnt/boot/efi`, which must be
empty (`I0125`), and adds a firmware start entry named PuzzleOS; no other entry is removed. It then writes your recipe
and the build state into the new system, adds the fstab line for `/var/lib/containers` (and the crypttab line if the
disk is encrypted), and turns every service off except those a system cannot start or be logged in to without, and
`bootloader-update`, which keeps the boot loader on the EFI partition up to date. The network is off too.

The new system does not boot yet: `pzdd` leaves out the kernel arguments only you know.

## 6. Finish the system from inside

```
pzroot /mnt
```

You are in the new system now, as root. Everything you change here is in the new system. `exit` leaves it, and `pzroot`
then sets the security labels of what you changed.

Make a user. A new user has no administrator rights:

```
useradd -m anna
passwd anna
usermod -aG wheel anna
visudo
```

`visudo` only shows you the rules (the line for the group `wheel` is already active). Without a member of `wheel` with
a password, or a root password, nobody can administer the system and `pzck` says so (`I0331`).

Turn on what you want. Services are off after `pzdd`, apart from the ones named above. For the tiny desktop that is
the login screen and the network:

```
systemctl enable greetd NetworkManager
```

If you skip the second one the system starts without a network. Nothing warns you.

Language, keyboard and time zone. The defaults are English, a US keyboard and UTC:

```
systemd-firstboot --force --locale=en_US.UTF-8 --keymap=us --timezone=UTC
exit
```

## 7. The last steps

These three are done outside `pzroot`.

**The key.** `pzkey` wants the fingerprint of the PuzzleOS signing key from a place that is not this stick and not the
image. The web site does not print it. The fingerprint is the first 40 hexadecimal digits of the SHA-256 of the DER form
of the public key, and the key is the file `system_files/etc/pki/containers/puzzleos.pub` in the source repository. Work
it out on another computer, then type it:

```
pzkey -f
```

It compares what you typed with the key that the new system's signature policy demands. If they differ, stop: the image
is not the one you meant (`I0104`).

**The kernel command line.** `pzdd` could not know how your disk is laid out, so you tell the new system. You need the
UUID of the root file system from `blkid`, and for an encrypted disk the UUID of the encrypted partition.

```
blkid /dev/mapper/root /dev/vda3
pzarg "root=UUID=ROOT-UUID rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=LUKS-UUID"
```

Leave `rd.luks.uuid` out if the disk is not encrypted. `pzarg` checks the line against the real disk and refuses a
line that does not lead to the root (`I0217`). It replaces the arguments of the same name in the `options` line of the
boot entry that ostree wrote, and ostree copies that line into every later deployment. Without `rootflags` the
system starts at the top of the disk instead of in the subvolume `root` and stops in an emergency shell.

**The firmware entry.** `pzdd` has already added one, named PuzzleOS. Look at it:

```
efibootmgr -v
```

If the list has no entry that starts `\EFI\fedora\shimx64.efi` on your first partition (a firmware that refused or
forgets it, a disk moved to another machine), write it yourself:

```
efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'
```

A boot entry file that you write by hand into `/boot/loader/entries` does not work: `/boot` is read-only on a running
system, and in our test ostree counted such a file as a second deployment of the same system. The kernel arguments and
the firmware entry are what you can write.

## 8. Check and seal

```
pzck
```

`pzck` runs every check and lists every failed diagnostic, not only the first. Fix them and run it again. When it
prints `pzck: 0 diagnostics`, you have 5 minutes:

```
pzseal
```

`pzseal` refuses after 5 minutes (`I0490`) and refuses if anything it checked has changed since (`I0492`). It writes a
seal into the new system, releases the disk (it unmounts everything and closes the encrypted device), and prints one
last line:

```
gg.
```

Now `reboot` and remove the stick. The disk passphrase is asked first if you encrypted it.

## What was tested

See [Testing](testing.md#the-virtual-machine-run) for what ran and what did not.
