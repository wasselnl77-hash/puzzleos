# How the system works

This page explains the design behind PuzzleOS: why the system is read-only, where your data lives, what happens during
an update and a rollback, and how the image is built and released. You do not need any of this for daily use.

## One image, not a pile of packages

On a classic Linux system, programs are installed one by one into the running system, and an update changes thousands of
files in place. If something stops half way, the system can be left in a state nobody tested.

PuzzleOS works the other way round. The maintainer builds the **whole system once**, as a container image (a packaged
set of files, the format that tools like Podman use), tests it, and signs it. Your computer stores that image on disk
(in a format called OSTree) and starts from it. An update downloads
the next image next to the current one. The old one is kept.

The tools involved:

- **bootc** and **rpm-ostree** download images, *stage* them (prepare them for the next start) and switch between
  them.
- **OSTree** stores the image files on disk, de-duplicated, and builds the boot entries.
- The file system is **btrfs**, which also gives Put its snapshots.

Words like these are explained in the [Glossary](glossary.md).

## What is read-only and what is not

| Path | State | Holds |
|---|---|---|
| `/usr` | read-only | programs, libraries, the desktop, PuzzleOS' own files |
| `/etc` | writable | settings. A new image brings its own defaults; your changes are kept and merged |
| `/var` | writable | data that stays: logs, `/var/home` (your files), containers, Flatpak |
| `/home` | a link to `/var/home` | your home folders |
| `/opt`, `/srv`, `/root`, `/mnt`, `/usr/local` | links into `/var` | so they are writable too |

The read-only `/usr` means a program cannot change the system programs, by mistake or on purpose, and that two computers
with the same image have the same system files. `pry` can open `/usr` for changes, on purpose and with warnings. See
[pry](pry.md).

## Where your things are

| | Where |
|---|---|
| **your files** | `/var/home/anna` (reached as `/home/anna` or `~`) |
| **settings of programs** | `~/.config`, `~/.local/share` |
| **Flatpak apps and their data** | the apps in `~/.local/share/flatpak` (your account) or `/var/lib/flatpak` (system), data in `~/.var/app` |
| **containers (`flpkg`, Distrobox)** | `~/.local/share/containers` |
| **Put snapshots** | `/var/home/.put/N` |
| **system settings you changed** | `/etc` |

Everything from this table survives an update and a rollback. The list of files is in [Files, settings and where they
live](ref-files.md).

## The disk

The installer makes this layout (see [Before you install](before-you-install.md)): an EFI partition (FAT32, 600 MiB), a
`boot` partition (ext4, 2 GiB) with the kernels and boot menu, and one btrfs file system, optionally inside LUKS2
(disk encryption). In the btrfs there are two subvolumes: `root` (the system) and `home` (mounted at `/var/home`).
Compression is zstd level 1.

`/var/home` being its own subvolume is what lets Put snapshot your files without the system, and lets a rollback of the
system leave your files alone.

## What an update does

1. A timer asks the registry whether the `latest` image changed. If so it downloads the new layers.
2. It checks the signature (see [Security, signatures and who you trust](security.md)).
3. It writes the new system next to the current one as a **staged deployment**. Nothing running changes.
4. Put sees the staged deployment and takes a snapshot of `/var/home`, "before update to VERSION".
5. At the next shutdown or restart the boot entry for the new system is made the default and the computer starts from
   it. Your `/etc` changes are carried over; `/var` is shared.
6. The previous deployment stays as a second boot entry.

Rollback swaps the order of the two entries. See [Updates and going back](updates.md).

## Where programs come from

| Source | Lives in | Updated by |
|---|---|---|
| the image | `/usr` | image updates |
| Flatpak (Flathub) | the Flatpak folders | timers, Discover, `flpkg upgrade` |
| containers (Ubuntu, Arch, Fedora) | `~/.local/share/containers` | `flpkg upgrade` or your own commands |
| your own builds | your home folder | you |

Flatpak apps run in a **sandbox**: each has only the permissions its package asks for. A Distrobox container is **not**
a sandbox: it shares your home, display and devices.

## The look is files, not a fork

KDE Plasma is stock. PuzzleOS adds: a Look-and-Feel package `org.puzzleos.base` (it builds the panel for a new user
once),
a Plasma theme `puzzleos`, the wallpapers, a widget (Quick Settings), kitty and fastfetch defaults, and a few settings
written into `/etc/xdg`. Nothing patches KDE's code.

## How the image is built

1. The build starts `FROM ghcr.io/ublue-os/kinoite-main:latest`.
2. `build_files/build.sh` copies `system_files/` into `/`, removes a few packages, installs a few (kitty, Dolphin,
   Distrobox, PyQt6 for the Help Center, JetBrains Mono, `power-profiles-daemon`, fastfetch), writes the defaults,
   installs the signature policy and enables the timers.
3. GitHub Actions (GitHub's build service) builds this on every change and once a day, and
   pushes it as the **`testing`** tag.
4. The maintainer tries a build on a real laptop. If it is good, they run `tools/release.sh` **on their own computer**.
   It signs the image with a private key that never leaves that computer. GitHub then attaches the signature and moves
   the **`latest`** tag.
5. Installed systems follow `latest` only.

One consequence: Fedora's own security fixes reach `latest` only when the maintainer promotes a new build, so how fast
they arrive depends on the maintainer. See [Versions and channels](ref-versions.md) and [Releasing](releasing.md).

## Systems you build yourself

The `pz` commands on an installed system build another image on your own computer, from a *recipe*: a short text file
that names a desktop, a shell and extras. With the `plasma` desktop the build starts from the signed PuzzleOS image.
With the other desktops it starts from a smaller Universal Blue image and copies the PuzzleOS tools in. You switch to
the result with `bootc`, like to any other image. The image you built is not signed, it gets fixes only when it is
rebuilt, and it is experimental. See [Pieces](pieces.md).

## Why `ID=fedora`

`/etc/os-release` says `NAME="PuzzleOS"` and `PRETTY_NAME="PuzzleOS Base 45"`, but keeps `ID=fedora` (and `ID_LIKE`).
The Universal Blue base says `fedora-remix`, and the tool that builds the install disks only knows Fedora's package
sources under the name `fedora-VERSION`. Programs that check `ID` treat PuzzleOS as Fedora.

## Where to read more

- [What is in the image](ref-image.md)
- [Services and timers](ref-services.md)
- [A tour of the repository](repo-tour.md)
