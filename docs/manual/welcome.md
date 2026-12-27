# Welcome and the PuzzleOS look

Welcome is a small window with the first steps. It opens once after your first login and gives Cinnamon, Xfce and
GNOME the look of PuzzleOS Base, if you want it. PuzzleOS Base has it. On Cinnamon, Xfce and GNOME it comes with the
piece [`look`](pieces.md#cinnamon-xfce-and-gnome-the-piece-look), which you choose when you make the system.

> **Careful:** Welcome and the look are new in 0.6. They were tried in virtual machines only, not on a real computer.
> On Plasma, Welcome opened at the first login and stayed away at the second. On GNOME and Cinnamon the look was put
> on and taken back, and the colours and the place of the bar were changed. Xfce was tried too; faults found there were
> fixed afterwards.

## When it opens

- Once, at the first login on each desktop. Puzzles share your home folder, so a second puzzle with another desktop
  opens it once too.
- Never by itself on the live system, on the installer, or after an install by hand or a
  [manual install](install-manual.md).
- Any time from the menu: **Welcome**.

Closing the window ends the program. Nothing of it keeps running.

On GNOME the piece `look` turns off the "Take Tour" window that GNOME opens at the first login, so there is one greeting
and not two. The tour itself is still in the menu, as **Tour**.

## The four pages

1. **Look** (Cinnamon, Xfce and GNOME only). `PuzzleOS look` or `Leave it as it is`. The look is applied when you press
   **Next**. Your files and apps stay as they are.
2. **Fine-tuning.** Dark or light (with the look), wallpaper, and where the bar is. Changes show at once. A row that
   cannot work on your desktop is not shown: GNOME can move its bar only with the look, and Plasma has no colours row
   here (use System Settings). Plasma has a switch for the [music bars](dav.md) (new in 0.7).
3. **What is missing.** Welcome looks for Bluetooth, printing, password storage and an app store on this computer and
   shows the commands that add what is not there. It never runs them.
4. **Done.** The Help Center, this handbook, and the button that takes the look back.

## What the look changes

| Desktop | Changes |
|---|---|
| All three | Purple folders (other icons are Breeze), Noto Sans, window colours of PuzzleOS with the accent `#9a4fcf` |
| Cinnamon | Panel and menu theme, a 48 pixel panel at the bottom, our logo on the menu button, a clock with the date; the menu bar of the file manager and the desktop icons are off |
| Xfce | One 48 pixel panel at the top with a new menu (Whisker) and taskbar (Docklike), own window frames, the file manager's menu bar off; the dock at the bottom is gone |
| GNOME | Dash to Panel: one bar at the top with our logo on the apps button |

Pinned programs are only set where you never chose your own.

Things the look cannot do:

- GNOME's own menus and pop-ups keep GNOME's grey, and its accent is GNOME's purple, a little different from ours.
- Programs that bring their own icon or theme keep it.
- On GNOME a new GNOME version can break Dash to Panel until it is updated too.

## Taking it back

Press **Undo the PuzzleOS look** on the last page, or choose `Leave it as it is` on the first. In a terminal:

```
puzzle-look status
puzzle-look apply
puzzle-look set colours light
puzzle-look set bar left
puzzle-look set wallpaper plain
puzzle-look set dav on
puzzle-look undo
```

`puzzle-look` changes your own settings only; do not use `sudo`. Before it changes a setting it writes the old value
into `~/.local/state/puzzleos/look-DESKTOP.json`. `undo` puts exactly those back, also if applying was interrupted.

A setting you changed yourself in the meantime is **not** overwritten by `undo`: it names it and leaves it. `puzzle-look
undo --force` puts those back too.

`apply` run again sets everything again, also what you changed by hand, and says which.

| Command | What it does |
|---|---|
| `status` | the desktop, whether the look is on, and how many settings were changed |
| `apply` | the look on; `--colours dark` or `light`, `--bar bottom`, `top`, `left` or `right` |
| `set colours VALUE` | `dark` or `light`, with the look on |
| `set bar VALUE` | `bottom`, `top`, `left` or `right` |
| `set wallpaper VALUE` | `facets`, `plain` or the full path of a picture |
| `set dav VALUE` | `on` or `off`: the [music bars](dav.md), only on Plasma |
| `undo` | the old settings back; `--force` also over your own later changes |

`--desktop cinnamon`, `xfce`, `gnome` or `plasma` before the command names the desktop; without it the one you are
using is taken. `--json` before the command gives an answer for programs.
