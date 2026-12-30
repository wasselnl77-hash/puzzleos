# A tour of the repository

This page walks through the PuzzleOS repository, folder by folder, so you know where to look. The repository is
https://github.com/wasselnl77-hash/puzzleos and everything in it is under the Apache License 2.0 (see
[Contributing](contributing.md)).

PuzzleOS started from Universal Blue's *image-template*, a starting repository for people who make their own system
image. A few files still come from it and are marked below.

## The big picture

The system image is built from three things:

1. `Containerfile`: says which base image to start from and runs the build script.
2. `build_files/build.sh`: the build script. It installs and removes packages and sets defaults.
3. `system_files/`: files that are copied into the image as they are. A file at `system_files/etc/foo` lands at
   `/etc/foo` in the image.

Everything else is for building ISOs, testing, releasing and documentation.

```
Containerfile              the image: base, build script, lint
build_files/               the build script, the signing rule
system_files/              what goes into the image, as /etc, /usr
console_files/             the console installer ISO (puzzle)
live_files/                the graphical live ISO (test tool)
disk_config/               settings of the disk image builder
branding/                  logo and wallpaper sources
tools/                     release, promote, site and doc generators
tests/                     all tests
docs/                      the handbook, the specs, the plan
site/                      the website's own pages
.github/workflows/         what GitHub builds and tests
Justfile, image-template.env   local builds with just and podman
```

## Top level

| File | What it is |
|---|---|
| `Containerfile` | `FROM ghcr.io/ublue-os/kinoite-main:latest`, runs `build_files/build.sh`, then the lint. |
| `Justfile` | Recipes for local builds (`just build`, `just build-qcow2`, ...). From the image-template, extended. |
| `image-template.env` | The image's name, owner, description and default tag (`testing`). The Justfile reads it. |
| `README.md` | The front page on GitHub. |
| `CONTRIBUTING.md`, `SECURITY.md` | Short pointers into this handbook. |
| `CLAUDE.md` | Notes for the AI assistant that helps maintain the project: decisions, state, next steps. |
| `LICENSE`, `NOTICE` | Apache License 2.0 and its notice (who must be credited). |
| `artifacthub-repo.yml` | Template leftover for the ArtifactHub index. It still holds placeholder values. |
| `.gitignore` | Ignores build output and `cosign.key` (so a signing key can never be committed by accident). |

## build_files/

- `build.sh`: copies `system_files/` over `/`, renames the system, removes and installs packages, sets the defaults,
  installs the signature policy, enables services, and then checks the result. See [What is in the image](ref-image.md).
- `coal/`: DAV's helper and the Quick Settings of the small desktops, in Coal, and `get-coal.sh`, which fetches the
  compiler (fixed version and checksum).
- `signing-policy.jq`: the one rule that makes `:latest` need our signature (a `jq` filter applied to
  `/etc/containers/policy.json`).
- `puzzleos-registry.yaml`: tells the tools where the signatures are stored.

## system_files/

The image's own files. See [Files, settings and where they live](ref-files.md) for every file with its purpose. The
shape:

| Path | Content |
|---|---|
| `etc/` | `profile.d` scripts, kitty and fastfetch defaults, zram, autostart, the public signing key. |
| `usr/bin/` | `flpkg`, `put`, `put-gui`, `keep-awake`, `pry`, `puzzle-help`, the `pz...` commands of pieces and puzzles. |
| `usr/lib/put/`, `usr/lib/pry/` | The Python libraries behind Put and pry. |
| `usr/lib/puzzle/pz/` | The Python code behind the `pz` commands and the puzzle screens, and the logo script. |
| `usr/share/puzzle/pieces/` | The pieces: one folder each, with a `piece.toml` and sometimes files and a script. |
| `usr/libexec/` | The root helper of Put and the Flatpak preinstall script. |
| `usr/lib/systemd/` | The units of Put, the preinstall, Keep awake and the puzzles (menu, password sync, weekly update). |
| `usr/lib/bootc/` | Install defaults and kernel arguments. |
| `usr/share/plasma/` | The Look-and-Feel package, the theme, the Quick Settings widget, the animated wallpaper. |
| `usr/share/put/`, `usr/share/puzzle-help/` | The windows of Put and the Help Center (QML and Python). |
| `usr/share/doc/pry/`, `usr/share/man/` | The generated manual of pry. Do not edit by hand. |
| `usr/share/polkit-1/`, `usr/share/kio/` | Put's polkit actions and Dolphin menus. |

`.gitkeep` files keep otherwise empty folders in git.

## console_files/

The console installer ISO: a small text-only system with the `puzzle` program. It is built from Fedora's own minimal
bootc image, not from PuzzleOS. See [puzzle](ref-puzzle.md).

