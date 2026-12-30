# Files, settings and where they live

This page lists every file that PuzzleOS adds to its base image or changes in it, what it is for, and how you
override it. The services are on [Services and timers](ref-services.md), the packages on
[What is in the image](ref-image.md).

## How the file system is divided

| Place | Behaviour |
|---|---|
| `/usr` | Read-only. Part of the signed image. An update replaces it as a whole. |
| `/etc` | Writable. Starts as a copy of the image's `/etc`. Your changes stay. |
| `/var` | Writable. An update never touches it. Logs, caches, Flatpak, containers, your homes. |
| `/var/home/USER` | Your home folder (`/home` is a link to it). Its own btrfs subvolume, so Put can snapshot it. |

- You cannot change `/usr`. `pry` can open it (see [pry](pry.md)).
- On an update, ostree compares three versions of `/etc`: the old image's, the new image's and yours. A file you
  did not change follows the new image. A file you changed keeps your version, even if the new image changed it too.
  To see what you changed, run `sudo ostree admin config-diff`.
- Your home folder survives updates and rollbacks.

The rule of thumb for settings: **a file in `/etc` or `/usr` is a default for everybody. The same setting in your home
folder (usually below `~/.config`) wins for you and survives everything.** Put your own changes in your home folder.

## Identity and signatures

### /usr/lib/os-release

Changed from the base. `ID=fedora`, `NAME="PuzzleOS"`, `PRETTY_NAME="PuzzleOS Base N"` (N is the Fedora version),
`HOME_URL`, `BUG_REPORT_URL`, `VARIANT="Base"`, `VARIANT_ID=puzzleos-base`, `ID_LIKE="fedora"`.

- Not meant to be changed.
- `ID` stays `fedora` because the ISO builder only knows Fedora's package sources under that name.

### /etc/pki/containers/puzzleos.pub

The public half of the PuzzleOS signing key (cosign). Replace it only in your own image (see
[Make your own version](make-your-own.md)).

### /etc/containers/policy.json

The base's policy plus one rule: `ghcr.io/wasselnl77-hash/puzzleos:latest` needs a `sigstoreSigned` signature made
with the key above. Other tags, such as `testing`, follow the base rules.

- It is a file in `/etc`, so your changes stay. Weakening it removes the protection.

### /etc/containers/registries.d/puzzleos.yaml

Says that the signatures of `ghcr.io/wasselnl77-hash/puzzleos` are stored next to the image in the registry
(`use-sigstore-attachments: true`).

## Install and boot defaults

- `/usr/lib/bootc/install/00-puzzleos.toml`: `[install.filesystem.root] type = "btrfs"`. The root file system for
  `bootc install` and for the disk image builder. The base declares none.
- `/usr/lib/bootc/kargs.d/10-puzzleos.toml`: the kernel arguments `rhgb` and `quiet`: the boot splash instead of
  scrolling text, and a proper window for a disk passphrase. Press Esc to see the messages.

To change kernel arguments on an installed system, use `rpm-ostree kargs` (see its manual). Do not edit these files.

## Memory

- `/etc/systemd/zram-generator.conf`: one zram device `zram0`, size `min(ram, 8192)` (MiB), compression `zstd`. The
  base uses lzo-rle. Edit the file; your version survives updates.
- `/usr/lib/sysctl.d/70-puzzleos-zram.conf`: `vm.swappiness = 180` and `vm.page-cluster = 0`. To change, add
  `/etc/sysctl.d/99-mine.conf` with your own values; later files win.

See [Memory, swap and battery](memory-and-battery.md).

## The desktop look

All of these are read-only parts of the image, below `/usr/share`. They are defaults for new users.

- `plasma/look-and-feel/org.puzzleos.base/`: the Plasma Look-and-Feel package "PuzzleOS Base". `contents/defaults`
  sets the Breeze widget style, the `BreezeDark` colours, accent `154,79,207`, `breeze-dark` icons, the Plasma theme
  `puzzleos`, the wallpaper `PuzzleOS-Facets`, the Breeze cursors, window decoration and splash.
  `contents/layouts/org.kde.plasma.desktop-layout.js` builds the panel (below).
- `plasma/desktoptheme/puzzleos/`: the Plasma theme `puzzleos`: Breeze Dark colours with a flat, solid panel without
  outline or shadow.
