# Share: the file format and the commands

This page lists every option of `puzzle share` and `puzzle get` and every rule of the shared file, format 1. The guide
is [Share a puzzle](share.md).

## Synopsis

```
puzzle share [NAME] [--as NAME] [--description TEXT] [-o FILE]
puzzle get LINK-or-FILE [--dry-run] [--as NAME]
puzzle nvidia [key]
puzzle rice [save | try | keep | undo | show | rm | share | get] ...
puzzle help
```

| Part | Meaning |
|---|---|
| `share NAME` | The puzzle to share. Without it: the running system's recipe |
| `share --as NAME` | The name written into the file. Default: the puzzle name, else `my-puzzle` |
| `share --description TEXT` | One line. Without the option it asks; empty is allowed |
| `share -o FILE` | Where to write. Default: `NAME.puzzle` in the current folder. Never overwrites |
| `get --dry-run` | Only show. Needs no root and no terminal |
| `get --as NAME` | The name of the new puzzle. A taken name gets `-2`, `-3` and so on |

`puzzle nvidia` and `puzzle rice` have their own pages: [NVIDIA graphics](nvidia.md), [Rice](rice.md).

`share` and `get` ask before they write and need a terminal for it. There is no `--yes`. `share` needs no root. A puzzle
that is not running and has no recipe of its own cannot be read; start it and run `puzzle share` there.

`get` saves `/var/lib/puzzle/puzzles/NAME/recipe` and `puzzle.json`, as `pznew` does, with the same checks for room.
Exit codes: as for the [pz commands](ref-pieces.md#exit-codes).

## The file

```
puzzleos-share 1
name tiny-games
description A small system for games.
puzzleos 45.20261220.0
recipe 1
desktop tiny
shell zsh
piece gaming
option dev editor helix
package htop
flatpak org.gimp.GIMP
```

| Line | Rule |
|---|---|
| `puzzleos-share 1` | First line, exactly. Another number is refused |
| `name NAME` | Required. 1 to 24 characters: `a` to `z`, digits, `-`; starts with a letter |
| `description TEXT` | Optional. At most 120 characters: letters, digits, spaces and `. , ! ? ' ( ) + -` |
| `puzzleos VERSION` | Optional: made with. Digits and dots. Shown, never acted on |
| `recipe 1` and after | A [recipe](ref-pieces.md#the-recipe): `desktop`, `shell`, `piece`, `option`, `package`, `flatpak` |

Rules for the whole file:

- Printable ASCII and LF only. No tab, control character, byte order mark or other letters.
- Before the check, two things are normalised and nothing else: CR LF becomes LF, and a missing line break after the
  last line is added. A carriage return anywhere else is refused.
- No comments, no empty lines.
- At most 16 KiB and 200 lines.
- Each header field at most once, before `recipe 1`. Unknown fields and keys are refused by name.
- A description may not hold a word over 30 characters, a word of 16 or more that mixes letters and digits, an IP or
  hardware address, or a disk identifier.
- Not accepted as names: a `package` ending in `.rpm` or one that can add a software source (`*-release`,
  `*-release-*`, `*-repos`, `*-repository`, `*-repositories`, `fedora-repos*`), a `flatpak` ending in `.flatpak`,
  `.flatpakref` or `.flatpakrepo`.
- `desktop`, `shell` and `piece` must be pieces of the receiver's signed image, of the right kind.
- `package` names are looked up in the repositories that are enabled: Fedora's and whatever else the system has
  turned on (PuzzleOS with Plasma also has Universal Blue's `akmods` repository for drivers). A file cannot add one.

## Links

`https://` only, with a plain host name and no user name. The certificate is checked. At most 5 redirects, each to
https. At most 16 KiB and 30 seconds in all, looking up the name and connecting included. The server must answer 200
with the plain file and say how long it is (a length or chunked). Proxy settings from the environment are not used.

The download runs in a child process that this command kills when the time is over. With `sudo`, the child first
becomes the user `nobody` without any group, can gain no rights again (`no_new_privs`), and has limits on processor
time, memory, open files, new files and new processes. The command checks the bytes itself.

A local file must be a plain file: links, devices and pipes are refused.

## What `share` leaves out

Comment lines of the recipe; your own pieces (their names, files, `build.sh`, services, removals); names that `get`
would refuse. For each own extra piece it asks whether its package and app names are written. It refuses the whole
puzzle if the desktop or shell is your own piece, or if `name` or `description` holds a user name, a real name or the
computer name of this computer.

## Risky names

`get` marks some package names that the file adds: programs that let other computers connect, network and password
attack tools, and basic or security parts of the system (kernel, systemd, SELinux, sudo and the like). The list is short
and incomplete. No mark does not mean safe.
