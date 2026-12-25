# The spare piece

A second, tiny system beside PuzzleOS, for the day PuzzleOS itself does not start or shows you nothing. It is a
terminal and a few tools. It does not read your screen settings, so a wrong setting cannot blank it.

> **Careful:** The spare piece is new. It has been tried in a virtual machine (Secure Boot, encrypted disk, German
> keyboard), and it put itself on a real laptop, but **nobody has started it on
> real hardware yet**. Keep a USB stick with the installer at hand.

## Which one you have

It puts itself on your computer after PuzzleOS has started properly once. In a terminal:

```
unstick spare
```

It says when your spare piece was built and with which kernel. If it says it is not on `/boot` yet, log in, wait a few
minutes and ask again. It also says so when `/boot` is too full for it.

## Start it

1. Switch the computer off (hold the power button if you have to) and on again.
2. In the boot menu choose **The spare piece**. If the menu is hidden, tap Esc right
   after switching on. If you land at a `grub>` line, type `normal`, press Enter, then tap Esc once.
3. If your disk is encrypted, type the disk passphrase. Press Enter on an empty line to change the keyboard layout,
   restart or switch off.
4. Type your account name and password.

The keyboard layout is the system's one, not the one you chose in the desktop settings.

It then says:

```
this is the spare. puzzleos is not running.
type help.
```

The shell is [flsh](https://github.com/wasselnl77-hash/flsh), which comes from FreeLFS, a system its author no longer
continues. It works much like bash.

## What you can type

| Type | What happens |
|---|---|
| `unstick` | The list of [Unstick](unstick.md): what changed. Type a number to put one thing back. |
| `unstick undo` | Takes that back again. |
| `back` | The previous version of PuzzleOS starts from now on. It names both versions and asks first. Administrator. |
| `look` | Goes to your files and lists them. `look Documents` goes into a folder. You cannot change them. |
| `rootshell` | A shell with all rights, after your password again. Administrator. |
| `help` | This list. |
| `reboot`, `poweroff` | Restart or switch off. |
| `exit` | Back to the login. |

Everything is mounted read-only. It becomes writable for the moment of a change and then read-only again. The root
shell starts read-only too and tells you the command to change that.

## When it starts by itself

If a new version of PuzzleOS does not start twice, the previous version starts ([Unstick](unstick.md)). If that one does
not start twice either, the spare piece starts, says why and waits for a key.

- **Press any key**: from now on it stays first in the menu until a start of PuzzleOS works or you choose something
  there. When you restart from it, it asks whether PuzzleOS may try again.
- **Nobody can press one** (black screen, dead keyboard): hold the power button. The next starts try PuzzleOS again:
  twice the new version, twice the previous one, then the spare piece.

You can always press Esc at startup and pick PuzzleOS in the menu. A start that works ends all of this.

To switch both off (administrator password), in PuzzleOS or in the spare piece:

```
unstick auto off
```

"Start" means what Unstick means by it: two minutes logged in, or ten minutes with the login screen up. Switching off
early several times after an update looks like failed starts.

## How it is updated

It is never updated together with PuzzleOS. A newer spare piece is copied to `/boot` only after the version that carries
it has started properly. It is written beside the old one, checked, and only then does the menu point to it. The old one
is removed at the next good start. If `/boot` is short of space, the old one stays, so that there is room for the next
system update.

## What it cannot do

- Help with a dead or unplugged disk, or a damaged `/boot` partition or boot menu. Use a USB stick.
- Work without restarting the computer.
- Get files to another computer: it has no network.
- Open a disk without the passphrase or a recovery key. A TPM chip or security key alone does not open it.
- Let you in without a password of an account on this computer. A forgotten password stays forgotten here.
- Change anything while PuzzleOS is hibernated (asleep on the disk). Start PuzzleOS once and shut it down properly.
- Keyboards or disks it has no drivers for: Bluetooth keyboards, Thunderbolt docks, hardware RAID, network disks.
- A PuzzleOS installed on LVM or xfs.
- Logins that are not ordinary local accounts (for example company logins).

## What protects your data, and what does not

The spare piece asks for a password before it gives you anything, and a person without one finds no shell in it. That
does not protect a computer someone else has in their hands:

- Without disk encryption, anybody can start a USB stick and read every file.
- Anybody at the keyboard can edit a boot entry in the GRUB menu (press `e`) and get a shell with all rights, in the
  spare piece or in PuzzleOS. That is how Linux boot menus work; PuzzleOS sets no GRUB password.
- With disk encryption your files stay closed without the passphrase.
- Secure Boot checks the spare piece's kernel, not the rest of it. The checksum of the copy on `/boot` finds a bad copy,
  not one that somebody changed on purpose.

## Related

- [Unstick](unstick.md)
- [Troubleshooting](troubleshooting.md)
