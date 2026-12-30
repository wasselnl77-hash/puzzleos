#!/usr/bin/python3
"""Generates the pry documentation from ONE source (this file + the code catalog in prylib.py):
   system_files/usr/share/man/man8/pry.8, man7/pry-gates.7, man7/pry-errors.7, man7/pry-P0xxx.7
   system_files/usr/share/doc/pry/pry.md, pry-gates.md, pry-errors.md, pry-P0xxx.md
The man pages and the Markdown are rendered from the same block list, so they cannot differ. The generated files are
committed. `gen-pry-docs.py --check` fails when a committed file differs or a file has no code (or the other way round).
Run:  python3 tools/gen-pry-docs.py [--check]
SPDX-License-Identifier: Apache-2.0"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.environ.get("PRY_LIB_FOR_DOCS", os.path.join(ROOT, "system_files", "usr", "lib", "pry")))
import prylib as P  # noqa: E402

MAN = os.path.join(ROOT, "system_files", "usr", "share", "man")
DOC = os.path.join(ROOT, "system_files", "usr", "share", "doc", "pry")
DATE = "2026-12-19"

# ---- the prose. Block syntax: paragraphs separated by a blank line; lines indented by 4 spaces are literal code;
# lines starting with "- " are bullets (one line each). `x` marks a command or literal.
GATE_TEXT = {
    "1": "Gate 1, attestation (`invariant<attested_session>`).",
    "2": "Gate 2, the booted deployment is pinned (`invariant<rollback_reachable>`).",
    "3": "Gate 3, a pinned Put snapshot younger than 24 hours exists (`invariant<data_recoverable>`).",
    "4": "Gate 4, the image is quiescent: no staged update and enough free space (`invariant<image_quiescent>`).",
    "5": "Gate 5, at least 60 seconds since `pry arm` (`invariant<time_elapsed>`).",
    "6": "Gate 6, run through sudo by a real user (`invariant<accountable_caller>`).",
    "7": "Gate 7, AC power, or battery of at least 30 % (`invariant<power_stable>`).",
    "8": "Gate 8, the typed sentence, or a nonce for callers without a terminal (`invariant<consent_given>`).",
    "9": "Gate 9, extra for `hotfix`: `loose` has been active for at least 10 minutes in this boot (`invariant<level_precedent>`).",
    "none": "No gate. This diagnostic is raised outside the gate sequence.",
    "10": "Gate 10, `fork` only: every change has a package or a line in the notes (`invariant<changes_explained>`).",
    "11": "Gate 11, `fork` only: the new system builds and passes its checks (`invariant<image_builds>`).",
}

PROSE = {
    "P0001": dict(
        MEANING="The command line is not one pry understands: an unknown argument, two commands, or an option without its value.",
        RATIONALE="pry runs as root. It accepts a small closed set of words and refuses to guess, so that no argument is ever interpreted as something it was not meant to be.",
        RESOLUTION="Use one of: `--read`, `loose`, `hotfix`, `fork`, `reset`, `arm`, `diff`, `log`, `explain`, optionally with `--json`, `--attest=HEX` and `--machine NONCE`. `pry --help` prints the line.",
        VERIFICATION="`pry --help` exits 0 and prints the usage line. A malformed call exits 2."),
    "P0103": dict(
        MEANING="Gate 1 failed. `--attest=` is missing, or its value is not the one derived for this machine, this day, this boot and this user.",
        RATIONALE="The token proves that the notice printed by `pry --read` was produced for this session. It is derived from the machine id, the local date, the SHA-256 of the notice text, the boot id and the numeric user id, so it cannot be copied from another machine, another day, another boot or another account, and it changes when the notice text changes.\n\nThe value is printed inside a sentence of the notice, not on a line of its own.",
        STATE_EXTRA="The token is the first 6 hex digits of SHA-256 over the NUL-joined strings `pry-attest-1`, the contents of /etc/machine-id, the local date `YYYY-MM-DD`, the SHA-256 of the notice template, the contents of /proc/sys/kernel/random/boot_id and the user id. Nothing is read from the deployment state.",
        RESOLUTION="Run `sudo pry --read`, read the notice, find the reference value in it and pass it as `--attest=VALUE` to the level command in the same boot, by the same user, on the same local date.",
        VERIFICATION="`sudo pry --read` twice in a row prints the same value. After a restart, after midnight, or as another user, the value differs."),
    "P0108": dict(
        MEANING="Gate 8 failed, or `pry reset` was not confirmed: the line read from standard input is not the required line.",
        RATIONALE="Typing a sentence that contains the host name and today's date cannot be done by accident, by a paste from a previous session, or by a script that does not know which machine it is on.\n\nFor `pry reset` the line is the word `reset`.",
        STATE_EXTRA="Level commands: the line must be exactly `I accept that HOSTNAME may break on YYYY-MM-DD`, where HOSTNAME is the kernel node name and the date is the local date. `pry reset`: the line must be exactly `reset`.",
        RESOLUTION="Run the command again from a terminal and type the sentence that pry prints, character for character. Callers without a terminal use gate 8 through `--machine` (see P0901).",
        VERIFICATION="`hostname` and `date +%F` show the two variable parts."),
    "P0207": dict(
        MEANING="Gate 2 failed. The booted deployment has `pinned: false`.",
        RATIONALE="A pinned deployment is never garbage-collected. The update that eventually follows will push the current deployment into the rollback slot, and pinning guarantees that this slot is still the known-good system and not something ostree has already deleted. The overlay never touches the deployment underneath it; the way back is a pinned, unmodified boot entry.",
        STATE_EXTRA="Index 0 is the first entry of both `ostree admin status` and the `deployments` array.",
        RESOLUTION="`sudo ostree admin pin 0` pins deployment 0. If deployment 0 is not the booted one (for instance a staged update is first), pin the booted one: `sudo ostree admin pin booted`.",
        VERIFICATION="`rpm-ostree status --json` shows `\"pinned\": true` on the deployment with `\"booted\": true`; `ostree admin status` shows `(pinned)`."),
    "P0211": dict(
        MEANING="Gate 4 failed. A deployment has `staged: true`: an update is waiting for the next restart.",
        RATIONALE="A staged update is applied at shutdown and replaces the base of the overlay. Opening the system while one is pending would mix a modified /usr with an update that knows nothing about the modification.",
        RESOLUTION="Restart so that the update is applied (`systemctl reboot`), or discard it with `sudo rpm-ostree cleanup --pending`.",
        VERIFICATION="`rpm-ostree status --json` shows no deployment with `\"staged\": true`."),
    "P0215": dict(
        MEANING="Gate 4 failed. The file system that holds /sysroot has less than 1 GiB free.",
        RATIONALE="The overlay's upper directory lives on the root file system (`<sysroot>/ostree/deploy/<os>/backing/<csum>.<n>/usr-transient/upper` for loose, `<deployment>/.usr-ovl-upper` for hotfix). A full disk during a write to /usr leaves half-written files in the system.",
        STATE_EXTRA="Free space is `f_bavail * f_frsize` of /sysroot.",
        RESOLUTION="Free space on the root file system, for example `sudo btrfs filesystem usage /sysroot` to see where it went, and `flatpak uninstall --unused`.",
        VERIFICATION="`df -h /sysroot` shows at least 1 GiB available."),
    "P0302": dict(
        MEANING="Gate 3 failed. `put list --json`, run as the invoking user, lists no snapshot with `pinned: true` that is younger than 24 hours, or Put itself failed.",
        RATIONALE="Put snapshots are the only copy of your files that /usr work cannot damage. A pinned one is exempt from automatic pruning, and a young one reflects the state of your files from the same day.",
        STATE_EXTRA="Put runs as the user, not as root: pry drops to the invoking user's uid and gid (no supplementary groups) before running it. The fields read are `pinned` (bool) and `epoch` (UTC seconds); the age is the wall clock minus `epoch`.",
        RESOLUTION="As the user: `put snap \"before pry\"`, then `put pin N` with the number it prints.",
        VERIFICATION="`put list --json` shows the snapshot with `\"pinned\": true` and an `epoch` of the last 24 hours."),
    "P0405": dict(
        MEANING="Gate 5 failed. `pry arm` was not run in this boot by this user, or it was run less than 60 seconds ago.",
        RATIONALE="A deliberate pause between deciding and doing. The measurement uses CLOCK_BOOTTIME, which no one can set, so changing the date does not shorten the wait. The arm record is bound to the boot id and the user, so it does not carry over a restart.",
        STATE_EXTRA="`pry arm` stores the boot id, the user id and CLOCK_BOOTTIME in /var/lib/pry/arm.json. The elapsed time is the current CLOCK_BOOTTIME minus the stored value. Time spent suspended counts.",
        RESOLUTION="Run `sudo pry arm`, wait at least 60 seconds, run the level command. Arming again restarts the wait.",
        VERIFICATION="`sudo pry explain` shows `armed_s:` counting up."),
    "P0417": dict(
        MEANING="Gate 9 (hotfix only) failed. `loose` is not active in this boot, or has been active less than 10 minutes.",
        RATIONALE="A persistent change is allowed only to someone who already lived with the temporary one. Ten minutes of `loose` is a short, safe trial that disappears with the next restart.",
        STATE_EXTRA="The booted deployment must report `unlocked: development`, and /var/lib/pry/tainted must say `level=loose` for this boot id; the age is CLOCK_BOOTTIME minus its `since_boottime`.",
        RESOLUTION="Run `pry loose` (all its gates apply), wait ten minutes, run `pry hotfix`.",
        VERIFICATION="`sudo pry explain` shows `unlocked: development` and `marker_level: loose`."),
    "P0430": dict(
        MEANING="Warning, not an error. The system has been open (loose or hotfix) for more than 30 days. Nothing is blocked.",
        RATIONALE="A system that has been open for a month is no longer the image it claims to be. The warning exists so that this is a decision and not a drift.",
        STATE_EXTRA="`since` in /var/lib/pry/tainted, compared with the wall clock. It is printed on every pry command except `pry log`.",
        RESOLUTION="Keep going, or `sudo pry reset` and restart.",
        VERIFICATION="`cat /var/lib/pry/tainted` shows `since=` as epoch seconds."),
    "P0501": dict(
        MEANING="Gate 6 failed. SUDO_USER and SUDO_UID are missing, malformed, unknown to the passwd database, disagree with each other, or name uid 0.",
        RATIONALE="Every action is attributed to a person, in the log and in the attestation and snapshot checks. A root shell has no one behind it.",
        STATE_EXTRA="pry reads exactly two environment variables, SUDO_USER and SUDO_UID, and ignores everything else. The name must match `[A-Za-z_][A-Za-z0-9_.-]{0,31}` and the passwd entry of that name must carry the given uid, which must not be 0.",
        RESOLUTION="Run it as `sudo pry ...` from your own account. `su` and a login as root do not set the variables.",
        VERIFICATION="`sudo sh -c 'echo $SUDO_USER $SUDO_UID'` prints your name and uid."),
    "P0502": dict(
        MEANING="pry was started without root privileges. Only `pry log` works without them.",
        RATIONALE="The state, the log and the overlay belong to root.",
        RESOLUTION="Run it through sudo.",
        VERIFICATION="`id -u` inside `sudo sh -c 'id -u'` prints 0."),
    "P0603": dict(
        MEANING="Gate 7 failed. No AC supply is online and the lowest battery is below 30 %.",
        RATIONALE="A power loss in the middle of a write to /usr is the one failure that no snapshot and no rollback entry repairs cleanly.",
        STATE_EXTRA="Every directory in /sys/class/power_supply is read: `type` is `Battery` (then `capacity`) or any other supply with `online` of 1. A machine without a battery passes.",
        RESOLUTION="Connect the charger, or charge the battery to 30 % or more.",
        VERIFICATION="`cat /sys/class/power_supply/*/online` shows a 1, or `cat /sys/class/power_supply/BAT*/capacity` shows 30 or more."),
    "P0701": dict(
        MEANING="The level `graft` is not implemented in this release.",
        RATIONALE="The word is reserved, so that nothing else takes it.",
        RESOLUTION="Use `loose`, `hotfix` or `fork`.",
        VERIFICATION="`pry --help` lists what there is."),
    "P0712": dict(
        MEANING="Gate 10 of `pry fork` failed. Files under /usr differ from the image, no package explains them, and the notes do not either. Or a line of the notes cannot be read; then the location names it.",
        RATIONALE="A fork makes the changes part of every system you build from now on. A year later the reason is the only thing that tells you whether a file is still needed.",
        STATE_EXTRA="pry reads the overlay (see DIFF in pry(8)), leaves out what belongs to packages that were installed, removed or changed, and what package scripts write by themselves (caches, the package database). Files of a new package that were changed after the installation count as yours (`rpm -V`). Repository files in /etc/yum.repos.d that the image does not have count too.\n\nA note `not portable` names a change that can only be dropped: a renamed directory, or a file in /usr/lib/modules, which fits one kernel only.",
        RESOLUTION="Edit /var/lib/pry/fork.notes. pry has written a line `? PATH` for every open change. Turn each into `keep PATH REASON`, `force PATH REASON` or `drop PATH`, then run `sudo pry fork` again. A path that ends in `/` speaks for everything below it; the longest path that fits wins. A path with a space stands in double quotes.",
        VERIFICATION="No line in /var/lib/pry/fork.notes starts with `?`."),
    "P0713": dict(
        MEANING="Gate 10 of `pry fork` failed. A package that you installed is not in any repository that the new system will have.",
        RATIONALE="A fork installs packages by name, so that every update brings the newest version. A package from a downloaded file has no such source.",
        STATE_EXTRA="A package counts as reachable if an enabled repository of the image has it, or one of yours whose file has a `keep` line in the notes.",
        RESOLUTION="The note names the packages. If they came from a repository you added, keep its file in /var/lib/pry/fork.notes. If they came from a downloaded file, remove them (`sudo dnf remove NAME`) or find a repository that has them.",
        VERIFICATION="`dnf repoquery --available NAME` prints a line."),
    "P0730": dict(
        MEANING="Gate 11 of `pry fork` failed: one of the programs that make the new system (`pzinit`, `pzadd`, `pzmk`, `pzsw`) ended with an error.",
        RATIONALE="An image that does not build must not become the boot image.",
        STATE_EXTRA="The recipe and the piece `forked` are put back as they were. The running system and the last good image are not touched.",
        RESOLUTION="Read the end of /var/lib/puzzle/last-build.log. If it says that the image has changed these files too, a newer image brings its own version of a file you changed: `force` in /var/lib/pry/fork.notes keeps yours, `drop` takes the new one. If it names a package, that package cannot be installed next to the others. If there is no space, free about 20 GB.",
        VERIFICATION="`sudo pry fork` ends with `you stayed.`"),
    "P0801": dict(
        MEANING="A program that pry runs to read or change the system exited with an error, printed something unreadable, or the replay of a transition failed. The location line names the command; the last notes carry its first message line and the state pry believes the system is in.",
        RATIONALE="pry does not hide failures of ostree or bootc, and does not guess what a failure left behind. It states the state it expects and leaves the check to you.",
        STATE_EXTRA="Programs used: `rpm-ostree status --json` (read), `bootc usr-overlay` (loose), `ostree admin unlock --hotfix` (hotfix), `umount /usr` and `mount -t overlay` (hotfix after loose), `bootc rollback` (reset of a hotfix).",
        RESOLUTION="Read the note. Compare with `rpm-ostree status` and `findmnt /usr`. Reboot if in doubt: a loose overlay is gone after it, a hotfix is dropped by `pry reset`.",
        VERIFICATION="`rpm-ostree status --json` shows `unlocked` for the booted deployment."),
    "P0802": dict(
        MEANING="The command does not apply to the current state: `loose` or `hotfix` while the system is already open (or open read-only), `reset` or `diff` while nothing is open, `reset` of a hotfix without a pristine rollback deployment, or the state directory is not a plain root-owned directory.",
        RATIONALE="Each command starts from one known state. Applying a level on top of another one that pry did not create would leave a state nobody has documented.",
        STATE_EXTRA="`unlocked` of the booted deployment is one of `none`, `development` (loose), `hotfix`, `transient` (a read-only overlay made by `bootc usr-overlay --read-only`; pry does not manage it).",
        RESOLUTION="Check `sudo pry explain`. A loose overlay ends with a restart; a hotfix ends with `sudo pry reset` and a restart.",
        VERIFICATION="`sudo pry explain` shows `unlocked:`."),
    "P0901": dict(
        MEANING="Gate 8 failed for a caller without a terminal. `--machine NONCE` is missing, or the nonce is unknown: never issued to this user in this boot, or already used.",
        RATIONALE="A program, including an AI, cannot type the sentence. It must instead have asked for a nonce first, which proves that it looked at the whole state. A nonce works once.",
        STATE_EXTRA="`pry explain` stores the SHA-256 of each nonce with the user id, the boot id and CLOCK_BOOTTIME in /var/lib/pry/nonces.json (mode 0600). A nonce is removed the moment it is presented.",
        RESOLUTION="`sudo pry explain --json`, take `nonce`, then `sudo pry loose --attest=HEX --machine NONCE` within 600 seconds.",
        VERIFICATION="`sudo pry explain` prints a `nonce:` line."),
    "P0904": dict(
        MEANING="Gate 8 failed for a caller without a terminal. The nonce is older than 600 seconds.",
        RATIONALE="The state that the nonce vouches for is the state at the time it was issued.",
        STATE_EXTRA="The age is CLOCK_BOOTTIME now minus CLOCK_BOOTTIME at issue, so changing the date does not extend it.",
        RESOLUTION="Run `sudo pry explain --json` again and use the new nonce.",
        VERIFICATION="The new `nonce_ttl_s` is 600."),
}

GATES_BODY = """\
A level command (`loose`, `hotfix`, `fork`) applies a level only after every gate has passed. The gates are evaluated in a fixed order; the first failure aborts, prints one diagnostic and states how many gates it did not evaluate.

