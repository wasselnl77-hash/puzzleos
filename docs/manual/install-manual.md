# Install manual

This page explains `puzzle install manual`: the installation where nothing is done for you. You connect the network
with the Linux tools, decide what to trust, write a `Containerfile`, build it with `podman`, install it with `bootc`
and finish the new system file by file. If you want the pieces menu and helpers, use
[Install by hand](install-by-hand.md). If you want a finished desktop, use [the guided installer](install.md).

To keep another system on the disk, read [By hand, next to another system](by-hand-next-to.md) first (0.6).

> **Careful:** These steps erase the disk you choose. `fdisk` and `mkfs` do not ask twice. Check the name with `lsdk`
> and think before you press Enter.

There is nothing to copy from top to bottom. Each step says what it is for and what its parts mean. Names in capitals
(`DISK`, `UUID`, `LUKS-UUID`) are yours to fill in.

## What you need

- The console stick, started in UEFI mode. Everything you install is downloaded.
- A disk of at least 40 GB and at least 2 GB of memory.
- A second screen or a phone to read the web site: you compare a key fingerprint with it.
- Several hours the first time.

## 1. Enter the mode

```
puzzle install manual
```

This changes the console, not the disk. The signature policy becomes "reject every image", NetworkManager is stopped,
and every network interface is taken down. `pzinit`, `pzadd`, `pzrm`, `pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl`
now refuse. `pzls`, `pzcat`, `pzdump`, `pzkey`, `pzck` and `pzseal` work: they look, check and seal.

The mode lasts until you type `puzzle install` or restart. A restart gives a fresh console, so you would type it again.
This page is on the stick: `less /usr/share/doc/puzzle/install-manual.md`. Ctrl+Alt+F2 opens a second login to read it
while you work in the first.

### Typing here

