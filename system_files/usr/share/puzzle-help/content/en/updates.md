# Updates and going back

PuzzleOS updates the whole system at once, and it does that by itself: the new version is downloaded in the background
and starts the next time you restart the computer. Apps from Discover update in the background too. There is nothing to
click, and nobody forces you to restart.

To get a new version right away, open the terminal, type this and then restart:

`sudo bootc upgrade`

## If an update does not work well

You can always go back to the version before:

- **From the boot menu:** restart, and in the menu that appears while the computer starts, choose the older entry.
  If no menu appears, hold F4 (on many laptops Fn+F4) right after switching on.
- **From the terminal:** `sudo bootc rollback`, then restart.

Both bring back the system as it was. Your files and your apps stay as they are.

## What changed?

If something acts weird after an update, open the terminal and type:

`puzzle changes`

It lists what is different from the version before: the kernel, the desktop, graphics, sound, network and programs.
It changes nothing and needs no internet. Apps from Flathub, such as Firefox, are not in that list; they update on their
own. To put one of your own settings back, type `unstick`.

After a bigger update you get one short notice at the next login. `puzzle changes notice off` turns it off.

## Is it really from us?

Official releases are signed, and your system checks the signature before it accepts a new version. An update that
somebody else made is refused.
