# Pieces: recipe, pieces and the pz commands

This page lists every command and option of the `pz` tools, every key of the recipe, every field of `piece.toml`,
every exit code, every file and every check. The guide is [Building your own system from pieces](pieces.md). The
design is in `docs/PIECES-SPEC.md` of the repository.

The ten commands are small launchers in `/usr/bin`. All code is Python (standard library only) in
`/usr/lib/puzzle/pz/pzlib/`. The commands that change the system must run as root (use `sudo`). They start with
`#!/usr/bin/python3 -I`, throw the environment away when they run as root, and start only three programs: `podman`,
`bootc` and `systemctl`, always by their full path and never through a shell.

> **Careful:** a piece can run code as root while the image is built. Pieces from the PuzzleOS image are signed with the
> image. Pieces you put in `/etc/puzzle/pieces/` are not checked by anyone but you. Read them with `pzcat` first.

## Synopsis

```
pzinit [--desktop NAME] [--shell NAME] [--piece NAME]... [--force]
pzls [--json]
pzcat NAME [--json]
pzadd NAME | --package NAME | --flatpak ID
pzrm NAME | --package NAME | --flatpak ID
pzdump [--json]
pzmk [--yes] [--plan] [--json] [--tools-image REF]
pzsw
pzup [--check] [--tools-image REF]
pzback [--keep-images] [--image REF]
```

Every command also takes `-h` and `--help`.

| Command | Does | Root | `--json` |
|---|---|---|---|
| `pzinit` | Asks the choices (recommended one first) and writes the recipe. | yes | no |
| `pzls` | Lists the pieces: name, kind, measured memory, whether it is in the recipe, where it is from. | no | yes |
| `pzcat NAME` | Shows everything a piece contains: fields, files, and the text of `build.sh`. | no | yes |
| `pzadd NAME` | Adds a piece to the recipe. A desktop or shell replaces the current one. | yes | no |
| `pzrm NAME` | Removes a piece from the recipe. | yes | no |
| `pzadd --package NAME`, `pzadd --flatpak ID` | Adds a Fedora package or a Flathub app to the recipe. `pzrm` takes the same options. | yes | no |
| `pzdump` | Shows the recipe and what it leads to: base, pieces, packages, services. | no | yes |
| `pzmk` | Shows the plan and what changed, asks, then builds and checks the image. | yes (not for `--plan`) | yes |
| `pzsw` | Makes the built image the next system (`bootc switch`). | yes | no |
| `pzup` | Builds again if the recipe, a piece or the base changed, and stages the result. | yes | no |
| `pzback` | Returns to the official image, with the signature check. | yes | no |

### Options

- `pzinit --desktop NAME`, `--shell NAME`, `--piece NAME` (repeatable): write the recipe without asking. Missing
  `--desktop` means `plasma`, missing `--shell` means `bash`. Without any of the three, `pzinit` asks and needs a
  terminal.
- `pzinit --force`: replace an existing recipe. Without it `pzinit` refuses.
- `--json` (`pzls`, `pzcat`, `pzdump`, `pzmk`): print one JSON document instead of text. On an error it prints
  `{"ok": false, "error": "...", "exit": N}` and exits with N.
- `pzmk --yes`: do not ask. Needed when there is no terminal.
- `pzmk --plan`: only show the plan and the changes. Builds nothing, needs no root, writes nothing.
- `pzmk --tools-image REF`: **for testing only.** Copy the PuzzleOS tools out of REF instead of
  `ghcr.io/wasselnl77-hash/puzzleos:latest`. An image named `localhost/...` that already exists is used without a pull.
- `pzup --check`: say whether a rebuild is needed (exit 10) or not (exit 0). Builds nothing.
- `pzup --tools-image REF`: for testing only, as above.
- `pzback --keep-images`: do not delete the built images afterwards.
- `pzback --image REF`: **for testing only.** Return to another signed image. The signature check stays on.

## The recipe

`/etc/puzzle/recipe`: plain text, one choice per line. It is data, never code. `pzmk` reads it as root, so the reader is
strict. The first line that is wrong stops everything, with its line number.

```
recipe 1
desktop tiny
shell zsh
piece gaming
piece put
option dev editor helix
package htop
flatpak org.gimp.GIMP
```