Order for `loose`: 1 2 3 4 5 6 7 8 (8 gates).

Order for `hotfix`: 1 2 3 4 5 6 7 9 8 (9 gates). Gate 9 is evaluated before gate 8 because gate 8 is the only one that asks a question.

Order for `fork`: 2 4 6 7 10 8 11 (7 gates). The system is open already, so gates 1, 3 and 5 have been passed. Gate 11 is last because it takes the longest.

## The gates

- 1  attestation: `--attest=` carries the value from `pry --read` (P0103)
- 2  the booted deployment is pinned (P0207)
- 3  a pinned Put snapshot younger than 24 hours exists (P0302)
- 4  no staged update (P0211) and at least 1 GiB free (P0215)
- 5  at least 60 seconds since `pry arm`, measured with CLOCK_BOOTTIME (P0405)
- 6  run through sudo by a real user (P0501)
- 7  AC power, or battery of at least 30 % (P0603)
- 9  hotfix only: `loose` active for at least 10 minutes in this boot (P0417)
- 8  the typed sentence, or `--machine NONCE` without a terminal (P0108, P0901, P0904)
- 10  fork only: every changed file has a package or a reason (P0712), every package a repository (P0713)
- 11  fork only: the new system builds (P0730)

Gates 1 and 3 need to know who the invoking user is. If that is not established, gate 1 fails with P0501 and says so in a note; gate 6 would have failed the same way.

