# Quick Settings

Quick Settings is the popup behind the small arrow at the top of the panel. It is where you change volume, brightness,
Wi-Fi and similar things. This page describes every control, what a click and a right-click do, and when a control
disappears.

The usual way: click the arrow, drag a slider or click a tile (a square button), then click anywhere else to close it.

![Quick Settings in a virtual machine: Keep awake is on. A laptop shows more tiles.](img/quick-settings.png)

The widget is a PuzzleOS package (`org.puzzleos.quicksettings`). It has been used on one laptop, and not every tile
was checked one by one (see [Testing](testing.md)). The details below are read from its code.

## Opening and closing

| Action | Result |
|---|---|
| Click the arrow button | opens the popup to the right of the panel. The arrow turns around while it is open. |
| Click the arrow again, press Esc, or click elsewhere | closes it |
| Esc inside the notifications or sound output page | goes back to the main page first |
| Space or Enter on the focused arrow button | opens or closes it |
| the shortcut "Activate Quick Settings" | opens or closes it. No key is assigned by default. |
| the gear button at the bottom right | opens System Settings and closes the popup |

The popup is 372 pixels wide. Each time it opens it starts on the main page.

## The main page

From top to bottom:

1. Volume slider and sound output
2. Brightness slider
3. Tiles in two columns: Wi-Fi, Bluetooth, Night Light, Do Not Disturb, Airplane mode, Keep awake
4. Battery and power mode
5. Media player
6. Notifications row and the gear button

Every part hides itself when the computer cannot do what it controls. On a desktop PC without Wi-Fi you will not see
the Wi-Fi tile, and a computer without a battery shows no battery percentage.

### Volume

| Action | Result |
|---|---|
| Drag or click on the slider | sets the volume from 0 to 100 percent. Moving it above 0 also un-mutes. |
| Click the speaker icon at the left end | mutes or un-mutes. The slider turns grey while muted. |
| Left or Right arrow key on the focused slider | changes the volume by 5 points |
| Space on the focused slider | mute or un-mute |

The icon shows muted, low (under 34 percent), medium (under 67) or high. The percentage is written at the right end.
The slider appears only if a sound output exists that is not the dummy output.

### Sound output

Below the volume slider, the outputs are shown like this:

| Number of outputs | What you see |
|---|---|
| 0 | nothing |
| 1 | a pill with the device name. Click it to open the output page. |
| 2 or 3 | one-click buttons side by side. Click one to switch. |
| 4 or more | a pill with the name of the current output. Click it to open the output page. |

If there are 2 or more outputs, a small menu button at the right opens the page "Sound output" with the full list. On
that page, click a row (or press Space or Enter on it) to make it the default. The current one has a tick. The back
arrow returns to the main page.

An output with several ports (for example the speakers and the headphone jack of one sound chip) is listed as one
entry per port, so you switch between speakers and headphones with one click. Virtual and inactive devices are left
out. A name that contains "head" gets a headphones icon, all others a speaker icon.

### Brightness

A slider like the volume slider, shown only when the system can control the screen brightness. If the computer has a
built-in display, only that display is changed. Without one (a desktop with external monitors), every controllable
display is changed together. The icon at the left does nothing.

### Tiles

Each tile has an icon in a round badge, a name and a second line. A lit (purple) tile means the feature is on. A click
switches it. A **right-click, or a long press, opens the matching System Settings page.** The keyboard works too: Tab to
a tile, then Space or Enter.

- **Wi-Fi**. Second line: `Off`, `Airplane mode`, or the name of the connection (`On` if none). Click: turns Wi-Fi on
  or off. Does nothing in airplane mode. Right-click: the network settings (Wi-Fi & Networking). Tile is hidden when:
  there is no Wi-Fi card, or its hardware switch is off.
- **Bluetooth**. Second line: `Off`, `On`, the name of the one connected device, or `2 devices` and so on. Click: turns
  Bluetooth on or off. Right-click: Bluetooth settings. Tile is hidden when: there is no Bluetooth adapter and it is not
  blocked.
- **Night Light**. Second line: `Set up`, `On`, `Off`. Click: see below. Right-click: Night Light settings. Tile is
  hidden when: the desktop does not offer Night Light.
- **Do Not Disturb**. Second line: `On`, `Off`. Click: turns notification pop-ups off or on. Right-click: Notification
  settings. Tile is hidden when: the notification service is not running.
- **Airplane mode** (all radios off). Second line: `On`, `Off`. Click: turns airplane mode on or off. Right-click:
  nothing. Tile is hidden when: there is no Wi-Fi card and no mobile modem.
- **Keep awake**. Second line: `On`, `Off`. Click: turns [Keep awake](keep-awake.md) on or off. Right-click: Power
  Management settings. Tile is hidden when: never.

