# flpkg

`flpkg` installs, removes, updates and finds software from one command. This page lists every command, option,
prompt, exit code and file of `flpkg`. The step-by-step guide is [Installing software](installing-software.md).

It is one bash script, `/usr/bin/flpkg`, in the system image. It runs as you. It never uses `sudo` and never changes
the system image.

## Synopsis

```
flpkg install [--from=SOURCE] [--yes] NAME...
flpkg remove  [--from=SOURCE] [--yes] NAME...
flpkg upgrade
flpkg search TEXT
flpkg list
flpkg stop-idle
flpkg help
```

Without a command, `flpkg` prints the help text and exits with 0.

## Sources

A source is a place software comes from. They are always tried in this order.

| `--from=` | Place | Installs go to | Box name |
|---|---|---|---|
| `flatpak` (or `flathub`) | Flathub | your account (`flatpak --user`), no root | none |
| `apt` | Ubuntu 24.04 | a Distrobox container | `puzzleos-apt` |
| `pacman` | Arch Linux | a Distrobox container | `puzzleos-pacman` |
| `dnf` | Fedora | a Distrobox container | `puzzleos-dnf` |

- `--from=flathub` is accepted and means `flatpak`.
- `--from=nix` stops with "Nix is not available on PuzzleOS yet". Nix is not built.
- Any other value stops with "unknown source 'X' (flatpak, apt, pacman, dnf)".
- Container images: `docker.io/library/ubuntu:24.04`, `docker.io/library/archlinux:latest` and
  `registry.fedoraproject.org/fedora:N`. N is `VERSION_ID` from `/etc/os-release` (45 on PuzzleOS 0.4). If that file
  cannot be read, N is 43.
