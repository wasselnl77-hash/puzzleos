# Installing PuzzleOS (spec, decided with the user 2026-12-19)

There is ONE PuzzleOS and one ISO. It boots into a bare root console (like the Arch ISO), with no desktop and no
graphical installer. The system is downloaded during the install (Arch style: small ISO, network needed).

Status: the console ISO and `puzzle install base` are built (console_files/); the manual path is not. The graphical live ISO (build-live.yml) stays only as a test tool for us.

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

Command names are old-Unix terse on purpose (user: "less modern", "what does this mean?"). Real Linux tools are
used wherever they exist; the handbook (`puzzle help`, `man`) explains everything.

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
| partition | `fdisk /dev/nvme0n1` (ESP 1 GiB + root) |
| encrypt (optional) | `cryptsetup luksFormat /dev/nvme0n1p2`, `cryptsetup open /dev/nvme0n1p2 root` |
| format | `mkfs.fat -F32 /dev/nvme0n1p1`, `mkfs.btrfs /dev/mapper/root` |
| mount | `mount /dev/mapper/root /mnt`, `mount --mkdir /dev/nvme0n1p1 /mnt/boot/efi` |

### Pieces and the recipe
| Step | Command |
|---|---|
| start a recipe (shows the choices below) | `pzinit` |
| list pieces | `pzls` |
| show what a piece contains | `pzcat gaming` |
| add / remove a piece | `pzadd gaming`, `pzrm gaming` |
| show the recipe | `pzdump` |
| build the image from the recipe | `pzmk` |
| write the image to the mounted target | `pzdd /mnt` |
| enter the installed system | `pzroot /mnt` (like arch-chroot) |

Choices `pzinit` shows (number = order, first = recommended):
```
package manager:  1. flpkg (recommended)   2. flatpak only   3. none
desktop:          1. plasma (recommended: the PuzzleOS look)   2. gnome   3. hyprland   4. sway   5. none
file system:      1. btrfs (recommended: needed for put)   2. xfs   3. ext4
encryption:       1. luks (recommended on laptops)   2. none
kernel:           1. fedora (recommended)   2. lts
terminal:         1. kitty (recommended)   2. konsole   3. foot
shell:            1. bash (recommended)   2. zsh   3. fish
snapshots:        1. put (recommended)   2. none
browser:          1. firefox (recommended)   2. none
```

### The last steps (deliberately hateful; each has a real purpose)
| Step | Command | Error if wrong | Purpose |
|---|---|---|---|
| verify the image signing key by typing its 40-hex fingerprint | `pzkey -f` | `error[I0104]: trust anchor not established` | the image really is ours |
| write the kernel command line yourself (root=UUID=… from `blkid`, rootflags, rw) | `pzarg "root=UUID=… rw"` | `error[I0217]: cmdline does not resolve a root` | know how the system finds its root |
| write the boot entry by hand in the editor | `vi /boot/loader/entries/puzzleos.conf` | `error[I0223]: no bootable entry references the deployed kernel` | know what boots |
| create the user; no admin rights by default | `useradd -m alex`, `passwd alex`, `usermod -aG wheel alex`, `visudo` | `error[I0331]: no principal can elevate` | nothing has rights you did not give |
| services are all OFF, network included | `systemctl enable NetworkManager` (no error: you just boot without internet; the handbook says so in an unexpected place) | | only what you chose runs |
| keyboard, language, time zone (default: English, US keyboard) | `localectl set-keymap de`, `localectl set-locale de_DE.UTF-8`, `timedatectl set-timezone Europe/Berlin` | | nothing decided for you |
| check everything | `pzck` | lists every failed I-code | |
| seal: only within 5 minutes after a passing `pzck` | `pzseal` | `error[I0490]: verification stale (seal window elapsed)` | sealed against the current state |

Error style: dry, compiler-like, no hints (same as docs/PRY-SPEC.md). Every I-code has a man page
(`man pzinstall-I0217`) with MEANING, STEP, RATIONALE, STATE, RESOLUTION, VERIFICATION, SEE ALSO, plus Markdown copies
in /usr/share/doc/puzzle/.

After a successful `pzseal`, the very last output is one line:
```
gg.
```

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
