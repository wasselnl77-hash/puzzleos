# The desktop

This page describes the PuzzleOS desktop as it is set up for a new user: the panel, what is pinned, the look, the
programs that come with the system, and what was turned off on purpose.

![The desktop after the first login](img/desktop.png)

The desktop is KDE Plasma 6 (KDE is the project that makes it; Wayland is how it draws on the screen). Everything not
named here is normal Plasma, and KDE's own documentation applies.

## In short

- To start a program, click the **puzzle piece** at the bottom left, type the name and press Enter. It works like the
  Windows Start button.
- Programs that are running appear in the panel. Click one to go back to it.
- Volume, brightness and Wi-Fi are behind the small arrow at the top ([Quick Settings](quick-settings.md)).
- To shut down or restart, use the buttons in the menu.

## The panel

One solid panel (the taskbar) sits on the **left edge**. It is 56 pixels wide (48 before 0.9), attached to
the screen edge (not floating) and opaque. From top to bottom it holds:

| Position | Item | Notes |
|---|---|---|
| 1 (top) | Quick Settings button | a small arrow. See [Quick Settings](quick-settings.md). |
| 2 | flexible space | |
| 3 | taskbar with pinned apps | Help Center, Firefox, Discover, Mission Center, kitty. Open programs appear here too. |
| 4 | flexible space | the pinned apps sit in the vertical middle |
| 5 | system tray (small icons) | the network icon; other things are behind the tray arrow |
| 6 | clock | time only; the date shows when you hover or click it |
| 7 (bottom) | menu button | the puzzle piece as white outlines, no text. Opens the application menu. |

Details:

- **Pinned apps** are these start menu entries (desktop files): `puzzle-help`, `org.mozilla.firefox`,
  `org.kde.discover`, `io.missioncenter.MissionCenter` and `kitty`. Dolphin is not pinned; find it in the menu.
- **Firefox** and **Mission Center** are installed from Flathub on the first start with a network. Before that, their
  pins do nothing.
- **Tray.** The network applet is shown. Notifications stay loaded but hidden. Volume, battery, brightness and Bluetooth
  are not in the tray, because Quick Settings replaces them. Everything that registers later (clipboard, removable
  devices, media controller, keyboard layout, screen layout, KDE Connect, vaults) stays behind the tray arrow. The Keep
  awake program registers its own
  tray icon while it is on.
- **Menu.** The menu button opens Plasma's standard application menu with the puzzle piece as icon.
- To change any of this, right-click an empty part of the panel and choose **Show Panel Configuration**.

The panel layout is built once, when a new user logs in for the first time. Changes you make afterwards stay.
The update to 0.9 brings the outline icon and the wider panel to older accounts once, but only where the icon and the
width were never changed.

## Look

| Part | Setting |
|---|---|
| Colour scheme | Breeze Dark |
| Accent colour | purple-magenta `#9a4fcf` (154, 79, 207) |
| Icons | Breeze Dark |
| Window decoration | Breeze |
| Cursor | Breeze |
| Plasma theme | `puzzleos`: Breeze Dark colours with a flat panel without outline and shadow |
| Wallpaper | PuzzleOS Facets, a low-poly mesh from purple to magenta |
| Login and lock screen | the same wallpaper |
| Login manager | Plasma Login Manager |

More on wallpaper and colours: [Wallpaper, colours and the terminal](look.md).

## Programs that come with the system

Checked on an installed system:

| Kind | Programs |
|---|---|
| Files and text | Dolphin, Kate, KWrite, Ark (archives), KFind, Filelight (disk usage) |
| Terminals | kitty (pinned), Konsole (kept as a fallback) |
| System | System Settings, Info Center, KDE Partition Manager, Firewall, KWalletManager (stored passwords) |
| Software | Discover (Flathub), Help Center |
| Screenshots | Spectacle |
| Terminal tools | htop, nvtop, fastfetch, nano, vim |
| Web, PDF, pictures | Firefox, Okular, Gwenview (from Flathub, at the first start with a network) |
| Phone link | KDE Connect (see below) |
| Remote desktop | Krfb (in the menu) and System Settings, Remote Desktop |
| PuzzleOS tools | Put, Keep awake, [Puzzles](pieces.md#the-puzzle-menu) (in the menu); `flpkg`, `pry` (terminal) |

Not included: an office suite, a media player application and compilers. `git` is there. Install them
(see [Installing software](installing-software.md) and [Programming on PuzzleOS](development.md)).

`fastfetch` prints the system information with the logo, a sleepy puzzle piece. It does not run by itself; type
`fastfetch`.

## What was turned off and how to turn it on

PuzzleOS turns a few default Plasma features off to save memory. They are part of the image, so the defaults are set
for new users. All of them can be switched back on by you.

| | State | Why | How to turn it on |
|---|---|---|---|
| **On-screen keyboard** | off | about 86 MB of memory | System Settings, Keyboard, Virtual Keyboard. On touch devices turn it on there. |
| **Searching inside files** | off (names only) | the content index took 215 MB on a big home folder | System Settings, Search, File Search: set "Data to index" to "File names and contents" |
| **KDE Connect at login** | not started at login | 15 MB, and it listens on the network | open KDE Connect from the menu when you want it |
| **Update notifier of Discover** | not started at login | updates do not need it, timers do them | see below |
| **power profiles by `tuned`** | replaced by `power-profiles-daemon` | two Python daemons, about 80 MB | not needed: the Saver, Balanced and Performance buttons in Quick Settings work with the new one |
| **Screen sharing helper `xwaylandvideobridge`** | removed | 39 MB; only for sharing windows of old X11 programs | not available; current browsers and Discord use the screen-sharing portal |

The sizes are the measurements from the build notes, taken on one laptop.

**KDE Connect** (it links your phone and the computer) runs from the moment you open it until you log out. To have it
at every login, add its widget to the system tray (right-click the tray, Configure System Tray, Entries). Accounts
made with PuzzleOS 0.1 have that widget, so it starts by itself there; disable the entry in the same place. While it
runs it listens on port 1716 on the local network.

**Discover's update notifier** (the icon that says there are updates). The system hides it with `Hidden=true` in
`/etc/xdg/autostart/`. The XDG rule is that a file with the same name in `~/.config/autostart/` takes precedence, so
you can copy the file there and set `Hidden=false`. This was not tested here.

## Everything else

- Virtual desktops, window rules, shortcuts, activities and display settings are normal Plasma. Open System Settings.
- Quick Settings can be opened with a keyboard shortcut ("Activate Quick Settings"). No key is set for it; assign one
  in System Settings, Keyboard, Shortcuts if you want one.
