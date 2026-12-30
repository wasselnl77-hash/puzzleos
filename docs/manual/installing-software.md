# Installing software

This page explains how to get programs onto PuzzleOS, how to remove them, and how `flpkg` (PuzzleOS's install command)
decides where a program comes from. The complete option list is in [flpkg](ref-flpkg.md).

A `.exe` installer from Windows is not the way here (see [Windows programs](windows-programs.md)). Programs come from
**Flathub**, a large collection of Linux apps (packaged as "Flatpak" apps), or from a **container**: a small second
Linux (Ubuntu, Arch or Fedora) that runs inside yours.

## Three ways in

| Way | For | Where the program comes from |
|---|---|---|
| **Discover** (the app store) | apps with windows, by clicking | Flathub |
| **`flpkg install NAME`** | the terminal | Flathub first, then containers |
| **Distrobox yourself** | development, special cases | a container you control, see [Programming](development.md) |

For most things, use Discover.

## Discover

1. Open **Discover** from the panel.
2. Search for the app and press **Install**. When it is done, the app is in the menu (the puzzle piece).

To remove an app, open the "Installed" page and press **Remove**.

Flatpak apps can be installed for the whole computer or for one account. `flpkg list` shows which each one is
(`user` or `system`); apps you install with `flpkg` are always `user`.

Discover's update notifier is off. Updates run from timers (see [Updates and going back](updates.md)).

## flpkg: how it decides

Open a terminal (the kitty icon in the panel) and type `flpkg install` and the name, for example
`flpkg install vlc`. When it worked, the last line says `installed` and how to start the program.

> **Careful:** In version 0.4 and older, `flpkg` installs a similar app **without asking** if Flathub has none with
> your name: `flpkg install htop` gives you a game whose name contains the letters "htop". Since 0.5 it shows what it
> found and asks first. For a program you type in a terminal, say the source (`flpkg install --from=dnf htop`), or look
> first with `flpkg search htop`. To undo, `flpkg remove htop`.

`flpkg install NAME` works through these sources in a fixed order:

| Order | Source | What it is | Names to type |
|---|---|---|---|
| 1 | `flatpak` | Flathub, installed for your account only, no password | the app name, such as `firefox` |
| 2 | `apt` | a container with Ubuntu 24.04 | Ubuntu package names |
| 3 | `pacman` | a container with Arch Linux | Arch package names |
| 4 | `dnf` | a container with Fedora (same release number as the system) | Fedora package names |

What happens, step by step:

1. `flpkg` searches Flathub. Each app there has an ID such as `org.mozilla.firefox`. If an ID ends in the name you
   typed (for `firefox`), only those results count. Otherwise the first five results count.
2. It also searches the containers that **already exist**. It never creates a container only to search.
3. If one place has it, it installs from there. If several do, it lists them numbered and asks `Which one? [1]`. The
   first is preselected, so pressing Enter takes the Flathub one.
4. If nothing was found, you are in a terminal, and Distrobox is present, it asks one by one
   `Try Ubuntu (apt)? [y/N]`, then Arch, then Fedora. The default is no. It does not search first: it tries to install
   the name as typed.
5. With `--from=SOURCE` only that source is used. `--from=apt|pacman|dnf` skips the search and installs the name you
   typed, creating the container if needed.

> **Careful:** `--yes` answers yes to every question. If Flathub does not have the name, `flpkg install --yes NAME` goes
> on to create the Ubuntu container and runs `apt install NAME` in it, without asking.

Without a terminal (a script) the questions use their default: the container creation is declined, and the first
match is taken.

### Flathub installs

The command behind it is `flatpak install --user -y --noninteractive flathub APP-ID`. The first time, `flpkg` adds the
Flathub remote for your account. Start the app from the menu, or with `flatpak run APP-ID`.

The data of Flatpak apps is in `~/.var/app/APP-ID`. Removing an app keeps that folder.

### Container installs

Containers are made by the programs Distrobox and Podman, without administrator rights, so no password is needed. A
container is created only after a notice and a question:

| Source | Container name | Image | Download | On disk |
|---|---|---|---|---|
| apt | `puzzleos-apt` | `docker.io/library/ubuntu:24.04` | about 30 MB | 150 MB |
| pacman | `puzzleos-pacman` | `docker.io/library/archlinux:latest` | about 135 MB | 450 MB |
| dnf | `puzzleos-dnf` | `registry.fedoraproject.org/fedora:VERSION` | about 75 MB | 250 MB |

These are the sizes of the image alone. The first start of a container installs a few more tools, and every program
you install adds to it. The container lives in your home folder, under `~/.local/share/containers`.

The notice reads: `no Ubuntu (apt) container yet. Creating one downloads ... and keeps it in your home
(~/.local/share/containers).` followed by `Create the Ubuntu (apt) container? [y/N]`.

After the container exists, `flpkg` runs the package manager inside it (`apt-get update` then `install`, `pacman -Sy
--noconfirm`, or `dnf install -y`), then:

- exports a start menu entry if the package has a `.desktop` file;
- exports the package's command, if it has one with the package's name, into `~/.local/bin`.

The container shares your home folder, the display, sound and USB devices with the system. That is how Distrobox works
(see https://distrobox.it/). Programs inside can read and change your files, so the container is for convenience, not
for running untrusted software.

A container in which nothing runs is stopped after about 10 to 20 minutes and starts again when you use it (new in
0.8). See [flpkg stop-idle](ref-flpkg.md#stop-idle).

### Where commands land

A command from a container is a small launcher in `~/.local/bin`. A new terminal has that folder on its path (the
list of folders it searches for commands). If the
current one does not, `flpkg` says `... is not on the PATH of this terminal: open a new terminal, or run: export
PATH=$PATH:...`.

If the package has no command with its own name (for example a package that only pulls in other packages), `flpkg`
says `installed (it has no command of its own; look in the start menu)`.

## Why not `dnf install`

The system is a read-only image, so installing into it the classic way does not work. PuzzleOS answers when you try:

```
PuzzleOS: 'dnf install' cannot install here: the system is a read-only image, so updates can
swap it whole and roll it back. Install software like this instead:
  flpkg install NAME     (searches Flathub, then Ubuntu, Arch and Fedora boxes)
  flpkg install --from=dnf NAME   (Fedora packages, in a box)
  Discover                  (apps, by clicking)
More: flpkg help, or the Help Center page "Installing apps".
```

While the system is opened with [pry](pry.md), the hint steps aside and `dnf install` works.

This applies to `dnf`, `dnf5`, `yum` (only the commands that change the system: install, remove, upgrade, swap,
autoremove, group and a few more), and to `apt`, `apt-get`, `pacman` and `zypper`, which do not exist on this system.
Read-only dnf commands such as `dnf search`, `dnf info` and `dnf list` run normally. The hint is set up in
interactive bash only; it also catches `sudo dnf install ...`.

## Other flpkg commands

| | What it does |
|---|---|
| **`flpkg search TEXT`** | lists matches: `flathub/APP-ID VERSION NAME`, and `apt/NAME ..` for each container that exists. At most 25 lines per source. |
| **`flpkg list`** | the Flatpak apps (both installations, with version and `user` or `system`) and the container packages flpkg installed |
| **`flpkg remove NAME`** | removes it from the source that installed it |
| **`flpkg upgrade`** | updates all Flatpaks and every existing container |
| **`flpkg help`** | the command list |

## Removing

`flpkg remove NAME` looks NAME up in flpkg's own record (`~/.local/state/flpkg/sources.list`), by name or by ID. If it
is
not there, it looks for a Flatpak app whose ID ends in the name, so apps installed with Discover are found too. If
several sources have it, it asks which.

- A Flatpak in your account is removed without a password. A system-wide one asks for the administrator password.
- A container package is removed with the container's own tool, and its menu entry and command are deleted. Programs
  that were installed along with it stay, and so does the container.
- The data of the program stays: for Flatpak in `~/.var/app/APP-ID` (`~` is your home folder). To delete it too,
  either remove the app with `flatpak uninstall --delete-data APP-ID` instead of `flpkg remove`, or run
  `flatpak uninstall --delete-data` with no name afterwards. The second one deletes the data of **every** app that is no
  longer installed. Deleted data is gone for good.
- To drop a whole container: `distrobox rm puzzleos-apt` (or `-pacman`, `-dnf`). Everything installed in it goes away.

## Updating

`flpkg upgrade` runs `flatpak update` (system-wide and user Flatpaks) and `distrobox upgrade` for each existing
container. It does not touch the system image. For the system and the Flatpaks
there is the app Updates, see [Updates and going back](updates.md).

The help text says "update everything flpkg installed". In fact it updates every Flatpak, also the ones you
did not install with `flpkg`.

## Messages you may see

| Message | Meaning |
|---|---|
| `NAME: nothing found` | no source has it. Try `flpkg search` with a different word, or `--from=dnf`. |
| `cancelled` | you answered no to the container question |
| `NAME: the install failed` | the source reported an error. Check the name with `flpkg search`. |
| `Nix is not available on PuzzleOS yet` | `--from=nix` is reserved for later |
| `unknown source 'X'` | only `flatpak` (or `flathub`), `apt`, `pacman`, `dnf` exist |

## Related

- [Games](gaming.md) for Steam
- [Programming on PuzzleOS](development.md)
- [Troubleshooting](troubleshooting.md#a-program-from-flpkg-will-not-start)
