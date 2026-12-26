# puzzle (the console ISO)

`puzzle` is the program on the PuzzleOS console ISO. It installs PuzzleOS onto a disk and connects to Wi-Fi. This page
lists every command and option, every screen, the exact disk layout it makes, the kernel arguments, what it writes into
the new system, the log file and every message with what to do about it. The guide is [Install PuzzleOS, screen by
screen](install.md).

This `puzzle` exists only on the console ISO; the code is in `console_files/`. An installed system has another
program of the same name with `share` and `get`, see [Share: the file format and the commands](ref-share.md).

**0.6, not released:** it can also use only the unallocated space of a GPT disk, next to another system. See
[Next to another system](#next-to-another-system).

> **Careful:** `puzzle install base` erases the whole disk you pick, unless you choose the free space. Before it
> erases, it asks you to type the disk's name. Nothing on an erased disk can be brought back. Everything on other disks
> stays as it is.

## Synopsis

```
puzzle help
puzzle wifi
puzzle install
puzzle install manual
puzzle install base [--dry-run] [--image REF]
```

| Command | Meaning |
|---|---|
| `puzzle`, `puzzle help`, `puzzle -h`, `puzzle --help` | Print the help text. Exit code 0. |
| `puzzle install base` | The guided installer (screens, below). |
| `puzzle install` | Prints the steps of the manual installation, in order. Exit code 0. Installs nothing. The steps are the programs of [Install by hand](ref-install-by-hand.md). |
| `puzzle install manual` | Enters the mode where nothing is done for you: the console rejects every image, stops NetworkManager, and the helpers refuse. Needs root, only on the stick. [Install manual](install-manual.md). |
| `puzzle wifi` | Connect to a Wi-Fi network without the installer. |

`puzzle help` also names `pzget --list`, see [Install with an AI agent](ref-install-with-ai.md).

`puzzle install` and `puzzle install base` leave the manual mode: the console's own policy and NetworkManager come back.
`base` always puts the console's policy back before it looks at it, so it never runs with one somebody wrote.

### Options of `puzzle install base`

- `--dry-run`: walks through every screen and "runs" the plan without executing anything. For testing the installer
  itself. See [Dry run](#dry-run).
- `--image REF`: **for testing only.** Installs the image REF instead of `ghcr.io/wasselnl77-hash/puzzleos:latest`,
  **without the signature check**. The installed system will then update from REF.

Both are left out of the help text on purpose: the normal way is `puzzle install base` alone.

With `--image`, the installer prints a warning and waits 4 seconds (0 in a dry run):

```
WARNING: --image is for testing. REF is NOT checked against the PuzzleOS signature.
The installed system will update from this image, not from the official one.
```

The first screen then also says "WARNING: test mode". REF must look like `registry/path` or `registry/path:tag`:
lower-case start, only letters, digits, `.`, `_`, `/`, `-`, no spaces, no leading dash. If `--image` is the last
word, it has no value and `Unknown option: --image` is printed.

## What runs before the screens

1. Unless `--dry-run`, you must be root (you are, on the console). Otherwise:
   `Please run this as root (you are root on the PuzzleOS console).` Exit code 1.
2. Unless `--image` or `--dry-run`, the container policy of the ISO must demand a signature for the official image.
   If it does not, `Refusing to install: this console image has no signature rule for IMAGE. That means it was built
   without the PuzzleOS key. Nothing was changed.` Exit code 1.

## The screens

Keys on every screen: **Up/Down** (or `k`/`j`) move, **Enter** chooses, **Esc** goes one step back, **PgUp/PgDn**,
**Home/End** jump, a letter jumps to the next entry that starts with it. In text fields, **Ctrl-U** clears the line.
Text fields accept only printable ASCII characters (space to `~`); an
accented letter is refused with a message. The screen is made for an 80 by 25 console.

The order is fixed. The header shows "step N of 10". If the computer is already online, the network step shows no
screen, but it is still counted.

| Step | Screen | What it asks | Default |
|---|---|---|---|
| 1 | Language | The language of the system and of the installer: German for the German entries, else English (German is in work, not released). | English (United States) |
| 2 | Hello | Nothing. Says what is coming. | |
| 3 | Keyboard | Your keyboard, applied at once with `loadkeys`. | the one that fits the language |
| 4 | Network | Only if the computer cannot reach `ghcr.io:443`. Connect to Wi-Fi, check the cable again, or skip. | |
| 5 | Where should PuzzleOS go? | The disk. Then you type its name to confirm erasing it. | first disk |
| 6 | Encrypt the disk? | No or yes (LUKS2). With yes: a passphrase, typed twice. | No |
| 7 | Time zone | Region, then city. | the one that fits the language |
| 8 | Your account | User name, password (twice), computer name. | computer name `puzzleos` |
| 9 | Ready to install | A summary. "Install PuzzleOS now" or "Go back and change something". | |
| 10 | Installing PuzzleOS | A progress bar. No questions. | |

The language only moves the highlight in the keyboard and time zone lists, and only until you have chosen a keyboard.
What
you choose there is used as chosen.

### Keyboards

German (QWERTZ), US English, UK English, German (no dead keys), Swiss German, French (AZERTY), Spanish, Italian,
Dutch, Polish, Portuguese, Portuguese (Brazil), Swedish, Norwegian, Danish, Finnish, Czech, Turkish, Russian.

Each entry sets three things in the new system: the console keymap (`KEYMAP=` in `/etc/vconsole.conf`) and the
X11/Plasma layout and variant.

### Languages

English (United States) `en_US.UTF-8`, English (United Kingdom) `en_GB.UTF-8`, Deutsch (Deutschland) `de_DE.UTF-8`,
Deutsch (Schweiz) `de_CH.UTF-8`, Deutsch (Oesterreich) `de_AT.UTF-8`, Francais `fr_FR.UTF-8`, Espanol `es_ES.UTF-8`,
Italiano `it_IT.UTF-8`, Nederlands `nl_NL.UTF-8`, Polski `pl_PL.UTF-8`, Portugues (Portugal) `pt_PT.UTF-8`,
Portugues (Brasil) `pt_BR.UTF-8`, Svenska `sv_SE.UTF-8`, Turkce `tr_TR.UTF-8`. The value goes to `LANG=` in
`/etc/locale.conf`.

### The disk screen

Only disks that pass all of these are offered:

- a whole disk whose path is `/dev/vdX`, `/dev/sdX`, `/dev/xvdX`, `/dev/nvmeXnY` or `/dev/mmcblkX`,
- not read-only,
- nothing on it (or on its partitions) is mounted,
- not the stick PuzzleOS is running from (recognised by its mount points, an `iso9660` or `squashfs` file system,
  or the label `PuzzleOS-Console`),
- at least 24 GiB.

Each disk is shown with its size and model, and the first five things on it (partitions and file systems), so you
can tell it apart. To confirm, you type its short name (for example `nvme0n1`). A wrong name shows
`That was not the name. Nothing was changed.` Esc goes back to the list.

### Next to another system

Version 0.6, not released. Offered if the disk has a sound GPT (both copies), the computer started in UEFI mode,
nothing on the disk is in use and one unallocated piece of at least 24 GiB and three free table entries exist.

The steps run `/usr/lib/puzzle/beside STEP`, with the confirmed plan as JSON on standard input:

| Step | What it does |
|---|---|
| `preflight` | checks UEFI, `efibootmgr` and that the table is the confirmed one; saves it in `/var/log/puzzle-gpt` |
| `add` | adds three entries (backup copy first, then the first copy), reads back, compares every other entry |
| `check [efi\|boot\|root]` | the kernel shows our partitions, by PARTUUID, at the planned place |
| `format efi\|boot\|root` | the same check, then `wipefs` and `mkfs` on that partition |
| `mounted` | what is mounted at `/boot/efi` of the target is our EFI partition |
| `loader` | the boot loader files are there |
| `system` | `/boot/efi` in the new fstab, the guard for `bootloader-update.service`, the Windows entry in `custom.cfg` |
| `entry` | `efibootmgr --create` with the label `PuzzleOS`; every old entry must still be there |
| `finish` | renames the partitions from `PuzzleOS-new ...` to `PuzzleOS ...` |
| `remove` | takes out unfinished entries, makes both copies of the table equal |

`bootc install` runs with `--bootloader none`; then `bootupctl backend install --write-uuid /target` installs the
boot loader without `--device`, so only to the mounted EFI partition. Our partition GUIDs end in `50555a5a4c45`.

Before anything is written, the old table is saved with `sfdisk --dump`. If the table on the disk is ever not what was
written, the step stops and names the file and the command that puts it back. The file is in memory only.

### Input rules

- **User name:** lower-case letters, digits, `-` and `_`; starts with a letter or `_`; at most 32 characters; not a
  name the system uses: `root`, `daemon`, `bin`, `sys`, `sync`, `games`, `man`, `lp`, `mail`, `news`, `uucp`, `proxy`,
  `nobody`, `wheel`, `adm`, `sudo`, `polkit`, `sshd`, `systemd-network`, `systemd-resolve`, `dbus`, `gdm`, `sddm`.
- **Computer name:** lower-case letters, digits and `-`; does not start or end with `-`; at most 63 characters.
- **Password and disk passphrase:** at least 4 characters, no line break. Only ASCII characters can be typed.

Messages: `Please type a user name.`, `The user name can have at most 32 characters.`,
`Use only small letters a-z, digits, - and _, and start with a letter.`,
`'NAME' is used by the system. Please pick another name.`, `Please type a computer name.`,
`The computer name can have at most 63 characters.`,
`Use only small letters, digits and -, and do not start or end with -.`,
`The password needs at least 4 characters.`, `The two did not match. Try again.`

The account is a member of `wheel`, so it may use `sudo` (it asks for your password). There is no separate root login
on the installed system.

## The disk layout

Made by `sgdisk` (GPT). Sizes are exact.

| Partition | Size | Type code | Name | File system | Label | Mounted at |
|---|---|---|---|---|---|---|
| 1 | 600 MiB | `ef00` (EFI system) | `EFI` | FAT32 | `EFI` | `/boot/efi` |
| 2 | 2 GiB | `8300` (Linux) | `boot` | ext4 | `boot` | `/boot` |
| 3 | the rest | `8300`, name `root` (with encryption: `8309`, name `luks`) | | btrfs | `puzzleos` | see below |

Partition names follow the disk: `/dev/nvme0n1p3` for NVMe and MMC disks (names ending in a digit), `/dev/sda3`
otherwise. With encryption, partition 3 holds a LUKS2 container, opened as `/dev/mapper/puzzleroot`, and the btrfs
file system is inside it.

The btrfs file system is made with compression `zstd:1`. Subvolumes:

| Subvolume | Mounted at | Mount options |
|---|---|---|
| `root` | `/` | `subvol=root,compress=zstd:1` |
| `home` | `/var/home` | `subvol=home,compress=zstd:1` (an `/etc/fstab` line) |
| `_installtmp` | nowhere, only during the install | Holds the downloaded image. Deleted at the end. |

`/var/home` being its own subvolume is what Put needs (see [put](ref-put.md)). Everything else, including `/var`,
lives inside `root`.

## What the install does, step by step

Shown as the names on the progress screen, with the programs behind them. Each step must succeed, except where marked.

Before the list below, **Checking the computer**: `test -d /sys/firmware/efi`. Without UEFI nothing is written.
Right before the first write (step 2) the chosen disk is compared with what you confirmed (name, size, model, serial
number, partitions); if it differs, nothing is written.

1. **Checking that PuzzleOS can be downloaded**: `/usr/lib/puzzle/check-image.sh IMAGE signed` (or `any` with
   `--image`). It asks the registry with `skopeo inspect` (3 retries). It also reads the size for the progress bar.
   For the official image it also checks that a signature object exists next to the image (the tag
   `sha256-DIGEST.sig`). **Nothing is erased before this succeeds.** The signature itself is verified later, when the
   image is downloaded.
2. **Preparing the disk**: `wipefs --all --force DISK`.
3. **Partitioning the disk**: `sgdisk --zap-all --clear` and the three partitions; then `partprobe` and
   `udevadm settle` (may fail); then `wipefs` on the three partitions, for headers of an earlier system.
4. **Formatting the boot partitions**: `mkfs.fat -F 32 -n EFI`, `mkfs.ext4 -F -q -L boot`.
5. **Encrypting / Unlocking the disk** (only with encryption): `cryptsetup luksFormat --type luks2 --batch-mode
   --key-file -`, then `cryptsetup open`. The passphrase goes in on standard input.
6. **Creating the file system**: `mkfs.btrfs --force --label puzzleos`, reads the UUIDs with `blkid`, mounts the top
   level at `/mnt/puzzle-top`, creates the subvolumes.
7. **Mounting the new system**: `root` at `/mnt/puzzle-target`, then `/boot` and `/boot/efi`. The scratch subvolume
   is bind-mounted over `/var/lib/containers`, so the image goes to the new disk and not into memory.
8. **Downloading PuzzleOS**: `podman pull docker://IMAGE`. Podman checks the signature of `:latest` here, against
   the policy of the ISO. This and the next step are 40 shares of the progress bar each; all other steps 1 each.
   If less than 2 MB were received or written in 120 seconds, or podman fails, it is started again after 20 seconds, up
   to 10 times in all. Podman keeps the parts it already has. The screen then shows `Connection lost, try 2 of 10`.
9. **Installing PuzzleOS**: the scratch subvolume is also bind-mounted over `/var/tmp` for this step. A privileged
   container of the image runs `bootc install to-filesystem` (details below).
   **Installing the boot loader**: the same kind of container runs `bootupctl backend install --write-uuid`, which
   writes to the mounted EFI partition only; `test` then checks the files.
10. **Setting up your account**: mounts the `home` subvolume at `/var/home` of the new system, makes the password
    hash with `openssl passwd -6 -stdin`, then runs `post-install.sh` inside the image with no network.
11. **Finishing**: `sync`, unmount, delete the scratch subvolume (may fail without stopping), unmount everything,
    close the LUKS container.
12. **Adding the start entry**: `efibootmgr --create`, a firmware entry named PuzzleOS. No other entry is removed.

Then: "PuzzleOS is installed. Remove the USB stick now, then press Enter." Enter restarts the computer:
the kernel is asked directly, because with the stick pulled no program can be started from it.

### `bootc install` and the kernel arguments

The command is `bootc install to-filesystem` with `--bootloader none` (else `bootc` would delete every firmware entry
named `Fedora`, also another disk's), `--skip-finalize`, `--root-mount-spec UUID=<btrfs uuid>` and, for
the official image, `--target-imgref ghcr.io/wasselnl77-hash/puzzleos:latest --enforce-container-sigpolicy`. With
`--image`, the target is REF and the policy is not enforced.

The kernel command line of the installed system has these arguments added by the installer (on top of `rhgb quiet`
from the image):

| Argument | Why |
|---|---|
| `rootflags=subvol=root,compress=zstd:1` | Mounts the `root` subvolume (see below). |
| `vconsole.keymap=KEYMAP` | The disk passphrase prompt is typed with the keyboard you chose. |
| `vconsole.xkb_layout=LAYOUT` | The same for the graphical passphrase screen. |
| `vconsole.xkb_variant=VARIANT` | Only if the keyboard has a variant (German, no dead keys). |
| `rd.luks.uuid=UUID` | Only with encryption: which partition to unlock. |

Without `rootflags`, the start-up code mounts the top of the btrfs, finds no system there and stops at an emergency
shell (seen in the first test boot).

The installed system follows `ghcr.io/wasselnl77-hash/puzzleos:latest`, and accepts that tag only with the PuzzleOS
signature. See [Versions and channels](ref-versions.md).

## What is written into the new system

By `post-install.sh`, inside the new system's `/etc` (the deployment's own copy) and `/var`:

| Path | Content |
|---|---|
| `/etc/hostname` | The computer name. |
| `/etc/locale.conf` | `LANG=` the language. |
| `/etc/vconsole.conf` | `KEYMAP=` the console keymap. |
| `/etc/localtime` | Symbolic link to the chosen time zone. |
| `/etc/X11/xorg.conf.d/00-keyboard.conf` | `XkbLayout` and `XkbVariant`. |
| `/etc/xdg/kxkbrc` | The Plasma keyboard layout (`LayoutList`, `VariantList`, `Use=true`). |
| `/etc/plasma-setup-done` | An empty file: Plasma's first-run wizard would ask for a user again. |
| `/etc/fstab` | The line for `/var/home`. |
| `/etc/crypttab` | With encryption: `luks-UUID UUID=UUID none discard`. |
| the user | `useradd` with home `/var/home/USER`, group `wheel`, shell `/bin/bash`; password hash by `chpasswd -e`. |
| `/var/home/USER/` | Copy of `/etc/skel`, owned by the user, mode 700. |
| SELinux labels | `setfiles` on `/etc` and on the home folder. |

The group `wheel` is created with id 10 if the image lacks it.

The password is never on a command line, in the environment or in the log. It is passed on standard input, as a hash.
The boot entry file is written by `bootc install`, the boot loader by `bootupctl`, the firmware entry by `efibootmgr`.

## The log

`/var/log/puzzle-install.log`, mode 0600. For every step it lists the command (`$ ...`), the output, and
`-> exit N`. Secret steps are marked `(secret input)` and have no input or output in the log. The console ISO lives in
memory: **the log is gone after the restart.** If something failed, copy it to a stick before you restart.

## Messages and what to do

Before the disk is touched:

- `PuzzleOS could not be reached. Is the internet connection working? Nothing was changed on your disk.` The registry
  did not answer. Check the connection (`puzzle wifi`, or a cable) and run `puzzle install base` again.
- `unexpected answer from the server: X. Nothing was changed on your disk.` The registry answered with something that
  is not an image digest. Try again later.
- `The current PuzzleOS release is not signed, so it will not be installed. Nothing was changed on your disk.` There is
  no signature next to `:latest`. Do not force it; report it (see [Contributing](contributing.md)).
- `I found no disk I may install to (needs at least 24 GB, not the stick you booted from). Nothing was changed.` No
  disk passes the rules above. Unmount a disk that is in use, or use a bigger one.

These three come up on the screen "Nothing was installed", and your disk was not touched. The same screen shows if the
computer was not started in UEFI mode or the chosen disk changed. **Installed, without a start entry** means the
system is complete and only the firmware refused the entry.

On the network screen:

- `Still no connection. Is the cable plugged in?` The check to `ghcr.io:443` failed.
- `No Wi-Fi card found. Plug in a network cable, then choose 'check again'.` NetworkManager lists no Wi-Fi device.
- `No Wi-Fi networks found. Move closer to the router and try again.` The scan found nothing.
- `Connected to Wi-Fi but no internet. Try another network.` The Wi-Fi works, `ghcr.io` does not (the login page of a
  hotel network, for example).

During the install:

- `The installation stopped`, then `STEP failed (exit code N)` and the last lines of output. A step failed. The
  installer lets go of the disk so it is offered again, but the disk you chose is already changed. Read the output,
  copy the log (below) if you want to report it, then run `puzzle install base` again.

On the command line:

- `Unknown: puzzle install X` and `Unknown option: X`: a typo. Exit code 2.
- `puzzle: unknown command 'X'.` followed by a pointer to `puzzle help`: a typo. Exit code 2.

If a step fails after step 2, the disk has no usable system until a new install works. Nothing on other disks is
touched.

## puzzle wifi

Connects to a Wi-Fi network from the command line, without the installer.

1. If the computer is already online, it says `You are already online.` and goes on.
2. It finds the Wi-Fi card and scans. If there is none: `No Wi-Fi card found.`; if no network: `No networks found.`;
   exit code 1 for both.
3. It lists the networks, strongest first, one line each: number, name, signal in percent, and the security
   type. Type the number at `Number of your network:`. Anything else prints `Cancelled.`, exit code 1.
4. For a protected network, `Password (nothing is shown):`.
5. It writes a NetworkManager connection file `/etc/NetworkManager/system-connections/puzzle-NAME.nmconnection`
   (mode 0600, in memory on the ISO) and brings it up. `Connected.` and exit code 0, or `Could not connect. Is the
   password right?`, the file is removed again, and exit code 1.

The password is never on a command line. WPA and WPA2 personal networks and WPA3 (SAE) work. Networks that need a
user name (WPA enterprise) are not supported.

## Dry run

`puzzle install base --dry-run` shows every screen and runs the progress bar with a fake runner that executes
nothing and prints `(dry run) COMMAND` for each step. It needs no root. The reboot at the end is skipped.

It is not completely harmless:

- Choosing a keyboard still runs `loadkeys`, which changes the keymap of the console you are on.
- If you pick a Wi-Fi network on the network screen, the connection is really made.
- The disk list is the real one. (Tests set `PUZZLE_LSBLK_JSON=FILE` to a saved `lsblk -J -b` output to use fake disks.)

`PUZZLE_FORCE_ONLINE=1` makes the network check say "online" without testing. Both variables are for tests.

## The console ISO

- **Built by** the workflow *Build console ISO* (see [Building](build.md)), from `quay.io/fedora/fedora-bootc:45`.
- **Name:** `puzzleos-console-x86_64.iso` and a `.sha256` file.
- **Size:** about 1.2 GB. The system it installs (about 3.5 GB) is downloaded during the install.
- **Boot menu**, timeout 5 seconds: `PuzzleOS console`, `PuzzleOS console (also on the serial port)` and
  `PuzzleOS console (safe graphics mode)` (adds `nomodeset`).
- **Login:** automatic as root on the first console and on the serial port. The root password is empty.
- **Kernel arguments:** `root=live:CDLABEL=PuzzleOS-Console enforcing=0 rd.live.image rd.live.overlay.overlayfs=1`.
  SELinux is permissive on the ISO only.
- **Packages for the job:** NetworkManager with Wi-Fi, btrfs-progs, cryptsetup, dosfstools, e2fsprogs, gdisk, parted,
  skopeo, podman, bootc, efibootmgr, openssl, jq, policycoreutils, kbd, nano, vim-minimal, python3 and the firmware of
  common Wi-Fi cards.
- **Not on it:** a desktop, an updater (`bootc-fetch-apply-updates` is masked), SSH.

The first screen is printed by `/etc/profile.d/puzzleos-console.sh`: the logo and the three commands. The prompt is
`root@puzzleos ~ #`. The installer needs the classic text console, so the ISO removes `kmscon` (it broke automatic
login and `loadkeys`).

Tested in a virtual machine with Secure Boot, including an encrypted install. An install of the signed `latest` was
tested too, also
with the network cut in the middle. Not tested: Wi-Fi, real disks. See [Known problems](known-problems.md).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Help, the list of manual steps, a made Wi-Fi connection, or a normal end of the installer. |
| 1 | Not root; no signature rule; `puzzle wifi` failed or was cancelled; the installer stopped with an error. |
| 2 | Unknown command, subcommand or option. |
| 130 | Ctrl-C. |
