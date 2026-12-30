# Wallpaper, colours and the terminal

This page covers the wallpaper (static and animated), the colours, and the kitty terminal: its defaults and its
shortcuts. For the panel, see [The desktop](desktop.md). To save a whole look, switch it or share it, see
[Rice](rice.md).

## Wallpaper

The default is **PuzzleOS Facets**: a low-poly mesh of triangles from purple to magenta. It is a PNG of 3840 by 2160
pixels, used for the desktop, the login screen and the lock screen.

To change it: right-click the desktop, choose **Desktop and Wallpaper**, pick another picture and press **Apply**.
The new picture shows at once.

### The animated wallpaper

There is an animated version of the same mesh: a colour wave slowly sweeps from left to right, then from top to bottom,
in a calm loop. It is off by default.

1. Right-click the desktop and choose **Desktop and Wallpaper**.
2. Set **Wallpaper type** to `PuzzleOS Facets (animated)`.
3. Press **Apply**.

The colours start to move, slowly. To undo, set **Wallpaper type** back to the entry for a still picture.

Two settings appear:

| Setting | Default | Range |
|---|---|---|
| Seconds per full loop | 90 | 20 to 600 |
| Pause while a window is maximized or full screen | on | on or off |

It is drawn by the graphics processor, so it costs power on a laptop; the pause option lets it rest when a maximized
or full-screen window hides it. It has not been tested on real hardware (see [Testing](testing.md)), and its effect on
battery was not measured.

## The logo

Since 0.9 the logo is a puzzle piece with one tired eye, "the sleepy one". It is drawn in five styles by
`branding/sleepy.py`, and each has its own places:

| Style | Where |
|---|---|
| Outlines | the menu button: white on a dark bar, dark on a light one |
| Ink | app icons, Welcome, Help Center, Updates |
| Airbrush | the loading screen after the login: asleep while the desktop loads, awake when it is there |
| Pixels | the start of the computer, and every icon of 48 pixels or less |
| Woodcut | places with one colour, and the page about [pry](pry.md) |

The loading screen can be changed in System Settings under **Splash Screen**. A choice made there is kept.

## Colours

PuzzleOS sets these defaults for new users:

- colour scheme **Breeze Dark**, icons Breeze Dark, window decoration Breeze, cursor Breeze;
- the accent colour **`#9a4fcf`** (154, 79, 207): the purple used for lit tiles, selections and the active tab in kitty;
- the Plasma theme `puzzleos`: Breeze Dark colours with a flat panel without outline or shadow.

PuzzleOS has no accent picker of its own. System Settings still has its usual colour pages; whether changing the
accent there looks right with the PuzzleOS theme was not tested. Quick Settings uses a fixed purple, so it does not
follow a changed accent.

## The terminal: kitty

A terminal is a window where you type commands. **kitty** is pinned in the panel; Konsole is installed too. Open
kitty from the panel or the menu.

To copy and paste in kitty, use **Ctrl+Shift+C** and **Ctrl+Shift+V**. Ctrl+C and Ctrl+V are not copy and paste there:
they go to the program (Ctrl+C usually stops it).

kitty reads `/etc/xdg/kitty/kitty.conf` (the PuzzleOS defaults). **Your own `~/.config/kitty/kitty.conf` replaces it
completely**, it does not add to it. To start from the PuzzleOS defaults and change them:

```
mkdir -p ~/.config/kitty && cp /etc/xdg/kitty/kitty.conf ~/.config/kitty/
```

It prints nothing. A file of your own that is already there is overwritten without a question.

### What the PuzzleOS config sets

| | Setting |
|---|---|
| **Font** | JetBrains Mono, size 11; ligatures turn off at the cursor |
| **Window** | padding 10 by 12 pixels, starts 100 columns by 30 rows and remembers the size, closing never asks for confirmation |
| **Bell** | no sound, no visual flash |
| **Cursor** | thin beam, blinks every 0.6 s and stops blinking after 15 s |
| **Tabs** | bar at the top, slanted "powerline" style, titles like `1: title`, the active tab in bold |
| **Colours** | dark background `#1b1d20`, text `#e6e4ea`, selection and active tab in the accent purple |

The config contains no key mappings. So **every shortcut is a kitty default**. In kitty the default modifier
("kitty_mod")
is Ctrl+Shift. These were read from the installed kitty 0.48.2:

| Shortcut | Action |
|---|---|
| Ctrl+Shift+T | new tab |
| Ctrl+Shift+Q | close tab |
| Ctrl+Shift+Right, Ctrl+Shift+Left | next, previous tab |
| Ctrl+Shift+Enter | new window (a split inside the tab) |
| Ctrl+Shift+W | close window |
| Ctrl+Shift+N | new OS window |
| Ctrl+Shift+L | next layout |
| Ctrl+Shift+C, Ctrl+Shift+V | copy, paste |
| Ctrl+Shift+S | paste the selection |
| Ctrl+Shift+Up, Ctrl+Shift+Down | scroll one line (also K and J) |
| Ctrl+Shift+Page Up, Ctrl+Shift+Page Down | scroll one page |
| Ctrl+Shift+H | show the scrollback in a pager |
| Ctrl+Shift+Plus, Ctrl+Shift+Minus | bigger, smaller text |
| Ctrl+Shift+Backspace | reset the text size |
| Ctrl+Shift+E | open a URL with hints |
| Ctrl+Shift+F11 | full screen |
| Ctrl+Shift+F2 | edit `kitty.conf` |
| Ctrl+Shift+F5 | reload `kitty.conf` |
| Ctrl+Shift+Delete | reset the terminal |

The full list is in the kitty documentation: https://sw.kovidgoyal.net/kitty/.

## fastfetch

`fastfetch` prints the system data next to the logo, a sleepy puzzle piece, in the purple colours. Its config
(`/etc/xdg/fastfetch/config.jsonc`) lists system, kernel, desktop, the number of Flathub apps, shell, CPU, GPU, memory,
disk use of `/var/home` and uptime. It does not run by itself. Your own `~/.config/fastfetch/config.jsonc` replaces it.

If the system is open for changes with `pry`, an extra line `pried` shows `open: /usr is writable`. See [pry](pry.md).
