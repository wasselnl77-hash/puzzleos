# Updates and going back

PuzzleOS updates the whole system at once. A system built from pieces is rebuilt from your recipe by a weekly timer
once you have switched to it; the new version starts the next time you restart the computer.

To get a new version right away, open a terminal, type this and then restart:

`sudo pzup`

## If an update does not work well

You can always go back to the version before:

- **From the boot menu:** restart, and in the menu that appears while the computer starts, choose the older entry.
  If no menu appears, hold F4 (on many laptops Fn+F4) right after switching on.
- **From a terminal:** `sudo pzback`, then restart.

Both bring back the system as it was. Your files and your apps stay as they are.
