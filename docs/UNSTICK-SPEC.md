# Unstick (2026-12-25, tried in a virtual machine, not on a real computer)

A recovery that asks. User idea: notice a broken setup (100 Hz and black), but "i do what i want".

## Rules
1. A person who can answer is asked. 2. Alone only after two failed starts of a new version. 3. One change, never a
reset. 4. It says what it did; `unstick undo` brings it back. No guessing what is broken: only what differs.

## Decisions
- Last known good: a graphical session of >= 5 minutes that ended (user unit, ExecStop). Stored: its start time and the
  booted checksum, last 5, in `~/.local/state/unstick/good.json`. Compared with the newest Put snapshot not newer than
  that start. No session recorded: the newest snapshot before this boot, and the output says so.
- No second snapshot system: home = Put; `/etc` = previous deployment, else `/usr/etc`; system = ostree deployments.
  Only the files that are about to be replaced are copied (for undo).
- Home: a fixed list of folders (`kinds.DIRS`), so browser profiles and keyrings are never read. One item = one kind of
  key in one file (KConfig and KWin's JSON are merged key by key).
- Noise, found in the VM: not listed are the GTK files Plasma writes, the first panel layout, KWin's tiling layouts,
  `[$...]` groups, shortcuts that were only registered, one screen being renumbered, and files not touched since the
  last good session began. Files without a name of their own (`kinds.rank`) come after settings.
- pzsync (saved puzzles) carries `/etc/hostname` and a few others and keeps the newer by time, so a put back and an
  undo both stamp the file with the current time.
- Root never reads or writes a home folder with root's rights (`core.as_user`). Paths are walked without following
  links. `/etc` writes need root-owned folders. The pkexec helper takes a file name or checksum, never content.
- Boot entry: a marked block in `custom.cfg`, built from the default deployment's BLS file like the puzzle screens;
  target `unstick.target`; `menu-login` asks for the account password (PAM), no root shell.
- Own boot counter, not greenboot: greenboot (greenboot-rs) reboots by itself after a failed health check and counts
  with `boot_counter`, which needs GRUB's `08_fallback_counting`; bootupd's static config on PuzzleOS does not have it
  (read on the running system). Ours is one variable, `unstick_try` (0, 1, 2, fell), in the same custom.cfg block.
- Armed at shutdown (after `ostree-finalize-staged`) only if the new default is newer and never started. Cleared by a
  start that works. After a fallback: `ostree admin set-default`, the digest is held (a staged copy is removed with
  `rpm-ostree cleanup --pending`), a notice is shown.
- No running process: oneshot units, one timer that stops itself, two path/boot hooks.
- Key: Meta+Ctrl+Backspace, a terminal with `unstick`. No new window of our own.

## Seen in a VM (UEFI, image built from testing-749fd24 plus this branch)
The boot entry and the screen with PAM (wrong password, Ctrl+C restarts, Ctrl+Alt+F2 is only a login); put back and
undo from there and from the desktop; Meta+Ctrl+Backspace; a session recorded at shutdown; GRUB counting to 2 and
taking the previous version on the third start, after two power-offs and after a truncated initramfs; home files
unchanged (checksums); no second swing; a held version staged again removed (on the retry after 30 s); updates that
start are kept; `auto off`; an `/etc` change with SELinux enforcing; no AVC from Unstick.

## Not proven
A real computer; encrypted disks and keyboard layout at the boot screen; sound and network changes; non-Plasma
sessions; whether an update keeps `/etc` modification times. No test can show a monitor going black.

Since flshbos (docs/FLSHBOS-SPEC.md): the counter goes on into the previous version and then to the spare piece, whose
boot entry replaces Unstick's. The Unstick entry and screen are only used while no spare piece is on /boot.
