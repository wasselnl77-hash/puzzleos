# What PuzzleOS is

PuzzleOS is a Linux desktop system that updates as one piece and can go back to the version before. You can take the
finished KDE Plasma desktop or build your own system from pieces. This page says what it is made of, what PuzzleOS
itself adds, and how far along it is.

> **Careful:** This handbook documents PuzzleOS 0.4, a pre-release, and in a few marked places what is newer on the
> main branch. One laptop has used it every day so far. Keep backups of anything you cannot lose
> (see [Backups](backups.md)).

## The short version

- PuzzleOS Base is a ready desktop: you install it, log in and have KDE Plasma 6 with its own look. You do not need a
  terminal for everyday use.
- The whole system is one *image*: one finished package with every system file in it. An update replaces it as a
  whole, and the version before stays on the disk, so you can go back. See [Updates and going back](updates.md).
- The system files are read-only. You install programs as Flatpak apps (Discover) or with the `flpkg` command, never
  into the system itself. See [Installing software](installing-software.md).
- PuzzleOS is made by one person and an AI: AI assistants write most of the code, the person decides, tests and signs
  releases (see [Contributing](contributing.md#ai-written-code)). It is not a company product and nobody promises
  support. Problems go to https://github.com/wasselnl77-hash/puzzleos/issues.

## What it is built from

| | What it is | Who makes it |
|---|---|---|
| **Base image** | `ghcr.io/ublue-os/kinoite-main`, Fedora's KDE atomic desktop with codecs and drivers added | Universal Blue and Fedora |
| **Update engine** | bootc and rpm-ostree, which swap whole images | Fedora and the bootc project |
| **Desktop** | KDE Plasma 6 on Wayland | KDE |
| **PuzzleOS layer** | look, panel, Quick Settings, Help Center, Put, `flpkg`, keep-awake, `pry`, the installer | PuzzleOS |

The build starts from the Universal Blue image and adds the PuzzleOS files and a few packages (kitty, Dolphin,
Distrobox, fastfetch and others). The exact steps are in `build_files/build.sh` in the repository. The system reports
itself as "PuzzleOS Base" with the Fedora release number: `PRETTY_NAME="PuzzleOS Base 45"` at the time of writing.
Its `ID` stays `fedora`, because the tool that builds disk images only knows Fedora under that name.

## What PuzzleOS adds

- **The look.** A solid panel on the left edge, a purple low-poly wallpaper ("Facets") and the purple accent
  `#9a4fcf`. See [The desktop](desktop.md) and [Wallpaper, colours and the terminal](look.md).
- **Quick Settings.** One popup for volume, brightness, Wi-Fi, Bluetooth, battery and more. See
  [Quick Settings](quick-settings.md).
- **Help Center.** A small built-in help app with short pages.
- **Put.** Hourly snapshots of your home folder and a window to get old versions back. See
  [Getting files back with Put](put.md).
- **Pieces.** Build your own system from a recipe, and keep several systems to choose from at startup. See
  [Pieces](pieces.md).
- **flpkg.** One command that looks for a program on Flathub first and then in Ubuntu, Arch or Fedora containers
  (separate small Linux systems next to yours).
- **Keep awake.** One switch that stops sleep, screen-off and lock. See [Keep awake](keep-awake.md).
- **pry.** A deliberately hard way to make the read-only system writable. See [pry](pry.md).
- **A console installer.** A small ISO that downloads the system while it installs. See
  [Install PuzzleOS, screen by screen](install.md).
- **Signed updates.** Systems accept the `latest` image only with the maintainer's signature. See
  [Security, signatures and who you trust](security.md).

The full list, including what is missing, is in [What it has, and what it does not have](features.md).

## What it is not

- It is not a new kernel or a new desktop. Almost everything is Fedora and KDE software.
- It does not come with an office suite or a media player application. You install them yourself
  (see [Your first hour](first-hour.md)).
- Building your own system from [pieces](pieces.md) is experimental. It was tried mostly in virtual machines; one
  system with the Cinnamon desktop was built and started on a real laptop.
- The console installer of 0.4 installs PuzzleOS Base only. [Installing by hand](install-by-hand.md), where you choose
  the pieces from the stick, is on the main branch, not on the 0.4 ISO, and was tried in a virtual machine only.
- There is no NVIDIA variant yet. NVIDIA graphics with Secure Boot have not been tested.

## Where it comes from

PuzzleOS is the successor of FreeLFS, a project by the same maintainer that was discontinued on 2026-12-18. The
PuzzleOS files are under the Apache License 2.0.

## Next

- [Before you install](before-you-install.md)
- [How the system works](how-it-works.md) if you want to know why things are the way they are
- [Compared with other systems](compared.md)