- **Keyboard:** `loadkeys de` for a German one, `loadkeys fr` for a French one. Do it first.
- **Quotes:** this page uses the straight quote `'` and the double quote `"`. On a German keyboard `'` is Shift and `#`,
  next to Enter. The slanted ones (`´`, `` ` ``, `’`) look alike and do not work.
- **Again:** the arrow key up brings back the last line, so you can fix one letter instead of typing it all again. Tab
  completes a file name.
- **`>` at the start of the line** means that a quote is still open. Ctrl+C gives up that line.
- **`clear`** empties the screen. Your work is not gone.
- **`nano FILE`** is the easy editor. To save: Ctrl+O, Enter. To leave: Ctrl+X. If it asks `Save modified buffer?`,
  press `Y` and Enter. `N` throws away everything you typed. Green blocks at the end of a line are spaces and do no
  harm.

## 2. Network

Look at what there is:

```
rfkill list
ip link
```

`rfkill` shows radios that are switched off. `Soft blocked: yes` is undone with `rfkill unblock wifi`. A hard block is
a key or switch on the computer. `ip link` lists the interfaces: `lo` is the computer itself, names that start with
`e` are cables, names that start with `w` are Wi-Fi.

### A cable

```
ip link set enp0s2 up
dhcpcd enp0s2
```

`ip link set ... up` powers the interface. `dhcpcd` asks your router for an address, a route and a name server, and
stays in the background to renew them. **Use the name that `ip link` showed you**, for example `enp0s3`, not the one on
this page. A line that starts with
`resolvconf: unrecognized option` can be ignored: the name server arrives anyway.

Without a router that hands out addresses you set them yourself:

```
ip addr add 192.168.1.50/24 dev enp0s2
ip route add default via 192.168.1.1
resolvectl dns enp0s2 192.168.1.1
```

### Wi-Fi

```
ip link set wlan0 up
iw dev wlan0 scan | grep SSID
wpa_passphrase MyWifi > /etc/wpa.conf
wpa_supplicant -B -i wlan0 -c /etc/wpa.conf
iw dev wlan0 link
dhcpcd wlan0
```

`iw ... scan` lists the networks. `wpa_passphrase` waits for you to type the passphrase (it is visible) and writes the
configuration. `wpa_supplicant` does the encrypted handshake: `-B` keeps it running in the background, `-i` names the
interface, `-c` the file. `iw ... link` says `Not connected` if the passphrase was wrong. Wi-Fi was not tested: the
test machine had a cable only.

### Test it

```
ip addr
ip route
resolvectl status
ping -c 3 ghcr.io
```

An interface needs an `inet` address, there must be a line `default via ...`, and `resolvectl` needs a `DNS Servers`
line. `/etc/resolv.conf` is a link to the file that this service (`systemd-resolved`) writes, so editing it by hand does
not last. If `ping` of a number works (`ping -c 3 1.1.1.1`) and of a name does not, it is the name server.

## 3. Clock

Signatures and encrypted connections have dates in them. With a wrong clock the downloads fail with errors about
certificates, not about clocks.

```
date -u
chronyd -q 'pool pool.ntp.org iburst'
```

`date -u` prints the time in UTC. `chronyd -q` asks time servers once, sets the clock and quits. `iburst` sends the
first questions quickly. Without a network time source: `date -u -s "2026-12-24 21:30:00"`.

## 4. The disk

```
lsdk
fdisk /dev/vda
```

`lsdk` lists the disks and says which one is the stick. In `fdisk`: `g` makes a new GPT table, `n` a partition, `t`
sets its type, `p` shows the table, `w` writes it (the point of no return). On a disk that was used before, `fdisk`
asks whether to remove an old signature: `y`. You need three:

| Partition | Size | Type | Becomes |
|---|---|---|---|
| 1 | 600 MiB (`+600M`) | EFI System (1) | the boot loader, FAT32 |
| 2 | 2 GiB (`+2G`) | Linux filesystem | `/boot`: kernels, ext4 |
| 3 | the rest | Linux filesystem | the system, btrfs, encrypted if you want |

Key by key, with Enter after each (`Enter` alone takes what `fdisk` offers):

| For | Type |
|---|---|
| a new table | `g` |
| partition 1 | `n`, Enter, Enter, `+600M` |
| its type | `t`, `1` |
| partition 2 | `n`, Enter, Enter, `+2G` |
| partition 3 | `n`, Enter, Enter, Enter |
| look at it | `p` |
| write it | `w` |

Nothing is written before `w`. If something went wrong, `q` leaves without changes.

Encryption is optional. `luksFormat` asks for `YES` in capitals and the passphrase twice. `open` makes the readable
device `/dev/mapper/root`.

```
cryptsetup luksFormat /dev/vda3
cryptsetup open /dev/vda3 root
```

Then the file systems. Without encryption use `/dev/vda3` wherever this page says `/dev/mapper/root`.

```
mkfs.fat -F32 /dev/vda1
mkfs.ext4 /dev/vda2
mkfs.btrfs /dev/mapper/root
```

Look at the numbers twice: 1 is FAT, 2 is ext4, 3 is btrfs. If you formatted the wrong one, just run the right command
on it. `mkfs.btrfs` then refuses because it finds the old file system; `mkfs.btrfs -f /dev/vda3` (with a space after
`-f`) overwrites it.

Two subvolumes on the root: `root` for the system, `scratch` for the images you download and build.

```
mount /dev/mapper/root /mnt
btrfs subvolume create /mnt/root /mnt/scratch
umount /mnt
```

Mount them in this order, outer before inner:

```
mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt
mount --mkdir /dev/vda2 /mnt/boot
mount --mkdir /dev/vda1 /mnt/boot/efi
mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers
```

`-o subvol=` picks the subvolume, `compress=zstd:1` compresses what is written, `--mkdir` creates the mount point.

The console runs from memory. `/var/lib/containers` is where `podman` keeps images, so the last line puts them on the
disk. Do not call `podman` before that line: it would remember that the fast way to store images does not work here, and
the build later takes 45 minutes longer. If you did, `rm /run/containers/storage/overlay/overlay-false` before you go
on. `podman` and `bootc` also unpack downloads in `/var/tmp`, which is memory too. Put that on the disk as well, or
the machine fills up in the middle of a download:

```
mkdir /var/lib/containers/tmp
mount --bind /var/lib/containers/tmp /var/tmp
```

Every file system has a UUID, a long number that names it. Look at them:

```
blkid /dev/mapper/root /dev/vda3 /dev/vda2
```

The UUID of `/dev/mapper/root` is the file system (`UUID` on this page). The UUID of `/dev/vda3` is the encrypted
container (`LUKS-UUID`). They are not the same, and mixing them up is the classic mistake. You do not have to copy them:
step 8 puts them into short names.

## 5. Trust

The console trusts no image. You say whose images it may take, and which key proves it.

```
cat /etc/containers/policy.json
ls /etc/pki/containers /etc/containers/registries.d
```

A key file on a stick proves nothing by itself. Compare its fingerprint with the one published somewhere else: on the
web site, page Security, and for Universal Blue in the file `cosign.pub` of their repository `ublue-os/main`.

```
openssl pkey -pubin -in /etc/pki/containers/puzzleos.pub -outform DER | sha256sum
```

`openssl pkey -pubin` reads a public key, `-outform DER` writes its bytes, `sha256sum` hashes them. The first 40
characters are the fingerprint. Do the same for `ublue-os.pub` and `ublue-os-backup.pub`. If one differs, stop.

Now write the policy with `nano /etc/containers/policy.json` (or `vi`). It is JSON. Save it now and then with Ctrl+O,
Enter, not only at the end. The parts:

- `default`: the rules for every image that nothing else names. Keep `[{"type": "reject"}]`.
- `transports`, then `docker` (that means a registry), then a *scope*: a repository (`ghcr.io/owner/name`) or
  everything below a name (`ghcr.io/owner`), each with a list of rules.
- A rule of `type` `sigstoreSigned` demands a signature. `keyPath` names one key file, `keyPaths` a list of them.
  `signedIdentity` with `"type": "matchRepository"` accepts a signature made for any tag of the same repository.
- `transports`, then `containers-storage`, scope `""`: your own local images. They have no signature, so they need
  `[{"type": "insecureAcceptAnything"}]`, and only they.

The shape, for an image that is not one of yours:

```
{"default": [{"type": "reject"}],
 "transports": {"docker": {"registry.example.org/team": [
   {"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/team.pub",
    "signedIdentity": {"type": "matchRepository"}}]}}}
```

You need two scopes under `docker`, one for `ghcr.io/wasselnl77-hash/puzzleos` (its key) and one for
`ghcr.io/ublue-os` (both of their keys), and the `containers-storage` entry. Then check that it still is JSON:

```
jq . /etc/containers/policy.json
```

The files in `registries.d` say where the signatures are (`use-sigstore-attachments: true`: in the registry, next to
the image). Read them: you need them again in the new system.

Mistakes look like this: `Source image rejected: Running image docker://... is rejected by policy` (no scope matches
the name), `A signature was required, but no signature exists` (no `registries.d` entry, or really unsigned).

