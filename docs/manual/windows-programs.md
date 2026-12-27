# Windows programs

This page is for you if you come from Windows: how to try a `.exe` or `.msi` on PuzzleOS, how to remove it again, and
what usually does not work. It is new in PuzzleOS 0.6.

> **Careful:** only a few small programs were tried, in a virtual machine: see
> [Does my program work?](#does-my-program-work). In Bottles, only an editor. Expect to find things out yourself.

Windows programs run through **Wine**, a free program that stands in for Windows. It is not Windows and not a virtual
machine. Some programs work well, some partly, some not at all.

Do not count on a program because you need it. These generally **do not work**: games and programs with anti-cheat
that runs inside the Windows kernel, programs that need their own Windows driver, and some installers. The full list is
[further down](#what-usually-does-not-work).

Look for a Linux program first ([Installing software](installing-software.md)). It is usually less trouble.

## Bottles or the piece

| | Bottles | The `windows` piece |
|---|---|---|
| What it is | an app from Flathub | Wine, winetricks and Bottles in your own system |
| How you get it | `flpkg install bottles` | add the piece and build ([Pieces](pieces.md)) |
| Where programs live | in "bottles", each a separate Windows folder | in `~/.wine` (Wine) or in bottles |
| Your files | Bottles sees only the file you open | a program run with Wine can read and change all your files |
| Double-click offers | **Open in Bottles** | **Run** and **Open in Bottles** |

**Start with Bottles.** It needs no rebuild, it keeps programs apart, and you can throw a bottle away. Take the piece if
you want programs started straight from a double-click with entries in the start menu, or if you need `winetricks`
(a helper that adds Windows parts such as fonts and runtimes to Wine).

## Get Bottles

```
flpkg install bottles
```

It is a large download: the app and the GNOME parts it runs on are already about 620 MB (1.7 GB on disk), and more
parts come with them. You need less if you have some of them. At its first start Bottles also downloads its own copy of
Wine from the Bottles project, so it needs the internet then. With its first bottle that was another 3.3 GB in your home
folder. Bottles also shows a window that asks for a donation: you can close it.

## Get the piece

On a running PuzzleOS, if you have no recipe yet (use your own desktop and shell):

```
sudo pzinit --desktop plasma --shell bash --piece windows
```

If you have a recipe already:

```
sudo pzadd windows
```

Then build, switch and restart:

```
sudo pzmk
sudo pzsw
```

After the restart, fetch Bottles once:

```
flatpak preinstall -y --system
```

The packages of the piece are about 500 MB to download and 2.2 GB on disk, worked out from Fedora 45's package lists
against a Plasma PuzzleOS. A smaller desktop may need somewhat more. Bottles comes on top, with the sizes
above. `pzsw` and `pzback` work as for every piece.

Wine from the piece brings what .NET programs and web pages inside programs usually ask for (called Mono and Gecko), so
it should not need the internet to start a program. In our test Wine did not ask to download them. A test without
internet, and one with a .NET program, are still missing.

The piece adds no service. When no Windows program is running, Wine is not running either.

**The piece loosens one security rule.** SELinux, the guard that limits what programs may do, stops 32-bit Windows
programs on systems built like PuzzleOS. The piece adds one rule, called `puzzleos-wine`, that lets the kernel (the core
of the system) accept program libraries that are changed while they load. Everything else SELinux forbids stays
forbidden. Without the piece the rule is not there, and removing the piece removes it.

## The question before anything runs

A double-click on a `.exe`, `.msi` or `.lnk` file never runs it at once, also not on a USB stick. A small window shows:

- the file name and its size,
- where it was downloaded from, if the browser wrote that down (many do not; no address does not mean safe),
- the reminder that a Windows program can read and change your files.

Then you choose **Run** (with the piece), **Open in Bottles** (if Bottles is there) or **Cancel**. Cancel is
preselected, so Enter, Escape and closing the window start nothing. Without Wine and without Bottles the window only
says how to get them.

A file is only offered if it begins the way such a file does. Wine runs anything else it is given as a Linux program,
so a script that is merely named `setup.exe` is not started. A shortcut (`.lnk`) can still point to something else than
its name says, so the window says so.

On Plasma, the file manager Dolphin may ask its own question first ("Would you like to launch this file?"). Our window
comes after it, so you answer twice. On Xfce only our window comes.

The question never runs anything as root (the administrator). Do not use `sudo wine` either: the program could then
change the whole computer.

A file whose name or folder holds `"`, `` ` ``, `$`, `\` or a line break is not started. Rename it first.

The question is for opening files. It does not come up when you type `wine file.exe` in a terminal, or when you start a
program you installed from the start menu. If you choose another program under **Open With** and make it remember that,
your choice wins over the question.

## Install a program

### With Bottles

1. Open Bottles and make a new bottle. Give it a name and choose the environment (for a normal program, the one for
   applications).
2. Open the bottle, press **Run Executable** and pick the installer.
3. Follow the installer's own windows.

Or double-click the installer, choose **Open in Bottles** and pick the bottle. Then Bottles gets this one file only. An
installer that needs other files beside it will not find them. Let Bottles see that folder, then try again:

```
flatpak override --user --filesystem=xdg-download com.usebottles.bottles
```

### With Wine (the piece)

1. Double-click the installer and choose **Run**. The first time, Wine sets up the folder `.wine` in your home folder.
   That can take a few minutes. A message says so, and Wine shows a small window while it works. Wait for it.
2. Follow the installer's own windows.
3. Look for the program in the start menu, under **Wine**. Some programs also put an icon on the desktop.

To run a program that needs no installer, double-click it and choose **Run**. It runs from where it is, so a program on
a USB stick needs the stick to stay in. A program that wants to write beside itself cannot do that on a read-only disk;
copy it into your home folder first.

A program can set itself to start with Windows. Wine then starts it whenever you run **any** Windows program. It does
not start when you log in to PuzzleOS.

## If it does not start

- **A message says Wine could not start it, or nothing happens with any program.** The folder `.wine` may be broken or
  only half made (for example after the computer was switched off during the first start). Move `~/.wine` to the trash
  and try again. Programs installed in it and what they saved there go with it: copy your work out first.
- **After a system update a program that worked stops working.** Type `wineboot -u` in a terminal. It brings `.wine` up
  to date with the new Wine. Wine may not notice by itself on PuzzleOS (not tested).
- **32-bit programs** need nothing extra with the piece. Very old 16-bit programs may not run.
- **Bottles opens its main window and forgets the file.** That can happen at its very first start, while it sets itself
  up. Finish that, then open the file again.
- To see the error text, type `wine "/path/to/the/file.exe"` in a terminal. This starts it at once, without the
  question. On Plasma, `xdg-open file.exe` in a terminal is refused; that is KDE's own rule.

## Remove a program

- **Wine:** open **Remove Windows programs** in the application menu (or type `wine uninstaller`), pick the program and
  remove it. Files the program saved may stay behind.
- **Bottles:** delete the bottle. This removes the program and everything it saved inside the bottle, so copy your work
  out first.
- **Everything Wine ever installed:** move `~/.wine` to the trash. This also deletes settings and files that programs
  saved in there.

## Remove the piece

```
sudo pzrm windows
sudo pzmk
sudo pzsw
```

After the restart Wine and winetricks are gone. Your home folder and your apps are not touched, so these stay:

| What stays | How to remove it |
|---|---|
| `~/.wine`, with every program installed with Wine and what they saved there | move it to the trash |
| Start menu entries of those programs, which no longer work | delete `~/.local/share/applications/wine/`, `~/.config/menus/applications-merged/wine*` and `~/.local/share/desktop-directories/wine*` |
| Icons those programs put on your desktop | delete them |
| The app Bottles | `flatpak uninstall com.usebottles.bottles` |
| Your bottles and Bottles' settings | move `~/.var/app/com.usebottles.bottles` to the trash |

The question for `.exe` files stays, as it is in every PuzzleOS. Without Wine and Bottles it only says how to get them.

## Where the files are

| What | Where |
|---|---|
| Wine's "C:" drive | `~/.wine/drive_c` |
| Programs installed with Wine | `~/.wine/drive_c/Program Files` and `Program Files (x86)` |
| Settings and saved data of those programs | mostly `~/.wine/drive_c/users/anna/AppData` |
| Bottles | `~/.var/app/com.usebottles.bottles/data/bottles/bottles/NAME/drive_c` |
| Start menu entries made by Wine | `~/.local/share/applications/wine/` |

`~` is your home folder. In a file manager, show hidden files to see these folders. Wine shows your whole system to a
program as the drive `Z:`, and by default your Documents folder inside Windows is your real one. All of this is part of
the [Put](put.md) snapshots, and large programs take space there too.

PuzzleOS stops Wine from registering its own file types, so your `.txt` or `.pdf` files do not suddenly open in a
Windows program.

## What usually does not work

- Games and programs with **anti-cheat that runs inside the Windows kernel**. They do not work. Other anti-cheat
  depends on the game, and many online games refuse to run.
- Programs with **strong copy protection** or a USB licence key.
- **Drivers**: most things that talk to special hardware through its own Windows driver (printers, audio interfaces,
  scanners, VPN programs). Use the Linux driver if there is one.
- **Some installers** stop with an error or a blank window.
- Apps from the Microsoft Store.

## Games

For Windows games, use Steam and its tool Proton, not this piece: see [Games](gaming.md).

## Viruses

> **Careful:** Wine is not a protective box. A Windows virus started with Wine can damage or steal your files, just as
> it could on Windows. Run only programs you trust, from the maker's own website.

Bottles from Flathub is closed off from most of your files, but it still has the network, and whatever you give a bottle
access to is open to the programs in it. It is not a promise of safety either.

`winetricks` and Bottles download extra parts from other places than Fedora and Flathub when you ask them to.

## Does my program work?

1. Search for it in the WineHQ Application Database at `https://appdb.winehq.org`. Read the newest reports and look at
   the Wine version they used.
2. Try it, in its own bottle if you can.

What we tried ourselves, in a virtual machine on 26 and 27 December 2026. With the piece:

| Program | What happened |
|---|---|
| 7-Zip 23.01, 32-bit installer (`.exe`) | installs, adds its menu entries, starts |
| 7-Zip 23.01, 64-bit installer (`.msi`) | its first window opens; not installed to the end |
| PuTTY 0.85, 32-bit | its window opens; no connection was made |
| Wine's own Notepad, 32-bit and 64-bit | starts |

With Bottles, on a PuzzleOS without the piece: installed with `flpkg install bottles` (4 minutes here), made a bottle of
the kind "Application" (about 4 minutes), double-clicked a copy of Wine's Notepad, **Open in Bottles**, chose the
bottle: the program starts.

That says nothing about larger programs.

## Related

- [Installing software](installing-software.md)
- [Building your own system from pieces](pieces.md)
- [Games](gaming.md)