## Session

An attestation token and an arm record are valid for one session: this boot and this user. They cannot be used after a restart or by another account. A nonce from `pry explain` is valid for 600 seconds, one use.

## Failure examples

    pry: error[P0207]: unsatisfied precondition in instantiation of 'gate<level::loose, 2>'
      --> /sysroot/ostree/deploy/default/deploy/<checksum>.0
       |
       | deployment[0] { booted: true, pinned: false, staged: false }
       |                               ^^^^^^^^^^^^^ expected `true`
       |
       = note: required by 'level::loose' -> 'gate<2>' -> 'invariant<rollback_reachable>'
       = note: candidate deployments considered: 2 (0 pinned)
    error: aborting; 6 gate(s) not evaluated (P0207 is fatal)

## After success

The level is applied by the system's own mechanism, a marker is written (see pry(8)), and the last line printed, alone, is:

    return while you can.

It is printed after a successful `loose`, `hotfix`, and the reset of a hotfix, never after a failure. After a `fork` it is:

    you stayed.
"""

ERRORS_INTRO = """\
Every diagnostic pry prints has this shape:

    pry: error[CODE]: TITLE
      --> LOCATION
       |
       | THE STATE THAT WAS READ
       |     ^^^^^^^^^ what was expected
       |
       = note: ...
    error: aborting; N gate(s) not evaluated (CODE is fatal)

