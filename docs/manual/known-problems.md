# Known problems

What we know is wrong or odd in PuzzleOS 0.7, and in older installers that people may still have. If you find something
that is not here, please [report it](https://github.com/wasselnl77-hash/puzzleos/issues).

## Installing

- **Ventoy and Secure Boot.** Starting the ISO from a Ventoy stick with Secure Boot on ends in "Security Violation".
  Turn Secure Boot off while installing, or write the ISO directly to the stick. See [Before you
  install](before-you-install.md).
- **0.4 removes the start entry of a Fedora on another disk.** Installing PuzzleOS 0.4 deletes every entry in the
  firmware's start list that is named `Fedora`, also on disks you did not choose. This concerns you if Fedora (or
  Silverblue, Kinoite or another system whose entry has that name) is on a second disk. Its files are not touched;
  only the entry is gone. See [Get a Fedora entry back](#get-a-fedora-entry-back).
- **Up to 0.5 the installer erases the whole disk you choose.** Keeping Windows or another system is
  new in [version 0.6](next-to-windows.md). Tested with Windows 11 in a virtual machine, never on a real computer.
- **The 0.5 installer can leave a letter out of a password.** It does not accept letters such as `ä`, `ß` or `é`. 0.5
  says so in a line that goes away with the next key, leaves the letter out and goes on, and in a password field you
  cannot see that it is missing. If your password does not work on a system installed with 0.5, try it without that
  letter. Fixed in 0.6: it takes no password in which a key was refused.
- **0.5 and older leave dead start entries in the firmware** when you install again on the same disk. They do no harm.
  You can remove one in the firmware setup, or with `sudo efibootmgr -b NUMBER -B`; be sure of the number.
- **A disk you copied and then unplugged.** If you install over the original while the copy is not connected, the
  installer cannot know the copy exists, and removes the start entry that the copy would have used too. Its files are
  not touched; start it once with "boot from file" in the firmware.
- **In 0.6 and older the installer looks stuck at 56 percent** for up to about 15 minutes while it copies the system. It
  is not; wait. On the disk question, Esc does not lead back there if you are online. Both are fixed in 0.7.
- **0.4 cannot install without encryption over an encrypted system.** It stops with "unknown filesystem type
  'crypto_LUKS'". Use the 0.7 ISO.
- **0.4 can fail with "no space left on device"** on a computer with little memory (seen with 2 GB), because it unpacks
  the system in memory. Use the 0.7 ISO.
- **0.4 may not restart after you pull the stick.** On the last screen it says to remove the stick and press Enter, but
  it can still need the stick: you see "Bus error". The installation is finished; switch the computer off and on.
- **In 0.4 the entry in your computer's boot menu is called "Fedora"**, because the signed boot files come from
  Fedora.

### Get a Fedora entry back

1. Start that Fedora once from the firmware: in its setup or boot menu choose "boot from file" (the name differs
   between computers), pick the EFI partition of Fedora's disk and open `EFI`, `fedora`, `shimx64.efi`. Not every
   firmware has this; choosing Fedora's disk itself in the boot menu often works too.
2. In the running Fedora, find its EFI partition:

```
findmnt -no SOURCE /boot/efi
```

3. Add the entry again. For `/dev/nvme1n1p1` the disk is `/dev/nvme1n1` and the partition is `1`; for `/dev/sdb1` they
   are `/dev/sdb` and `1`. Use yours:

```
sudo efibootmgr --create --disk /dev/nvme1n1 --part 1 --label Fedora --loader '\EFI\fedora\shimx64.efi'
```

`efibootmgr` then lists it first, so the computer starts Fedora by default. To start PuzzleOS by default again, change
the order in the firmware setup.

## Using it

- **An app in a Distrobox container survives "end process".** Mission Center ends only the small program that started
  it. Use the app's own Quit.
- **KDE Connect starts by itself in accounts made with 0.1**, and listens on the local network. New accounts do not have
  this. To stop it, see [The desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on).
- **0.5 and older: `grub-boot-success` shows as failed** after login. We know of no harm from it.
- **`systemd-remount-fs` can show as failed** after an installation with our old graphical ISO. We know of no harm
  from it.
- **0.5 and older list two programs called "Help Center"** when you search the menu: ours (the purple lifebuoy) and the
  one of KDE.
- **`mcelog` shows as failed in virtual machines.** It watches real hardware and has nothing to do there.
- **No boot menu appears?** It is hidden when the last start went well. Hold F4 (on many laptops Fn+F4) right after
  switching on. Tapping Esc works too, but only once: see [Updates](updates.md).

## Your own pieces and puzzles

This part is experimental. A *puzzle* is one of several systems on the same computer, see
[Pieces](pieces.md#the-puzzle-menu).

- **A browser can log you out of websites** when puzzles with different desktops share it: the desktops keep its key in
  different places. Use a browser profile of its own in each. This follows from how Chromium browsers store logins and
  was not tested with every browser.
- **A puzzle is updated only while it runs.** A system built from pieces gets fixes only when it is rebuilt.
- **The boot menu cannot be reordered.** The puzzle that starts by default is first. There is room for about six.
- **Some desktops have no password storage** (tiny, Sway, niri, COSMIC, none). This is on purpose; you add it yourself.
- **niri shows a black screen** in a virtual machine without a graphics chip. It has not been tried on real hardware.

## Not tested enough

- PuzzleOS runs on two laptops (an HP with AMD graphics, and an Acer). Intel graphics, NVIDIA cards, desktops,
  several screens, printers and touch screens: not confirmed yet.
- `pry` has only run in virtual machines. Do not try it on a computer you need tomorrow.
