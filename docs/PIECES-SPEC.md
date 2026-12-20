# Pieces: building your own PuzzleOS (spec, 2026-12-19)

The goal of the project: pick pieces, get your own system, with the same updates and the same way back. The commands and
their old-Unix names come from [INSTALL-SPEC.md](INSTALL-SPEC.md) (user decision). This file says how it works inside.

## Two steps

1. **On a running PuzzleOS** (first milestone): write a recipe, build the image, switch to it, go back if it is bad.
2. **From the console ISO** (`puzzle install`): the same commands, plus disks by hand and the hateful last steps.

## The recipe

`/etc/puzzle/recipe`, plain text, one choice per line, `#` starts a comment:

```
recipe 1
desktop tiny
shell zsh
piece gaming
piece put
```

- **It is data, never code.** Only known keys, names of pieces that exist, and options a piece declares. Anything else stops
  with the line number. `pzmk` runs as root on a file an AI or a web page may have influenced.
- The order of the lines does not matter. Writing it twice gives the same file (so it can live in git).
- Without a recipe a system is plain Base and nothing here does anything.

## A piece

A directory `/usr/share/puzzle/pieces/NAME/` from the signed image, or `/etc/puzzle/pieces/NAME/` for your own:

| File | What |
|---|---|
| `piece.toml` | `name`, `summary` (one plain sentence), `kind` (desktop, shell, extra), `needs`, `conflicts`, `packages`, `remove`, `flatpaks`, `services`, `memory` (measured MB after login, with the date, or missing) |
| `files/` | copied into the system |
| `build.sh` | only if packages and files are not enough |

A piece may run code while the image is built, so your own pieces are as powerful as root. `pzls` marks them `yours`, and
`pzmk` says which ones it is about to run. A piece never downloads and runs anything from outside Fedora, Flathub or
Universal Blue.

## What the image is made from

- `desktop plasma`: from the signed `ghcr.io/wasselnl77-hash/puzzleos:latest`.
- every other desktop: from Universal Blue's signed `base-main`, plus PuzzleOS's own tools copied out of the signed PuzzleOS
  image (`COPY --from`), so there is one source for them.
- Both are pulled under `/etc/containers/policy.json`: without a valid signature nothing is built.
- `pzmk` writes a normal `Containerfile` to `/var/lib/puzzle/build/` and a lock file with the digests it used. People who
  outgrow the tool take that file and go on by hand.

## Commands of the first milestone

| Command | Does | Root |
|---|---|---|
| `pzinit` | asks the choices, recommended one first, and writes the recipe | yes |
| `pzls` | lists pieces: name, summary, measured memory, whether it is in the recipe | no |
| `pzcat NAME` | everything a piece contains | no |
| `pzadd NAME`, `pzrm NAME` | change the recipe; says what a piece needs or fights with | yes |
| `pzdump` | the recipe and what it leads to (packages, services, base) | no |
| `pzmk` | shows the plan, asks, builds the image | yes |
| `pzsw` | makes the built image the next system (`bootc switch`), after `pzmk` passed | yes |
| `pzup` | builds again if a newer base exists, and stages it; a timer can do this | yes |
| `pzback` | returns to the official `latest` with the signature check | yes |

Read-only commands take `--json`. Errors say what is wrong in plain words here; the cryptic style belongs to the last steps
of `puzzle install` and to `pry`.

## Rules that must hold

- The running system is never changed before `pzsw`, and `pzsw` keeps the running version in the boot menu.
- `pzmk` checks the built image before it calls it good: it boots a desktop or a login, has the kernel, SELinux labels,
  the signature policy, NetworkManager, and `bootc container lint` passes.
- Not enough disk space is found before the build, not in the middle of it.
- A failed build leaves the last good image in place.
- Updates keep working: a system built from a recipe that nobody rebuilds gets no security fixes. `pzsw` turns on a weekly
  `pzup` timer and says so.

## First pieces

Desktops: `plasma` (Base), `tiny` (labwc with a solid bar on the left in the PuzzleOS look, for weak computers), `niri`.
Shells: `bash`, `zsh`, `fish`. Extras: `gaming`, `dev`, `office`, `put`, `flpkg`, `bluetooth`, `printing`.
Hyprland is not packaged by Fedora, so it is not offered.

## Real choice (user, 2026-12-20: "only tiny and plasma, which sucks")

- **Desktops:** plasma, gnome, cinnamon, cosmic, xfce, sway, niri, tiny, and `none` (text console only). Offered only after it was
  built, started and logged in to in a VM. Each keeps its own look; ours is only for plasma and tiny. PuzzleOS wallpaper where
  that is one setting.
- **Your own programs:** `package NAME` (Fedora) and `flatpak ID` (Flathub) lines in the recipe. Names only, checked against the
  repositories before the build, never options, paths or URLs.
- **More extras:** bluetooth, printing, a terminal, browser and file manager of your choice.
- **Screens:** desktops with one honest line and measured memory; "Anything else?" to type package names, with a search.
- Hyprland is not in Fedora. Third-party repositories are not offered: nobody here could vouch for them.