## 6. The Containerfile

The `Containerfile` is your system, written down: what it starts from and what is done to it. It lives in a folder
together with every file it copies, because the installed system builds from it again for every update.

```
mkdir /var/lib/containers/hand
```

Read what a piece contains. `pzcat` prints the base image, the packages, the packages to remove, the services, the
files and where they are on the stick, and the build script. A piece that says `needs:` needs those pieces too.

```
pzls
pzcat tiny
pzcat lean
```

Copy what the image will need into the folder. `cp -a` keeps the modes; a script copied without its execute bit does
not run.

```
cd /var/lib/containers/hand
cp /etc/containers/policy.json .
cp -r /etc/pki/containers keys
cp -r /etc/containers/registries.d .
cp -a /usr/share/puzzle/pieces/lean/files lean
cp -a /usr/share/puzzle/pieces/tiny/files tiny
```

Now write the file `Containerfile` in that folder. One instruction per line, a `\` at the end continues a line.

| Instruction | What it does |
|---|---|
| `FROM image AS name` | A first stage that is only there to copy from. Always write the full name with `ghcr.io`. |
| `FROM image` | What your system starts from. The last `FROM` is the one that becomes the system. |
| `COPY --from=name SRC DEST` | Copies out of the named stage. |
| `COPY SRC DEST` | Copies from the folder of the Containerfile. `SRC/` copies the contents of a folder. |
| `RUN command` | Runs a command inside the image while it is built. It must not ask questions. |

An image name may hold a variable only if an `ARG` line gives it a default (`ARG V=43`, then `FROM name:$V`).
Without one the update could not tell what to download: `pzck` prints I0504 and `pzup` builds nothing.

What your system needs, in this order:

1. A stage from `ghcr.io/wasselnl77-hash/puzzleos:latest`, then `FROM` the base image that `pzcat` named.
2. The PuzzleOS tools, so that the system can rebuild itself. From the first stage: `/usr/lib/puzzle`,
   `/usr/bin/pz*` and the two units `puzzle-up.service` and `puzzle-up.timer` in `/usr/lib/systemd/system/`.
   `tiny` and `sway` also use pictures from there: `/usr/share/wallpapers/PuzzleOS-Facets` and
   `/usr/share/icons/hicolor/scalable/apps/puzzleos-menu.svg`.
3. Your trust, so that it can check what it downloads: `policy.json` to `/etc/containers/`, the keys to
   `/etc/pki/containers/`, `registries.d` to `/etc/containers/registries.d/`.
4. The packages of all your pieces: `dnf5 install -y` (`-y` answers yes; `--setopt=install_weak_deps=False` leaves out
   the merely recommended ones). Packages to remove: `dnf5 remove -y`.
5. The files of the pieces, each folder to `/`, and their build scripts if `pzcat` shows any.
6. `systemctl enable` for the services of the pieces and for `puzzle-up.timer`. A service that is not enabled here does
   not start; without the timer the system gets no updates.
7. The name. Without it your system calls itself `Fedora Linux` in the boot menu and in `fastfetch`. In a `RUN` line:
   `sed -i -e 's|^NAME=.*|NAME="PuzzleOS"|' -e 's|^PRETTY_NAME=.*|PRETTY_NAME="PuzzleOS by hand"|' /usr/lib/os-release`.
   The text after `PRETTY_NAME=` is yours. Leave `ID=fedora` alone: `dnf5` and other programs need it.
8. Optional: `python3 /usr/lib/puzzle/pz/brand/brand-logos.py` puts the PuzzleOS logo where Fedora's is. For the logo in
   `fastfetch` also copy `/etc/xdg/fastfetch` and `/usr/share/puzzleos` from the first stage, each to the same place.
9. `bootc container lint` as the last line: it fails the build if the image cannot work as a bootable system.

Mistakes look like this: `dnf5` stops with `No match for argument` (a package name), `COPY` fails with `no such file or
directory` (the source is not in the folder), `lint` names what is wrong with the image.

## 7. Build

```
podman build --layers=false -t localhost/puzzleos-custom:current /var/lib/containers/hand
```

`--layers=false` stores the result once, at the end. Without it podman stores a layer after every line, and on the stick
each of those takes many minutes. `-t` is the name of the result. Use exactly this one: the installed system updates
this name. The folder at the end is where the `Containerfile` and the files are. The first build downloads several
gigabytes, each image checked against your policy. `podman images` lists what you have now. A failed step prints its
command; fix the file and build again.

## 8. Write it to the disk

`bootc` installs the image, from inside a container of that same image:

```
I=localhost/puzzleos-custom:current
U=$(blkid -s UUID -o value /dev/mapper/root)
L=$(blkid -s UUID -o value /dev/vda3)
R="podman run --rm --privileged --pid=host --net=host --security-opt label=disable"
B="-v /dev:/dev -v /var/lib/containers:/var/lib/containers -v /mnt:/target"
echo "$U $L"
```

These are short names, so that you type the long parts once. The last line must print two different UUIDs. Without
encryption leave out the `L` line, use `/dev/vda3` in the `U` line, and leave out `--karg=rd.luks.uuid=$L` below.

```
$R $B $I bootc install to-filesystem \
  --target-transport containers-storage --target-imgref $I \
  --enforce-container-sigpolicy --skip-finalize --root-mount-spec UUID=$U \
  --karg=rw --karg=rootflags=subvol=root,compress=zstd:1 --karg=rd.luks.uuid=$L \
  --karg=systemd.gpt_auto=0 --bootloader none /target