- `wallpapers/PuzzleOS-Facets/`: the wallpaper, a 3840 by 2160 picture. The login and lock screens use it too.
- `plasma/wallpapers/org.puzzleos.facets.animated/`: the animated version (GPU shaders `facets.frag` and `ids.frag`
  with compiled `.qsb` files). Off by default. Settings: seconds per loop (90) and pause while a window covers it (on).
- `plasma/plasmoids/org.puzzleos.quicksettings/`: the Quick Settings panel widget (QML). Settings: open on hover
  (off) and own animation (off).
- `icons/hicolor/scalable/apps/`: `puzzleos-menu.svg` (menu button), `puzzleos-logo.svg`,
  `puzzleos.svg` (app icon), `put.svg`,
  `puzzle-help.svg`. `16x16` to `48x48` hold `puzzleos-logo.png` and `puzzleos.png`, the pixel drawing for small sizes;
  `symbolic/apps/puzzleos-logo-symbolic.svg` is the one-colour version.
- `plasma/look-and-feel/org.puzzleos.base/contents/splash/`: the loading screen after the login.
- `puzzleos/fastfetch-logo.txt`: the ASCII logo used by fastfetch.

**The panel.** The layout script builds one solid panel, 56 pixels wide, on the left edge. From top to bottom: Quick
Settings, a spacer, the pinned apps (Help Center, Firefox, Discover, Mission Center,
kitty), a spacer, the system tray with
only the network icon visible, the clock (time only), and the menu button with the logo. The script runs **once for a
new user**. An existing user keeps their own panel, and you can change yours freely. One
exception: `plasma/shells/org.kde.plasma.desktop/contents/updates/puzzleos_09_menu.js` brings the outline menu icon and
the wider panel of 0.9 to older accounts, once, and only where the old defaults are untouched.

### System-wide defaults written by the image build

These were written with `kwriteconfig6` while the image was built. A file of the same name in your `~/.config`
overrides them.

- `/etc/xdg/kdeglobals`: `[KDE] LookAndFeelPackage=org.puzzleos.base` and `[General] AccentColor=154,79,207`.
- `/etc/xdg/plasmarc`: `[Theme] name=puzzleos`.
- `/etc/xdg/kscreenlockerrc`: the lock screen wallpaper (`Image` and `PreviewImage`) is the Facets wallpaper.
- `/etc/xdg/baloofilerc`: `only basic indexing=true`. File search by names only, not by contents.
- `/usr/share/kde-settings/kde-profile/default/xdg/kwinrc`: `[Wayland] VirtualKeyboardEnabled=false`, and the
  `InputMethod` line removed.
- `/usr/lib/plasmalogin/defaults.conf`: the login screen wallpaper (`Image` and `PreviewImage`) is the Facets
  wallpaper. Plasma Login Manager also reads `/etc/plasmalogin.conf` and `/etc/plasmalogin.conf.d/`. Overriding there
  is not tested.
- `/etc/xdg/autostart/org.kde.kdeconnect.daemon.desktop` and `org.kde.discover.notifier.desktop`: `Hidden=true`. They
  are not started at login. To start one again, copy it to `~/.config/autostart/` without that line.

## Shell and terminal

### /etc/xdg/kitty/kitty.conf

The kitty look: JetBrains Mono 11, a window of 100 by 30 characters, a beam cursor, tabs at the top in powerline
style, Breeze-dark greys with the purple accent.

- `~/.config/kitty/kitty.conf` **replaces** this file completely. To start from it:
  `cp /etc/xdg/kitty/kitty.conf ~/.config/kitty/`.

### /etc/xdg/fastfetch/config.jsonc

What fastfetch shows, and the logo. It includes a line "open: /usr is writable" while the system is pried open.

- `~/.config/fastfetch/config.jsonc` replaces it.

### /etc/profile.d/puzzleos-pkg-hint.sh

In an interactive shell, `dnf`, `dnf5`, `yum`, `apt`, `apt-get`, `pacman` and `zypper` (also after `sudo`) print how to
use `flpkg` and Discover instead, and return 1, when they would change the system. Read-only `dnf` commands
(`search`, `info`, `list` and others) run normally.

- It is a file in `/etc`. To run the real program once, put `command` in front, for example `command dnf5 install ...`.
  On the read-only system it fails anyway.

### /etc/profile.d/puzzleos-pry.sh

In a new interactive terminal, one line on standard error while `/usr` is writable:
`pry: /usr is writable (LEVEL). This system is not what the image says it is.` It is silent otherwise. It is a
warning, not meant to be removed.

## Commands and apps

