# Testing

This page lists every test suite in `tests/`: what it covers, how to run it, what it needs (a plain computer, a real
PuzzleOS session, a virtual machine) and what it does not prove. The rule behind all of them: **every check must be able
to fail.** For most suites a second script (a *negative control*) breaks the program one rule at a time and demands
that the tests then fail.

## Where tests run

| Level | What it means | Suites |
|---|---|---|
| Mock | Anywhere with bash and Python. No root, no network. Fake programs. | flpkg, Put, pry, installer, hint, docs |
| Real session | A running PuzzleOS (KDE Plasma) session. Changes real settings for a moment. | keep-awake |
| Container tools | Needs `podman`, `cosign`, `skopeo`, `jq`. Starts a throwaway registry on your computer. | signing |
| Virtual machine | Makes loop devices and file systems. Run only in a VM, as root. | Put on real btrfs |
| By eye | Renders pictures to look at. | Quick Settings |

GitHub runs the mock level on every push (`tests.yml`, see [Building](build.md)). The other levels run only when a
person runs them.

## Run everything that needs nothing special

From the repository root:

```
bash tests/flpkg/test-flpkg.sh
bash tests/pkg-hint/test-pkg-hint.sh
bash tests/put/test-put.sh
python3 tests/pry/test-pry.py
python3 tests/pry/test-fork.py
python3 tools/gen-pry-docs.py --check
python3 -W ignore tests/install/test_install.py
bash tests/install/negative-control.sh
python3 tests/docs/check-docs.py
```

Each prints one line per check and ends with PASS or a count. A non-zero exit code means a failure.
`tests/install/run.sh`
runs the installer's tests, its negative control and a syntax check of its scripts in one go.

## The suites

### flpkg: `tests/flpkg/test-flpkg.sh`

- **How:** `bash tests/flpkg/test-flpkg.sh`. Another copy of the script can be tested with `FLPKG_UNDER_TEST=PATH`.
- **Needs:** bash. Fake `flatpak` and `distrobox` programs log every call.
- **Covers:** help and errors, `--from=nix`, an unknown source, install from Flathub per user, the search order, the
  question when two sources have the name, the preselection, the container question (no, yes, `--yes`), the three boxes
  and their images, the Fedora version fallback, recording what was installed, remove by recorded source, system-wide
  Flatpaks, upgrade of both installations, list, and the live-session warning in all four forms.
- **Result when run for this handbook:** 29 checks, all pass.
- **Does not prove:** that real Flathub, Distrobox or the three container images behave as the fakes do. `flpkg` has
  been tried on a real laptop in part only.

### Package hint: `tests/pkg-hint/test-pkg-hint.sh`

- **Covers:** `/etc/profile.d/puzzleos-pkg-hint.sh`: `sudo dnf install` and the others are blocked, the hint names the
  packages, read-only `dnf` commands and other `sudo` commands run the real program. `command` is replaced by a fake, so
  no real `dnf` or `sudo` runs.
- **Result:** PASS.

### First apps: `tests/preinstall/test-preinstall.sh`

- **Covers:** the apps are installed once on a new system, tried again after a failure, and never added to a system in
  use.
- **How:** `bash tests/preinstall/test-preinstall.sh`. Uses a fake `flatpak`.

### Put: `tests/put/test-put.sh` (mock) and `tests/put/negative-control.sh`

- **How:** `bash tests/put/test-put.sh`.
- **Needs:** Python 3. `PUT_MOCK=DIR` makes plain folders play the btrfs subvolume and its snapshots, so no root and no
  btrfs.
- **Covers:** snapshot numbering (never reused), the pruning rules (24 hourly, 7 daily, 4 weekly, pinned, newest,
  update snapshots, low space), the prune with real calendar days, put back and undo, changed and deleted, the time
  words, the update snapshot, argument validation of the helper, the JSON and status output, and static checks of the
  files. About 150 checks.
- **Negative control:** 12 mutations (a quota off by one, pinned snapshots can be pruned, the newest can be pruned, put
  back may overwrite, numbers are reused, `yesterday` means 24 hours ago, and others). Each must make the tests fail.
- **Result when run for this handbook, on the PuzzleOS laptop:** 149 pass, **1 fails**: "pkexec: a snap goes to the real
  path and fails here, the mock stays untouched". The test assumes that the real Put path is unusable on the machine
  that runs it, as on a GitHub runner. On PuzzleOS, `/var/home/.put` exists, so the helper gets as far as the lock file
  and stops with a permission error (an `OSError`, where the test waits for a refusal). The program behaves correctly
  (it
  does not take a snapshot as a normal user); the test is wrong for this machine. Because of it, the negative control
  also says "unbroken copy: FAIL (control is meaningless)" on PuzzleOS. On a GitHub runner both pass.
