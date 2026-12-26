# Installing PuzzleOS (spec, decided with the user 2026-12-19)

There is ONE PuzzleOS and one ISO. It boots into a bare root console (like the Arch ISO), with no desktop and no
graphical installer. The system is downloaded during the install (Arch style: small ISO, network needed).

Status: the console ISO, `puzzle install base` and the manual path are built (console_files/). The graphical live ISO (build-live.yml) stays only as a test tool for us.

## The first screen

```
PuzzleOS

  puzzle install base     the ready-made desktop: a few questions, done in 15 to 40 minutes
  puzzle install          build your own system, piece by piece
  puzzle help             the handbook

root@puzzleos ~ #
```

## `puzzle install base` (friendly, for beginners)

A guided text UI (menus, arrow keys, Enter): Wi-Fi if there is no cable, disk (typing the disk's name confirms
erasing it), keyboard, time zone, language, user + password, computer name, install with a progress bar, "remove
the stick, press Enter". Result: PuzzleOS Base (the look, Help Center, kitty, flpkg, Put). Nothing nasty here.

## `puzzle install` (manual, Arch/Gentoo style)

Built 2026-12-20; see "Decisions made while building it" below for where the spec above changed.

Command names are old-Unix terse on purpose (user: "less modern", "what does this mean?"). Real Linux tools are
used wherever they exist; the handbook (`puzzle help`, `man pzinstall`) explains everything. `puzzle install` prints
the list of steps and nothing else.

### Network (several steps, like iwctl)
| Step | Command |
|---|---|
| list Wi-Fi devices | `wlctl dev` |
| scan | `wlctl scan wlan0` |
| list networks found | `wlctl ls wlan0` |
| connect (asks for the passphrase) | `wlctl assoc wlan0 MyWifi` |
| test | `ping -c 3 ghcr.io` |

### Disk (real tools)
| Step | Command |
|---|---|
| list disks | `lsdk` |
| partition: ESP 600 MiB, /boot 2 GiB, the rest root | `fdisk /dev/nvme0n1` |
| encrypt (optional) | `cryptsetup luksFormat /dev/nvme0n1p3`, `cryptsetup open /dev/nvme0n1p3 root` |
| format | `mkfs.fat -F32 /dev/nvme0n1p1`, `mkfs.ext4 /dev/nvme0n1p2`, `mkfs.btrfs /dev/mapper/root` |
| subvolumes `root` and `scratch` | `mount /dev/mapper/root /mnt`, `btrfs subvolume create /mnt/root /mnt/scratch`, `umount /mnt` |
| mount | `mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt`, `mount --mkdir /dev/nvme0n1p2 /mnt/boot`, `mount --mkdir /dev/nvme0n1p1 /mnt/boot/efi` |
| build storage on the target disk | `mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers` |

The last line is the answer to "pzmk needs disk space": the console runs from memory, so the build (several GB) goes to
a subvolume of the disk that is being installed to. The new system mounts the same subvolume at /var/lib/containers
(`pzdd` writes the fstab line), so the image it follows for updates is already there. `pzmk` on the console refuses
(I0118) if /var/lib/containers is not a disk mount; `pzdd` refuses (I0119) if it is on another file system.

### Pieces and the recipe
| Step | Command |
|---|---|
| start a recipe (shows the choices below) | `pzinit` |
| list pieces | `pzls` |
| show what a piece contains | `pzcat gaming` |
| add / remove a piece | `pzadd gaming`, `pzrm gaming` |
| show the recipe | `pzdump` |
| build the image from the recipe, into /var/lib/containers | `pzmk` |
| write the image to the mounted target | `pzdd /mnt` |
| enter the installed system | `pzroot /mnt` (like arch-chroot) |

Choices `pzinit` shows are read from the pieces that exist, recommended first; nothing else is offered:
```
desktop:  plasma (recommended: the PuzzleOS look), cinnamon, cosmic, gnome, niri, none, sway, tiny, xfce
shell:    bash (recommended), fish, zsh
extras:   bluetooth, dev, flpkg, gaming, office, printing, put      (pieces that exist only for a desktop are not listed)
```
`pzadd --package NAME` and `--flatpak ID` add single programs. There is no choice of file system, kernel, terminal,
browser or snapshot tool: the first was removed (below), the others have no pieces.

