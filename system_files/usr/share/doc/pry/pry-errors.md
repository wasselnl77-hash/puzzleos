# pry-errors(7): the diagnostics of pry

## DESCRIPTION

Every diagnostic pry prints has this shape:

```
pry: error[CODE]: TITLE
  --> LOCATION
   |
   | THE STATE THAT WAS READ
   |     ^^^^^^^^^ what was expected
   |
   = note: ...
error: aborting; N gate(s) not evaluated (CODE is fatal)
```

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

- `P0001`  malformed invocation (error)
- `P0103`  attestation token absent or stale (error)
- `P0108`  typed sentence or confirmation does not match (error)
- `P0207`  booted deployment is not pinned (error)
- `P0211`  an update is staged (error)
- `P0215`  not enough free space for the overlay (error)
- `P0302`  no pinned Put snapshot younger than 24 h (error)
- `P0405`  cooldown after pry arm not over (error)
- `P0417`  loose has not been active long enough for hotfix (error)
- `P0430`  system has been open for more than 30 days (warning)
- `P0501`  no valid invoking user (error)
- `P0502`  not running as root (error)
- `P0603`  battery low and no AC power (error)
- `P0701`  level is not implemented (error)
- `P0712`  unexplained files in pry diff (error)
- `P0713`  package not in any repository (error)
- `P0730`  test build failed (error)
- `P0801`  the system mechanism refused (error)
- `P0802`  state precondition of the command not met (error)
- `P0901`  no usable nonce (error)
- `P0904`  nonce expired (error)

The page of a code is `pry-CODE`(7), for example `pry-P0207`(7), and /usr/share/doc/pry/pry-CODE.md.
