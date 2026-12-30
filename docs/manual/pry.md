# pry: opening the read-only system

![The sleepy one, cut in wood](img/pry.svg)

`pry` makes the read-only system files of PuzzleOS writable, on purpose the hard way. This page is the guide to it:
what it is for, what it can cost, every gate in order, how to read what it prints, and a full walk-through. The manual
pages (`man pry`) and one page per code say the same in a dry, exact form.

`pry` is not advertised anywhere in the desktop. It has no window, no menu entry and no Help Center page. It is
meant to be hard to use and hard to use by accident. Every obstacle has a real safety purpose. Nothing it prints is
a hint, and everything it prints is documented.

> **Careful:** `pry` has only been tested in virtual machines. It has not been used on a laptop that someone depends
> on. A broken `/usr` can leave a computer that does not start. Do not use it on a machine you need tomorrow.

## What it is for

The system image is read-only, so that an update can replace it as a whole and a rollback can bring the old one back.
That is also why you cannot change a file in `/usr` or install a program with `dnf`. Almost everything you want is
possible without touching `/usr`: apps from Flathub, programs in a container with [flpkg](ref-flpkg.md), settings in
your home folder.

`pry` is for the rest: you want to try a patch in a system file, find out why a program breaks, test a change before
you put it into your own image (see [Make your own version](make-your-own.md)), or look at how the system works from
the inside. It is the way for people who take things apart.

## What it can cost

Read this list before the first command. `pry --read` prints the same list.