- **Does not prove:** anything about real btrfs, `pkexec` or the window. See the next suite.

### Leaving folders out: `tests/put/test-skip.py`

- **How:** `python3 tests/put/test-skip.py`, also run by `bash tests/put/test-put.sh`. With
  `PUT_BTRFS_DIR=DIR` (a folder on btrfs, no root) it runs a second time with real subvolumes, reflinks and snapshots,
  only with files it makes in DIR.
- **Covers:** `put skip` and `put unskip`: everything about the files is the same afterwards, every refusal, a program
  killed or failing at each step, writes by others during the copy and the switch, a bad copy, and what the other
  commands say afterwards. The negative control breaks these rules too (with `PUT_BTRFS_DIR`, two more).
- **Does not prove:** Put's read-only snapshots (the test takes writable ones, which it can remove again), a full disk,
  files of another user (both faked), a real power cut, or Dolphin.

### Menu entry and boot timer: `tests/desktop/test-desktop.sh`

- **How:** `bash tests/desktop/test-desktop.sh`. Plain files, no root.
- **Covers:** KDE's Help Center entry is hidden at build time and ours is not, and the `grub-boot-success` timer is
  switched off on image-based systems.
- **Does not prove:** what the menu shows or what systemd does on an installed system.

### Put on real btrfs: `tests/put/vm-btrfs.sh`

- **How:** as root, in a virtual machine only: `sudo PUT_VM_TEST=yes bash tests/put/vm-btrfs.sh`. It refuses to run
  outside a VM unless `PUT_FORCE=yes`.
- **Needs:** `mkfs.btrfs`, `btrfs`, `losetup`, `mkfs.ext4`, `runuser`, Python 3, root.
- **What it does:** copies Put's code, points the copy at a throwaway btrfs on a loop file (not at `/var/home`), and
  drives the root helper directly. At the end it prints what to check by hand for `pkexec` and polkit.
- **Status:** the script itself has not been run. Put on a real btrfs home folder was seen working on one laptop (hourly
  snapshots, manual snapshots, `put list`). Not tested: the polkit prompts, the Dolphin menus, the window, the
  free-space
  numbers after deleting snapshots.

### pry fork: `tests/pry/test-fork.py`

- **How:** `python3 tests/pry/test-fork.py`. A made-up overlay, made-up package databases, recorded `pz` commands. The
  build script then runs for real on a made-up root.
