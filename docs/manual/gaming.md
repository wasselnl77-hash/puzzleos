# Games

PuzzleOS has no game launcher built in, and no gaming image. You install Steam or another launcher as a Flatpak. This
page says what is in the system for games, how to install Steam, and what was not tested.

## What the system provides

- **Graphics drivers for AMD and Intel**: the open-source Mesa drivers, as in Fedora. Flatpak apps get their own
  matching
  copy through Flatpak's graphics runtime.
- **Codecs**: the Universal Blue base brings ffmpeg from a multimedia repository, so common video and audio formats
  play.
- **GameMode** (`gamemode`): installed in the image. Whether a Flatpak game picks it up by itself was not tested.
- **Wayland and Plasma**: games run in the Plasma session. Variable refresh rate and HDR depend on your display and on
  Plasma's display settings. Not tested by the project.
- **NVIDIA**: the image has no NVIDIA driver and there is no NVIDIA variant yet. Not tested, and not tested with Secure
  Boot (which needs a key enrolled by you).

## Install Steam

```
flpkg install steam
```

This installs `com.valvesoftware.Steam` from Flathub for your account. Flatpak also downloads the runtimes it needs,
including a 32-bit one, which takes time and disk space. Or use Discover. Start Steam from the application menu.

Steam Play (Proton) uses a container system (pressure-vessel) that, according to the Flatpak's wiki, needs Flatpak
1.11.1 or newer and unprivileged user namespaces. Whether it runs on PuzzleOS for your games was not tested.

## More game launchers

These exist on Flathub (checked): Lutris (`net.lutris.Lutris`), Heroic Games Launcher (`com.heroicgameslauncher.hgl`)
and Bottles (`com.usebottles.bottles`). Install them with `flpkg install lutris` and so on. PuzzleOS has not tested
them.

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
Deleting a game does not free its space at once: the old snapshots keep it for up to four weeks, or until the disk is
below 10 percent free. See [Getting files back with Put](put.md#what-it-costs-on-disk). If you keep the library on a
separate disk, this does not apply.

## Memory and power

Use the **Performance** power mode in [Quick Settings](quick-settings.md) while you play on AC power, and turn
[Keep awake](keep-awake.md) on for long sessions.

## Related

- [Installing software](installing-software.md)
- [Memory, swap and battery](memory-and-battery.md)