- `/usr` stops being a verified image. Nothing below it is checked while it is open.
- The next update does not know what you changed. A hotfix is dropped by it.
- A broken `/usr` can leave the machine unable to start. The previous system in the boot menu is the way back.
- What you change is not reproducible. Nobody can restore it, unless you [fork](#keep-it-fork) it.
- Put snapshots protect your files. They do not protect the system.
- It does not touch firmware, Secure Boot keys, the other systems in the boot menu or the Put snapshots.

What stays closed even when `pry` has opened `/usr`: the signed image underneath the overlay, the other deployments in
the boot menu, firmware and Secure Boot keys, and the Put snapshots.

## Levels

| Level | Effect | Lasts | Mechanism |
|---|---|---|---|
| `loose` | `/usr` is writable, as an overlay on top of the image | until the next restart | `bootc usr-overlay` |
| `hotfix` | the same, and it stays | until the next system update | `ostree admin unlock --hotfix` |
| `reset` | drops the changes of a hotfix | at the next restart | `bootc rollback` |
| `fork` | your changes become part of a system of your own | for good, updates keep them | `pzmk`, `pzsw` |
| `graft` | a reserved word | not built | |

- An **overlay** puts a writable layer over the read-only files. Reading shows the combination, writing goes into the
  layer. The image underneath is never changed. Removing the layer returns the image.
- `loose` is the one to start with: a restart undoes everything.
- `hotfix` keeps the layer across restarts, until the next update replaces the system.
- `fork` keeps what you changed, also after updates. See [Keep it: fork](#keep-it-fork). New in 0.9.
- `graft` is only a reserved word and prints the error `P0701`.

## Before you start

Check these, in this order. Each one is a gate below; doing them first saves failed attempts.

1. Log in as your own user, in a terminal, and run `pry` through `sudo`. A shell from `su` or a login as root does
   not work.
2. No update is waiting. If one is, restart first: the restart changes which system is booted, and undoes the arming.
3. The booted system is pinned: `sudo ostree admin pin 0`.
4. Take a Put snapshot and pin it: `put snap "before pry"`, then `put pin N` with the number it prints.
5. At least 1 GiB free on the root file system.
6. On the charger, or the battery at 30 % or more.
7. `sudo pry arm`, then wait 60 seconds.
8. `sudo pry --read`, and write down the six-character value in item 4 of its list.

## Commands

```
pry --read
pry arm
pry [--attest=HEX] [--machine NONCE] loose
pry [--attest=HEX] [--machine NONCE] hotfix
pry [--machine NONCE] reset
pry diff
pry log
pry explain
pry [--machine NONCE] fork
pry graft
pry [--json] COMMAND
```

Every command except `log` needs root. Run them as `sudo pry ...` from your own account. `pry --help` and
`pry -h` print the usage line without root and exit with 0.

- **`pry --read`** prints the notice (the list above) with the attestation value embedded in item 4.
- **`pry arm`** starts the 60 second cooldown. It is valid for this boot and this user.
- **`pry loose`** and **`pry hotfix`** run the gates, then open `/usr`. On success the last line is
  `return while you can.` On one maker's computers it is something else.
- **`pry fork`** makes the changes part of your own system. See [Keep it: fork](#keep-it-fork).
- **`pry reset`** drops the changes. See [Reset](#reset).
- **`pry diff`** lists every file under `/usr` that differs from the image. See [diff](#diff).
- **`pry log`** prints the log. It needs no privileges.
- **`pry explain`** prints the whole state in one block and a nonce for machine callers.
- **`--json`** turns every output, errors included, into one JSON object per command.
- **`--attest=HEX`** carries the value from `pry --read`.
- **`--machine NONCE`** replaces the typed sentence when there is no terminal. See [Machine callers](#machine-callers).

Exit codes: 0 success, 1 a diagnostic (something was refused), 2 a malformed command line (or no command at all).

`pry` reads two variables of the environment and nothing else: `SUDO_USER` and `SUDO_UID`, set by `sudo`. It throws the
rest away, and checks both against the user database.

## The gates

A level command opens `/usr` only after every gate has passed. The gates are checked in a fixed order. **The first
failure ends the command** and prints one diagnostic. The diagnostic says how many gates it did not check after it.
Nothing is changed by a command that fails.

- Order for `loose`: gates 1, 2, 3, 4, 5, 6, 7, 8.
- Order for `hotfix`: gates 1, 2, 3, 4, 5, 6, 7, 9, 8.
- Order for `fork`: gates 2, 4, 6, 7, 10, 8, 11. Gates 10 and 11 are explained in [Keep it: fork](#keep-it-fork).

Gate 9 belongs to `hotfix` only. Gate 8 is last because it is the only one that asks you something.

Before the gates, `pry` checks that the command fits the current state (code `P0802`): `loose` needs a closed
system; `hotfix` needs a closed one or one that is open as `loose`; a hotfix that is already open refuses both.

### Gate 1: attestation

It wants: the value from `pry --read`, given as `--attest=VALUE`.

- Code `P0103`, "attestation token absent or stale".
- The value is six hex characters. It is computed from the machine's id, today's date, a fingerprint of the notice
  text, this boot and your user id. It means nothing on another machine, another day, another boot or another account.
  It stops working at midnight.
- Why: to prove that the notice was shown in this session. Nothing is read from the system for it.
- Fix: run `sudo pry --read` again and use the new value.

If `pry` does not know who you are, this gate fails with `P0501` and a note that says so. Gate 6 would have failed the
same way.

### Gate 2: the booted system is pinned

It wants: `pinned: true` on the deployment you booted.

- Code `P0207`. Checked with `rpm-ostree status --json`.
- Why: a pinned system is never cleaned up. After the next update it becomes the rollback entry, and pinning makes
  sure that entry is still the known good system.
- Fix: `sudo ostree admin pin 0`. If the first entry is not the booted one, `sudo ostree admin pin booted`.

### Gate 3: your files are covered

It wants: at least one pinned Put snapshot that is less than 24 hours old.

- Code `P0302`. Checked with `put list --json`, run as your user.
- Why: whatever goes wrong with the system, your files can come back from a snapshot.
- Fix: `put snap "before pry"`, then `put pin N`.

### Gate 4: nothing is waiting, and there is room

It wants: no staged update, and at least 1 GiB free on `/sysroot`.

- Codes `P0211` (an update is staged) and `P0215` (not enough free space).
- Why: an update that arrives at the same time as an open `/usr` is the worst combination. And the overlay needs room.
- Fix: restart to apply the update, or `sudo rpm-ostree cleanup --pending` to drop it. For space:
  `sudo btrfs filesystem usage /sysroot` to see where it went, and `flatpak uninstall --unused`.

### Gate 5: time has passed

It wants: at least 60 seconds since `pry arm`, in this boot.

- Code `P0405`. Measured with the boot clock, which nobody can set backwards.
- Why: a pause between "I decided" and "I do it". Arming again restarts the wait.
- Fix: `sudo pry arm`, wait a minute, try again.

### Gate 6: a person is accountable

It wants: that you run it through `sudo` from your own account.

- Code `P0501`. `SUDO_USER` and `SUDO_UID` must name a real user of this system who is not root.
- Why: the log must say who did it. A root shell has no name.
- Fix: `sudo pry ...` from your account. `su` and a login as root do not set them.

### Gate 7: the power will not go away

It wants: the charger connected, or a battery at 30 % or more. A computer without a battery always passes.

- Code `P0603`. Read from `/sys/class/power_supply`.
- Why: a power cut at the wrong moment is a bad idea while `/usr` is open.
- Fix: connect the charger.

### Gate 9: `loose` came first (hotfix only)

It wants: `loose` has been open for at least 10 minutes in this boot.

- Code `P0417`.
- Why: you must have lived with the temporary change before you make it last.
- Fix: run `pry loose` (all its gates apply), wait ten minutes, run `pry hotfix`.

### Gate 8: you say it

It wants, with a terminal: you type this sentence, exactly, when asked:

```
I accept that puzzlebox may break on 2026-12-19
```

Your computer's name and today's date go in the sentence. Without a terminal, `--machine NONCE` replaces it.

- Codes `P0108` (the sentence does not match), `P0901` (no usable nonce), `P0904` (the nonce is too old).
- Why: it is the one step that cannot be done by a script that did not read the message.
- A mismatch gives a diagnostic that says only how many words you typed, not what was wrong.

## Reading a diagnostic

Every refusal has the same shape. This one is real output of the test setup (see
[A complete walk-through](#a-complete-walk-through)):

```
pry: error[P0207]: unsatisfied precondition in instantiation of 'gate<level::loose, 2>'
  --> /sysroot/ostree/deploy/default/deploy/967ec5dd...152304c.0
   |
   | deployment[0] { booted: true, pinned: false, staged: false }
   |                               ^^^^^^^^^^^^^ expected `true`
   |
   = note: required by 'level::loose' -> 'gate<2>' -> 'invariant<rollback_reachable>'
   = note: candidate deployments considered: 2 (0 pinned)
error: aborting; 6 gate(s) not evaluated (P0207 is fatal)
```

Line by line:

1. `error[P0207]` is the code. The text says which level and which gate failed.
2. `-->` is what was examined: a file, a deployment or a command.
3. The line after `|` is the state that was read, written like a data structure. The carets mark the value that does
   not satisfy the gate, and `expected` says what would.
4. `= note:` lines say which rule required it, and some extra facts. The name after `invariant<` is the gate's
   name. They never say what to do.
5. The last line says how many gates after this one were not checked. "0 gates not evaluated" means it was the last.
   A diagnostic outside the gate sequence ends with `error: aborting (CODE is fatal)`. A warning ends with
   `warning: continuing (CODE is not fatal)`.

To find what to do, read the page of the code: `man pry-P0207` or
[pry-P0207](../../system_files/usr/share/doc/pry/pry-P0207.md). Each page has the same parts: MEANING, GATE, RATIONALE
(the real purpose), STATE (the exact command `pry` used), RESOLUTION, VERIFICATION and SEE ALSO. Also `man pry`,
`man pry-gates` and `man pry-errors`. The same files are in `/usr/share/doc/pry/` as Markdown, so a program or an AI
assistant can read them.

With `--json`, the diagnostic is one JSON object and nothing goes to standard error:

```
{"ok": false, "command": "loose", "diagnostic": {"code": "P0207", "kind": "error", "title": "...", "location": "...",
"snippet": [{"line": "...", "mark": "...", "label": "..."}], "notes": ["..."], "gates_not_evaluated": 6}}
```

(One line in reality.) A success is `{"ok": true, "command": "...", "result": {...}}`, plus `"closing"` when a level was
opened.

## The codes

Every code has a page.

| Code | Gate | Meaning |
|---|---|---|
| [P0001](../../system_files/usr/share/doc/pry/pry-P0001.md) | none | malformed invocation |
| [P0103](../../system_files/usr/share/doc/pry/pry-P0103.md) | 1 | attestation token absent or stale |
| [P0108](../../system_files/usr/share/doc/pry/pry-P0108.md) | 8 | typed sentence or confirmation does not match |
| [P0207](../../system_files/usr/share/doc/pry/pry-P0207.md) | 2 | booted deployment is not pinned |
| [P0211](../../system_files/usr/share/doc/pry/pry-P0211.md) | 4 | an update is staged |
| [P0215](../../system_files/usr/share/doc/pry/pry-P0215.md) | 4 | not enough free space for the overlay |
| [P0302](../../system_files/usr/share/doc/pry/pry-P0302.md) | 3 | no pinned Put snapshot younger than 24 h |
| [P0405](../../system_files/usr/share/doc/pry/pry-P0405.md) | 5 | cooldown after `pry arm` not over |
| [P0417](../../system_files/usr/share/doc/pry/pry-P0417.md) | 9 | `loose` has not been open long enough for `hotfix` |
| [P0430](../../system_files/usr/share/doc/pry/pry-P0430.md) | none | open for more than 30 days (a warning) |
| [P0501](../../system_files/usr/share/doc/pry/pry-P0501.md) | 6 | no valid invoking user |
| [P0502](../../system_files/usr/share/doc/pry/pry-P0502.md) | none | not running as root |
| [P0603](../../system_files/usr/share/doc/pry/pry-P0603.md) | 7 | battery low and no AC power |
| [P0701](../../system_files/usr/share/doc/pry/pry-P0701.md) | none | level is not implemented (`graft`) |
| [P0712](../../system_files/usr/share/doc/pry/pry-P0712.md) | 10 | unexplained files in `pry diff` |
| [P0713](../../system_files/usr/share/doc/pry/pry-P0713.md) | 10 | package not in any repository |
| [P0730](../../system_files/usr/share/doc/pry/pry-P0730.md) | 11 | test build failed |
| [P0801](../../system_files/usr/share/doc/pry/pry-P0801.md) | none | the system mechanism refused |
| [P0802](../../system_files/usr/share/doc/pry/pry-P0802.md) | none | state precondition of the command not met |
| [P0901](../../system_files/usr/share/doc/pry/pry-P0901.md) | 8 | no usable nonce |
| [P0904](../../system_files/usr/share/doc/pry/pry-P0904.md) | 8 | nonce expired |

The first digits group them: P00xx invocation, P01xx attestation, P02xx system, P03xx data, P04xx time, P05xx identity,
P06xx power, P07xx levels, P08xx mechanism, P09xx machine callers.

- `P0801` means a program that `pry` runs (`rpm-ostree`, `bootc`, `ostree`, `umount`) refused or answered something
  unreadable. The first line of its message is in the notes, and so is the state `pry` believes the system is in.
  Compare with `rpm-ostree status` and `findmnt /usr`, and restart if in doubt.
- `P0430` is only a warning. After 30 days open, every `pry` command except `pry log` prints it before doing its work.
  It never blocks.

## Machine callers

When standard input is not a terminal (a script, an AI assistant), gate 8 cannot ask for the sentence. The caller does
this instead:

1. `sudo pry explain --json`: read the state, and take the `nonce` from the answer.
2. Within 600 seconds: `sudo pry loose --attest=VALUE --machine NONCE`.

A nonce works once, only for the user and the boot that asked for it. `pry` keeps only a fingerprint of it
(`/var/lib/pry/nonces.json`) and holds at most 16 at a time. The same step is used by `pry reset` in place of its
confirmation. `--machine` with a terminal is refused (`P0001`): a person types the sentence.

The `explain` output has these fields: `booted`, `pinned`, `staged`, `unlocked`, `marker_level`, `open_since`,
`armed_s`, `ac`, `battery`, `put_pinned_within_24h`, `free_mib`, `user`, `boot_id`, `nonce`, `nonce_ttl_s`. A
caller can see from them which gate would fail, before it tries.

## diff

`pry diff` lists everything that differs from the image, with one letter in front.

```
D /usr/bin/old-tool  (whiteout)
A /usr/local  (dir)
A /usr/local/bin  (dir)
A /usr/local/bin/mytool
M /usr/share/doc/hello.txt
pry: diff: 5 change(s) against the image (development)
```

- `A` added, `M` changed, `D` deleted, `R` a renamed directory. A directory that replaces the one underneath is `M`,
  and what it hides is `D`.
- It does not compare two file systems. It reads the writable layer of the overlay, which holds exactly what was
  added or changed, and checks each entry against the untouched tree underneath. That is why it is fast and exact.
- The word in brackets at the end is the state: `development` for `loose`, `hotfix`.
- With nothing open, `pry diff` prints `P0802`.
- `--json` gives `state`, the `upper` directory, and `entries` (each with `status`, `path`, `type`, `detail`).

The layer for `loose` is `/sysroot/ostree/deploy/OS/backing/CHECKSUM.SERIAL/usr-transient/upper`. The layer for
`hotfix` is `/sysroot/ostree/deploy/OS/deploy/CHECKSUM.SERIAL/.usr-ovl-upper`. The untouched tree is
`/sysroot/ostree/deploy/OS/deploy/CHECKSUM.SERIAL/usr`.

## log

`pry log` prints `/var/log/pry.log`, one line per command, successes and refusals:

```
2026-12-19T18:06:40+0100 uid=1000 user=anna cmd=["pry", "loose", "--attest=<token>"] result=P0207
```

The line holds the time, your user id and name, the command (attestation values and nonces replaced by
`<token>` and `<nonce>`) and the result: `ok` or the code. The file is world-readable and only ever appended to. `pry
log` itself is not logged.

## Keep it: fork

*New in 0.9.* An update throws away what you changed with `loose` or `hotfix`. `pry fork` keeps it: it reads what is
different, and builds a system of your own from the PuzzleOS image plus your changes. When there is an update, the
system is built again with the newest image, and your changes go in again.

You need about 20 GB of free space, and time: the first build downloads about 4 GB.

1. Open the system (`loose` or `hotfix`) and change what you want. `sudo dnf install NAME` works while it is open,
   and so do scripts that install things.
2. Run it once. It stops and writes a list of the files that no package explains:

   ```
   sudo pry fork
   ```

   ```
   pry: error[P0712]: unsatisfied precondition in instantiation of 'gate<level::fork, 10>'
     --> /var/lib/pry/fork.notes
      |
      | delta { files: 3, explained: 0, unexplained: 3 }
      |                                 ^^^^^^^^^^^^^^ expected `0`
   ```

3. Give each one a line. Open the list with `sudoedit /var/lib/pry/fork.notes`:

   ```
   keep /usr/bin/mytool my own script
   keep /usr/share/icons/MyIcons/ the icons I like
   drop /usr/bin/test
   ```

   | Word | Meaning |
   |---|---|
   | `keep PATH REASON` | It comes along. The reason is for you, a year from now |
   | `force PATH REASON` | It comes along, even if a newer image has changed the same file |
   | `drop PATH` | It stays behind |

   A path that ends in `/` speaks for everything below it. A path with a space goes in double quotes.
4. Run `sudo pry fork` again. It shows what it takes along, asks for the sentence of gate 8, builds, and ends with:

   ```
   you stayed.
   ```

5. Restart. `/usr` is closed again, with your changes in it. The system before stays in the boot menu.

Good to know:

- **Packages** are taken by name and come fresh with every update. Without a line in the list: only files need one.
- **A repository you added** (Copr, RPM Fusion) is a file in `/etc/yum.repos.d`, and it is on the list. If you drop it,
  packages that only it has are refused (`P0713`). So are packages from a downloaded file.
- **When a newer image has changed a file that you changed too**, the build stops and names it. Your running system
  stays as it is. Decide with `force` or `drop`, then `sudo pry fork`.
- **More changes later:** open the system again, change it, and fork again. It adds to the first fork.
- **Kernel modules cannot come along.** They fit one kernel only.
- **Settings in `/etc` and your files** are not part of it. They stay on the computer anyway.
- **Undo:** `sudo pzback` goes back to the plain PuzzleOS. The fork is a [piece](pieces.md) named `forked`.

Tested in a virtual machine on 2026-12-30: niri and other packages, a removed package, own and changed files, two forks
after another, the stop when the image has changed the same file, and a restart after each. Not tested: a real laptop,
an update to a really newer image, a repository of your own.

## Reset

`pry reset` is how you drop a `hotfix`.

- If the system is open as `loose`, it only explains: `pry: reset: loose is not persistent; the next restart drops
  every change in /usr` and changes nothing. Restart.
- If it is open as `hotfix`, it asks you to type `reset` (or takes `--machine NONCE`) and runs `bootc rollback`. That
  queues the untouched copy of the same system, which `ostree admin unlock --hotfix` keeps next to the unlocked one.
  After the restart, every hotfix change is gone. It also throws away an update that was staged.
  If that untouched copy is not there, `pry reset` refuses with `P0802`.
- On success the last line is `return while you can.`
- With nothing open, `P0802`.

## After the level is open

- `findmnt /usr` shows an overlay while `/usr` is writable.
- New terminals print `pry: /usr is writable (loose). This system is not what the image says it is.` once. `fastfetch`
  shows the line `open: /usr is writable`.
- A marker file `/var/lib/pry/tainted` records level, start time, boot id and system. A `loose` marker counts only in
  the boot that made it. A `hotfix` marker counts only while the same system is booted.
- Not yet shown while open: the Help Center and `put status`. (The first design planned it; it is not built.)
- A system update replaces the hotfix: after it, `/usr` is the new image again and your changes are gone. To keep them,
  [fork](#keep-it-fork) first.

## A complete walk-through

You want to try a change in a system file. This goes from a closed system to an open one and back.

**Output below** comes from the test setup, which runs the real `pry` program against a pretend computer named
`puzzlebox`, for user `anna`. On your machine paths, numbers and the value are different.

1. **Get ready.** If an update is waiting, restart. Then pin the system and cover your files:

   ```
   sudo ostree admin pin 0
   put snap "before pry"
   put pin 12
   ```

   (`put snap` prints the number to use instead of 12.)

2. **Arm it, and wait a minute.**

   ```
   sudo pry arm
   ```

   ```
   pry: armed; boot b98cf58d, user anna
   ```

3. **Read the notice.** Take the value from item 4.

   ```
   sudo pry --read
   ```

   ```
   pry opens the read-only system for writing. Read all of this.

     1. /usr stops being a verified image. Nothing below it is checked while it is open.
     2. The update that arrives next does not know what you changed. Hotfixes are dropped by it.
     3. A broken /usr can leave the machine unable to boot. The rollback entry is the way back.
     4. The reference value of this notice is f056e8. It appears here and nowhere else.
     5. Put snapshots protect your files. They do not protect the system.
     6. What you change here is not reproducible. Nobody can restore it, unless you fork it.
     7. Firmware, Secure Boot keys, other deployments and Put snapshots stay read-only.

   If any of this is unclear, stop.
   ```

4. **Open it as `loose`.** If a gate fails you get a diagnostic like the one above. Read the page of its code, fix it
   and run the same command again.

   ```
   sudo pry loose --attest=f056e8
   ```

   It asks you for the sentence, with your computer's name and today's date:

   ```
   pry: type the following sentence to continue:
     I accept that puzzlebox may break on 2026-12-19
   >
   ```

   After you type it exactly and press Enter:

   ```
   pry: loose: /usr is writable until the next restart

   return while you can.
   ```

5. **Make your change** in `/usr`, as root. For example edit a file with `sudo`.

6. **Look at it.**

   ```
   sudo pry diff
   ```

   ```
   M /usr/share/doc/hello.txt
   pry: diff: 1 change(s) against the image (development)
   ```

7. **Decide.** Four ways out:

   - **Restart.** Everything is gone, the system is the image again. This is the normal end.
   - **Keep it until the next update:** wait at least 10 minutes after step 4, then `sudo pry hotfix --attest=VALUE`
     (the same value, the same boot, the same day; the arming of step 2 is still valid). `pry` takes the loose layer
     off, makes the persistent one and replays your changes into it.
   - **Keep it for good:** `sudo pry fork`, see [Keep it: fork](#keep-it-fork).
   - **Drop a hotfix:** `sudo pry reset`, type `reset`, restart.

8. **If the system does not start.** After `loose`, restart. After `hotfix`, choose the second entry in the boot menu
   (Esc right after switching on shows the menu): the clean copy of the same version. `pry` does not touch your files;
   use [Put](put.md) if you need an older version of one.

What was tested: in a virtual machine, all gates in order, `loose`, `diff`, `hotfix` after `loose`, a restart,
`reset` and another restart gave the results above. On a laptop, none of it.

## What is not built

- `pry fork`: turning your changes into your own image (`P0701`). `P0712` and `P0730` are reserved for its checks.
- `pry graft`: reserved, prints `P0701`.
- The marker is not yet shown by the Help Center or by `put status`.
- Running `pry` on a computer: it has not been tried on real hardware.

For a permanent change, today, build your own image: [Make your own version](make-your-own.md).

## Files

`/usr/bin/pry`, `/usr/lib/pry/prylib.py`, `/var/lib/pry/` (`arm.json`, `nonces.json`, `tainted`), `/var/log/pry.log`,
`/etc/profile.d/puzzleos-pry.sh`, `/usr/share/doc/pry/`, `/usr/share/man/man8/pry.8`, `/usr/share/man/man7/pry-*.7`.
The documentation is generated from the program by `tools/gen-pry-docs.py` and checked by `tests/pry/test-pry.py`
(see [Testing](testing.md)).