The first line is the title; for a gate it names the instantiation `gate<level::LEVEL, N>`. The location is the file, the deployment or the command that was examined. The line under the bar is the state that was actually read, and the carets mark the value that does not satisfy the gate. The notes say which rule required it. There are no hints: the page for the code has the resolution.

`N gate(s) not evaluated` counts the gates after the one that failed. Diagnostics that do not belong to a gate end with `error: aborting (CODE is fatal)`. A warning ends with `warning: continuing (CODE is not fatal)`.

Exit status: 0 success, 1 a diagnostic, 2 a malformed invocation. With `--json`, the diagnostic is a JSON object on standard output (`{"ok": false, "diagnostic": {...}}`) and nothing is printed to standard error.

Codes are grouped by area:

- P00xx  invocation
- P01xx  attestation
- P02xx  system invariants
- P03xx  data invariants
- P04xx  timing
- P05xx  identity
- P06xx  power
- P07xx  fork
- P08xx  mechanism
- P09xx  machine callers

## Codes
"""

PRY_BODY = """\
## SYNOPSIS

    pry --read
    pry arm
    pry [--attest=HEX] [--machine NONCE] loose
    pry [--attest=HEX] [--machine NONCE] hotfix
    pry [--machine NONCE] fork
    pry [--machine NONCE] reset
    pry diff | log | explain
    pry [--json] COMMAND

