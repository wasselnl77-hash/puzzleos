# Updates and going back

PuzzleOS updates the whole system at once. A system built from pieces is built again from your recipe, when you say
so. Open "Updates" from the menu: it shows what is new for the system and your apps. The new version starts the next
time you restart the computer.

You get a notice when there is something new. Security fixes wait for you too, so do not leave it for months. In a
terminal it is `puzzle updates`, and `puzzle updates install`.

## If an update does not work well

You can always go back to the version before:

- **From the boot menu:** restart, and in the menu that appears while the computer starts, choose the older entry.
  If no menu appears, hold F4 (on many laptops Fn+F4) right after switching on.
- **From a terminal:** `sudo pzback`, then restart.

Both bring back the system as it was. Your files and your apps stay as they are.