### The last steps (deliberately hateful; each has a real purpose)
| Step | Command | Error if wrong | Purpose |
|---|---|---|---|
| verify the image signing key by typing its 40-hex fingerprint | `pzkey -f` | `error[I0104]: trust anchor not established` | the image really is ours |
| write the kernel command line yourself (root=UUID=... from `blkid`, rootflags, rw, the LUKS device) | `pzarg "root=UUID=... rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=..."` | `error[I0217]: kernel command line does not resolve a root` | know how the system finds its root |
| look at the firmware boot entry (`pzdd` added one; create it by hand if the firmware refused or lost it) | `efibootmgr -v`, `efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'` | `error[I0226]` (from `pzck`) | know what the firmware starts |
| create the user; no admin rights by default | in `pzroot`: `useradd -m alex`, `passwd alex`, `usermod -aG wheel alex`, `visudo` | `error[I0331]: no principal can elevate`, `error[I0332]` | nothing has rights you did not give |
| services are all OFF, network included | in `pzroot`: `systemctl enable NetworkManager` (no error: you just boot without internet) | | only what you chose runs |
| keyboard, language, time zone (default: English, US keyboard, UTC) | in `pzroot`: `systemd-firstboot --locale=de_DE.UTF-8 --keymap=de --timezone=Europe/Berlin` | | nothing decided for you |
| check everything | `pzck` | lists every failed I-code | |
| seal: only within 5 minutes after a passing `pzck` | `pzseal` | `error[I0490]: verification stale (seal window elapsed)` | sealed against the current state; releases the disk |

Error style: dry, compiler-like, no hints (same as docs/PRY-SPEC.md). Every I-code has a man page
(`man pzinstall-I0217`) with MEANING, STEP, RATIONALE, STATE, RESOLUTION, VERIFICATION, SEE ALSO, plus Markdown copies
in /usr/share/doc/puzzle/. Both are generated from the catalog in `puzzlelib/icodes.py` by `tools/gen-install-docs.py`
(the machinery of `tools/gen-pry-docs.py`).

After a successful `pzseal`, the very last output is one line:
```
gg.
```

### Dead start entries (0.6)
`puzzle install base` reads `lsblk` and `efibootmgr -v` before the first write and again after the new file systems
exist, then removes the entries that start a file on an EFI partition of the erased disk (`puzzlelib/firmware.py`, which
lists every condition). Any doubt leaves an entry. `pzdd` removes none: it erases nothing.

### Decisions made while building it (2026-12-20)
- **Only what exists.** Hyprland (not packaged by Fedora), the lts kernel (no piece, no second kernel), the terminal,
  browser and snapshot choices (no pieces) are gone from `pzinit`. xfs and ext4 as the root file system are gone: Put needs
  btrfs, the image declares btrfs, and nobody here has installed and booted the others. (ext4 is used for /boot, as in
  `puzzle install base`.) Encryption is not a recipe choice: it is `cryptsetup`, done by hand.
- **Partitions** are ESP 600 MiB, /boot 2 GiB ext4, root: the same as `puzzle install base`, not "ESP 1 GiB + root".
- **The system is a real bootc/ostree system.** `pzdd` runs `bootc install to-filesystem` from the image `pzmk` built
  (the same podman command as engine.py: `--privileged ... bootc install to-filesystem --enforce-container-sigpolicy
  --skip-finalize`, but without the root arguments), with `--target-transport containers-storage --target-imgref localhost/puzzleos-custom:current` so that
  `bootc upgrade` and `pzup` follow the local build, exactly as after `pzsw`. The signature policy is the one of the image
  (`ostree-image-signed:`). `pzdd` also writes the recipe, the build state (so `pzup` works), the fstab line and, with LUKS,
  the crypttab line, and turns off every enabled service except those a system cannot start or be logged in to without
  (systemd-*, dbus, getty, ostree-*, ...) and `bootloader-update.service` (without it the shim and GRUB on the EFI
  partition never get fixes, and nothing would say so); what is still enabled afterwards because the image links it under /usr is masked.
