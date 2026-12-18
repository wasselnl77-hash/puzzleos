# PuzzleOS

An atomic Linux desktop you can **build from pieces**: start from a finished desktop, or put your own system together.

> **Early work.** Nothing here is ready for daily use yet.

## PuzzleOS Base

The ready-made system: you boot it and get a full KDE Plasma desktop with its own PuzzleOS look. No terminal needed.

- Built on [Universal Blue](https://universal-blue.org/) (Fedora atomic with codecs and drivers included).
- **Atomic updates:** the whole system is one image. An update swaps it for the newest one and keeps your files; if
  something breaks, start the previous version from the boot menu or run `bootc rollback`.
- The desktop: panel at the bottom, a "Menu" button at the left, Help Center, Discover, Mission Center and the kitty
  terminal pinned, tray and clock at the right. A built-in Help Center explains the basics.
- Apps come from Flathub (Discover), so they never touch the system image.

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