- `/usr/bin/flpkg`: the software command ([flpkg](ref-flpkg.md)).
- `/usr/bin/put`, `/usr/lib/put/putlib.py`, `/usr/libexec/put/put-helper`: Put ([put](ref-put.md)).
- `/usr/bin/put-gui`, `/usr/share/put/main.qml`, `/usr/share/put/put-gui.py`: the Put window.
- `/usr/share/applications/put.desktop`: the **Put** menu entry.
- `/usr/share/kio/servicemenus/put.desktop` and `put-folder.desktop`: Dolphin's "Older versions..." on files and
  "Show deleted files here" on folders.
- `/usr/share/polkit-1/actions/org.puzzleos.put.policy`: Put's polkit actions.
- `/usr/bin/unstick`, `/usr/lib/unstick/`, `/usr/libexec/unstick/unstick-helper`: Unstick ([Unstick](unstick.md)),
  with `/usr/share/man/man1/unstick.1`, `/usr/share/applications/org.puzzleos.unstick.desktop` (menu entry and
  Meta+Ctrl+Backspace), `/usr/share/polkit-1/actions/org.puzzleos.unstick.policy`,
  `/etc/xdg/autostart/unstick-notice.desktop` and `/etc/profile.d/puzzleos-unstick.sh` (the notices).