Details that are not obvious:

- **Night Light.** If Night Light is not set up (switched off in System Settings), the second line says `Set up` and
  a click opens its settings page. Once set up, a click pauses or resumes it (it switches off until you click again,
  it does not change the schedule). The tile is lit when Night Light is active now.
- **Do Not Disturb.** Turning it on silences pop-ups for one year ("until turned off"). Turning it off also removes
  silencing set by applications.
- **Airplane mode.** It uses the same airplane-mode switch as Plasma's network applet. While it is on, the Wi-Fi
  tile says `Airplane mode` and ignores clicks.
- **Keep awake.** The tile is lit while the Keep awake service is running. A click starts or stops that service.

### Battery and power mode

A card shows the battery icon, the percentage and one line:

| Line | Meaning |
|---|---|
| `Charging, 1 h 20 min until full` | charging, with the estimate if the system has one |
| `2 h 5 min left` | on battery, with an estimate |
| `On battery`, `Charging` | no estimate yet |
| `Fully charged` | full |
| `Plugged in`, `Not charging` | plugged in but not charging, or not plugged in and not discharging |

Below it, three buttons choose the power mode: **Saver** (battery lasts longer), **Balanced**, **Performance**
(faster, uses more power). They come from the system service `power-profiles-daemon`. Only the modes the computer
supports are shown; the card needs at least two. A computer without a battery shows the title "Power profile" and the
buttons only. A computer with a battery but without power modes shows only the battery. If it has neither, the card is
hidden.

### Media

A card with cover art, track, artist (or the player's name) and three buttons: previous, play or pause, next. It
appears while a media player (a program that tells the desktop what it plays: browsers, Spotify, VLC and others) is
playing or paused, and disappears when the player stops or quits. Previous and next are dimmed when the player
cannot skip.

### Notifications

The row below shows `No notifications`, `1 notification` or `N notifications`. A click opens the notifications page:

- a list of the latest notifications (up to 60, newest first, including ones that already expired or were dismissed),
  with application name, title and up to two lines of text;
- the **x** button on a row removes it;
- the clear button at the top right removes all of them;
- the back arrow returns to the main page.

The row is hidden if the notification service is not running.

## Settings of the widget

Right-click the arrow button and choose **Configure Quick Settings**. There are two options, both off by default:

- **Open on hover.** The popup opens after the pointer rests on the button for 0.2 seconds. It closes 0.4 seconds
  after the pointer has left both the button and the popup. A popup you opened with a click stays open.
- **Animate inside the popup instead of the window manager's popup effect.** Changes only how the popup opens. By
  default the desktop animates the whole window, which is the smoother of the two.

## What to do if something is missing

| Missing | Likely reason |
|---|---|
| no Wi-Fi tile | no Wi-Fi card detected, or a hardware switch or key is off. `nmcli device` lists the cards. |
| no brightness slider | the display cannot be controlled by software (some external monitors) |
| no media card | nothing is playing |
| no battery card | desktop computer, or the power service does not run |
| the arrow button does nothing | see [Troubleshooting](troubleshooting.md#quick-settings-does-not-open) |

If a part of the widget fails to load, only its tile or card disappears. The rest keeps working, and the widget writes a
warning that starts with `[quicksettings]` to the log. To see it (not tested here):

```
journalctl --user -b | grep quicksettings
```

## On tiny, sway and niri

These desktops have a small window of their own since 0.9. Click the volume, network or battery sign in the bar to open
it, and click again, or press Esc, to close it.

| Part | What it does |
|---|---|
| Volume | Drag, turn the mouse wheel over it, or use the arrow keys. **Mute** switches the sound off and on. |
| Brightness | The same, never below 5 percent. Only there if the computer has a built-in screen that can do it. |
| Wi-Fi | On and off, and the networks around you, the strongest first. Turn the wheel for more. Click a network to connect, click the connected one to leave it. |
| Battery | How full it is, and whether it charges. |
| Lock, Log out, Restart, Shut down | The last three ask "Sure?" and want a second click within 4 seconds. |

For a new network with a password, NetworkManager's own text window opens and asks for it. Quick Settings never sees
a password. A right click on the volume sign switches the sound off and on, a right click on the network sign opens the
text window with all network settings.

The window is written in [Coal](pieces.md#coal-and-drunk), needs about 1.2 MB of memory while it is open, and nothing of
it runs while it is closed. It speaks English and German. It does not follow your colours.

Tested: every button on a pretend desktop with made-up networks; volume, mouse-free use and closing on tiny in a
virtual machine. Not tested: with a real Wi-Fi card, real brightness, on sway and on niri.
