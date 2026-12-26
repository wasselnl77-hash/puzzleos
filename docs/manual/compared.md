# Compared with other systems

This page compares PuzzleOS with systems that are close to it or that people often choose instead. It says what each is
for, where PuzzleOS is behind, and where it differs. The facts about other systems come from their own web pages
(linked); where nothing could be confirmed, nothing is claimed.

An **atomic** (or image-based) system, a word used below, is updated as one whole and can go back as one whole.

> **Careful:** PuzzleOS 0.5 is a pre-release used on one laptop. Older, larger systems are tested by far more people. If
> you need a system you can rely on today, that counts more than any feature below.

## Where PuzzleOS stands

PuzzleOS is built on the same base as several others. The differences are a small set of additions, not a different
foundation.

- **Fedora Kinoite**. Relation to PuzzleOS: PuzzleOS is built on it, through Universal Blue. Aim: KDE Plasma as an
  atomic desktop.
- **Aurora (Universal Blue)**. Relation to PuzzleOS: same base family, KDE. Aim: daily use and development.
- **Bazzite (Universal Blue)**. Relation to PuzzleOS: same base family, KDE or GNOME. Aim: gaming and handhelds.
- **NixOS**. Relation to PuzzleOS: a different approach. Aim: the whole system described by a configuration.
- **Ubuntu, Linux Mint, Fedora Workstation, openSUSE and similar**. Relation to PuzzleOS: the classic model. Aim:
  packages installed into the system.

## Fedora Kinoite

Fedora's own atomic KDE desktop
([fedoraproject.org/atomic-desktops/kinoite](https://fedoraproject.org/atomic-desktops/kinoite/)).
Updates apply as one unit at the next reboot, the previous version is kept, graphical apps come from Flatpak,
development tools live in containers, and RPM packages can also be layered onto the system.

PuzzleOS adds: a ready look and panel, Quick Settings, Put (snapshots of your files with a window), `flpkg`, Keep awake,
`pry`, the console installer and a signing rule. Kinoite has Fedora's name, Fedora's team and a long track record.
Layering RPMs onto PuzzleOS is not tested and not part of its design; use `flpkg` and Flatpak instead.

## Aurora

Aurora is a community KDE Plasma system in the Universal Blue project, made for daily use, productivity and development
([getaurora.dev](https://getaurora.dev/en)). According to its page it is image-based with background updates and
rollback, ships a curated set of apps, integrates Flathub, includes Homebrew for command-line tools, has a developer
edition (Docker, Podman, VS Code, DevContainers, JetBrains tools), and has Intel/AMD and NVIDIA editions.

Aurora is the better choice if you need NVIDIA drivers, a developer edition, or a project with a community and
forums. PuzzleOS is smaller and has one variant. PuzzleOS differs in its own look, Quick Settings, Put and the
`flpkg` command.

## Bazzite

Bazzite is built for gaming and everyday use on desktops, laptops, handhelds and home-theatre PCs. It is based on Fedora
Kinoite and Silverblue, with Steam and Lutris pre-installed; its handheld and home-theatre images start into Steam
Gaming Mode ([bazzite.gg](https://bazzite.gg/)). If gaming is your main use, especially on a handheld, Bazzite is built
for it and PuzzleOS is not. See [Games](gaming.md) for what PuzzleOS offers.

## NixOS

NixOS builds the whole system from a configuration you write, with repeatable results and rollbacks
([nixos.org](https://nixos.org/)). That is a different idea from a ready image: you describe your system, and you can
reproduce it on another computer. PuzzleOS starts as a finished desktop. You can also build a system of your own from a
short recipe file, see [Pieces](pieces.md), but a recipe is much simpler than a NixOS configuration: it picks a desktop,
extras and packages, and it does not promise the same result down to the last file. `flpkg --from=nix` is reserved and
does nothing but refuse.

## Classic distributions

On Ubuntu, Linux Mint, Fedora Workstation, openSUSE and the like, you install programs into the running system with a
package manager, and a single update can change the system in place. The repositories are large and software that
needs system-wide changes (drivers, kernel modules, system services) installs directly. In PuzzleOS such software has to
be built into a [system of your own](pieces.md), which takes longer than one install command.

In return, PuzzleOS updates as a whole and keeps the previous version. It is not the only one that can go back:
openSUSE Tumbleweed does it with [Btrfs snapshots](https://doc.opensuse.org/documentation/tumbleweed/snapper/), and
Linux Mint has [Timeshift](https://linuxmint-installation-guide.readthedocs.io/en/latest/timeshift.html), which you set
up first.

## Where PuzzleOS is the wrong choice

- You need NVIDIA's own graphics driver, or your computer has only BIOS (no UEFI).
- You want a well-tried way to keep Windows next to Linux. PuzzleOS 0.4 erases the whole disk; 0.6 (not released)
  can use unallocated space, tested only on image files.
- You need a system many other people have tested.
- You rely on software that must be installed into the system (some VPN clients, drivers, system services).
- You want a project with a support team. PuzzleOS has one maintainer.

## Where PuzzleOS may fit

- You want a KDE desktop where a bad update is one command away from undone.
- You like having snapshots of your files with a simple window, without setting up a backup tool.
- You want one command (`flpkg`) that finds software across Flathub and three package families.
- You want to read how a system is put together: the repository is small and documented. See
  [A tour of the repository](repo-tour.md).

## Measured

Idle memory on the same laptop: PuzzleOS 1.3 to 1.4 GB, openSUSE Tumbleweed KDE live 1.38 GB. See
[Memory, swap and battery](memory-and-battery.md). No other numbers were measured; the project makes no speed claims.