Every command except `log` runs as root, through sudo, by a real user.

## DESCRIPTION

PuzzleOS runs from a read-only image. `pry` is the deliberately difficult way to make `/usr` writable, for people who want to change the system itself. It is a terminal tool with no graphical interface. Every obstacle has a purpose, which `pry-gates`(7) and the page of each code explain.

pry opens the system, it never closes it silently: the changes are made by the system's own mechanisms (bootc and ostree), and a marker says that the system is open.

## LEVELS

- `loose`  /usr becomes writable through an overlay over the image. It lasts until the next restart. Mechanism: `bootc usr-overlay`, which asks libostree to unlock the booted deployment in the `development` state.
- `hotfix`  the same, persistent. It lasts until the next system update. Mechanism: `ostree admin unlock --hotfix`. Because ostree refuses to unlock a deployment twice, `hotfix` after `loose` takes the loose overlay off, makes the hotfix overlay and replays the loose changes into it (see TRANSITION).
- `fork`  the changes become part of a system of your own. It survives updates. See FORK.
- `reset`  drops all changes at the next restart.

What stays read-only: the signed image underneath the overlay, the other deployments in the boot menu, firmware and Secure Boot keys, Put snapshots.

## COMMANDS

- `pry --read`  prints the notice. The attestation token is embedded in it, in a sentence.
- `pry arm`  starts the 60 second cooldown (gate 5). Valid for this boot and this user.
- `pry loose`, `pry hotfix`  run the gates, then apply the level. On success the last line is `return while you can.`
- `pry fork`  makes the changes permanent, see FORK. On success the last line is `you stayed.`
- `pry reset`  for `loose` it only explains: a restart drops the overlay. For a `hotfix` it asks for confirmation (type `reset`) and runs `bootc rollback`, which queues the pristine deployment for the next restart. It also discards a staged update.
- `pry diff`  every file under /usr that differs from the image: `A` added, `M` changed, `D` deleted, `R` renamed directory. See DIFF.
- `pry log`  the log (/var/log/pry.log). Needs no privileges.
- `pry explain`  the whole state in one block, and a one-time nonce for machine callers.
- `--json`  everywhere. Success: `{"ok": true, "command": ..., "result": ...}`; for a level that was applied the object has `"closing": "return while you can."`.

