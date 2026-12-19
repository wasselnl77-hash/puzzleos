<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/logo.svg">
    <source media="(prefers-color-scheme: light)" srcset="branding/logo-dark.svg">
    <img alt="PuzzleOS logo" src="branding/logo-dark.svg" width="96">
  </picture>
</p>

# PuzzleOS

**[Website](https://wasselnl77-hash.github.io/puzzleos/)** · **[Download](https://wasselnl77-hash.github.io/puzzleos/download.html)** ·
**[Handbook](https://wasselnl77-hash.github.io/puzzleos/docs/)** · **[What it has and what it does not](docs/manual/features.md)**

An atomic Linux desktop you can **build from pieces**: start from a finished desktop, or put your own system together.

> **Early work.** One laptop uses it every day so far. Expect rough edges and keep backups.

## PuzzleOS Base

The ready-made system: you boot it and get a full KDE Plasma desktop with its own PuzzleOS look. No terminal needed.

- Built on [Universal Blue](https://universal-blue.org/) (Fedora atomic with codecs and drivers included).
- **Atomic updates:** the whole system is one image. An update swaps it for the newest one and keeps your files; if
  something breaks, start the previous version from the boot menu or run `sudo bootc rollback`. Secure Boot works.
- The desktop: a solid panel on the left edge with Help Center, Discover, Mission Center and the kitty terminal pinned
  in the middle, the network icon and clock at the bottom, and the PuzzleOS logo as the menu button in the bottom-left
  corner, on the purple "Facets" wallpaper. The arrow button at the top of the panel opens **Quick Settings** (volume
  with one-click speaker/headphone switching, brightness, Wi-Fi, Bluetooth, Night Light, Do Not Disturb, Keep
  awake, battery and power mode, media, notifications). A built-in Help Center explains the basics.
- Apps come from Flathub (Discover), so they never touch the system image.

### Animated wallpaper (optional)

There is an animated version of the Facets wallpaper: the same low-poly mesh, with a colour wave that slowly
sweeps left to right, then top to bottom, in a calm loop. It is off by default. To turn it on, right-click the
desktop, choose Desktop and Wallpaper, set Wallpaper type to "PuzzleOS Facets (animated)" and press Apply. There you can
also set the seconds per loop (default 90) and whether it pauses while a maximized or full-screen window covers
it. It is drawn by the GPU (shaders in
`system_files/usr/share/plasma/wallpapers/org.puzzleos.facets.animated/`; recompile them after editing with
`tools/compile-shaders.sh`).

### Installing software

- **Apps:** open Discover and press Install (Flathub).
- **Everything else:** `flpkg install NAME` in a terminal. It looks on Flathub first (installed for your account only,
  no root). If Flathub does not have it, it can use a Distrobox container with Ubuntu (`apt`), Arch (`pacman`) or
  Fedora (`dnf`). A container is created only after asking, with a download notice, and the system image is never
  touched. Apps from a container show up in the menu; commands land in `~/.local/bin`.
  Also: `flpkg remove`, `flpkg upgrade`, `flpkg search`, `flpkg list`, `flpkg help`; `--from=flatpak|apt|pacman|dnf`
  picks the source.

### Getting files back (Put)

**Put** is PuzzleOS's own tool for "put it back". The system takes a read-only btrfs snapshot of the home folders every
hour and one before each system update. Open **Put**, drag the slider back in time, right-click a file and choose
**Put back**: the old version appears next to the current one (`report (Tue 14:00).odt`), nothing is overwritten.
Dolphin has **Older versions…** (files) and **Show deleted files here** (folders).

- Keeps 24 hourly, 7 daily and 4 weekly snapshots; pinned snapshots and update snapshots (14 days) are kept; the oldest
  unpinned go first when less than 10 % of the disk is free.
- Terminal: `put list`, `put status`, `put back FILE [--from N|yesterday|2h ago|before update]`, `put undo`,
  `put changed A [B]`, `put deleted [FOLDER]`, `put snap`, `put pin N`, `put unpin N`; every command takes `--json`.
- Needs `/var/home` to be its own btrfs subvolume (the installers make one); otherwise `put status` and the window say so.
- Put protects against mistakes. It is not a backup: it lives on the same disk.

### Switch an existing Fedora atomic system to PuzzleOS

```bash
sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:latest
```

Restart. Then switch on the signature check (your old system did not know our key yet) and restart once more:

```bash
sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
```

### Channels

| Tag | What it is |
|---|---|
| `latest` | Tested builds. Installed systems update from here. |
| `testing` | Every change and the daily rebuild, untested. |

Try the testing channel with `sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:testing` and go back with the command
above. Maintainers sign and release a tested build with `tools/release.sh`. Systems accept `latest` only with the PuzzleOS
signature; the signing key is not on GitHub, so access to this repository is not enough to ship an update.

### Install it (console ISO)

A small ISO (about 1.2 GB) that starts in a text console. Type `puzzle install base` and answer a few questions: disk,
encryption, keyboard, time zone, language, your account. It downloads the current release (about 3.5 GB) straight onto
the new disk. Before anything is erased it checks that the release can be downloaded and is signed.

- Take the ISO from the [releases page](https://github.com/wasselnl77-hash/puzzleos/releases). `puzzle wifi` connects to
  Wi-Fi. Every screen is explained in the [handbook](docs/manual/install.md).
- Tested in a virtual machine, with Secure Boot. Building your own system piece by piece (`puzzle install`) is planned.
- Files: `console_files/`, tests in `tests/install/`.

### Try it without installing (live ISO)

Boot PuzzleOS from a USB stick without touching your disk, look around, and install from there if you like it.

- Run the **Build live ISO** workflow (Actions tab, manual start) and download the `puzzleos-live` artifact:
  `puzzleos-live-x86_64.iso` plus a `.sha256` file. Check it with `sha256sum -c puzzleos-live-x86_64.iso.sha256`.
- Write it to a USB stick (Fedora Media Writer, `dd`, or copy it onto a Ventoy stick) and boot it in UEFI mode.
  The first menu entry starts the desktop; "Safe Graphics Mode" helps if the screen stays black.
- You are logged in as `liveuser` into the normal PuzzleOS desktop. **Install PuzzleOS** is on the
  desktop. Nothing is saved on the stick, everything you change in the live session is gone after
  a restart.
- The installer (Anaconda web interface) puts the PuzzleOS image that is already on the stick onto the disk, so the
  install itself needs no internet. Updates come from ghcr.io afterwards like on any PuzzleOS.
- The ISO is large (about 4 GB) because it carries the whole system twice: once to run, once to install.
- Built with [Titanoboa](https://github.com/ublue-os/titanoboa), the way Aurora builds its ISOs; the live-only parts
  are in `live_files/` and never end up in an installed system.

### For people who take things apart (pry)

The system is read-only on purpose. `pry` opens it anyway. It is meant to be hard, it explains nothing by itself, and
everything it prints is documented. `man pry`.

## Plans

See [docs/PLAN.md](docs/PLAN.md): Base first, then pieces (other desktops, gaming, developer sets, FreeLFS apps)
and the `puzzle` tool that builds your own image from them.

## Credits and license

PuzzleOS is the successor of [FreeLFS](https://github.com/wasselnl77-hash/freelfs). This repository started from
Universal Blue's [image-template](https://github.com/ublue-os/image-template). PuzzleOS's own files are under the
Apache License 2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)): use, change and share them freely, with credit.