```

A `\` at the end of a line means that the command goes on. The names are gone after a restart or in another login.

| Part | Why |
|---|---|
| `--rm` | remove the container afterwards |
| `--privileged --security-opt label=disable` | the installer writes file systems, labels and the boot loader |
| `--pid=host --net=host` | it works with the processes and network of the console |
| `-v A:B` | shows the folder `A` of the console as `B` in the container: devices, images, your target |
| `--target-transport` and `--target-imgref` | where the new system looks for updates: your local image |
| `--enforce-container-sigpolicy` | the new system only takes images its policy accepts |
| `--skip-finalize` | leave the target writable, you are not done |
| `--root-mount-spec UUID=...` | becomes `root=` on the kernel command line: the file system UUID |
| `--karg=rw` | mount the root writable |
| `--karg=rootflags=...` | mount the subvolume `root`, not the top of the disk |
| `--karg=rd.luks.uuid=...` | open this encrypted device first: the LUKS UUID. Leave it out without encryption. |
| `--karg=systemd.gpt_auto=0` | only mount what your `fstab` names. Otherwise systemd uses every swap and `/home` partition on this disk, also those of another Linux. |
| `--bootloader none` | `bootc` installs no boot loader: you do it next |
| `/target` | the target, as the container sees it |

> **Careful:** Do not leave out `--bootloader none`. Without it `bootc` deletes every firmware start entry named
> `Fedora`, also the one of a Fedora on another disk.

Then install the boot loader, to the partition mounted at `/mnt/boot/efi` and nowhere else:

```
$R $B $I bootupctl backend install --write-uuid /target
```

If another system shares this disk, first read [By hand, next to another system](by-hand-next-to.md).

A wrong argument gives a system that stops at start in an emergency shell. `cat /mnt/boot/loader/entries/*.conf` shows
what was written; the `options` line is the kernel command line. If the install fails, format partition 3 and 2 again
and start from step 4: `bootc` wants an empty target.

## 9. Tables

`bootc` made one *deployment*: the file tree of your system, below `/mnt/ostree`. Give it a short name:

```
ls /mnt/ostree/deploy/default/deploy/
export D=$(echo /mnt/ostree/deploy/default/deploy/*.0)
export V=/mnt/ostree/deploy/default/var
```

`$D` is the new system, `$V` is its `/var` (everything that changes while it runs, home folders included). `export`
hands the two names on to the shells that you start from this one; without it, step 10 runs on the stick instead of the
new system.

`/etc/fstab` of the new system says what to mount. One line has six fields: device, mount point, type, options, and two
zeros. It needs the store of your images, or the installed system finds no image to update from. `>>` adds a line to the
end of a file (a single `>` would replace the file):

```
echo "UUID=$U /var/lib/containers btrfs subvol=scratch,compress=zstd:1 0 0" >> $D/etc/fstab
cat $D/etc/fstab
```

With encryption, `/etc/crypttab` describes the device for the running system: name, device, key file, options. `none`
means "ask for the passphrase", `discard` lets an SSD know which blocks are free. The disk opens at start because of
`rd.luks.uuid`; this line is what the system knows about it afterwards.

```
echo "luks-$L UUID=$L none discard" >> $D/etc/crypttab
```

## 10. Inside

Work inside the new system with `chroot`. It needs the kernel's folders and its `/var`. `unshare -m` first starts a
shell with its own list of mounts: whatever you mount there is gone when you `exit` it, and nothing can leak back and
unmount the console's `/dev`.

```
unshare -m bash
mount --bind $V $D/var
mount -t proc proc $D/proc
mount --rbind /sys $D/sys
mount --rbind /dev $D/dev
mount -t tmpfs tmpfs $D/run
chroot $D /bin/bash
```

`--bind` shows a folder a second time, `--rbind` with everything mounted inside it, `-t` makes a new file system of
that kind. Now you are root in the new system.

A new user has no rights. Pick a short name in small letters: you type it again and again, and at every login. Make
one, give it a password, and let it become administrator:

```
mkdir -p /var/home
useradd -m anna
passwd anna
usermod -aG wheel anna
visudo
```

`useradd` may say `Creating mailbox file: No such file or directory`, which does no harm. `visudo` opens the `nano`
editor: Ctrl-X leaves it. `-m` creates the home folder. `-aG wheel` adds the group `wheel` (without `-a` it would
replace all groups). `visudo` shows who may use `sudo`; the line for `%wheel` is what counts.

Language, keyboard, time zone and name. Without them: English, US keyboard, UTC.

```
systemd-firstboot --force --locale=en_US.UTF-8 --keymap=us --timezone=UTC
echo puzzlebox > /etc/hostname
exit
exit
```

`systemd-firstboot` prints red lines saying that systemd is not running here. It is right, and the files are written all
the same. The first `exit` leaves the new system, the second the shell with the mounts.

## 11. The Containerfile in the new system

The installed system rebuilds from the folder `/etc/puzzle/hand`. Copy yours there, everything included:

```
mkdir -p $D/etc/puzzle
cp -a /var/lib/containers/hand $D/etc/puzzle/hand
chown -R root:root $D/etc/puzzle
chmod -R go-w $D/etc/puzzle
```

Whoever can change this file decides what runs as root after the next update. So it must belong to root and nobody
else may write it, or `pzup` refuses it.

## 12. Labels

SELinux gives every file a label, and the new system enforces them. Files that you wrote from outside have the labels
of the console, or none. A wrong label on a password file means nobody logs in. `setfiles` sets them from the rules of
the new system:

```
F=$D/etc/selinux/targeted/contexts/files/file_contexts
P=$(echo $D/etc/selinux/targeted/policy/policy.*)
setfiles -F -c $P -r $D $F $D/etc
mkdir -p /run/label/var
mount --bind $V /run/label/var
setfiles -F -c $P -r /run/label $F /run/label/var
umount /run/label/var
mkdir -p /run/label/var/lib/containers
mount --bind /var/lib/containers /run/label/var/lib/containers
setfiles -F -c $P -r /run/label $F -e /run/label/var/lib/containers/storage /run/label/var/lib/containers
umount /run/label/var/lib/containers
```

`-c` is the compiled policy of the new system, `-r` is the folder that counts as `/`, `-F` replaces the whole label,
`-e` leaves a folder out (`podman` labels its own store). The two bind mounts put `/var` and the store where the system
will see them, because the rules go by path. `-n -v` instead of `-F` only shows what would change.

## 13. The firmware

```
efibootmgr -v
```

Nothing has told the firmware about your system yet. Add the start entry, with your disk and the number of your EFI
partition:

```
efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'
```

`efibootmgr -v` then lists it first. This adds an entry and removes none.

## 14. Check and seal

```
pzkey -f
pzck
cd /
pzseal
```

`cd /` matters: a shell that still stands in a folder of the new disk keeps it busy. `pzseal` then stops with
`error[I0495]` and names that shell, before it has changed anything. Also look at a second login (Ctrl+Alt+F2).

`pzkey -f` asks for the fingerprint of the PuzzleOS key, from the web site again, and compares it with the key that the
new system demands. Spaces do not matter. You can also write it behind the command, `pzkey -f "727d 90..."`: after a
typing mistake the arrow key up brings the line back. `pzck` checks the whole result and lists every failed
diagnostic: `error[I0352]` has the page `man pzinstall-I0352`. It says what is wrong. How to mend it is on this page.
When it prints `pzck: 0 diagnostics`, you have 5 minutes for `pzseal`, which releases the disk and prints:

```
gg.
```

`reboot` and remove the stick.

## Updates

A system installed by hand updates from your `Containerfile`. If you enabled the timer in step 6, then
`puzzle-up.timer` runs `pzup` once a week: it downloads newer versions of the images after `FROM` (checked by your
policy), builds, checks the result and stages it for the next start. If anything fails, the running system stays as it
is.

```
sudo pzup --check
sudo pzup
pzmenu
```

`--check` only says whether a rebuild is due (exit status 10 if it is). `pzls` and `pzmenu` show the system as
`by hand`. To change your system, edit `/etc/puzzle/hand/Containerfile` and run `sudo pzup`. A rebuild happens when
that folder or a base image changed. New package versions arrive with new base images. `pzsw` refuses to put a recipe
in place of your file.

Only one of `pzup`, `pzmk`, `pzsw`, `pzback` and `pzdrop` works at a time; a second one says so and does nothing.

The first `pzup` after the installation always builds: the system does not know yet what it was built from.

## A kernel of your own

An optional chapter, **not tested yet**: [A kernel of your own](kernel-by-hand.md). Source from kernel.org,
configured, compiled and signed by you. Do it after the new system has started.

## What was tested

See [Testing](testing.md#the-manual-mode-in-a-virtual-machine) for what ran and what did not.