- **The boot entry.** ostree writes /boot/loader/entries/ostree-N.conf from its deployments, and /boot is read-only on a
  running system. Tested in the VM: a copy of an entry put there by hand was counted by ostree as a second deployment
  and renamed at the next `ostree admin deploy`; a new deployment took the `options` line (root, rootflags, rd.luks.uuid)
  from the booted entry. So the hand-written parts are `pzarg`, which rewrites the `options` line of the entry that
  ostree wrote (ostree's own `kargs edit-in-place` can only append in this version), and the firmware entry. pzdd
  adds a firmware entry named PuzzleOS itself (bootc runs with `--bootloader none`: its `--update-firmware` would delete
  every entry named Fedora, also another disk's; `bootupctl backend install` without `--device` then writes to the
  mounted EFI partition only), so `efibootmgr -v` is how the person looks at it, `--create` is for a
  firmware that refused or lost it. `--generic-image` was tried and dropped: it also installs the BIOS boot loader, which fails on
  a GPT disk without a BIOS boot partition. bootc passes only `root=UUID=`, so the system does not boot until `pzarg` adds
  `rootflags=subvol=root,...` (and `rd.luks.uuid=`). `pzck` checks the entry ostree wrote (I0223, I0217) and the
  firmware (I0226).
- **pzseal** re-reads everything `pzck` hashed and refuses (I0492) if anything differs, writes /etc/puzzle/sealed in the
  new system, syncs, unmounts the target and the build storage, closes the LUKS device, and only then prints `gg.`.
- **Signature policy on the console.** The console's policy now also requires Universal Blue's signature for
  ghcr.io/ublue-os, so `pzmk` pulls base-main under a signature check like the PuzzleOS image does.

## An AI agent that installs it for you (user idea 2026-12-19, not built)

The Arch way: fetch your own tools into the live system, then let the agent work.

```
pzget browser       a real browser, full screen from the console (sign in here)
pzget opencode      or: pzget claude
opencode
> install PuzzleOS for me. old laptop, small and fast, I mostly game
```

- Nothing of it is on the ISO. `pzget` says what it downloads, how big it is and how much memory is left, and that what you
  type and the hardware list go to the company behind the agent. The browser runs in a minimal full-screen compositor.
- The agent does the whole installation: pieces, recipe, build, and the last steps too (user decision).
- **Two things stay with the person, enforced by the system:** typing the name of the disk before it is erased, and
  passwords, passphrases and Wi-Fi keys. So the agent runs as its own user without root or access to block devices, and
  starts privileged steps through one helper that asks at the console. The helper takes known steps only, never a command.
- The recipe stays data, checked by `pzmk`; before building, the person sees what is in it.
- If the agent did the last steps, the last line is `gg. (the AI did it)`. If the person did them, it is `gg.`
- Every `pz*` command has `--json`, and the handbook is on the ISO as plain text for the agent to read.

The live system is in memory. To measure: browser plus agent with 4 GB and 8 GB, closing the browser after signing in, and
whether opencode's free models work without signing in.

Order: the manual path first, then this.

## Dev mode (`pzdev`, user wish 2026-12-19)

Develop, build and test PuzzleOS on PuzzleOS itself (also for Claude Code / opencode running on the system), like
FreeLFS's fldev. Also a `pzinit` choice: `dev mode: 1. off (recommended)   2. on`.

| Command | What it does |
|---|---|
| `pzdev on` | dev box (Distrobox: git, podman, editors, build tools, Claude Code + opencode), repo cloned to ~/src/puzzleos |
| `pzdev mk` | build an image from the local repo (podman build) |
| `pzdev try` | boot that image in a VM without touching the system |
| `pzdev sw` | switch the real system to the local build (`bootc switch --transport containers-storage`); the old deployment stays in the boot menu |
| `pzdev back` | switch back to ghcr.io/wasselnl77-hash/puzzleos:latest |
| `pzdev off` | remove the dev box (the repo stays) |

## `puzzle install manual` (user decision 2026-12-24, not built)

User: "you have to use more commands than just selecting stuff (that's archinstall difficulty, which is not difficult). we
want gentoo type shit". Then: "puzzle install, which is easy like right now, but then puzzle install manual which is hell".

| Command | For whom | State |
|---|---|---|
| `puzzle install base` | answers a few questions, gets a finished desktop | built |
| `puzzle install` | disks by hand, `pzinit` menu, `pzmk`, `pzdd`, last steps, `gg.` | built, stays as it is |
| `puzzle install manual` | hell: this section | not built |

`puzzle install manual` puts the console into its own mode: it swaps in a policy that rejects every image, and `pzinit`,
`pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse there. `puzzle install` gives them back. The other two are not changed.

Rules
- No menus and no pick lists. In this mode `pzinit` prints `error[I0100]: there is no menu` and exits 1.
- No command of ours may do a step that a real Linux tool can do. Ours only look (`pzls`, `pzcat`), check (`pzck`) and
  seal (`pzseal`). `pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse in this mode; their knowledge moves into the
  handbook and into what `pzck` checks.
- Every step has a real purpose, and `pzck` finds every mistake that would leave a system that does not start, cannot be
  logged in to, is not trusted or does not update. It says what is wrong, never how to fix it (I-codes, man pages).
- The handbook explains each command: what it does, why it is needed, what the options mean, what a mistake looks like.
  Hard to do, easy to look up. It gives no block to paste for the whole install.

| Step | `puzzle install` | `puzzle install manual` |
|---|---|---|
| Wi-Fi | `wlctl` | `rfkill`, `ip link`, `iw dev wlan0 scan`, `wpa_passphrase`, `wpa_supplicant -B`, then an address with a DHCP client, `/etc/resolv.conf` |
| Clock | not asked | `date` or `chronyd -q`: signatures and TLS fail with a wrong clock |
| Disks | real tools | same, plus: write down the UUIDs, they are needed four times |
| Trust | built in | the console trusts nothing (`policy.json` rejects everything). Write the policy: whose images, which key. Compare the key fingerprint (`openssl`, `sha256sum`) with the web site |
| Recipe | `pzinit` menu | write a `Containerfile` in an editor: `FROM`, the packages (`pzcat` shows what a piece contains), config files, users of services, `systemctl enable`, `bootc container lint` |
| Build | `pzmk` | `podman build` by hand, storage on the target disk |
| Write | `pzdd` | `bootc install to-filesystem` by hand, with every `--karg` (root, rootflags, rd.luks.uuid) |
| Tables | written by `pzdd` | `/etc/fstab` and `/etc/crypttab` by hand |
| Enter | `pzroot` | find the deployment, bind `/dev /proc /sys /run` and `/var`, `chroot` |
| Labels | `pzroot` | `setfiles` by hand after changing files from outside |
| Users, locale | by hand | same |
| Firmware | look at it | same, `efibootmgr` |
| End | `pzkey`, `pzarg`, `pzck`, `pzseal` | `pzkey -f`, `pzck`, `pzseal`, `gg.` |

Updates: the Containerfile is the person's recipe. It is kept in the installed system and `pzup` (and its timer) rebuilds
from it, so a system installed by hand keeps getting security fixes. `pzls` shows such a puzzle as `by hand`.

### A kernel of your own (optional chapter, written 2026-12-25, **not tested**)

`docs/manual/kernel-by-hand.md`, checks I0601-I0607 in `pzlib/kernel.py`, build files used by the real test in
`tests/install/own-kernel/`. The page says plainly that nobody updates this kernel for you.

| Decision | Reason |
|---|---|
| Done in the installed system, not on the stick | the previous version with Fedora's kernel is the way back; the stick has no `mokutil` |
| Kernel built once into `localhost/own-kernel:VERSION-ownN`; the system `Containerfile` only copies it | `pzup` builds with `--layers=false`, so a stage in that file would compile every week |
| The version is pinned by the name in `FROM`; a new build needs a new name | `pzup` does not compare `localhost/` images |
| Stages start from `ghcr.io/ublue-os/base-main` | already trusted by the hand-made system's policy; other images are rejected |
| Longterm, 6.12 or newer | 6.6 has no `lowerdir+`/`datadir+`; file-backed erofs is 6.12 |
| Modules signed by the build's one-time key, deleted in the same `RUN`; the owner's key signs `vmlinuz` only | the long-lived key is used once per build; no private key in any layer |
| Owner's key: build secret, unencrypted file in `/var/roothome/kernel-key` | the build cannot ask for a passphrase; weekly `pzup` never needs the key |
| `LOCK_DOWN_KERNEL_FORCE_INTEGRITY` | the lockdown under Secure Boot is a Fedora patch, not in kernel.org source |
| Fedora's packages removed with `rpm -e --nodeps` | `dnf5` protects a kernel with the running version |
| `ostree admin pin booted` before the first switch | otherwise two rebuilds delete the last Fedora kernel |
| One copy of the checks in `pzlib/kernel.py`; `pzck` calls it through `puzzlelib/kernelck.py` | both images ship `pz/`; the chapter works in the installed system, where `pzck` never runs |
| `pzup` judges the mounted image before it names it, only if the kernel is not Fedora's or there are two | Fedora users pay one `podman image mount`; an unmountable image is refused like any failed check |
| Secure Boot, keys and disk are read from the running system; `MokNew` counts, with a note | the key is asked for before `pzup`, and confirmed at the restart |
| RSA keys are compared by their modulus, read in Python | `pzup` may not start `openssl` |

Not proven: that any of it builds or starts; the package list of the tools stage; `sign-file` of older longterm with
OpenSSL 4; `rpm -e` scriptlets in a build; `dracut` for a foreign kernel in a build; MokManager on real firmware; the
pin with `bootc`; times and sizes marked as estimates; the checks of `pzup` on a really built image (podman and the firmware are played by
the tests). A hand-made system gets them with the `puzzleos` image that first carries them.
