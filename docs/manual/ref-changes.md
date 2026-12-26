# puzzle changes

Every option of `puzzle changes`, which lists what is different between two systems on the disk. The short guide is in
[Updates and going back](updates.md#what-changed). *New in 0.6, which is not released yet.*

## Synopsis

```
puzzle changes [--next | FROM [TO]] [--all] [--json]
puzzle changes list
puzzle changes notice [on|off]
```

It changes nothing on the system, needs no root and no internet, and reads only what is on the disk.

## Which systems are compared

| Command | Compares |
|---|---|
| `puzzle changes` | The system that was there before the running one, with the running one. |
| `puzzle changes --next` | The running one, with the one that starts next (a waiting update or a rollback). |
| `puzzle changes FROM` | System number FROM, with the running one. |
| `puzzle changes FROM TO` | Any two, by their numbers from `puzzle changes list`. |

"Before" means: of the versions of the same puzzle, the one that arrived on this computer last before the running
one. If there is none (you went back), the newer one you left is used, and the first line starts with `from`. If there
is no other version of the same puzzle, another puzzle on the disk is used, with a note that says so.

| Case | What you get |
|---|---|
| Only one version on the disk (a new installation) | A sentence: there is nothing to compare it with. If an update waits, it says so. |
| The same version twice (for example after `bootc switch` to another tag of the same image) | Copies of one version are never compared with each other. `--next` and `FROM TO` say in one sentence that they are the same. |
| The next start uses something that is not a newer version (you went back, or another puzzle is the default) | It is not called an update: `the next start uses a different system`. |
| Two builds that carry the same version number (a puzzle you rebuilt) | A note says so; the lines below show what differs. |
| A puzzle you built (`pzmk`) | Compared with that puzzle's own earlier build. On its first start, with another system on the disk. |

## Options

| Option | What it does |
|---|---|
| `--next` | See above. |
| `--all` | Also names every added and removed program, every changed package and every CVE number. The last two are one entry per line, never wrapped. |
| `--json` | Prints the same as data. With `--all` it includes the packages. |

## The lines

In this order:

| Line | What is in it |
|---|---|
| kernel | Linux, the boot loader, general firmware. |
| sound | PipeWire, WirePlumber, ALSA, sound firmware. |
| network | NetworkManager, Wi-Fi, network firmware, Bluetooth, the firewall. |
| desktop | The login screen and the desktop: KDE Plasma, KDE libraries, Qt, or GNOME, Cinnamon, Xfce, COSMIC, Sway, niri. |
| browser | A browser that is part of the system: Firefox, Chromium, Chrome, Brave, Vivaldi, LibreWolf, Falkon, GNOME Web. Base ships Firefox from Flathub, so it usually has no such line. |
| graphics | Mesa, the NVIDIA driver, graphics firmware, Xwayland. |
| our programs | PuzzleOS's own tools, compared file by file (they are not packages). Of the spare piece only its own code counts, not the kernel built into it. |
| security | Only if there is something: see below. |
| added, removed | Programs that have an entry in the menu, by their names. Without `--all` the first four. |
| smaller parts | The number of all other packages that changed, came or went. |

A line is left out when nothing of its kind is installed. `parts changed` means the version shown is the same, but a
package that belongs to it is different. `(older)` marks a version that went down.

The text is wrapped to the width of the terminal, at most 96 columns; on a very narrow one the entries go under their
label. Into a pipe or a file it is always 96 columns wide.

**Security.** The list counts CVE numbers (the public numbers of security holes) that are named in the change notes of
newer packages, in notes written after the package you had was built. That is all the computer can tell without the
internet. Fixes without a CVE number in the notes are not counted, so a missing line does **not** mean that an update
had no security fixes.

Apps from Flathub (Base gets Firefox from there) and programs in `flpkg` containers are not in the list.

## The notice

At login, `/etc/xdg/autostart/puzzle-changes-notice.desktop` runs `puzzle changes _notice`. It sends one notification
if the running system is newer than the one before and its kernel (Linux), graphics or desktop changed. It does this
once for each version, then ends. Nothing stays running. There is no notification after going back.

The title is `PuzzleOS was updated`, the text `Changed: kernel, graphics. To see what: puzzle changes` (with the parts
that changed, out of kernel, graphics and desktop). `graphics` includes graphics firmware and Xwayland, `desktop`
includes the KDE libraries and Qt, so it shows after most bigger updates. It does not show: at the first start of a new
installation, for a change to anything else only (sound, network, browser, our programs, the boot loader), in a live
session, or for root. If it cannot be shown, or the file below cannot be written, it says nothing; a failed
notification is tried again at the next login.

`puzzle changes notice off` turns it off for your account, `puzzle changes notice on` turns it on again, and
`puzzle changes notice` says which it is.

| File | What |
|---|---|
| `~/.config/puzzleos/changes-notice-off` | Exists while the notice is off. |
| `~/.local/state/puzzleos/changes.json` | The versions you were already told about. |

The notice was never seen in a real session: not on a desktop, not in a virtual machine.

It is a setting of your account, so run these without `sudo`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Done. Also when there is nothing to compare, and when the reader of a pipe stops early. |
| 2 | Wrong use. |
| 4 | The systems or a package list could not be read. |
