# Games

PuzzleOS has no game launcher built in. You install Steam or another launcher as a Flatpak (an app from Flathub). This
page says how to install Steam, what is in the system for games, and what was not tested. Games were not tested by the
project at all, so expect to find things out yourself.

## Install Steam

In Discover, search for Steam and press **Install**. Or in the terminal:

```
flpkg install steam
```

This installs `com.valvesoftware.Steam` from Flathub for your account. Flatpak also downloads the runtimes it needs
(shared parts), including a 32-bit one, which takes time and disk space. Then start Steam from the application menu.
If it does not start, type `flatpak run com.valvesoftware.Steam` in the terminal and read the error.

Windows games run through **Proton**, Steam's tool for that (Steam's compatibility settings). Whether it works for your
games on PuzzleOS was not tested.

For Windows programs that are not games, see [Windows programs](windows-programs.md) (new in 0.6).

## What the system provides

- **Graphics drivers for AMD and Intel**: the open-source Mesa drivers, as in Fedora. Flatpak apps get their own
  matching
  copy through Flatpak's graphics runtime.
- **Codecs**: the Universal Blue base brings ffmpeg from a multimedia repository, so common video and audio formats
  play.
- **GameMode** (`gamemode`, a service that a game can ask for more performance): installed in the image. Whether a
  Flatpak game picks it up by itself was not tested.
- **Wayland and Plasma**: games run in the Plasma session. Variable refresh rate and HDR depend on your display and on
  Plasma's display settings. Not tested by the project.
- **NVIDIA**: the normal PuzzleOS has only the open driver that Fedora ships. A second version with NVIDIA's own driver
  exists for testing, see [NVIDIA graphics](nvidia.md). Games on NVIDIA were not tested.

## More game launchers

These exist on Flathub (checked): Lutris (`net.lutris.Lutris`), Heroic Games Launcher (`com.heroicgameslauncher.hgl`)
and Bottles (`com.usebottles.bottles`). Install them with `flpkg install lutris` and so on. We tried Bottles
with a small program, not with a game, and the other two not at all.

## Roblox

Roblox runs through Sober (`org.vinegarhq.Sober` on Flathub). If your graphics are weak, Drunk starts it at a lower
resolution: see [Coal and Drunk](pieces.md#coal-and-drunk).

## Other drives for your game library

A Flatpak app sees only what it is allowed to. To let Steam use a second disk, mounted for example at
`/run/media/anna/GAMES`:

```
flatpak override --user --filesystem=/run/media/anna/GAMES com.valvesoftware.Steam
```

Then add the folder as a library in Steam's storage settings. A disk mounted with `noexec` will not run games. This
comes from the Flatpak documentation of Steam and was not tested here.

## Controllers

The Steam Flatpak page says that most controllers need udev rules on the host system, which the Flatpak cannot install
itself, and that on Fedora they come from the `steam-devices` package of RPM Fusion. PuzzleOS does not include that
package. Whether your controller works without it was not tested. If it does not, see
[Troubleshooting](troubleshooting.md#a-game-controller-is-not-found).

## Disk space and Put

Game files in your home folder (including `~/.var/app/com.valvesoftware.Steam`) are part of the hourly Put snapshots.
Deleting a game does not free its space at once: the automatic snapshots keep it for up to four weeks (manual and
pinned snapshots longer), or until Put needs the space because less than 10 percent of the disk is free. See
[Getting files back with Put](put.md#what-it-costs-on-disk). If you keep the library on a separate disk, this does not
apply.

## Memory and power

Use the **Performance** power mode in [Quick Settings](quick-settings.md) while you play on AC power, and turn
[Keep awake](keep-awake.md) on for long sessions.

## Related

- [Installing software](installing-software.md)
- [Memory, swap and battery](memory-and-battery.md)