- **Covers:** which packages and files are taken, the notes, both new gates, a failed build, a fork of a fork.
- **In a virtual machine:** see [pry](pry.md#keep-it-fork).

### pry: `tests/pry/test-pry.py` and `tests/pry/negative-control.sh`

- **How:** `python3 tests/pry/test-pry.py`. `UPDATE_GOLDEN=1` rewrites the golden files.
- **Needs:** Python 3. `PRY_MOCK=DIR` plays the file system and the machine (clock, deployments, Put, power, users);
  every
  state-changing command is only recorded.
- **Covers:** every gate passing and failing, the order of the gates and the "not evaluated" counts, the hardening for
  root (environment, paths, refusing test hooks), nonces, the parsing of the overlay for `diff` with whiteouts, `--json`
  everywhere, full success with the marker, the log and `reset`, and that the documentation is complete both ways and
  generated from one source. 11 golden diagnostics in `tests/pry/golden/` are compared character by character.
- **Result when run for this handbook:** 163 checks, all pass.
- **Negative control:** 35 mutations, each must make the tests fail. It takes about 8 minutes. Run for this handbook:
  all 35 caught.
- **Does not prove:** how `bootc` and `ostree` behave on a real system. That was seen in a virtual machine (all gates,
  `loose`, `diff`, `hotfix` after `loose`, `reset`, with restarts), not on a laptop.
- **Documentation:** `python3 tools/gen-pry-docs.py --check` fails if a committed manual page differs from what the
  program would generate, or if a code has no page.

### Installer: `tests/install/run.sh`, `test_install.py`, `negative-control.sh`

- **How:** `bash tests/install/run.sh` (everything below), or `python3 -W ignore tests/install/test_install.py`.
- **Needs:** Python 3. No disk is touched.
- **Covers:** the exact list of commands the install makes, NVMe partition names, encryption, the signature rule for
  the official image only, a custom image updating from itself, the image stored on the new disk and not in RAM, the
  home subvolume, the skipped first-run wizard, that every placeholder is resolved, that a password never appears in
  a command line or in the environment or in the log, the keyboard being asked before every password, that nothing is
  erased if the image cannot be installed, the disk filter and its reasons for refusing, the input rules for user and
  computer names and passwords, every keyboard and language entry, parsing of Wi-Fi lists, and the policy check.
- **Result when run for this handbook:** 38 tests, all pass.
- **Negative control:** 35 mutations, each must make the tests fail. Run for this handbook: all 35 caught
  (`tests/install/run.sh`: ALL OK).
- **Does not prove:** a real install. The install was run in a virtual machine (with Secure Boot and with encryption),
  not on a physical disk, and Wi-Fi was never tested.

### Install by hand: `test_manual.py`, `negative-control-manual.sh`

- **How:** `python3 -B -W ignore tests/install/test_manual.py` and `bash tests/install/negative-control-manual.sh`
  (both also run by `tests/install/run.sh`).
- **Needs:** Python 3. A fake machine answers `findmnt`, `blkid`, `efibootmgr`, `cryptsetup` and `podman`. No disk is
  touched.
- **Covers:** every diagnostic with a case that raises it and a case that does not, the key fingerprint, the
  kernel command line checks, `pzarg` rewriting only the `options` line, the checks of `pzck` (boot entry, firmware
  entry in both spellings of `efibootmgr`, accounts, sudoers, fstab, Put's subvolume), the 5 minute window and the
  changed-state check of `pzseal`, release of the disk before `gg.`, what `pzdd` refuses and the exact `bootc` command,
  what it writes into the new system, `pzroot` mounting in a private namespace and unmounting in reverse order,
  `lsdk` and `wlctl` against fake tools, and that every code has a man page and a Markdown page.
- **Result when run for this handbook:** 73 tests, all pass. Negative control: every mutation caught
  (`tests/install/negative-control-manual.sh`).
- **Also:** the pieces tests (`tests/pieces/test_pieces.py`) check the disk rule of `pzmk` on the console.

### Install manual: `test_hell.py`, `negative-control-hell.sh`

- **How:** `python3 -B -W ignore tests/install/test_hell.py` and `bash tests/install/negative-control-hell.sh` (both
  also run by `tests/install/run.sh`).
- **Needs:** Python 3. The same fake machine. No disk and no network is touched.
- **Covers:** the mode (the policy swapped for one that rejects everything and put back, never a written one for
  `puzzle install base`, NetworkManager stopped and started), every refusal, each new diagnostic of `pzck` and that it
  writes nothing, the changed-state check of `pzseal`, and `pzup` from a Containerfile: what it pulls, when it
  rebuilds, that a failed build, pull or check changes nothing, and that a file others may write is refused.
- **Result when run for this handbook:** 61 tests, all pass. Negative control: all 76 mutations caught.
- **Does not prove:** that `podman`, `bootc` and SELinux behave as the fake ones do. That is the virtual machine run.

#### The virtual machine run

An install by hand was done in a virtual machine (Secure Boot on, an encrypted disk, the `tiny` desktop, a 60 GB
disk, 2 GB of memory), with the commands of [Install by hand](install-by-hand.md), on the old console image with the new
programs copied in over HTTP. What happened:

- `pzmk` built the image on the disk (about 19 GB of downloads and layers).
- `pzdd` installed it with `bootc`; `pzck` listed `I0104`, `I0217`, `I0331` before the fixes and passed after them.
- `pzseal` after more than 5 minutes refused with `I0490`; a new `pzck` and `pzseal` ended with `gg.` and the disk was
  closed.
- The system started with Secure Boot, asked for the disk passphrase, the user logged in, `sudo` worked for a member of
  `wheel`, `bootc status` showed the local image with the signature policy and `bootc upgrade --check` said no changes.
- The test also found that a boot entry file written by hand is not kept by ostree, and that a new deployment keeps the
  kernel arguments of the booted entry.
- Not tested: the new console image itself (it needs a build on GitHub from a pushed commit), Wi-Fi with `wlctl`, real
  hardware, a desktop other than `tiny`, an unencrypted disk, and a real update after the install.

#### The manual mode in a virtual machine

Run on 2026-12-24 and 25: the released console image, with the new files copied into the running system over the
network, on a 60 GB disk with encryption and Secure Boot, typing the commands of [Install manual](install-manual.md).
The released PuzzleOS image has no tools for this yet, so the build folder carried the new ones as `overlay/`.

- The mode rejected every image, stopped NetworkManager, and `pzinit` and `pzmk` answered `I0100` and `I0102`. A cable
  set up by hand (DHCP, then a static address) worked, the signed images were pulled under a policy written by hand, and
  `puzzle install` brought the console's policy and NetworkManager back.
- The hand-written `Containerfile` built the `tiny` desktop and `bootc` installed it. `setfiles -n` listed wrong labels
  on the copied `/etc/puzzle/hand`, on `/var/home` and on the image store, so step 12 is needed.
- `pzck` listed `I0331`, `I0354` and `I0502` for three things broken on purpose, then `pzck: 0 diagnostics` and `gg.`.
- The system started with Secure Boot, asked for the disk passphrase, the user logged in, `sudo` and `bootc status`
  worked, SELinux was enforcing.
- In the installed system `pzup` built from the changed `/etc/puzzle/hand/Containerfile`, passed its five checks and
  staged the result, and that system started. A second `pzup` started meanwhile did nothing. A first try failed on a
  Fedora mirror, and the running system stayed as it was.
- The run found mistakes in the handbook, now corrected: the names `D` and `V` were not handed to the shell of step 10,
  a shell left in the build folder made `pzseal` fail with `I0495`, and without `--layers=false` the build took more
  than half an hour for its first lines.
- Not tested: Wi-Fi, real hardware, a desktop other than `tiny`.

Run again on 2026-12-27 with the released 0.7 stick, this time by a person (the maker of PuzzleOS) with this handbook,
without encryption, in a virtual machine. It took 2 hours and 27 minutes from `puzzle install manual` to `gg.`. An AI
typed `policy.json`, the `Containerfile`, the names of step 8, step 9 and step 12. The system started, the user logged
in, and `pzup` rebuilt it with two more lines. What went wrong on the way is why this page of the handbook changed in
0.8. The changed commands of steps 8 and 9 are the ones used there; the changed `pzseal` and the keyboard layout of
`tiny` have only run in tests, not in a whole installation.

### Updates: `tests/updates/test_updates.py`

- **How:** `python3 tests/updates/test_updates.py`. Fake programs, no network, no root.
- **Covers:** what counts as new; the size; that looking and the daily look install nothing; one notice, not two; no
  look on a metered connection; the order when installing; the two switches; and that the news take only plain text,
  `https` links and real pictures.
- **In a virtual machine (2026-12-27):** the app, copied into an installed 0.6, found 0.7, downloaded 407 MB, went on
  without its window, and the restart led into 0.7 with the old version still in the menu and a Put snapshot before
  it. An app from Flathub went from 1.1.0 to 1.2.0. "Stop", both switches, the notice, no internet, and German were
  tried too.
- **From 0.7 to 0.8 (2026-12-27, test version, virtual machine):** the three old timers were on before and off after it,
  the daily look was on, and no service failed that did not fail before. `rpm-ostree` went on downloading after the
  first way of stopping it (`SIGTERM`) and stopped after the one used now (`SIGINT`).
- **A system built from pieces (2026-12-29, test version, virtual machine, `xfce`):** the window on Xfce, "Build again",
  "Install all" and "Stop" (the build really ends; without the password it goes on), then the restart into the new
  system. After it the app said "up to date" and the three timers were off. Two errors came out and are corrected: the
  button **Restart** did nothing on Xfce, and files that are new in a version were missing after the first build.
- **A new installation (2026-12-29, 0.8 test ISO, virtual machine, Secure Boot on):** the guided installer took about 14
  minutes; the three timers were off, the daily look and the idle timer of `flpkg` were on, Welcome opened.
- **A new installation (2026-12-31, 0.9, virtual machine, Secure Boot on):** the guided installer took about 20 minutes.
  The new logo showed at the start, on the loading screen and in the menu, the helper of the music bars answered, and
  only `mcelog.service` failed, as in every virtual machine here. The 0.9 ISO on the download page was built once more
  after that, with a different colour on its first screen; that one was only started, not installed from.
- **The idle timer of `flpkg` (2026-12-29, test version, real laptop):** it stopped an unused Ubuntu box by itself.
- **Not tested:** the window on Cinnamon and GNOME, and a self-built system going from 0.7 to 0.8.

### NVIDIA: `tests/nvidia/test-nvidia.sh`

- **How:** `bash tests/nvidia/test-nvidia.sh`. A fake card and a fake `mokutil`, no root, no network.
- **Covers:** `puzzle nvidia` names the right reason in every case, `puzzle nvidia key`, and that the tags `latest` and
  `nvidia` need our signature.
- **In a virtual machine (2026-12-29), Secure Boot on, without an NVIDIA card:** an installed PuzzleOS switched to the
  NVIDIA version. Without the key the driver was refused and the desktop started. After the key was added the driver
  loaded and said that there is no card. The desktop also started with nothing but the simple display of the firmware.
- **Not tested:** any real NVIDIA card. So also no games, no sleep, no second screen, no laptop with two graphics chips.

### Rice: `tests/rice/test-rice.py`

- **How:** `python3 tests/rice/test-rice.py`. Two made-up people with a home folder each, no desktop, no network.
- **Covers:** save, try, keep, undo, share and get; that login brings the old look back; a power cut after every step;
  that pinned apps, desktop icons and settings which are not the look stay; files that want to write elsewhere.
- **In a virtual machine (2026-12-30), Plasma 6.8:** four different looks one after the other, `undo`, `keep`, a new
  login after `try` and after `keep`, a look from another computer with a live wallpaper and a widget, `share`.
- **Not tested:** a real laptop, several screens, big icon themes, Kvantum, window effects from the internet, a rice by
  someone we do not know.

### Keep awake: `tests/keep-awake/test-keep-awake.sh`

- **How:** from a terminal **inside a running Plasma session on the real system, not in a box**. Turn your own
  inhibitors (video players, other keep-awake tools) off first.
- **Needs:** KDE Plasma, PyQt6, `systemd-inhibit`. It installs nothing: it puts a copy of the service in the runtime
  folder and removes it at the end.
- **Covers:** it starts off; on; on twice stays on with one sleep lock; the lid is ignored while on; off gives the lock
  and the lid setting back; toggle; killing the service with `KILL` leaves nothing behind; and the Quick Settings tile's
  backend (`KeepAwakeBackend.qml`) switches the service.
- **Changes while it runs:** it changes `LidAction` in your PowerDevil settings for a moment and puts it back.
- **Result:** not run for this handbook (it needs a session).

### Signing: `tests/signing/test-signing.sh`

- **How:** on the real system, not in a box: `bash tests/signing/test-signing.sh`. The port can be set with `PORT`
  (default 5077).
- **Needs:** `podman`, `cosign`, `skopeo`, `jq`, a registry image from Docker Hub (it starts one on `127.0.0.1`).
- **Covers:** `tools/release.sh` and the policy rule end to end against a throwaway registry and a throwaway key: no
  release without a key, `keygen` never replaces a key, `testing` needs no signature, a release signs and promotes, a
  signed `latest` is accepted, an unsigned one and one signed with a foreign key are refused, `check` says signed or
  not signed, and releasing again with our key works. No real key and no `ghcr.io`.
- **Result:** not run for this handbook.

### Quick Settings: `tests/quicksettings/run.py`

- **How:** `python3 tests/quicksettings/run.py --shots DIR`.
- **Needs:** PySide6 (not in the image). It uses Qt's software renderer, so no screen.
- **What it does:** copies the widget's QML, swaps in fake backends, renders the popup to PNG files and records the
  open and close animation frame by frame. You look at the pictures. It does not decide pass or fail. Its header refers
  to a `README` in that folder that does not exist.
- **Does not prove:** the Wi-Fi, Bluetooth, volume and battery tiles; these can only be tested on real hardware.

### The handbook: `tests/docs/check-docs.py`

- **How:** `python3 tests/docs/check-docs.py`. With `--pages a.md,b.md` for some pages only. `--self-test` proves that
  the check catches a broken copy.
- **Checks:** every page of `docs/manual/pages.txt` exists; links and `#anchors` resolve (anchors are made as
  `tools/build-site.py` makes them); no line is over 120 characters; no em dash; no personal data (paths of other users
  than `anna`, e-mail addresses); one title per page; tables and wrapped list items are shaped as the site builder
  needs; and that every command and option of `put`, `flpkg`, `keep-awake` and `puzzle`, and every command and code of
  `pry`, is mentioned on its reference page. The list of commands is read from the code, so a new command without
  documentation fails the check.
- **Not in `tests.yml` yet.**

## What is not tested at all

Plain words, so that nobody assumes:

- Wi-Fi, Bluetooth, volume, brightness and battery tiles of Quick Settings on hardware other than one laptop.
- Intel graphics, NVIDIA, several screens, printers, touch screens.
- The animated wallpaper on real hardware, and the lock screen.
- An update from a real signed `latest` that is refused for a bad signature.
- `pry` on a laptop.
- The console installer on a real disk, and with Wi-Fi. The same for the install by hand.

See [Known problems](known-problems.md) for what is known to be wrong.

## Adding a test

A new feature comes with a test that can fail. Add it to the suite of the part it belongs to; if there is a negative
control for that part, add a mutation that breaks the new rule, and run the whole control. Details:
[Contributing](contributing.md).
