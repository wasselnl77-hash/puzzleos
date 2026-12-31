<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/logo.svg">
    <source media="(prefers-color-scheme: light)" srcset="branding/logo-dark.svg">
    <img alt="PuzzleOS logo" src="branding/logo-dark.svg" width="96">
  </picture>
</p>

# PuzzleOS

A Linux desktop based on Fedora 45 that updates as one piece: take the finished KDE Plasma desktop, or build your own
system from pieces.

**[Website](https://wasselnl77-hash.github.io/puzzleos/)** · **[Download](https://wasselnl77-hash.github.io/puzzleos/download.html)** ·
**[Handbook](https://wasselnl77-hash.github.io/puzzleos/docs/)** · **[Features](docs/manual/features.md)** ·
**[Known problems](docs/manual/known-problems.md)**

> **Status: version 0.9, a pre-release.** It runs on two laptops. The installer has only been tested in virtual
> machines, and it **erases the whole disk you choose**, unless you pick the free space next to another system. Building
> your own system is experimental. Use a spare computer or a virtual machine, and keep backups.

![Put, the tool for old versions of your files, open on the PuzzleOS desktop with its panel on the left](site/img/put.png)

## Who it is for

- People who want a ready desktop, and an update they can take back if they do not like it.
- People who like to put their system together themselves and still want that way back.

The system is *atomic*: it is one finished image with read-only system files. An update replaces the whole image at the
next restart and keeps the one before.

## What is special

- **PuzzleOS Base**, the ready desktop: KDE Plasma 6 with its own look and a Help Center. Everyday use needs no
  terminal, and apps come from Flathub. [The desktop](docs/manual/desktop.md)
- **Your own system from pieces**: choose a desktop (Plasma, GNOME, Cinnamon, Xfce, COSMIC, Sway, niri, the small
  "tiny", or none), a shell, extras and any Fedora package or Flathub app. It is built on your own computer. You can keep
  several such systems and choose one at startup. [Pieces](docs/manual/pieces.md)
- **Going back**: choose the previous version in the boot menu, or run `sudo bootc rollback`. Installed systems accept
  the `latest` image only with the PuzzleOS signature, and the signing key is not on GitHub.
  [Updates](docs/manual/updates.md), [security](docs/manual/security.md)
- **Put**: a snapshot of your home folder every hour and before every system update. Drag a slider back in time and put
  a file back next to the current one. It lives on the same disk, so it is not a backup. [Put](docs/manual/put.md)
- **flpkg**: `flpkg install NAME` looks on Flathub first, then in Ubuntu, Arch and Fedora containers. The system itself
  stays unchanged. [Installing software](docs/manual/installing-software.md)
- **pry**: opens the read-only system for people who want to take it apart. It is hard on purpose and has only run in
  virtual machines. [pry](docs/manual/pry.md)

## Ways to install

| Way | What you get | State |
|---|---|---|
| Console ISO from the [releases page](https://github.com/wasselnl77-hash/puzzleos/releases), then `puzzle install base` | PuzzleOS Base on a whole disk, or in free space next to another system | Tested in virtual machines, with Secure Boot and encryption, and next to Windows 11. Not on a real disk, Wi-Fi not tried. |
| Switch from another Fedora atomic system (below) | PuzzleOS Base, your files stay | Not tested with each of those systems |
| [Pieces](docs/manual/pieces.md) on a running PuzzleOS | Your own system, next to or instead of Base | Experimental. Virtual machines; one Cinnamon system on a real laptop. |
| [`puzzle install`, by hand](docs/manual/install-by-hand.md) | Your own system straight onto a disk | New on the 0.5 ISO. Tried in a virtual machine only. |

For the console ISO you need a 64-bit PC with UEFI, a disk of at least 24 GB and an internet connection (about 3.5 GB
are downloaded during the installation). Read [Before you install](docs/manual/before-you-install.md), then
[Install, screen by screen](docs/manual/install.md).

## Switch from another Fedora atomic system

For Silverblue, Kinoite and Universal Blue images. Your files and Flatpak apps stay. Packages you added with
`rpm-ostree install` are not part of PuzzleOS, and `bootc` cannot update a system that has them, so remove them first.
This route was not tested with each of those systems.

1. Switch, then restart:

   ```bash
   sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:latest
   ```

2. Switch on the signature check, then restart once more:

   ```bash
   sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
   ```

The second step is needed because your old system does not know the PuzzleOS key yet, so the first download is not
checked against it. To go back to your old system right after the first restart: `sudo bootc rollback`.

There is also a `testing` channel with untested builds: [Versions and channels](docs/manual/ref-versions.md).

## Read on

- [What PuzzleOS is](docs/manual/what-is-puzzleos.md) and [how the system works](docs/manual/how-it-works.md)
- [Building the image and the ISOs](docs/manual/build.md), [a tour of the repository](docs/manual/repo-tour.md),
  [make your own version](docs/manual/make-your-own.md)
- [Contributing](CONTRIBUTING.md) and [reporting a security problem](SECURITY.md)
- Plans and open ideas: [docs/PLAN.md](docs/PLAN.md)

## Made by one person and an AI

PuzzleOS is made by one person, [wasselnl77-hash](https://github.com/wasselnl77-hash), and an AI. AI assistants write
most of the code and this documentation. The person decides what is built, tries releases on a real laptop and signs
them. It is a hobby project: there is no support team. [How the AI is used](docs/manual/contributing.md#ai-written-code)

## License and credits

PuzzleOS's own files are under the Apache License 2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)): use, change and share
them, with credit. The software inside the image keeps its own licenses.

- Built on [Universal Blue](https://universal-blue.org/) and Fedora, with KDE Plasma. The repository started from
  Universal Blue's [image-template](https://github.com/ublue-os/image-template).
- The ISOs are made with [Titanoboa](https://github.com/ublue-os/titanoboa).
- PuzzleOS is the successor of [FreeLFS](https://github.com/wasselnl77-hash/freelfs); `flpkg` comes from there.