- The containers are created only when you ask for them (see [Prompts](#prompts)). The package lists of a new
  container are empty, so `flpkg` updates them before the first install (`apt-get update`, `pacman -Sy`).

## Commands

### install

```
flpkg install [--from=SOURCE] [--yes] NAME...
```

The name `flstudio` (also `fl studio` or `fl-studio`, in any case) is answered in two lines and nothing is installed,
with every `--from`: FL Studio is a Windows program by Image-Line, not one of ours, and only sounds like the
fl-names of FreeLFS. The exit code is 1. Other names on the same line are still installed. See
[Windows programs](windows-programs.md). (New in 0.6.)

For each NAME, in the order given:

1. With `--from=apt|pacman|dnf`: the name is used as typed. If the box does not exist, it is created after a question.
   If the box exists, it is searched for an exact (case-insensitive) match first.
2. Otherwise all sources are searched (only Flathub and boxes that already exist). Flathub results whose last name
   part, full ID or name equals NAME win (`vlc` finds `org.videolan.VLC`); if none does, the first five are kept.
   If nothing found anywhere is called NAME, `flpkg` lists what only contains it and asks, with "no" as the default.
   With `--yes` or without a terminal it installs nothing and fails. (Version 0.4 did not ask.)
3. If nothing was found on Flathub and you gave no `--from` and you are in a terminal, `flpkg` offers to try the
   Ubuntu, Arch and Fedora boxes, one after the other, each with a question (default no).
4. If more than one place has it, you choose (see [Prompts](#prompts)). Without a terminal, or with `--yes`, the
   first one is taken. If only one has something called NAME, it is installed without a question.
5. The package is installed. A Flathub app runs
   `flatpak install --user -y --noninteractive flathub ID`. If the Flathub remote is missing for your account, it is
   added first (`flpkg: adding the Flathub remote for your account (flatpak --user)`).
6. The result is recorded in `sources.list` (see [Files](#files)).

For a box package, after the install:

- `distrobox-export --app NAME` puts a package with a `.desktop` file into the start menu.
- If the package has a command of the same name, `distrobox-export --bin` puts it into `~/.local/bin`.
- If `~/.local/bin` is not on the `PATH` of your terminal, `flpkg` says so and prints the `export` line to use.

Output you will see at the end:

```
flpkg: installed - run it from the start menu, or with: flatpak run ID
```

or, for a box package with a command:

```
flpkg: installed - run it with: htop
```

or, for a box package without a command of its own:

```
flpkg: installed (it has no command of its own; look in the start menu)
```

If one NAME fails, the next ones are still tried and the exit code is 1. A failed box install prints
`(is NAME in ...'s repositories under that name? look with: flpkg search TEXT)`.

### remove

```
flpkg remove [--from=SOURCE] [--yes] NAME...
```

Removes NAME from the source that installed it. `flpkg` looks NAME up in its record (`sources.list`) by the name you
typed or by the package id. If there is no record, it looks for a Flatpak app whose last name part is NAME, so apps
installed with Discover or preinstalled apps can be removed too.

- A Flatpak in your account is removed with `flatpak uninstall --user -y --noninteractive ID`.
- A system-wide Flatpak (for example Mission Center) is removed with `--system`. That asks for your password.
- A box package is removed with the box's own tool (`apt-get remove -y`, `pacman -R --noconfirm`, `dnf remove -y`).
  The exported menu entry and command are removed too.
- After a Flatpak, the runtimes that no app needs any more go too (`flatpak uninstall --unused`). New in 0.8.
- If the box itself is gone, the record is dropped and `flpkg` says so.
- If NAME is in several sources, you choose, as for `install`.
- `flpkg: NAME is not installed` and exit code 1 if nothing matches.

### upgrade

```
flpkg upgrade
```

No arguments. It runs `flatpak update -y --noninteractive` (both your account and the system installation) if any
Flatpak app is installed, and removes the runtimes that no app needs any more. Then it runs
`distrobox upgrade puzzleos-apt`, `-pacman` and `-dnf` for each box that exists. It does not touch the system image:
that is updated by the system itself (see [Updates](updates.md)). Exit code 1 if any part failed.

### search

```
flpkg search TEXT
```

Searches Flathub and every existing box. Several words are joined with a space. Output is one line per hit,
`SOURCE/NAME VERSION TEXT` (TEXT is the app's name for Flathub, a description for a box), at most 25 lines per
source. Flathub's hits are sorted: the app that is called TEXT, then names that start with it, then names that
have it in them, then the rest; plugins come last. A box is searched only once it exists (`install --from=apt`
and so on create it). Exit code 1 and `flpkg: nothing found for 'TEXT'` if there is no hit. Without TEXT:
`usage: flpkg search TEXT`.

Example of the shape:

```
flathub/org.videolan.VLC VERSION VLC
apt/vlc  VLC media player
```

### list

```
flpkg list
```

Prints your Flatpak apps and the packages `flpkg` installed into boxes. It always exits with 0.

```
flatpak/io.missioncenter.MissionCenter VERSION (system)
flatpak/org.videolan.VLC VERSION (user)
apt/htop
```

The part in brackets says which Flatpak installation has the app: `user` (your account) or `system`. Only apps are
listed, not runtimes. Box packages are listed from the record, only while their box exists.

### stop-idle

```
flpkg stop-idle
```

New in 0.8. Stops the boxes in which nothing runs. You do not need to type it: `flpkg-idle.timer`, a user timer, does it
every 10 minutes. A box starts again by itself when you open an app from it or use `flpkg` (about 2 seconds).

- It only looks at `puzzleos-apt`, `puzzleos-pacman` and `puzzleos-dnf`. Containers you made yourself are never touched.
- A box is in use while anything runs in it: an app, an open terminal, a program left in the background. It looks twice,
  20 seconds apart, and stops the box only if it was empty both times.
- Stopping frees the memory and the processor time of the box, not its disk space. Your packages stay installed.
- To switch it off: `systemctl --user mask --now flpkg-idle.timer`. Back on:
  `systemctl --user unmask --now flpkg-idle.timer`, then log in again.

The packages a box downloads are deleted once they are installed (after `install` and `upgrade`). That is what saves
disk space, most of all with Arch, which otherwise keeps every version it ever downloaded.

### help

`flpkg help` and `flpkg` alone print the usage text and exit with 0. An option `-h` or `--help` **after** a command
turns that command into `help` (`flpkg install --help`). As the very
first word they do the same.

## Options

| Option | Meaning |
|---|---|
| `--from=SOURCE` | Use only this source: `flatpak`, `flathub`, `apt`, `pacman`, `dnf`. |
| `--yes`, `-y` | Answer every question so that the install goes on: create the container, take the first choice. |
| `-h`, `--help` | Print the help. |

Any other word that starts with `-` stops with `flpkg: unknown option X for flpkg COMMAND (see 'flpkg help')`.
An unknown command prints `flpkg: unknown command 'X'`, then the usage text on standard error, and exits with 1.

`--yes` also answers the live-session question (below) with yes.

## Prompts

`flpkg` asks only when standard input is a terminal. Without a terminal it uses each question's default, and a
default of "no" means the step is cancelled.

| Prompt | Default | When |
|---|---|---|
| `Create the Ubuntu (apt) container? [y/N]` | no | A box is needed and does not exist (below). |
| `Try Ubuntu (apt)? [y/N]` | no | Nothing was found on Flathub. Asked for apt, then pacman, then dnf. |
| `Which one? [1]` | 1 | The name exists in more than one place (below). |
| `Install here anyway? [y/N]` | no | Only in a live session (below). |

Before the container question, `flpkg` says which image it will download, how big it is, and that it is kept in
`~/.local/share/containers`. For `Which one?`, the list shows number, source, id and version, and marks the first
entry `(preselected)`.

Answering "no" to the container question ends with `flpkg: cancelled` and exit code 1. Download sizes of the
images alone (the first start installs a few more tools inside them):

| Box | Download | On disk |
|---|---|---|
| Ubuntu (apt) | about 30 MB | 150 MB |
| Arch (pacman) | about 135 MB | 450 MB |
| Fedora (dnf) | about 75 MB | 250 MB |

### The live session

If the kernel command line contains `rd.live.image` (booted from the old graphical live ISO), `install` and `upgrade`
warn that everything installed lives in memory and is gone after a restart, show the free space, and ask
`Install here anyway?`. This does not happen on an installed system.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, or help, or `list`. |
| 1 | Any failure (see the list below). |

Failures that give exit code 1: a name not found or not installed, an install or remove that failed, a cancelled
question, an unknown command, option or source, a missing argument.

With several names, the exit code is 1 if any one of them failed, and the others are still processed.

## Files

| File | Purpose |
|---|---|
| `~/.local/state/flpkg/sources.list` | What was installed from where (tab-separated, see below). |
| `~/.local/state/flpkg/bin-puzzleos-SOURCE-PACKAGE` | The exported command of a box package (see below). |
| `~/.local/bin/` | Commands exported from boxes. |
| `~/.local/share/applications/` | Menu entries exported from boxes (made by `distrobox-export`). |
| `~/.local/share/containers/` | Where the box images and boxes live (rootless Podman). |
| `~/.local/share/flatpak/` | Your Flatpak apps. |

`sources.list` has three tab-separated columns: source, package id, the name you typed. The `bin-...` files remember
which command was exported to `~/.local/bin` for a box package, so that `remove` can take it away again.

If `XDG_STATE_HOME` is set, the state folder is `$XDG_STATE_HOME/flpkg` instead.

Deleting `sources.list` loses only the record. The software stays installed; `flpkg remove` still finds Flatpak apps
by their name.

## Environment variables

For users: `HOME` and `XDG_STATE_HOME` decide where the state folder is. `flpkg` has no settings file.

For tests only (the test suite uses them to run `flpkg` against fake programs; do not set them for daily use):

| Variable | Default | Meaning |
|---|---|---|
| `FLPKG_FLATPAK` | `flatpak` | Program to run instead of `flatpak`. |
| `FLPKG_DISTROBOX` | `distrobox` | Program to run instead of `distrobox`. |
| `FLPKG_STATE` | see Files | State folder. |
| `FLPKG_OS_RELEASE` | `/etc/os-release` | File the Fedora version is read from. |
| `FLPKG_PODMAN` | `podman` | Program to run instead of `podman` (only `stop-idle` calls it). |
| `FLPKG_IDLE_WAIT` | `20` | Seconds between the two looks of `stop-idle`. |
| `FLPKG_ASSUME_TTY` | unset | If set, behave as if standard input were a terminal. |
| `FLPKG_CMDLINE` | `/proc/cmdline` | File checked for `rd.live.image`. |

## Containers and the system

A box is a normal Distrobox container. You can enter one yourself, for example `distrobox enter puzzleos-apt`, and
remove it with `distrobox rm puzzleos-apt`. Boxes are created with `--no-entry --unshare-process`. Inside a box you
have `sudo` without a password; that applies to the box only.

Why `dnf install` and `apt install` do not work in the host terminal: see [How the system works](how-it-works.md).
The terminal prints a hint that points to `flpkg`; that hint is the file `/etc/profile.d/puzzleos-pkg-hint.sh`
(see [Files](ref-files.md#shell-and-terminal)).

## Not built

- Nix as a source (`--from=nix`).
- Searching boxes that do not exist yet: only existing boxes are searched.
- Installing a version: `flpkg` installs the version the source offers.