## MACHINE CALLERS

When standard input is not a terminal, gate 8 cannot ask. Run `pry explain --json`, read the state, take the `nonce` and pass it as `--machine NONCE` within 600 seconds. A nonce works once, only for the user and the boot that asked for it. `--machine` with a terminal is refused.

## DIFF

pry does not compare the file systems. It reads the overlay's upper directory, which contains exactly what was added or changed, and checks each entry against the pristine tree underneath.

- Upper directory for `loose`: `/sysroot/ostree/deploy/OS/backing/CHECKSUM.SERIAL/usr-transient/upper`.
- Upper directory for `hotfix`: `/sysroot/ostree/deploy/OS/deploy/CHECKSUM.SERIAL/.usr-ovl-upper`.
- Pristine tree: `/sysroot/ostree/deploy/OS/deploy/CHECKSUM.SERIAL/usr`.
- A character device 0/0 in the upper directory is an overlayfs whiteout: the file was deleted (`D`). A whiteout of a name that does not exist underneath is ignored.
- A directory with the extended attribute `trusted.overlay.opaque` = `y` replaces the directory underneath: it is `M`, and everything underneath that it hides is `D`.
- A directory with `trusted.overlay.redirect` was renamed (`R`).
- Other entries: `M` if the same path exists in the pristine tree, else `A`.

Sources: libostree `ostree_sysroot_deployment_unlock()` in src/libostree/ostree-sysroot.c (mount options `lowerdir=usr,upperdir=.usr-ovl-upper,workdir=.usr-ovl-work` for hotfix; `upperdir=.../usr-transient/upper` for development) and bootc 1.17 `usroverlay()` in crates/lib/src/cli.rs; overlayfs whiteouts and xattrs: Documentation/filesystems/overlayfs.rst in the Linux kernel.

## TRANSITION

`hotfix` after `loose`: pry reads the diff of the loose overlay, runs `umount /usr` (the overlay on top, nothing else), removes the runtime flag `/run/ostree/deployment-state/CHECKSUM.SERIAL/unlocked-development`, runs `ostree admin unlock --hotfix`, and replays the recorded changes through the new mount, so that they land in the persistent upper directory. If the unlock fails, pry mounts the loose overlay again. If the replay fails, the state is stated in the diagnostic (P0801).

## FORK

`fork` works while the system is open as `loose` or `hotfix`. It reads what was changed and writes it into a piece named `forked` (/etc/puzzle/pieces/forked, see `pzcat forked`). Then it runs `pzadd forked`, `pzmk --yes` and `pzsw`. On plain Base it makes the recipe first: Plasma and bash, which is Base itself.

