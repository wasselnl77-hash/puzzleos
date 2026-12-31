# What it has, and what it does not have

The complete list for PuzzleOS 0.9. "Works" means it was used on a real laptop. "VM" means it was tested in a virtual
machine only. "Untested" means it is in the system, but nobody has tried it yet.

## The system

| Has | State |
|---|---|
| The whole system is one image, built on Fedora 45 (through Universal Blue) | Works |
| Read-only system files: nothing can change them by accident | Works |
| [Updates](updates.md): an app that shows what is new and installs it when you say so; the system part starts at the next restart. With news from the maker. New in 0.8 | VM, on Plasma |
| Going back: start the previous version from the boot menu | Works |
| Signed releases: the system refuses a `latest` without the PuzzleOS signature | Works |
| Secure Boot | Works on one HP laptop |
| Disk encryption (LUKS2), chosen in the installer | VM |
| Compressed swap in memory (zram with zstd), tuned for machines with little memory | Works |
| Video and audio codecs, from Universal Blue | Works |
| SELinux on, firewall on (Fedora's defaults) | Works |

## The desktop

| Has | State |
|---|---|
| KDE Plasma 6 on Wayland, with its own look: solid panel on the left, purple "Facets" wallpaper, own logo | Works |
| [Quick Settings](quick-settings.md): volume, brightness, Wi-Fi, Bluetooth, Night Light, power mode, media, notifications | Works; not every tile was checked one by one |
| [Keep awake](keep-awake.md): no sleep, no screen-off, no lock until you turn it off | Works |
| Animated wallpaper, off by default | Untested on real hardware |
| Login and lock screen in the same look | Login works, lock screen untested |
| Help Center with the basics, in English | Works on Plasma; its pages for the other desktops are untested |
| [Welcome](welcome.md): first steps after the first login; on Plasma bar, wallpaper, what is missing | VM |
| [The PuzzleOS look](welcome.md) for Cinnamon, Xfce and GNOME, and taking it back | VM |
| [Music bars in the panel (DAV)](dav.md), off until switched on. New in 0.7 | VM |
| German, as the first second language: Help Center, Put, Quick Settings, Keep awake, `flpkg`, Unstick, Welcome, the question before a Windows program, the puzzle screens (`pzui`) and the guided installer. The `pz` commands, their error messages, the report on a shared puzzle, `puzzle changes`, the installs by hand and by an AI, and this handbook stay English. New in 0.6 | Installer and desktop VM, the other texts on screenshots and in tests; never on a real computer |
| kitty terminal with its own theme, `fastfetch` with the PuzzleOS logo | Works |
| Dolphin (files), Discover (apps), Kate and KWrite (text), Ark (archives), Spectacle (screenshots) | Works |
| Firefox, Okular (PDF), Gwenview (pictures) and Mission Center (system monitor), installed from Flathub at the first start with internet | Mission Center works, the others VM |

## Its own tools

| Has | State |
|---|---|
| [Put](put.md): hourly snapshots of your files, one before each update, a window to bring files back | Snapshots work; the window VM; the Dolphin menus untested |
| [Unstick](unstick.md): put back one change since things last worked; back to the previous version after two failed starts of a new one | VM |
| [The spare piece](spare-piece.md): a tiny text system beside PuzzleOS, in the boot menu, for when PuzzleOS does not start | VM, also with Secure Boot and encryption; it put itself on a real laptop, but was never started on one |
| [What changed?](updates.md#what-changed): `puzzle changes` lists what an update changed; one notice at login after a bigger one. New in 0.6 | The command: tried on one real laptop; the notice: never seen in a real session |
| [flpkg](installing-software.md): one command for Flathub, Ubuntu, Arch and Fedora packages | Partly tested on real hardware |
| A hint when you type `dnf`, `apt` or `pacman`, pointing to the right command | Works |
| [Pieces](pieces.md): your own system from a recipe, with any Fedora package and Flathub app you name | VM; built once on a real laptop (cinnamon, office) |
| Desktops to choose from: Plasma, tiny, sway, xfce, cinnamon, gnome, cosmic, none | VM; cinnamon also started on a real laptop |
| [Quick Settings for tiny, sway and niri](quick-settings.md#on-tiny-sway-and-niri). New in 0.9 | VM (tiny), without Wi-Fi |
| niri as a desktop; the extras gaming, dev, bluetooth and printing | Built, not tried |
| The extras [coal and drunk](pieces.md#coal-and-drunk). New in 0.9 | Not built in an image yet |
| [The puzzle menu](pieces.md#the-puzzle-menu): several systems side by side, chosen at startup; New puzzle and Manage puzzles there and on the desktop | VM, also with Secure Boot; used once on a real laptop |
| [pry](pry.md): opens the read-only system, for people who take things apart | VM |
| [Rice](rice.md): save a whole desktop look, try one until the next login, share it. KDE Plasma only. New in 0.9 | VM |
| [Share a puzzle](share.md): a puzzle as one text file, names only; `puzzle get` shows it and asks. | VM |
| A question before a `.exe`, `.msi` or `.lnk` file runs, and the `windows` piece: [Windows programs](windows-programs.md). New in 0.6 | VM, a few small programs; Bottles untested |

## Installing

| Has | State |
|---|---|
| A small console ISO (1.2 GB) with a guided installer: [`puzzle install base`](install.md) | VM |
| Keyboard, time zone and language choices; 19 keyboard layouts | VM |
| Checks that the release can be downloaded and is signed before anything is erased | VM |
| Continues by itself after a lost connection | VM |
| Keep Windows or Linux: [use only unallocated space](next-to-windows.md) (new in 0.6) | VM, with Windows 11 |
| Wi-Fi in the installer | Untested on real hardware |
| Install by hand, with disk tools and the pz commands, ending in `gg.`: [Install by hand](install-by-hand.md) | VM, see the page |
| Install with nothing done for you, from your own Containerfile: [Install manual](install-manual.md) | VM, see the page |
| New in 0.6, experimental: an AI agent you fetch yourself does the install; you choose the disk and type the passwords: [Install with an AI agent](install-with-ai.md) | VM, once, with OpenCode |
| Build, sign and use your own kernel, by hand: [A kernel of your own](kernel-by-hand.md) | **Not tested yet** |

## What it does not have

Nothing in this list works today. Some of it is planned, none of it has a date.

| Does not have | Planned? |
|---|---|
| Password storage in tiny, sway, niri, cosmic and none. [You add it yourself](pieces.md#the-puzzle-menu) | No, on purpose |
| An AI agent on the ISO itself. You fetch one, see [Install with an AI agent](install-with-ai.md) | No, on purpose |
| A finished NVIDIA version. There is one [for testing](nvidia.md), never tried with a real card | Yes |
| Nix packages in flpkg | Yes |
| Choosing partitions yourself in the installer | With `puzzle install` |
| An offline installer. The system is downloaded during the installation | Not decided |
| Old computers without UEFI, 32-bit computers, ARM computers | No |
| An office suite, a mail program, a media player, games | Install them from Discover |
| Help Center, own tools and installer in other languages than English and German. KDE itself speaks yours | Yes |
| Backups. Put keeps old versions on the same disk, that is [not a backup](backups.md) | No, use a backup program |
| A support team. This is a hobby project | No |

## Numbers

| What | Value | Measured |
|---|---|---|
| Memory in use after login, nothing open | 1.3 to 1.4 GB | HP laptop with 7 GB usable memory, `free -m` |
| The same on openSUSE Tumbleweed with KDE | 1.38 GB | same laptop, live system |
| Download during the installation | 3.5 GB | |
| Time to install | about 15 minutes | virtual machine, fast internet |
| Disk space needed | at least 24 GB | the installer refuses smaller disks |
