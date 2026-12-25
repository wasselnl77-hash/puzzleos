# Share a puzzle (spec, 2026-12-25)

`puzzle share [NAME]` writes one text file from a puzzle. `puzzle get LINK-or-FILE` reads it, shows it, asks, and saves
it as a new recipe. Neither builds, installs or uploads anything. Code: `pzlib/share.py`. Format reference:
[manual/ref-share.md](manual/ref-share.md).

## Format 1

```
puzzleos-share 1
name tiny-games
description A small system for games.
puzzleos 45.20261220.0
recipe 1
desktop tiny
...
```

The magic line with the format version, `name` (required), `description` and `puzzleos` (made with; optional), then a
recipe as in [PIECES-SPEC.md](PIECES-SPEC.md). No comments, no empty lines, printable ASCII and LF only, at most 16 KiB
and 200 lines. CR LF and a missing last line break (gists, Windows editors) are normalised first; nothing else is. Anything not known is refused and named. A change to the format needs a new number.

## Threat model

The file and the server are hostile. The person, this computer's signed image, the package repositories it has enabled
(Fedora's, and on the PuzzleOS image Universal Blue's `akmods`) and Flathub are trusted.

| Attack | Defence |
|---|---|
| Code in the puzzle | The format has no field for files, scripts, run lines, services or repositories |
| Options, paths, URLs as names | The recipe patterns; also refused: `*.rpm`, `*.flatpakref` and the like |
| Another software source | Base image and pieces are the receiver's; packages named like ones that add repositories (`*-release`, `*-repos`, `*-repository`, `fedora-repos*`) are refused; this is a rule on names |
| The receiver's own pieces (they may run code) | A shared file may name only pieces of the signed image |
| The screen shows something else than what runs | Only printable ASCII; the file is printed behind a `\|` bar, long lines cut into pieces |
| The file answers the question | Question after parsing, needs a terminal, no `--yes`; the file is never standard input |
| Path tricks in names | `name` is a puzzle name (a to z, digits, `-`); an existing puzzle is never written over |
| Network | https only, certificate checked, redirects only to https (5), 16 KiB, 30 s in all, no cut downloads |
| A flaw in the code that reads from the server | The download runs in a child as `nobody`, no groups, `no_new_privs`, resource limits, terminal and other files closed; the parent kills it and checks the bytes itself |
| Personal data leaving | Comments dropped; names only; `name` and `description` checked for user, real and computer names, paths, addresses, long keys (package and app names are not checked) |

## Decisions

- **No code in a shared puzzle.** A piece with `files/` or `build.sh` runs as root while the image is built. Showing a
  script and asking does not protect somebody who cannot read scripts, and that is most people who would use a link.
- **Own pieces** are left out. For each own extra, `share` asks whether its package and app names travel as plain lines.
  Files, scripts, services and removals never do. An own desktop or shell makes the puzzle unshareable.
- **No `remove` lines.** The recipe has none, and a stranger removing packages adds risk. Removals happen only through
  pieces of the signed image; `get` lists them.
- **`get` saves a puzzle, not `/etc/puzzle/recipe`**, so nothing of the running system changes (same as `pznew`).
- **No `--yes`** for `share` or `get`.
- **A saved puzzle is listed as not built yet** (`pzmenu`, the screens). The screens can build it; a failed build keeps
  the recipe (a failed New puzzle does not).
- **An older tools image has no `/usr/bin/puzzle`.** The copy step skips that one file, so the build goes on and the new
  puzzle is as old as the tools image.
- **The list of risky names is a hint**, not a filter. Every package in Fedora can run code as root when it is installed.

## Not proven

- No real build of a puzzle that came from `get`, and no `get` as real root on a PuzzleOS system.
- No download from GitHub or a gist; the tests use a local https server with their own certificate.
- The puzzle screens were driven in a pseudo terminal with a stub, not on a real system or from the boot menu.
- ASCII look-alikes (`l` and `1`, a typo name that exists in Fedora or on Flathub) are not detected.
- The check for personal data knows the names on this computer and a few shapes. It cannot know a nickname or an address
  written in words. The person reads the whole file before it is written.
- The drop to `nobody` was run as root of a user namespace, not as real root on PuzzleOS with its SELinux policy. The
  child keeps the SELinux context of the command.
- The skipped tool was tried by running the copy script on directories, not in an image build.
- The file is not signed: a link shows what its server says today, not who wrote it.