- Packages you installed go in by name, without what they brought along, and come fresh from the repositories. Packages you removed are removed. A package that only has another version than in the image is named and left out.
- Every other file needs a line in /var/lib/pry/fork.notes (P0712). The files travel in one tar archive, with their modes and links.
- A repository you added is taken along if its file is kept.
- For a file of the image that you changed, the fingerprint of the original is stored. If a later image brings another original, the build stops instead of undoing the change of the image. `force` instead of `keep` switches that off.
- Changes in /etc, /var, /opt and /usr/local are not in it and need not be: they stay on the machine through every update.
- After the restart /usr is closed again. An update (`puzzle updates`, `pzup`) builds the system again from the newest image, with the changes.
- Opened and forked again, the new changes are added to the first ones. Without opening, `pry fork` only applies changed notes.
- `sudo pzback` returns to the plain system. `sudo pzrm forked` takes the changes out of the recipe.

## STATE AND MARKER

- /var/lib/pry/fork.notes  the reasons, written by you (world-readable)
- /var/lib/pry/fork.old  the piece before the last fork

- /var/lib/pry/arm.json  the arm record (root, 0600)
- /var/lib/pry/nonces.json  hashes of the nonces issued (root, 0600)
- /var/lib/pry/tainted  the marker, world-readable, `key=value` lines: `level` (loose or hotfix), `since` (epoch seconds), `since_boottime`, `boot_id`, `deployment` (CHECKSUM.SERIAL), `reset_pending`. A `loose` marker is valid only while `boot_id` is the current boot; a `hotfix` marker only while `deployment` is the booted deployment.
- /var/log/pry.log  one line per command: time, user id, user name, the command (nonces and tokens removed) and the result (`ok` or a code). Opened for appending, world-readable.

The authoritative sign that the system is open is an overlay mounted on /usr (`findmnt /usr`). New interactive terminals print one line while it is (/etc/profile.d/puzzleos-pry.sh); they read the mount table only and are silent otherwise. After 30 days open every pry command prints the warning P0430.

## SECURITY

pry is written for root: all paths and programs are compiled in; the environment is cleared (only SUDO_USER and SUDO_UID are read, and checked against the passwd database); arguments never become paths; the state directory must be a plain directory owned by root; test hooks are ignored for root.

## FILES

/usr/bin/pry, /usr/lib/pry/prylib.py, /var/lib/pry/, /var/log/pry.log, /etc/profile.d/puzzleos-pry.sh, /usr/share/doc/pry/.

## SEE ALSO

