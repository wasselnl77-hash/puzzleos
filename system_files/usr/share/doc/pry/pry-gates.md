# pry-gates(7): the gates of pry

## DESCRIPTION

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

```
pry: error[P0207]: unsatisfied precondition in instantiation of 'gate<level::loose, 2>'
  --> /sysroot/ostree/deploy/default/deploy/<checksum>.0
   |
   | deployment[0] { booted: true, pinned: false, staged: false }
   |                               ^^^^^^^^^^^^^ expected `true`
   |
   = note: required by 'level::loose' -> 'gate<2>' -> 'invariant<rollback_reachable>'
   = note: candidate deployments considered: 2 (0 pinned)
error: aborting; 6 gate(s) not evaluated (P0207 is fatal)
```

## After success

The level is applied by the system's own mechanism, a marker is written (see pry(8)), and the last line printed, alone, is:

```
return while you can.
```

It is printed after a successful `loose`, `hotfix`, and the reset of a hotfix, never after a failure. After a `fork` it is:

```
you stayed.
```
