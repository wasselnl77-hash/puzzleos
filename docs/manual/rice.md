# Rice: save, try and share a look

*New in 0.9.* A rice is a whole desktop look: panel, widgets, colours, wallpaper, icons, cursor, fonts, window frames.
`puzzle rice` keeps looks as files, so you can switch between them, try one without risk, and give one to a friend.
It works on KDE Plasma, the normal PuzzleOS desktop. It does not work on the other desktops yet.

## Save the look you have

```
puzzle rice save mine
```

It packs your current look into `~/.local/share/puzzle-rices/mine.rice`. Your desktop does not change. Do this first,
before you play around.

## Try another look

```
puzzle rice try puzzleos
```

`puzzleos` is the look PuzzleOS comes with; it is always there. The panel goes away for a few seconds and the new look
appears. Your open windows stay. Your pinned apps and the icons on your desktop stay yours too.

- You like it: `puzzle rice keep`. It stays.
- You do not: `puzzle rice undo`. Your old look is back at once.
- You do nothing: **your old look comes back by itself at the next login.** So if a rice breaks the desktop, log out
  and in, or restart the computer.

If you see no desktop at all, press Ctrl+Alt+F3, log in there and type `puzzle rice undo`.

> **Careful:** Going back also takes back what you changed on the look since then, such as a new widget. After `keep`,
> `undo` still knows the one look before, until you try the next one. Save a look you want to have for good.

Some open programs show the new font or style only after you start them again.

## Give a look to someone

```
puzzle rice share mine
```

It lists what is in the file, asks, and writes `mine.rice` into the current folder. Nothing is uploaded; you send the
file yourself. Left out are:

- your pinned apps and the icons on your desktop
- places, accounts, addresses and similar settings of widgets
- settings that contain your name, the name of the computer, an e-mail address or a folder of yours
- place and camera data in JPEG and PNG pictures

Lines in other files that may be about you are shown, and you decide. It cannot find everything, so read the list. For
wallpapers, fonts and themes made by other people, check whether you may pass them on.

## Take a look from someone

```
puzzle rice get mine.rice
```

A link that starts with `https://` works too. It shows what is inside and asks before it saves. Your desktop changes
only with `puzzle rice try`.

> **Careful:** Widgets, live wallpapers and window effects are small programs. They run with your rights and can read
> your files. `get` lists them, and also settings that can start a command, but it cannot say whether they are good.
> Take a rice only from someone you trust.

If a rice needs something you do not have, it says what, and which Fedora package it comes from. How to add a package:
[Building your own system from pieces](pieces.md).

## All commands

| Command | What it does |
|---|---|
| `puzzle rice` | Lists your rices, and says which one you are trying or wearing |
| `puzzle rice save NAME` | Saves the look of now. `--replace` writes over a rice with that name |
| `puzzle rice try NAME` | Puts it on until the next login |
| `puzzle rice keep` | The rice you are trying stays |
| `puzzle rice undo` | Back to the look before |
| `puzzle rice show NAME` | Lists what is inside, and what can run |
| `puzzle rice rm NAME` | Deletes a saved rice, after a question |
| `puzzle rice share NAME` | Writes a cleaned file. `-o FILE` says where; it never overwrites |
| `puzzle rice get LINK-or-FILE` | Checks a file, shows it, and saves it. `--as NAME` gives it another name |

A name has 1 to 24 characters: `a` to `z`, digits and `-`, and starts with a letter. None of this needs `sudo`; as root
it refuses. The exit code is 0 if it worked, 1 if not, 2 for a wrong command.

## What belongs to a rice

- **The desktop:** panels, widgets, wallpaper, lock screen wallpaper, colours, Plasma theme, icons, cursor, fonts,
  window frames, window effects and scripts that are switched on, splash screen, the GTK settings.
- **Programs, only if you have settings of your own:** kitty, Konsole profiles, fastfetch, btop, cava, starship,
  Kvantum, fontconfig. If a rice has none for a program, yours stay.
- **Themes and pictures** from your home folder that the look uses are packed. Those that come with the system are only
  named.

Not in a rice: shortcuts, the login screen, the boot screen, anything outside your home folder, the apps themselves,
folders of a picture slideshow.

## How it works

A `.rice` file is a compressed archive (tar, gzip) with `rice.json` and the files below `home/`. From KDE's settings
files only the lines about the look are taken, in both directions: a rice cannot change your browser or your lock
screen password rule. Files for any other place, links that leave their folder, more than 300 MB packed or 900 MB
unpacked are refused.

Before the change, the old look is written to `~/.local/state/puzzle-rice/before`. A small script in
`/etc/xdg/plasma-workspace/env/` looks at login whether a rice was only tried, and puts the old look back before the
desktop starts. Nothing runs in the background.
