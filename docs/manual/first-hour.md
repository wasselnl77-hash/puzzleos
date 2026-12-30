# Your first hour

This page lists what to do after the first start, in a sensible order, and what you should see at each step.

Some steps use the **terminal**, a window where you type a command and press Enter. Open it with the kitty icon in the
panel. A command that starts with `sudo` runs with administrator rights: it asks for your password, and nothing appears
while you type it. That is normal.

## 1. Look around (5 minutes)

At the first login the [Welcome](welcome.md) window opens. It shows what this computer does not have yet. Close it
when you are done; it is in the menu if you want it again.

- The panel (the taskbar) is on the left edge. Top: a small arrow button (Quick Settings). Middle: Help Center,
  Firefox, Discover, Mission Center, kitty. Bottom: network icon, clock, and the menu button (the puzzle piece), which
  works like the Windows Start button. See [The desktop](desktop.md).
- Click the arrow at the top. A popup opens to the right with volume, brightness, Wi-Fi and more. See
  [Quick Settings](quick-settings.md).
- Open the **Help Center** (lifebuoy icon). It has six short pages.

## 2. Connect to the network

If you installed over a cable you are online already. For Wi-Fi: click the network icon in the panel, click your
network, press **Connect** and type the password. The Wi-Fi from the installer was not kept.

You should see the network name in the Wi-Fi tile of Quick Settings. If the tile is missing, there is no Wi-Fi card
or its switch is off. If it does not connect, check the password and that Airplane mode is off.

## 3. Wait for the first apps

On the first start with a network, the system downloads four apps from Flathub in the background: **Firefox** (web),
**Okular** (PDF), **Gwenview** (pictures) and **Mission Center** (processor, memory and disks). That takes a few
minutes. Until then the Firefox and Mission Center icons in the panel are blank or do nothing. When an app has arrived,
its icon fills in by itself; you do not need to log out. If the computer was offline, the download is tried again every
5 minutes.

In PuzzleOS 0.5 and older the icon could stay blank until you logged out once.

To see whether they have arrived, open the menu and look for them, or type this in the terminal:

```
flatpak list --app
```

You should see four lines, one for each. If some are still missing after a while, see
[Troubleshooting](troubleshooting.md#firefox-okular-gwenview-or-mission-center-is-missing).

You can uninstall any of them in Discover. They are not put back.

## 4. Install the other apps you need

- In **Discover** (the app store): search for the app and press Install. The app then appears in the menu. Discover
  installs from Flathub, the main collection of Linux apps.
- Or in the terminal, for example a video player:

```
flpkg install vlc
```

The last line should say `installed`. Read [the warning about names](installing-software.md#flpkg-how-it-decides)
before you use `flpkg` for something else.

There is no office suite and no media player application. Install them the same way.

## 5. Make Put work for you

Put takes a snapshot (a kept copy of how your files were) of your home folder every hour. The first one appears
within about an hour of the first start (the timer runs on the hour plus up to two minutes). To see it, type in the
terminal:

```
put status
```

You should read `Put is working.`, the number of snapshots and the free space of the disk. If it says
`Put cannot be used here.`, see [Getting files back with Put](put.md#when-put-says-it-cannot-be-used).

To take the first snapshot at once:

```
put snap "fresh install"
```

It answers `Snapshot 1 taken.` (or a higher number).

## 6. Check for updates and know how to go back

Open "Updates" from the menu. It shows what is new, and installs it when you press the button; the new system starts at
the next restart. You get a notice when there is something, but nothing happens by itself. In a terminal:

```
puzzle updates
```

Learn the two ways back (the boot menu, and the command `sudo bootc rollback`) before you need them:
[Updates and going back](updates.md).

## 7. Bring your files over

Open **Dolphin** (the file manager, like the Windows Explorer) from the menu. Plug in the drive with your files, click
it in the left column, and copy them into your folders (Documents, Pictures and so on). Do a first backup soon. See
[Backups](backups.md).

## 8. Things you may want to change

| | Where |
|---|---|
| **Keep the laptop awake during a download** | [Keep awake](keep-awake.md) |
| **Moving wallpaper** | [Wallpaper, colours and the terminal](look.md) |
| **Steam and games** | [Games](gaming.md) |
| **Compilers, git, containers** | [Programming on PuzzleOS](development.md) |
| **Touch screen keyboard, searching file contents, KDE Connect** | [The desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on) |

## If something is wrong

See [Troubleshooting](troubleshooting.md) and [Known problems](known-problems.md).