- `Containerfile`, `build.sh`, `iso.yaml`: how the ISO's system is made and its boot menu.
- `usr/bin/puzzle`: the entry point.
- `usr/lib/puzzle/puzzlelib/`: the installer in Python (`cli.py` commands, `tui.py` screens, `engine.py` the plan of
  commands, `disks.py` which disks may be erased, `validate.py` input rules, `wifi.py`, `data.py` the lists,
  `inst.py` the programs for installing by hand, `icodes.py` their diagnostics).
- `usr/share/man/`, `usr/share/doc/puzzle/`: generated pages for those diagnostics. Do not edit by hand.
- The build also copies the `pz` code and pieces from `system_files/`, so the stick has `pzmk` and friends.
- `usr/lib/puzzle/check-image.sh`, `post-install.sh`: the check before erasing, and the set-up of the new system.
- `system_files/`: automatic login and the first screen.

## live_files/

A graphical live ISO: the whole PuzzleOS desktop on a USB stick with the Anaconda installer. It is a test tool of the
maintainers and not the way to install. It never reaches an installed system.

## disk_config/

`disk.toml` and `iso.toml` configure the *bootc image builder*, which turns the image into a virtual machine disk
(qcow2) or an Anaconda ISO.

## branding/

The sources of the look, not part of the image:

- `sleepy.py`: draws the logo, "the sleepy one": a puzzle piece with one tired eye, in four styles.
- `logo.svg`, `logo-dark.svg`: the main style, inked by hand, with and without a light edge.
- `woodcut.svg`: the same piece in one colour.
- `facets.py`: makes the low-poly wallpaper `facets.svg` from a few numbers. The PNG in
  `system_files/usr/share/wallpapers/` is rendered from it.

## tools/

| File | Job |
|---|---|
| `release.sh` | Signs a tested image on the maintainer's computer ([Releasing](releasing.md)). |
| `promote.sh` | Runs on GitHub (and in a test): checks the signature and moves `latest`. |
| `gen-pry-docs.py` | Writes pry's manual pages from the program's own list of codes. `--check` finds drift. |
| `gen-install-docs.py` | The same for the diagnostics of the installation by hand. |
| `compile-shaders.sh` | Compiles the animated wallpaper's shaders to `.qsb` files after you edit them. |
| `build-site.py` | Builds the website from `site/` and `docs/manual/`. Stops on a link that leads nowhere. |

## tests/

One folder per part: `flpkg`, `put`, `pry`, `pieces`, `install`, `keep-awake`, `preinstall`, `signing`, `pkg-hint`,
`quicksettings`, `docs`. What they cover and how to run them: [Testing](testing.md).

## docs/

- `manual/`: this handbook. `STYLE.md` has the rules, `pages.txt` the list of pages in order.
- `INSTALL-SPEC.md`: the design of the installer, including parts that are not built (such as the AI install).
- `PIECES-SPEC.md`, `MENU-SPEC.md`: the design of pieces and of the puzzle menu.
- `PRY-SPEC.md`: the design of pry. The handbook page is [pry](pry.md).
- `PLAN.md`: the phases of the project.

The specs are design notes, not documentation. Where they differ from the handbook or the code, they are out of date.

## site/

The pages of the website that are not part of the handbook: the home page and the download page, with a style and a
template. `tools/build-site.py` joins them with the handbook. Publishing is not done by a workflow in this repository
yet.

## .github/workflows/

| Workflow | When it runs | What it does |
|---|---|---|
| `build.yml` | every push to main, every day, by hand | Builds the image and pushes it as `testing`. |
| `tests.yml` | every push and pull request | Runs the tests that need no PuzzleOS system. |
| `promote.yml` | started by `tools/release.sh` | Checks the signature and makes the build `latest`. |
| `build-console.yml` | by hand | Builds the console ISO. |
| `build-live.yml` | by hand | Builds the graphical live ISO. |
| `build-disk.yml` | by hand | Builds a qcow2 disk and an Anaconda ISO from `latest`. |

`dependabot.yml` and `renovate.json5` keep the pinned versions of the workflow steps up to date. Details of the
workflows: [Building the image and the ISOs](build.md).

## Where to start reading

- Want to know how a command works? Its script is in `system_files/usr/bin/`, its logic in `system_files/usr/lib/`.
- Want to change the look? `system_files/usr/share/plasma/` and `branding/`.
- Want to add a package? `build_files/build.sh`.
- Want to add or change a piece? `system_files/usr/share/puzzle/pieces/` and
  [the reference](ref-pieces.md).
- Want to make your own version? [Make your own version](make-your-own.md).
