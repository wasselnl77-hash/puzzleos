# Memory, swap and battery

This page gives the measured memory use of the desktop, explains the compressed swap (zram) that PuzzleOS sets up, and
lists what saves battery. There is nothing you have to set up. To make the battery last longer, go to
[Battery](#battery).

## How much memory the desktop uses

Measured on one laptop with 7 GB of RAM, right after login with nothing open, read as "used" from `free -m`:

| System | Idle memory |
|---|---|
| PuzzleOS before the lean settings | about 1620 MB |
| PuzzleOS with them | 1.3 to 1.4 GB (1313 to 1389 MB over several runs) |
| openSUSE Tumbleweed KDE live image, same laptop | 1.38 GB |

So PuzzleOS Base is not heavier than another plain KDE system. In the PuzzleOS number, the Plasma shell takes about
235 MB and the Quick Settings widget about 6 MB.

Do not compare these with your own reading unless you also take it right after login without Mission Center or other
programs open: every open program adds its own memory, also Mission Center (the program that shows memory use).

Memory use has not been measured on computers with less than 7 GB. With 1.3 GB at idle, 4 GB is likely workable for
light use, but that is a guess, not a test.

## What was made lean

The build removed or switched off these (details in [The
desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on)):

- `tuned` and `tuned-ppd` replaced by `power-profiles-daemon` (about 80 MB less)
- `xwaylandvideobridge` removed (about 39 MB and it kept Xwayland running)
- the Discover update notifier is not started at login
- the on-screen keyboard is off (about 86 MB)
- file search indexes names only (the full index took 215 MB with a big home folder)
- KDE Connect is not started at login (about 15 MB)

## Swap: zram

PuzzleOS uses **zram**: swap space that is compressed memory instead of a disk file. Moving rarely used data there
frees real memory, and it is much faster than swapping to a disk.

The settings, from `/etc/systemd/zram-generator.conf` and `/usr/lib/sysctl.d/70-puzzleos-zram.conf`:

| Setting | Value | Meaning |
|---|---|---|
| `zram-size` | `min(ram, 8192)` | as large as the RAM, at most 8192 MB |
| `compression-algorithm` | `zstd` | packs tighter than Fedora's default (lzo-rle) |
| `vm.swappiness` | `180` | the kernel moves unused data into zram early, since zram is fast |
| `vm.page-cluster` | `0` | reads back one page at a time instead of groups of eight |

The usual value of `vm.swappiness` is 60; 180 is higher on purpose (the range is 0 to 200).

To look at it, type in a terminal:

```
zramctl
```

Real output from a laptop with 7 GB of RAM:

```
NAME       ALGORITHM DISKSIZE   DATA COMPR TOTAL STREAMS MOUNTPOINT
/dev/zram0 zstd            7G 357.1M 78.4M 81.6M         [SWAP]
```

Here 357 MB of data are held in 78 MB of real memory. `free -m` shows the swap line.

There is no swap file or swap partition on the disk, so hibernation (suspend to disk) is not set up.

## Battery

What helps (the order is not a measurement):

1. **Power mode.** Choose **Saver** in [Quick Settings](quick-settings.md) when you want the battery to last. The mode
   is set by `power-profiles-daemon`. **Performance** uses more power.
2. **Screen brightness.** Usually the largest consumer. The slider is in Quick Settings.
3. **Keep awake** off. While it is on, the computer neither sleeps nor dims. See [Keep awake](keep-awake.md).
4. **The wallpaper.** The animated wallpaper is drawn by the GPU. It is off by default, and it pauses while a maximized
   window covers it. See [Wallpaper, colours and the terminal](look.md).
5. **Wi-Fi, Bluetooth** off when not needed: tiles in Quick Settings. Airplane mode switches the wireless off.

**Night Light** only makes the picture warmer; it saves no power.

The Quick Settings battery card shows the percentage and the time left or until full, from the system's estimate.

Battery life on PuzzleOS was not measured against other systems.

## Related

- [Compared with other systems](compared.md)
- [Troubleshooting](troubleshooting.md#the-computer-feels-slow-or-hot)
