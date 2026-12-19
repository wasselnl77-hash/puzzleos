# Installing PuzzleOS (spec, decided with the user 2026-12-19)

There is ONE PuzzleOS and one ISO. It boots into a bare root console (like the Arch ISO), with no desktop and no
graphical installer. The system is downloaded during the install (Arch style: small ISO, network needed).

Status: the console ISO and `puzzle install base` are built (console_files/); the manual path is not. The graphical live ISO (build-live.yml) stays only as a test tool for us.

## The first screen

```
PuzzleOS

  puzzle install base     the ready-made desktop: a few questions, done in about 10 minutes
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

## An AI agent before the system exists (`puzzle ask`, user idea 2026-12-19, not built)

On the console ISO, before anything is installed, a person can get help from an AI agent:

```
puzzle ask "small and fast, for an old laptop, I mostly game"
```

It looks at the hardware, asks a few questions, writes the recipe, says why it chose each piece, and explains I-codes
and the next step. For the manual path; `puzzle install base` does not need it.

**Off by default.** Nothing of it is on the ISO. The first `puzzle ask` says what it downloads, which company the questions
and the hardware list go to, and asks before doing either. The person picks the agent (opencode, Claude Code). There is no
browser here, so signing in uses a code or a QR code for the phone.

**Who may do what.** The limits are enforced by the system, not by the agent's instructions:

| The agent | Only the person, at the keyboard |
|---|---|
| read the hardware list and the handbook | choose, partition, format and mount disks |
| change the recipe (`pzadd`, `pzrm`, `pzdump`) | type Wi-Fi keys, passphrases and passwords |
| run `pzck` and explain the result | `pzmk`, `pzdd`, and every one of the last steps up to `pzseal` |

- It runs as its own user: not root, no sudo, no access to block devices, to /mnt or to NetworkManager's saved keys.
- The recipe is data: names of known pieces and known options, checked by `pzmk`. It can never hold a command or a script,
  because `pzmk` runs as root on something an AI wrote (and web pages the AI read may have influenced).
- Before `pzmk` builds, it shows the recipe and what the agent changed, and the person confirms.
- The agent may explain the hateful last steps but cannot do them. Otherwise the `gg.` is not earned.

**Needed from the other commands:** `--json` on every read-only `pz*` command and on `pzck` (like `pry`), and the handbook as
plain text in one place.

**Order:** together with the manual path, which it needs: first the recipe format and `pz*` commands, then `puzzle ask`.
To find out first: sign-in without a browser for each agent, download size and RAM use on a 4 GB machine.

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