| Line | Meaning |
|---|---|
| `recipe 1` | Format version. Must be the first line that is not a comment. |
| `desktop NAME` | The desktop. Exactly one. |
| `shell NAME` | The login shell for new users. Exactly one. |
| `piece NAME` | An extra piece. Any number, each at most once. |
| `option PIECE KEY VALUE` | A choice the piece declares (see [options](#options-of-a-piece)). |
| `package NAME` | A Fedora package of your own choice. Any number (at most 200 lines in all), each at most once. |
| `flatpak ID` | A Flathub app of your own choice (`org.example.App`). Installed after the first boot. |
| `# text` | A comment, only at the start of a line. |

Rules, all checked:

- Only printable ASCII and the line break (LF). A tab, a carriage return, a NUL byte, an escape character, a byte order
  mark, a non-ASCII letter (also look-alikes such as a Cyrillic "a") are errors.
- One space between words, none at the start or end of a line. The file must end with a line break.
- Names (`NAME`, `PIECE`): `a` to `z`, `0` to `9` and `-`, starting with a letter, at most 24 characters. Option keys
  follow the same rule. Option values: the same, but they may start with a digit.
- At most 16 KiB and 200 lines.
- Known keys only. A name must be a piece that exists, of the right kind: `desktop` names a desktop, `shell` a shell,
  `piece` an extra.
- `package` and `flatpak` take names only: a package is letters, digits and `. _ + -` (not starting with a dash), a
  Flatpak id has three or more parts separated by dots. No options, paths, URLs, `@groups`, versions or `*`.
- `pzmk` looks every `package` up in the enabled repositories (`dnf5 repoquery`) and every `flatpak` on Flathub
  (`flatpak remote-info`) before it pulls or builds anything, and names the ones that do not exist. If the lookup itself
  fails (no network), it stops and says so. `pzmk --plan` does not look anything up.
- No duplicates. The order of the lines does not matter.

`pzinit`, `pzadd` and `pzrm` write the file in one fixed order (version, desktop, shell, pieces sorted, options
sorted, packages sorted, Flatpak apps sorted), so the same choices give the same bytes. Comment lines above
`recipe 1` are kept. Other comments are dropped when a command rewrites the file.
The file is written with mode 0644 by replacing it atomically.

Without a recipe a system is plain Base and none of this does anything.

## A piece

A directory `NAME/` in `/usr/share/puzzle/pieces/` (from the signed image, `pzls` shows no mark) or in
`/etc/puzzle/pieces/` (yours, `pzls` shows `yours`). A name may exist in only one of the two places. Your piece cannot
replace one from the image.

| Entry | What |
|---|---|
| `piece.toml` | The description, see below. At most 32 KiB. Required. |
| `files/` | A tree copied to `/` of the image. Optional. |
| `build.sh` | A bash script run as root while the image is built. Optional, at most 256 KiB. |

Nothing else may be in the directory. As root, everything must belong to root and not be writable by group or others.
In `files/`: only directories and plain files, no symbolic links, no setuid or setgid files, no device or fifo files,
file names of letters, digits and `_ @ + , = : . -` (at most 100 characters, not starting with a dash), at most 12
directories deep, at most 4000 entries and 256 MiB.

### Fields of `piece.toml`

Unknown fields are errors.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `name` | text | yes | The piece name. Must equal the directory name. |
| `summary` | text | yes | One plain sentence, printable ASCII, 1 to 120 characters. |
| `kind` | text | yes | `desktop`, `shell` or `extra`. |
| `needs` | list of names | no | Pieces that are added automatically (also what they need). |
| `conflicts` | list of names | no | Pieces that cannot be in the same system. Works in both directions. |
| `packages` | list of text | no | Fedora packages to install. Plain names only: letters, digits and `. _ + -`, at most 100 characters, not starting with a dash. No groups (`@...`), no paths, no URLs. |
| `remove` | list of text | no | Packages to remove. Same rule. A package cannot be both installed and removed. |
| `flatpaks` | list of text | no | Flatpak application ids (`org.example.App`). Installed after the first boot by `flatpak preinstall`. |
| `services` | list of text | no | systemd units to enable (`name.service`, `.socket`, `.timer`, `.path` or `.target`). |
| `base` | text | no | Desktops only: start from this Universal Blue image instead of `base-main`. Only `ghcr.io/ublue-os/silverblue-main:latest` is allowed. |
| `session` | text | no | Desktops only: the login session the built image must have (the name of a `.desktop` file, a command in `/etc/greetd/environments`, or `tty` for a text login). `pzmk` checks it. |
| `desktops` | table | no | Extras only: the desktops this piece works with, each with the packages it adds there (`[]` for none). With another desktop the recipe is refused. |
| `memory` | table | no | `{ mb = NUMBER, date = "YYYY-MM-DD" }`: memory in use after login, measured, with the date. Left out when not measured. |
| `options` | tables | no | See below. |

At most 400 entries in a list, no entry twice.

### Options of a piece

```
[options.editor]
default = "neovim"

[options.editor.packages]
neovim = ["neovim"]
helix = ["helix"]
```

An option has a `default` and a table `packages` that maps each allowed value to the packages it adds. The recipe line
`option dev editor helix` picks a value. Without the line the default is used.

### How pieces combine

1. The recipe names the desktop, the shell and the extras. Each name must exist.
2. Every `needs` is added, and what it needs. The plan says "needed by X" for these.
3. If two pieces in the result conflict, it stops and names both.
4. The result must hold exactly one desktop and one shell.
5. Packages, removed packages, Flatpak apps and services of all pieces are joined, sorted, without duplicates.
6. The base is the signed PuzzleOS image if the desktop is `plasma`. `gnome` is built on Universal Blue's
   `silverblue-main` (GNOME already set up and tested by them; the signature rule for `ghcr.io/ublue-os` covers it).
   Every other desktop is built on `base-main`. Both get the PuzzleOS tools copied in. Which files these are says the
   list in the image they come from (since 0.8). Until 0.7 the system that built used its own list, so files that were
   new in an update were missing; `pzup` of 0.8 builds such a system once more.
7. Your own `package` and `flatpak` lines are added to the packages and Flatpak apps of the pieces.

## The pieces in the image

| Piece | Kind | What it is |
|---|---|---|
| `plasma` | desktop | KDE Plasma in the PuzzleOS look: the desktop of Base. Adds nothing. |
| `gnome` | desktop | GNOME on Universal Blue's `silverblue-main` (gdm, wallpaper set). |
| `cinnamon`, `xfce` | desktop | Cinnamon, Xfce. They need `xlogin` (lightdm, X server). Wallpaper set. |
| `cosmic` | desktop | COSMIC with its own login screen (cosmic-greeter). Default wallpaper. |
| `sway` | desktop | Sway with the PuzzleOS bar, colours and wallpaper. Needs `lean`. |
| `niri` | desktop | Niri with the same bar and colours. Needs `lean`. Not run in a VM yet (see the guide). |
| `tiny` | desktop | labwc with a solid 56 px bar on the left edge. Needs `lean`. |
| `none` | desktop | No desktop: text login on the console, `fastfetch`, `nmtui`. Conflicts with `gaming`, `office`, `windows`. |
| `bash`, `zsh`, `fish` | shell | The login shell of new users. `bash` is what Base has. With `zsh` there is no first-run wizard, and without a `~/.zshrc` of your own you get history, completion and a short prompt. |
| `lean` | extra | The bar, launcher, notifications, lock screen, login screen (greetd), file manager and fonts, and the button for [Quick Settings](quick-settings.md#on-tiny-sway-and-niri), used by `tiny`, `sway` and `niri`. Conflicts with every desktop that has its own login. |
| `xlogin` | extra | lightdm, the X server, sound and network tools for `xfce` and `cinnamon`. |
| `bluetooth` | extra | bluez, blueman; enables `bluetooth.service`. |
| `printing` | extra | CUPS, printer and scanner tools, Avahi; enables the CUPS and Avahi units. |
| `gaming` | extra | Steam, Gamescope, MangoHud, GameMode. |
| `drunk` | extra | [Drunk](https://github.com/wasselnl77-hash/drunk) 0.2, a launcher that runs Roblox at a lower resolution, and Sober (Flathub), which runs Roblox. Its `build.sh` downloads Drunk from GitHub and checks its SHA-256. Conflicts with `none`. New in 0.9, not built in an image yet. |
| `coal` | extra | [Coal](https://github.com/wasselnl77-hash/coal) 0.4, a small programming language: compiler, library, examples and guide in `/usr/lib/coal`, the command `coal`. Its `build.sh` downloads it from GitHub and checks its SHA-256. New in 0.9, not built in an image yet. |
| `windows` | extra | Wine, winetricks, Bottles (Flathub): [Windows programs](windows-programs.md). Its `build.sh` stops Wine from adding file types. New in 0.6; a few small programs were tried in a virtual machine. |
| `dev` | extra | Compilers, build tools, debuggers, git, tmux. Option `editor`: `neovim` (default), `helix`, `vim`, `emacs`. |
| `office` | extra | LibreOffice Writer, Calc, Impress, English and German spell checking, a PDF viewer. |
| `put` | extra | Put: hourly snapshots of your home folders (enables its timers; the tool itself is in every system). |
| `flpkg` | extra | Flatpak and Distrobox, the parts `flpkg` needs. |

Hyprland is not packaged by Fedora, so it is not offered. Third-party repositories are not offered either.

## What `pzmk` does, step by step

1. Reads the recipe and every piece. Stops at the first error.
2. Prints the recipe, the plan, the disk space and "changed since the last build".
3. Looks up your own `package` and `flatpak` names (see the recipe) and checks the disk space (below).
   Not enough: stops, nothing is changed.
4. Asks `Build this now? [y/N]`. Only `y` or `yes` builds. Without a terminal and without `--yes` it refuses.
5. Pulls the base (and the tools image) with `podman pull`. The signature policy of the system decides. An unsigned
   image stops the build.
6. Reads the digests and writes them to the lock file.
7. Writes `Containerfile` and the files it needs to `/var/lib/puzzle/build/`.
8. Builds `localhost/puzzleos-custom:next` with `podman build --pull=never`.
9. Runs the checks on `:next`. If one fails, `:next` is deleted and the old image stays.
10. Names `:next` as `:current`, deletes `:previous` and unused layers.
11. Writes `/var/lib/puzzle/state.json`.

The running system is never changed by `pzmk`.

### Disk space

The estimate (before anything is pulled): 3 GiB of working space, 60 MB per package, 7 GiB for the Universal Blue base
if it is not in the storage yet, 8 GiB for the PuzzleOS tools image if it is not there yet. It is measured where the
image storage is (`/var/lib/containers`). `pzsw` checks `/sysroot`: the size of the built image plus 1 GiB.

### The checks of the built image

Each runs in a container of the built image, with no network.

| Check | How |
|---|---|
| the kernel is there | `/usr/lib/modules/*/vmlinuz` exists |
| SELinux policy and labels are there | `SELINUX=enforcing` in `/etc/selinux/config` and a non-empty `file_contexts` |
| the signature policy rejects unsigned images and knows the PuzzleOS key | `policy.json` has a default `reject` and a rule for `ghcr.io/wasselnl77-hash/puzzleos:latest` |
| NetworkManager is installed and enabled | the program exists and `systemctl is-enabled` says yes |
| the login session exists | the desktop's `session`: a `.desktop` file (or a command in `/etc/greetd/environments`) whose program is installed. Without a `session` field: any `.desktop` file |
| a login screen is enabled | `greetd`, `sddm`, `plasmalogin`, `gdm`, `lightdm` or `cosmic-greeter` is enabled |
| a text login exists (`none` only) | the system starts in `multi-user.target`, no display manager is enabled, `getty`, `fastfetch` and `nmtui` are there; replaces the two checks above |
| the pz commands are there | `pzmk`, `pzsw`, `pzback` exist |
| the services of the pieces are enabled | only if a piece lists services |
| `bootc container lint` passes | run in the image |

The check of SELinux looks at the policy files. It does not prove that every file has the right label: labels are set
when bootc deploys the image.

## The Containerfile

`/var/lib/puzzle/build/Containerfile` is a normal Containerfile. Everything is written in exec form, as JSON lists, so a
value from a recipe or piece is a string and never a shell command. Package names go to a small script as arguments. The
base is named by digest. People who outgrow the tool can take this file and go on by hand (the second line says how).

## Switching, updating, going back

- `pzsw` runs `bootc switch --enforce-container-sigpolicy --transport containers-storage
  localhost/puzzleos-custom:current`. It does not reboot. The system you run stays in the boot menu. It turns on
  no timer (until 0.7 it turned on `puzzle-up.timer`).
- `pzup` pulls the base again. If the recipe, a piece file or a base digest changed, it builds, checks and stages like
  `pzmk` followed by `pzsw`. It never asks. If nothing changed it prints `nothing to do`.
- `pzback` runs `bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest`, turns the timer
  off and deletes the built images (not with `--keep-images`). The recipe stays.

## The puzzle menu commands

| Command | Does | Root |
|---|---|---|
| `pzkeep NAME` | keeps the running system as the puzzle NAME (pins it, titles its boot entry `PuzzleOS NAME`) | yes |
| `pzmenu` | lists puzzles: name, default, running, age; a saved recipe without a system as `not built yet` (`--json`: `not_built`) | no |
| `pzmenu --default NAME` | the puzzle that starts by itself (`ostree admin set-default`); refused while an update is staged | yes |
| `pzmenu --ask SECONDS`, `--no-ask` | show the menu for 1 to 3600 seconds, or hide it (writes a marked block in `/boot/grub2/custom.cfg`, own lines stay) | yes |
| `pzmenu --rename OLD NEW` | the title in the boot menu (1 to 24 characters: letters, digits, spaces and `. _ ( ) + -`); the name stays | yes |
| `pzdrop NAME [--yes] [--json]` | unpins and removes a puzzle, its images and its files; never the running or the last one | yes |
| `pznew NAME` | the recipe of a puzzle that is not running: `--recipe FILE`, or `--desktop`, `--shell`, `--piece`, or the questions; `--yes`, `--json`. Refuses before building when `/boot` or the disk is too full, 6 systems exist, an update waits for a restart or the name is kept | yes |
| `pzui` | the puzzle screens (curses, 80x25); asks for the password through `sudo` (or `pkexec`); `--boot --screen new\|manage` is used by the boot menu | yes |
| `pzsync [--save] [--quick]` | carries accounts and settings; runs by itself from `puzzle-sync.service` and `.path` | yes |
| `pzmk`, `pzsw`, `pzup`, `pzback` | `--puzzle NAME` (pzmk, pzsw): files and image of that puzzle (`/var/lib/puzzle/puzzles/NAME`, `localhost/puzzleos-custom-NAME`) | yes |
| `pzsw --keep-default` | with `--puzzle NAME`: stages it, finalizes it (`ostree admin finalize-staged`), pins it and keeps the old default first | yes |
| `pzkeep`, `pzsw`, `pzup`, `pzdrop`, `pznew` | `--json`: one JSON object (`ok`, and the facts); an error is `{"ok": false, "error": ..., "exit": N}` | per command |

A puzzle made with `pznew` has its own recipe, `/var/lib/puzzle/puzzles/NAME/recipe` (`"own_recipe": true` in
`puzzle.json`); `pzmk`, `pzsw` and `pzadd` use it instead of `/etc/puzzle/recipe`. `pzup --check` remembers its answer
in the state file (`update_check`); `pzmenu --json` shows `update_ready` only for the running puzzle and only if that
answer is newer than the last build. A rename is `title` in `puzzle.json`.

Boot menu: with a kept puzzle, the marked block in `/boot/grub2/custom.cfg` also has two entries, `New puzzle`
(`puzzle-new`) and `Manage puzzles` (`puzzle-manage`). Each is the boot entry of the system that starts by default
(its `linux`, `initrd` and `options` lines, read from `/boot/loader/entries`, without `rhgb`, `quiet` and `splash`)
plus `plymouth.enable=0 systemd.unit=puzzle-menu.target puzzle.screen=new` (or `manage`). Only plain characters are
copied; if the lines hold anything else (a variable, a quote, a semicolon) no entries are written. They are written
again whenever the default or the puzzles change (`pzmenu`, `pzkeep`, `pzdrop`, `pzsw --keep-default` and `pzsync` at
startup), so after an update they can be wrong until the next start. A GRUB `configfile` that loads the menu again was
tried first: the second load shows no system entries (`blscfg` adds none there), so it cannot be used.
`puzzle-menu.target` (multi-user, no graphical session) starts `puzzle-menu.service`, which runs
`/usr/lib/puzzle/menu-login` on tty1: name and password through PAM (only members of `wheel`, never root), then
`pzui`, then a restart. Long work runs as `pzui --job NAME KIND` with a status file and a log in
`/var/lib/puzzle/jobs/`; a failed job takes back what it changed.

Limits: at most 6 puzzles; `pzsw` needs 350 MB free in `/boot`. `pzup --puzzle NAME` works only for the running puzzle.
Carried: human users (ids 1000 to 59999) with hash, groups, `wheel`-like memberships, `subuid`, `subgid`,
`/etc/hostname`,
`/etc/locale.conf`, `/etc/vconsole.conf`, the keyboard file, and NetworkManager connections.
`pzsync` gives what it writes in `/etc` the SELinux label of the policy (`restorecon`).
Files: `/var/lib/puzzle/accounts/accounts.json` (mode 0600), `/var/lib/puzzle/menu.json`,
`/var/lib/puzzle/puzzles/NAME/puzzle.json`.

`puzzle share` and `puzzle get` (one puzzle as one text file) are in [ref-share.md](ref-share.md).
The screens have them as **Share it** (in a puzzle) and **Get a shared puzzle** (in the list).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Done (or nothing to do). |
| 1 | Refused or impossible: bad recipe, unknown piece, conflict, not enough space, you answered no, nothing built yet. |
| 2 | Wrong use: unknown option, no terminal and no `--yes`, a name that is not a piece name. |
| 3 | The command needs root. |
| 4 | A step failed: pull (also an unsigned image), build, a check of the built image, `bootc switch`. |
| 10 | `pzup --check` only: a rebuild is needed. |
| 130 | Stopped with Ctrl-C. |

## Files and images

| What | Where |
|---|---|
| the recipe | `/etc/puzzle/recipe` |
| your own pieces | `/etc/puzzle/pieces/NAME/` |
| pieces of the image | `/usr/share/puzzle/pieces/NAME/` |
| the build directory (Containerfile, copied piece files, helper scripts) | `/var/lib/puzzle/build/` |
| the lock file: recipe digest, base and tools image digests, a hash of every piece | `/var/lib/puzzle/build/lock.json` |
| what was built and switched | `/var/lib/puzzle/state.json` |
| the log of the last build | `/var/lib/puzzle/last-build.log` |
| the built image | `localhost/puzzleos-custom:current` in the root image storage (`/var/lib/containers`) |
| during a build, the previous one | `localhost/puzzleos-custom:next`, `:previous` |
| the update timer and its service | `puzzle-up.timer`, `puzzle-up.service` |

`puzzle-up.timer` is off until you switch it on (`puzzle updates auto on`). It runs weekly (with up to 6 hours of
random delay, and a catch-up after a missed run). `puzzle-up.service` runs `pzup` only if the recipe and `state.json`
exist, with low priority and at most 3 GB of memory.

Pieces that ship with PuzzleOS put their files in these places: `/usr/share/puzzle/lean/` (bar, login style),
`/etc/xdg/labwc/` and `/usr/share/themes/PuzzleOS/openbox-3/` (tiny), `/etc/greetd/`
(login), `/etc/xdg/fuzzel/`, `/etc/xdg/mako/`, `/etc/swaylock/` (launcher, notifications, lock).

## Messages

| Message starts with | Means | What to do |
|---|---|---|
| `recipe line N: ...` | The recipe has a mistake on that line. | Fix the line, or start over with `pzinit --force`. |
| `there is no recipe` | No `/etc/puzzle/recipe`. | `sudo pzinit`. |
| `piece NAME: ...` | `piece.toml` or the tree has a mistake. | `pzcat NAME` after fixing it. |
| `... cannot be in the same system` | Two pieces conflict. | Remove one with `pzrm`. |
| `not enough disk space to build` | The estimate is above the free space. | Free space, see the guide. Nothing was changed. |
| `could not pull ...` | The base could not be downloaded or its signature did not pass. | Check the network. An unsigned image is never built. |
| `the built image did not pass its checks` | One of the checks failed. | The image was thrown away. Read the names in the message. |
| `the build failed` | `podman build` failed. | Read `/var/lib/puzzle/last-build.log`. |
| `needs root` | The command changes the system. | Run it with `sudo`. |

## Sources

- `bootc switch` and the `containers-storage` transport: <https://bootc.dev/bootc/man/bootc-switch.8.html> and
  <https://www.mankier.com/7/bootc-local-builds>. The image must be in the root container storage: an image built
  without root is in the user's own storage and bootc does not find it (a Universal Blue forum thread,
  <https://universal-blue.discourse.group/t/local-builds-and-rebase/8714>, shows that error).
- Signature policy and scopes: <https://github.com/containers/image/blob/main/docs/containers-policy.json.5.md>.
- Freeing space: <https://docs.podman.io/en/latest/markdown/podman-image-prune.1.html>.
