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
- The console installer on a real disk, and with Wi-Fi.

See [Known problems](known-problems.md) for what is known to be wrong.

## Adding a test

A new feature comes with a test that can fail. Add it to the suite of the part it belongs to; if there is a negative
control for that part, add a mutation that breaks the new rule, and run the whole control. Details:
[Contributing](contributing.md).
