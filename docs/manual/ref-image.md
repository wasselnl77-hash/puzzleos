# What is in the image

This page lists what the PuzzleOS system image is made of: the chain of images it builds on, every package PuzzleOS
adds or removes and why, every default it changes, and what is installed from Flathub. Everything here is read from
`Containerfile` and `build_files/build.sh` on the main branch, and checked on a running system where it says so.

The image is `ghcr.io/wasselnl77-hash/puzzleos`. It is a *bootc* image: a normal container image that can also be
started as a whole operating system (see [How the system works](how-it-works.md)).

## The chain

From the bottom up:

1. **Fedora 45.** The packages. The system reports `VERSION_ID=45`.
2. **Fedora Atomic Desktops, KDE edition (Kinoite).** Fedora's own image-based system with KDE Plasma 6. In this base
   (Fedora Remix Atomic Desktops) `os-release` said `ID=fedora-remix`; PuzzleOS changes that (see below).
3. **Universal Blue `kinoite-main`**, `ghcr.io/ublue-os/kinoite-main:latest`. Universal Blue adds video and audio
   codecs, drivers and some helper packages to Fedora. Its images are signed; the policy that checks them is in the
   image.
4. **PuzzleOS Base.** `Containerfile` starts with `FROM ghcr.io/ublue-os/kinoite-main:latest`, copies `system_files/`
   over `/`, and runs `build_files/build.sh`.

`bootc container lint` runs at the end of the build and fails it if the image breaks a rule for bootable images.

A running PuzzleOS 0.5 system has about 1900 packages (RPM) and uses the kernel of Fedora 45. KDE Plasma is version
6.8, and the login screen is Plasma Login Manager (not SDDM). The image of 0.5 downloads as about 3.5 GB (compressed,
128 layers). The layers are cut by `chunkah` so that an update downloads only the layers that changed.

## Packages removed

Removed with `dnf5 remove -y --no-autoremove`, so nothing else is removed with them. The reason is memory. Together
with the other "lean" changes below, idle memory on the HP laptop went from about 1620 MB to 1313 to 1389 MB.

| Package | Why it is gone |
|---|---|
| `tuned`, `tuned-ppd` | Two Python programs, about 80 MB. `power-profiles-daemon` does the same job. |
| `xwaylandvideobridge` | About 39 MB, keeps Xwayland running. Only lets X11 apps see windows in a screen share. |

After the removals, the build checks that none of the three is back. A change of the base image cannot bring them back
unnoticed: the build fails.

## Packages added

Installed with `dnf5 install -y` (up to three tries with fresh metadata, because a mirror sometimes serves a damaged
file).

| Package | Why |
|---|---|
| `kitty` | The terminal pinned in the panel. Konsole stays installed as a fallback. |
| `python3-pyqt6` | Runs the Help Center and the Put window (Qt Quick and QML; no compiler needed). |
| `distrobox` | The containers behind `flpkg`. Podman was already in the image. |
| `btrfs-progs` | Put calls `btrfs subvolume snapshot`. It was already there; it is listed so it stays. |
| `dolphin` | The base ships no file manager, and Put's menus live in Dolphin. |
| `jetbrains-mono-fonts` | The font of kitty. |
| `power-profiles-daemon` | The power mode, in place of `tuned`. Same D-Bus interface, so Quick Settings works. |
| `fastfetch` | System summary with the PuzzleOS logo. |

## Files copied in

All of `system_files/` is copied over `/`. The list, file by file, with the purpose of each, is
[Files, settings and where they live](ref-files.md). In short:

- the look: Look-and-Feel package, Plasma theme, wallpapers, Quick Settings, icons, kitty and fastfetch settings;
- the tools: `flpkg`, Put, `keep-awake`, `pry` with its manual, the Help Center;
- the [pieces](pieces.md) and the `pz` commands that build from them, with the puzzle menu;
- the units and policies for them;
- the signing key and the update policy;
- memory settings.

After copying, `build.sh` makes the scripts executable (the copy can lose the executable bit, and Plasma ignores
Dolphin service menus that are not executable).

## Defaults changed

| What | New value |
|---|---|
| `os-release` | `ID=fedora`, `NAME="PuzzleOS"`, `PRETTY_NAME="PuzzleOS Base N"`, `VARIANT="Base"`, `VARIANT_ID=puzzleos-base`, own URLs |
| Fedora's logo pictures | Replaced with the PuzzleOS logo (`brand-logos.py`). Since 0.5 |
| Plasma look for new users | Look-and-Feel `org.puzzleos.base`, accent `154,79,207`, theme `puzzleos` |
| Login and lock screen | The Facets wallpaper |
| Autostart | KDE Connect daemon and Discover's notifier hidden |
| File search (Baloo) | Names only, no content index (the content index took 215 MB with a big home folder) |
| On-screen keyboard | Off (about 86 MB). Touch devices turn it on in System Settings. |
| Root file system for installs | btrfs |
| Boot | `rhgb quiet` kernel arguments |
| Swap | zram with zstd, size `min(ram, 8192)` MiB, `vm.swappiness=180` |
| Updates | `:latest` accepted only with the PuzzleOS signature |

Each of these is explained in [Files](ref-files.md).

The name of `ID`: the disk image builder only knows Fedora's package sources under `fedora-VERSION`. With
`ID=fedora-remix` the ISO builds failed with `requested repository not found: for distribution "fedora-remix-45"`.
`ID_LIKE="fedora"` stays too.

## Services turned on

`puzzleos-flatpak-preinstall.service`, `podman.socket`, `put-auto.timer`, `put-update.path` and
`power-profiles-daemon.service`. Turned off since 0.8: the base's three update timers. See [Services and
timers](ref-services.md).

## From Flathub

These are installed from Flathub, system-wide, by `puzzleos-flatpak-preinstall.service` at the first start with internet
(branch `stable`):

| App | ID | Why |
|---|---|---|
| Firefox | `org.mozilla.firefox` | a fresh system needs a browser |
| Okular | `org.kde.okular` | PDF, KDE's default |
| Gwenview | `org.kde.gwenview` | pictures, KDE's default |
| Mission Center | `io.missioncenter.MissionCenter` | system monitor; Fedora has no RPM |

A system that already had its first start never gets apps added by an update.

The Flathub remote `flathub` is set up for the system installation. Everything else you install yourself, with
Discover or with `flpkg`.

## What is not in it

- No office suite and no media player. Install them (see [Your first hour](first-hour.md)).
- No NVIDIA driver. The [NVIDIA version](nvidia.md) is this image with one more layer (`Containerfile.nvidia`).
- No Nix. `flpkg` has no Nix source yet.

## Other images in the repository

These are not PuzzleOS Base and never reach an installed system:

| Directory | What it builds |
|---|---|
| `console_files/` | The console installer ISO, from `quay.io/fedora/fedora-bootc:45`. See [puzzle](ref-puzzle.md). |
| `live_files/` | A graphical live ISO on top of the PuzzleOS image. A test tool only. |
| `disk_config/` | Settings for the disk image builder (qcow2 and Anaconda ISO). |

How they are built: [Building the image and the ISOs](build.md).
