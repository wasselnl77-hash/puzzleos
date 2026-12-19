# Your first hour

This page lists what to do after the first start, in a sensible order, and what you should see at each step.

## 1. Look around (5 minutes)

- The panel is on the left edge. Top: a small arrow button (Quick Settings). Middle: Help Center, Discover,
  Mission Center, kitty. Bottom: network icon, clock, and the P> menu button. See [The desktop](desktop.md).
- Click the arrow at the top. A popup opens to the right with volume, brightness, Wi-Fi and more. See
  [Quick Settings](quick-settings.md).
- Open the **Help Center** (lifebuoy icon). It has six short pages.

## 2. Connect to the network

If you installed over a cable you are online already. For Wi-Fi: click the network icon in the panel, pick the
network and type the password. The Wi-Fi from the installer was not kept.

You should see the network name in the Wi-Fi tile of Quick Settings. If the tile is missing, there is no Wi-Fi card
or its switch is off.

## 3. Check that Mission Center arrived

On the first start with a network, the system downloads **Mission Center** (a viewer for processor, memory and disks)
from Flathub in the background. Until then its pinned icon in the panel may do nothing. If the machine was offline
the download is retried every 5 minutes.

To see whether it has arrived, open the menu and look for Mission Center, or in a terminal:

```
flatpak list --app
```

## 4. Install a web browser

PuzzleOS Base ships **no web browser**. Install one, for example:

- In **Discover**: search for the browser and press Install. Discover installs from Flathub.
- In a terminal (kitty):

```
flpkg install firefox
```

You should see lines that start with `flpkg: installing` and end with `flpkg: installed - run it from the start menu`.
If several matches exist, flpkg lists them and asks which one. The same works for other
browsers. See [Installing software](installing-software.md) for how `flpkg` picks and what to do when it finds
several matches.

The image has no office suite and no media player application either. Install them the same way.

## 5. Make Put work for you

Put takes a snapshot of your home folder every hour. The first one appears within about an hour of the first start (the
timer runs on the hour plus up to two minutes). To see it:

```
put status
```

You should read `Put is working.`, the number of snapshots and the free space of the disk. If it says it cannot be used,
the
home folder is not its own btrfs subvolume. See [Getting files back with Put](put.md#when-put-says-it-cannot-be-used).

To take the first snapshot at once:

```
put snap "fresh install"
```

## 6. Check for updates and know how to go back

Updates download by themselves around 04:00 and start at the next restart. To see the state now:

```
rpm-ostree status
```

Learn the two ways back (boot menu and `sudo bootc rollback`) before you need them:
[Updates and going back](updates.md).

## 7. Bring your files over

Copy your documents into your home folder with Dolphin (the file manager, in the menu). Do a first backup soon. See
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