`pry-gates`(7), `pry-errors`(7), `bootc-usr-overlay`(8), `ostree-admin-unlock`(1), `ostree-admin-pin`(1), `put`(1).
"""


# ---- block model ------------------------------------------------------------------------------------------------
def blocks(text):
    """text -> [('h', title) | ('p', text) | ('code', lines) | ('ul', [items])]"""
    out, para, code, ul = [], [], [], []

    def flush():
        nonlocal para, code, ul
        if para:
            out.append(("p", " ".join(para)))
        if code:
            out.append(("code", code))
        if ul:
            out.append(("ul", ul))
        para, code, ul = [], [], []

    for line in text.split("\n"):
        if line.startswith("## "):
            flush()
            out.append(("h", line[3:]))
        elif line.startswith("    "):
            if not code:
                flush()
            code.append(line[4:])
        elif line.startswith("- "):
            if not ul:
                flush()
            ul.append(line[2:])
        elif not line.strip():
            flush()
        else:
            if code or ul:
                flush()
            para.append(line)
    flush()
    return out


def man_esc(s):
    return s.replace("\\", "\\e").replace("-", "\\-").replace("'", "\\(aq")


def man_inline(s):
    parts = re.split(r"`([^`]*)`", s)
    out = []
    for i, p in enumerate(parts):
        e = man_esc(p)
        out.append("\\fB%s\\fR" % e if i % 2 else e)
    return "".join(out)


def man_line(s):
    s = man_inline(s)
    return ("\\&" + s) if s[:1] in (".", "'") else s


def to_man(name, section, title, intro, body_blocks, manual="pry"):
    out = ['.TH "%s" "%s" "%s" "PuzzleOS" "%s"' % (name.upper(), section, DATE, manual), ".SH NAME",
           "%s \\- %s" % (man_esc(name), man_esc(title))]
    for kind, val in intro + body_blocks:
        if kind == "h":
            out.append(".SH %s" % man_esc(val.upper()))
        elif kind == "p":
            out += [".PP", man_line(val)]
        elif kind == "ul":
            for it in val:
                out += [".IP \\(bu 3", man_line(it)]
        elif kind == "code":
            out += [".PP", ".nf", ".RS 4"] + [("\\&" + man_esc(l) if l[:1] in (".", "'") else man_esc(l)) for l in val] + [".RE", ".fi"]
    return "\n".join(out) + "\n"


def to_md(name, section, title, intro, body_blocks):
    out = ["# %s(%s): %s" % (name, section, title), ""]
    for kind, val in intro + body_blocks:
        if kind == "h":
            out += ["## " + val, ""]
        elif kind == "p":
            out += [val, ""]
        elif kind == "ul":
            out += ["- " + it for it in val] + [""]
        elif kind == "code":
            out += ["```"] + val + ["```", ""]
    return "\n".join(out).rstrip("\n") + "\n"


def code_page(c):
    pr = PROSE[c.code]
    sec = []
    def add(h, text):
        sec.append(("h", h))
        sec.extend(blocks(text))
    add("MEANING", pr["MEANING"])
    gate = GATE_TEXT[c.gate]
    add("GATE", gate)
    add("RATIONALE", pr["RATIONALE"])
    cmd = c.state
    extra = pr.get("STATE_EXTRA")
    add("STATE", "pry reads: %s." % cmd + ("\n\n" + extra if extra else ""))
    add("RESOLUTION", pr["RESOLUTION"])
    add("VERIFICATION", pr["VERIFICATION"])
    see = ["`pry`(8)", "`pry-errors`(7)"]
    if c.gate not in ("none",):
        see.insert(1, "`pry-gates`(7)")
    add("SEE ALSO", ", ".join(see) + ".")
    return sec


def outputs():
    files = {}
    pry_blocks = blocks(PRY_BODY)
    files[("man8", "pry.8")] = to_man("pry", 8, "make the read-only system writable, the hard way", [], pry_blocks)
    files[("doc", "pry.md")] = to_md("pry", 8, "make the read-only system writable, the hard way", [], pry_blocks)
    g = [("h", "DESCRIPTION")] + blocks(GATES_BODY)
    files[("man7", "pry-gates.7")] = to_man("pry-gates", 7, "the gates of pry", [], g)
    files[("doc", "pry-gates.md")] = to_md("pry-gates", 7, "the gates of pry", [], g)
    e = [("h", "DESCRIPTION")] + blocks(ERRORS_INTRO) + [("ul", ["`%s`  %s (%s)" % (c.code, c.title, "warning" if c.kind == "warning" else
                                                                                          "reserved" if not c.implemented else "error")
                                                              for c in P.CODES.values()]),
                                                          ("p", "The page of a code is `pry-CODE`(7), for example `pry-P0207`(7), and /usr/share/doc/pry/pry-CODE.md.")]
    files[("man7", "pry-errors.7")] = to_man("pry-errors", 7, "the diagnostics of pry", [], e)
    files[("doc", "pry-errors.md")] = to_md("pry-errors", 7, "the diagnostics of pry", [], e)
    for c in P.CODES.values():
        pg = code_page(c)
        nm = "pry-" + c.code
        files[("man7", nm + ".7")] = to_man(nm, 7, c.title, [], pg)
        files[("doc", nm + ".md")] = to_md(nm, 7, c.title, [], pg)
    return files


def path_of(kind, name):
    base = {"man8": os.path.join(MAN, "man8"), "man7": os.path.join(MAN, "man7"), "doc": DOC}[kind]
    return os.path.join(base, name)


def main():
    files = outputs()
    check = "--check" in sys.argv
    bad = 0
    for (kind, name), text in sorted(files.items()):
        p = path_of(kind, name)
        if check:
            try:
                same = open(p, encoding="utf-8").read() == text
            except OSError:
                same = False
            if not same:
                print("OUT OF DATE or missing: " + os.path.relpath(p, ROOT))
                bad = 1
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
    # files without a code
    known = {(k, n) for (k, n) in files}
    for kind, d, ext in (("man7", os.path.join(MAN, "man7"), ".7"), ("doc", DOC, ".md")):
        if os.path.isdir(d):
            for n in os.listdir(d):
                if n.startswith("pry-P") and (kind, n) not in known:
                    print("page without a code in the program: " + n)
                    bad = 1
    if check:
        print("docs: %s" % ("DIFFER" if bad else "up to date (%d files)" % len(files)))
    return bad


if __name__ == "__main__":
    sys.exit(main())
