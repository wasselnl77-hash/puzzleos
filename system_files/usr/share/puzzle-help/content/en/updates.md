# Updates and going back

PuzzleOS installs updates when you say so. Open "Updates" from the menu: it shows what is new for the system and for
your apps, and how big it is. "Install all" does it all. The new system starts the next time you restart, and nobody
forces you to restart.

You get a notice when there is something new. Security fixes wait for you too, so do not leave it for months. If you
would rather not think about it, turn on "Install updates by themselves" in the app.

In the terminal it is `puzzle updates`, and `puzzle updates install`.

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
It changes nothing and needs no internet. Apps from Flathub, such as Firefox, are not in that list.
 To put one of your own settings back, type `unstick`.

After a bigger update you get one short notice at the next login. `puzzle changes notice off` turns it off.

## Is it really from us?

Official releases are signed, and your system checks the signature before it accepts a new version. An update that
somebody else made is refused.
