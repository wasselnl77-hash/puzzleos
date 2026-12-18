<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/logo.svg">
    <source media="(prefers-color-scheme: light)" srcset="branding/logo-dark.svg">
    <img alt="PuzzleOS logo" src="branding/logo-dark.svg" width="96">
  </picture>
</p>

# PuzzleOS

An atomic Linux desktop you can **build from pieces**: start from a finished desktop, or put your own system together.

> **Early work.** Nothing here is ready for daily use yet.

## PuzzleOS Base

The ready-made system: you boot it and get a full KDE Plasma desktop with its own PuzzleOS look. No terminal needed.

- Built on [Universal Blue](https://universal-blue.org/) (Fedora atomic with codecs and drivers included).
- **Atomic updates:** the whole system is one image. An update swaps it for the newest one and keeps your files; if
  something breaks, start the previous version from the boot menu or run `bootc rollback`.
- The desktop: a solid panel on the left edge with Help Center, Discover, Mission Center and the kitty terminal pinned,
  tray and clock at the bottom, and the PuzzleOS logo as the menu button in the bottom-left corner, on the purple
  "Facets" wallpaper. A built-in Help Center explains the basics.
- Apps come from Flathub (Discover), so they never touch the system image.

### Installing software

- **Apps:** open Discover and press Install (Flathub).
- **Everything else:** `flpkg install NAME` in a terminal. It looks on Flathub first (installed for your account only,
  no root). If Flathub does not have it, it can use a Distrobox container with Ubuntu (`apt`), Arch (`pacman`) or
  Fedora (`dnf`). A container is created only after asking, with a download notice, and the system image is never
  touched. Apps from a container show up in the menu; commands land in `~/.local/bin`.
  Also: `flpkg remove`, `flpkg upgrade`, `flpkg search`, `flpkg list`, `flpkg help`; `--from=flatpak|apt|pacman|dnf`
  picks the source.

### Switch an existing Fedora atomic system to PuzzleOS

```bash
sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:latest
```

Restart afterwards. An install ISO will follow.

## Plans

See [docs/PLAN.md](docs/PLAN.md): Base first, then pieces (other desktops, gaming, developer sets, FreeLFS apps)
and the `puzzle` tool that builds your own image from them.

## Credits and license

PuzzleOS is the successor of [FreeLFS](https://github.com/wasselnl77-hash/freelfs). This repository started from
Universal Blue's [image-template](https://github.com/ublue-os/image-template). PuzzleOS's own files are under the
Apache License 2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)): use, change and share them freely, with credit.
