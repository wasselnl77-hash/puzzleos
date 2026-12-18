# PuzzleOS plan

## The idea

A Linux system you **put together from pieces**, the way Gentoo users like to build their own system, but **atomic**:
the whole system is one image, updates swap it in one go, and a bad update is undone with one rollback. Newcomers
never have to see a terminal. They boot **PuzzleOS Base**, a finished desktop.

Decided (2026-12-18):
- Name: **PuzzleOS**. Successor of FreeLFS, which is discontinued.
- Base: **Universal Blue** (`ghcr.io/ublue-os/kinoite-main`): Fedora atomic (bootc) with codecs and drivers.
- Desktop of Base: **KDE Plasma**, with a look that is clearly PuzzleOS, not stock Plasma.
- Users can choose other desktops later, as pieces.
- Audience: people who like to build their own system. Base is also for people who just want a working desktop.
- Built on **GitHub Actions**; images go to `ghcr.io/wasselnl77-hash/puzzleos`, ISOs are workflow artifacts.
- flpkg (from FreeLFS) stays as it is for now. It may come back later, either while the image is built or for
  installs into `/usr/local`, as its own repo.

## Phase 1: PuzzleOS Base

1. **Pipeline:** the image builds on every push and every day. The ISO workflow (`build-disk.yml`) makes an install ISO.
2. **Name:** `/usr/lib/os-release` says PuzzleOS Base (done in `build_files/build.sh`; ID stays `fedora`).
3. **The look**, as a Plasma Look-and-Feel package installed as the default for new users:
   - colour scheme, accent and window decoration;
   - panel layout (where the taskbar is, how it looks), wallpaper and icons;
   - login screen (SDDM) and boot splash (Plymouth).
   - Direction to be decided with the user (mockups first).
   - **Done (first version, untested in a VM):** Look-and-Feel package `org.puzzleos.base` (bottom panel 44 px, Menu button
     with logo, pinned Help Center / Discover / Mission Center / kitty, tray, clock with date below), placeholder logo
     (`puzzleos-logo`, grey outline), neutral grey accent, quiet grey wallpaper "PuzzleOS Hills". Each is one file to swap (`branding/hills.svg`
     is the wallpaper source).
   - **Still open:** colour scheme and window decoration of our own, icons, SDDM and Plymouth.
4. **First start:** a welcome screen. (Partly done: the **Help Center** `puzzle-help` is in; it does not start by itself yet.) It covers Flathub apps via Discover, how updates work, and the Base vs. pieces choice.
5. **Signing:** a cosign key pair, with the private key stored as the repository secret `SIGNING_SECRET`. The workflow
   then signs every image; until then images are unsigned.
6. **Test:**
   - in QEMU, from the ISO: install, update, roll back;
   - then on the two laptops (HP 255 G10 AMD, Acer Intel), including wired headphones, the problem FreeLFS never solved.
7. **NVIDIA variant:** `kinoite-nvidia` as a second image, `puzzleos-nvidia`.

Also in Base: Mission Center is installed from Flathub by `puzzleos-flatpak-preinstall.service` on the first online boot
(Fedora has no RPM for it); kitty and the Help Center (PyQt6 + QML, texts in `/usr/share/puzzle-help/content/en`) are in the image.

## Phase 2: pieces and the `puzzle` tool

- A piece is a small directory: a script and/or files that add one thing to the image. Examples:
  - a desktop (GNOME, Cinnamon, Hyprland, Sway);
  - gaming (Steam, gamemode);
  - developer tools;
  - office.
- `puzzle add kde gaming` writes your choice into a file.
- `puzzle build` writes the Containerfile and builds your own image, locally with podman or in your own GitHub fork.
- `puzzle switch` runs `bootc switch` to it.
- The generated Containerfile is a normal file: power users edit it by hand.

## Phase 3: FreeLFS pieces

- FreeLFS apps (Terminal, fledit, flview, Snappel, General Manager, Hardware) built against Fedora's libraries, as pieces.
- flde (the FreeLFS desktop) as an optional desktop piece, if porting flcomp and flpanel is worth it.
- flpkg: see above.

## How the work is done

- The coordinator (Claude Opus) plans, reviews every screenshot, commits and pushes.
- Sonnet agents write the code. opencode with DeepSeek (`opencode/deepseek-v4.1-flash-free`) tests like an outsider.
- Nothing is published as a release without the user's OK.
