# pry: making the read-only system writable (spec, approved by the user 2026-12-18)

`pry` opens the read-only PuzzleOS system for people (and AIs) who want to tinker. It is deliberately hard to
use: terminal only, no GUI, no Help Center page, no menu entry, nothing in the docs a beginner reads. Every
obstacle has a real safety purpose, and every error is cryptic like a C++ compiler diagnostic but has an exact
meaning that is documented in depth.

Status: stage 1 built (everything except `fork`), not yet tried on a real system.

## Levels

| Command | Effect | Lasts | Mechanism |
|---|---|---|---|
| `pry loose` | `/usr` writable (overlay over the image) | until restart | `bootc usr-overlay` |
| `pry hotfix` | same, persistent | until the next system update | `ostree admin unlock --hotfix` |
| `pry fork` | the changes become the user's own image | permanent, survives updates | Containerfile from `pry diff`, local build, `bootc switch` |
| `pry reset` | drop all changes at the next restart | | |

Helpers: `pry arm`, `pry --read`, `pry diff` (every file changed compared to the image), `pry log` (every pry
command run, who, when), `pry explain` (whole state in one block + a one-time nonce), `--json` everywhere.

What stays read-only: the signed image underneath the overlay, the other deployments in the boot menu, firmware
and Secure Boot keys, Put snapshots (`put fork N` makes a writable copy instead).

## Gates (all must pass; evaluated in order; the first failure aborts)

1. Attestation: `pry --read` prints the warnings with a code embedded in the text, derived from
   (machine-id, date, sha256 of the text); `--attest=<6 hex>` must match; valid for one session.
2. The booted deployment is pinned (`ostree admin pin 0`).
3. A pinned Put snapshot younger than 24 h exists.
4. No staged update is pending.
5. At least 60 s since `pry arm`.
6. Run via sudo as a real user (SUDO_USER set), not from a root shell.
7. On AC power, or battery >= 30 %.
8. The typed sentence: `I accept that <hostname> may break on <YYYY-MM-DD>` (interactive only).
Extra for `hotfix`: `loose` has been active >= 10 min in this boot. Extra for `fork`: `pry diff` contains no
unexplained files (each changed file needs a line in the fork's notes), and a local test build succeeds.
Machine callers (stdin not a tty): `--machine NONCE` with a nonce from `pry explain` younger than 600 s,
replacing gate 8.

Tainted state: while pried open, fastfetch, the Help Center and `put status` show it, and new terminals print one
line about it. After 30 days open: a warning only (P0430), never a block.

## Diagnostics

Style: dry, compiler-like, no jokes, no hints in the error itself (at most
`help: no help is emitted for this diagnostic`). Example:

```
pry: error[P0207]: unsatisfied precondition in instantiation of 'gate<level::loose, 2>'
  --> /sysroot/ostree/deploy/default/deploy/3f9c1e…d2.0
   |
   | deployment[0] { booted: true, pinned: false, staged: false }
   |                                   ^^^^^^^^^^^^^ expected `true`
   |
   = note: required by 'level::loose' -> 'gate<2>' -> 'invariant<rollback_reachable>'
   = note: candidate deployments considered: 2 (0 pinned)
error: aborting; 6 gate(s) not evaluated (P0207 is fatal)
```

| Range | Area | Codes |
|---|---|---|
| P01xx | attestation | P0103 attest token absent/stale; P0108 sentence mismatch |
| P02xx | system invariants | P0207 booted deployment not pinned; P0211 update staged; P0215 not enough space |
| P03xx | data invariants | P0302 no pinned Put snapshot < 24 h |
| P04xx | timing | P0405 cooldown after `pry arm`; P0417 `loose` too young for `hotfix`; P0430 open > 30 days (warning) |
| P05xx | identity | P0501 root shell without SUDO_USER |
| P06xx | power | P0603 battery < 30 % without AC |
| P07xx | fork | P0712 unexplained files in `pry diff`; P0730 test build failed |
| P09xx | machine callers | P0901 no nonce; P0904 nonce expired |

## Documentation (deep, but not advertised)

`man pry`, `man pry-gates`, `man pry-errors`, and one page per code (`man pry-P0207`), plus the same as Markdown
in `/usr/share/doc/pry/` (readable by AIs). Every code page has: MEANING, GATE, RATIONALE (the real purpose),
STATE (the exact command pry uses to check it), RESOLUTION, VERIFICATION, SEE ALSO. Nothing tells a beginner
to start with `man pry`.

## The one joke

After every gate passed and the level was applied successfully, pry prints one final line, alone:

```
return while you can.
```
