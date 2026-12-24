# Your first hour

This page lists what to do after the first start, in a sensible order, and what you should see at each step.

## 1. Look around (5 minutes)

- The panel is on the left edge. Top: a small arrow button (Quick Settings). Middle: Help Center, Firefox,
  Discover, Mission Center, kitty. Bottom: network icon, clock, and the P> menu button. See [The desktop](desktop.md).
- Click the arrow at the top. A popup opens to the right with volume, brightness, Wi-Fi and more. See
  [Quick Settings](quick-settings.md).
- Open the **Help Center** (lifebuoy icon). It has six short pages.

## 2. Connect to the network

If you installed over a cable you are online already. For Wi-Fi: click the network icon in the panel, pick the
network and type the password. The Wi-Fi from the installer was not kept.

You should see the network name in the Wi-Fi tile of Quick Settings. If the tile is missing, there is no Wi-Fi card
or its switch is off.

## 3. Wait for the first apps

On the first start with a network, the system downloads four apps from Flathub in the background: **Firefox** (web),
**Okular** (PDF), **Gwenview** (pictures) and **Mission Center** (processor, memory and disks). That takes a few
minutes. Until then the Firefox and Mission Center icons in the panel are blank or do nothing. If the computer was
offline, the download is tried again every 5 minutes.

To see whether they have arrived, open the menu and look for them, or type this in a terminal:

```
flatpak list --app
```

You can uninstall any of them in Discover. They are not put back.

## 4. Install the other apps you need

- In **Discover**: search for the app and press Install. Discover installs from Flathub.
- In a terminal (kitty), for example another browser:

```
flpkg install brave
```

If several matches exist, flpkg lists them and asks which one. See [Installing software](installing-software.md).

There is no office suite and no media player application. Install them the same way.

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
