# pry(8): make the read-only system writable, the hard way

## SYNOPSIS

```
pry --read
pry arm
pry [--attest=HEX] [--machine NONCE] loose
pry [--attest=HEX] [--machine NONCE] hotfix
pry [--machine NONCE] fork
pry [--machine NONCE] reset
pry diff | log | explain
pry [--json] COMMAND
```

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
