# Known problems

What we know is wrong or odd in PuzzleOS 0.3. If you find something that is not here, please [report
it](https://github.com/wasselnl77-hash/puzzleos/issues).

## Installing

- **Ventoy and Secure Boot.** Starting the ISO from a Ventoy stick with Secure Boot on ends in "Security Violation".
  Turn Secure Boot off while installing, or write the ISO directly to the stick. See [Before you
  install](before-you-install.md).
- **The installer erases the whole disk you choose.** There is no way to keep Windows or another system on it.
- **The entry in your computer's boot menu is called "Fedora"**, because the signed boot files come from Fedora.

## Using it

- **An app in a Distrobox container survives "end process".** Mission Center ends only the small program that started
  it. Use the app's own Quit.
- **KDE Connect starts by itself in accounts made with 0.1**, and listens on the local network. New accounts do not have
  this. To stop it, see [The desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on).
- **Two failed services after an installation with our old graphical ISO:** `systemd-remount-fs` and
  `grub-boot-success`. We know of no harm from them. The console installer does not set the disk up that way.
- **`mcelog` shows as failed in virtual machines.** It watches real hardware and has nothing to do there.
- **No boot menu appears?** It is hidden when the last start went well. Press Esc a few times right after switching
  on.

## Not tested enough

- PuzzleOS runs every day on one laptop (HP, AMD graphics). Intel graphics, NVIDIA cards, desktops, several screens,
  printers and touch screens: nobody has told us yet.
- `pry` has only run in virtual machines. Do not try it on a computer you need tomorrow.