- `/usr/lib/flshbos/`: [the spare piece](spare-piece.md). `payload/` holds its kernel (the image's own), its
  initramfs and `version.json`; the other files are its code and `sparehost.py`, which copies it to `/boot`.
- `/usr/bin/keep-awake`, `/usr/share/applications/keep-awake.desktop`: Keep awake ([keep-awake](ref-keep-awake.md)).
- `/usr/bin/pry`, `/usr/lib/pry/prylib.py`: pry ([pry](pry.md)).
- `/usr/share/man/man8/pry.8`, `/usr/share/man/man7/pry-*.7` and `/usr/share/doc/pry/*.md`: the manual pages of pry
  and their Markdown copies. 23 pages: the overview, the gates, the list of diagnostics and one page for each of the
  20 codes.
- `/usr/bin/puzzle-help`, `/usr/share/puzzle-help/`, `/usr/share/applications/puzzle-help.desktop`: the Help Center
  app (PyQt6 and QML). Its texts are in `/usr/share/puzzle-help/content/en/`; `content/de/` has the German pages
  (new in 0.6).
  Pages named `NAME-other.md` are shown instead of `NAME.md` on desktops other than Plasma.
- `/usr/bin/puzzle-welcome`, `/usr/share/puzzle-welcome/`: [Welcome](welcome.md). Its menu entry is
  `/usr/share/applications/org.puzzleos.welcome.desktop`, its start at the first login
  `/etc/xdg/autostart/org.puzzleos.welcome.desktop` (both links to `entries/` in its folder).
- `/usr/bin/puzzle-look`, `/usr/lib/puzzle/look/`: the PuzzleOS look ([Welcome](welcome.md)). `themes.py` makes the
  themes `PuzzleOS` and `PuzzleOS-Light` (`/usr/share/themes/`, `/usr/share/icons/`) when a puzzle with the
  piece `look` is built; Base does not have them.
- `/usr/bin/puzzle-winopen`: the question before a Windows program runs
  ([Windows programs](windows-programs.md)), with `/usr/share/applications/org.puzzleos.winopen.desktop` and
  `/etc/xdg/mimeapps.list`, which makes it the default for `.exe`, `.msi` and `.lnk` files. New in 0.6.
- `/etc/binfmt.d/wine.conf`: only a comment. It hides Wine's rule that would run a `.exe` file directly, should Wine's
  `wine-systemd` package ever be in your system. Delete it if you want that.
- Translations (new in 0.6): `/usr/lib/puzzle/pzl10n.py` reads them, `/usr/share/puzzleos/po/de.po` is the
  German source, and the image build compiles it to `/usr/share/puzzleos/locale/de/LC_MESSAGES/puzzleos.mo`, with
  copies for the two Plasma parts under `/usr/share/locale/de/LC_MESSAGES/`. The language is the one of the system
  (`LANG`, or `/etc/locale.conf` when `pzui` is started without one). Where a translation is missing, the English text
  shows.
- `/usr/libexec/puzzle-dav`, `/usr/share/plasma/plasmoids/org.puzzleos.dav/`: the [music bars](dav.md),
  off until switched on. Since 0.9 the helper is written in Coal (`build_files/coal/dav.coal`).
- `/usr/lib/puzzle/quick/puzzle-quick`: the
  [Quick Settings of tiny, sway and niri](quick-settings.md#on-tiny-sway-and-niri), also in Coal. New in 0.9. Plasma
  does not use it.
- `/usr/libexec/puzzleos-flatpak-preinstall`: the script behind the Flatpak install at the first start.
- `/usr/share/flatpak/preinstall.d/puzzleos.preinstall`: the Flatpak apps a new system gets:
  Firefox, Okular, Gwenview and Mission Center, branch `stable`.
- `/usr/lib/tmpfiles.d/puzzleos-flatpak-exports.conf`: makes the folders for Flatpak's menu entries and icons at boot,
  so icons of apps that arrive later are found without logging out.
- `org.kde.khelpcenter.desktop` gets `NoDisplay=true` (`build_files/kde-help.sh`): KDE's Help Center is not listed in
  the menu, so that only ours is. It is still installed and still opens `help:` links and F1.
- `/usr/lib/systemd/user/grub-boot-success.timer.d/50-puzzleos.conf`: keeps Fedora's `grub-boot-success.timer` off
  ([Services and timers](ref-services.md)).

## Units

`/usr/lib/systemd/system/put-auto.timer`, `put-auto.service`, `put-update.path`, `put-update.service`,
`puzzleos-flatpak-preinstall.service`, `unstick-boot.service`, `unstick-ok.timer` and `.service`,
`unstick-held.path` and `.service`, `unstick.target`, `unstick-screen.service`,
`/usr/lib/systemd/user/unstick-session.service`, `/usr/lib/systemd/user/puzzleos-keep-awake.service` and
`/etc/xdg/autostart/puzzleos-keep-awake-reset.desktop`, `/etc/xdg/autostart/puzzle-changes-notice.desktop`.
All are described on [Services and timers](ref-services.md).

## What PuzzleOS writes outside the image

| Path | Written by |
|---|---|
| `/var/home/.put/` | Put: the snapshots. |
| `~/.local/state/unstick/`, `/var/lib/unstick/` | Unstick: working sessions, replaced files, the start counter. |
| `/boot/grub2/custom.cfg`, marked blocks | The boot entry of the spare piece (or of Unstick) and the count of failed starts. |
| `/boot/flshbos/BUILT/` | The spare piece: `vmlinuz`, `initramfs.img`, `version.json`. About 50 MB, twice that between an update and the next good start. |
| `/var/lib/unstick/spare.json` | Why the spare piece was not copied, if it was not. |
| `~/.local/state/puzzleos/` | Welcome: `welcome-DESKTOP` (it was shown). `puzzle-look`: `look-DESKTOP.json`, the old settings. |
| `~/.config/gtk-4.0/gtk.css`, Cinnamon applet settings, `~/.config/xfce4/panel/docklike-102.rc` | `puzzle-look`, undone by `puzzle-look undo`. |
| `~/.local/state/put/restores.jsonl` | `put back` and `put undo`: the log of put-backs. |
| `~/.local/state/flpkg/` | `flpkg`: what it installed. |
| `~/.local/bin/`, `~/.local/share/applications/` | `flpkg`, through Distrobox: commands and menu entries. |
| `~/.local/share/containers/` | Podman: the boxes and their images. |
| `~/.local/state/puzzleos/changes.json`, `~/.config/puzzleos/changes-notice-off` | [`puzzle changes`](ref-changes.md): the notice after an update (new in 0.6). |
| `~/.local/state/puzzleos-keep-awake-lid.json` | `keep-awake`: the lid settings from before. |
| `~/.config/powerdevilrc` | `keep-awake`, temporarily: `LidAction` of three power profiles. |
| `/var/lib/puzzleos/flatpak-preinstall.sha` | The preinstall script: the first apps were installed (when). |
| `/var/lib/pry/` | `pry`: `arm.json`, `nonces.json`, and the marker `tainted` while the system is open. |
| `/var/log/pry.log` | `pry`: one line per command. |

## What survives what

| | Update | Rollback | Reinstall |
|---|---|---|---|
| `/usr` (the system) | replaced | the old one comes back | replaced |
| your changes in `/etc` | kept (merged) | the old deployment's `/etc` is used | lost |
| `/var`, Flatpak apps, boxes | kept | kept | lost |
| your home folder | kept | kept | lost |
| `pry` hotfix changes | dropped by the update | the old `/usr` is untouched | lost |
| `pry` loose changes | until the restart | until the restart | lost |

"Reinstall" means the console installer: it erases the whole disk. Details of updates and going back:
[Updates and going back](updates.md).
