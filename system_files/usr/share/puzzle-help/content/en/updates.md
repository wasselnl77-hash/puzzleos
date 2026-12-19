# Updates and going back

PuzzleOS updates the whole system at once, and it does that by itself: the new version is downloaded in the background
and starts the next time you restart the computer. Apps from Discover update in the background too. There is nothing to
click, and nobody forces you to restart.

To get a new version right away, open the terminal, type this and then restart:

`sudo bootc upgrade`

## If an update does not work well

You can always go back to the version before:

- **From the boot menu:** restart, and in the menu that appears while the computer starts, choose the older entry.
  If no menu appears, press Esc a few times right after switching on.
- **From the terminal:** `sudo bootc rollback`, then restart.

Both bring back the system as it was. Your files and your apps stay as they are.

## Is it really from us?

Official releases are signed, and your system checks the signature before it accepts a new version. An update that
somebody else made is refused.
