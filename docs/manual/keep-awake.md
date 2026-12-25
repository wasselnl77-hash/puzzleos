# Keep awake

Keep awake is one switch that stops the computer from sleeping, switching the screen off and locking, for example during
a long download, a film or a build. This page says how to turn it on and off, what exactly it blocks, and what it
changes. The command reference is [keep-awake](ref-keep-awake.md).

## Turn it on and off

> **Careful:** While Keep awake is on, **closing the lid does nothing**. A laptop that keeps running in a bag can get
> hot and drain the battery. Turn Keep awake off before you pack the laptop. The code was not tested for what happens
> when the battery gets critically low.

The usual way: click the small arrow at the top of the panel, then click the **Keep awake** tile. It turns purple and
says `On`, and a notification appears. Click it again to turn it off.

| | How |
|---|---|
| **Quick Settings** | click the **Keep awake** tile. It turns purple and says `On`. See [Quick Settings](quick-settings.md). |
| **Menu** | open **Keep awake** in the application menu. Each start flips the state. |
| **Terminal** | `keep-awake` or `keep-awake toggle` flips, `keep-awake on`, `keep-awake off`, `keep-awake status` prints `on` or `off` |
| **Tray icon** | while it is on, click its icon in the tray to turn it off |

Every change shows a short notification: `Keep awake is on` with "No sleep, screen-off or lock until you turn it off.",
or `Keep awake is off`.

Right-clicking the tile opens the Power Management settings.

## What it blocks while it is on

The Keep awake service (a background program) holds three locks:

- a Plasma power-management inhibit: no dimming, no screen-off, no automatic suspend;
- a screen saver inhibit: the screen does not lock by itself;
- a logind lock on `sleep`, `idle` and `handle-lid-switch`: the system does not sleep because of idleness, and does not
  act on the lid.

Plasma's power manager handles the lid itself, so Keep awake sets
"lid closed" to "do nothing" in your power settings for the three profiles (on AC, on battery, low battery), and puts
the old values back when it ends.

What is not changed: the lock you start yourself (the lock button, Meta+L), and shutting down or restarting. Whether
choosing "Sleep" from the menu by hand is refused while Keep awake is on was not tested.

## When it ends

Keep awake is a user service. It is not started at login, so **every logout, restart or crash turns it off**. Nothing
stays half on.

If the session ended in a crash while it was on, the lid setting could stay at "do nothing". A small autostart entry
("Keep awake: restore the lid setting") runs `keep-awake reset` at every login. If Keep awake is off by then, it
restores the lid setting from the file `~/.local/state/puzzleos-keep-awake-lid.json`. The same reset runs after the
service stops.

## If it does not turn on

- **a notification says `It could not be switched: see journalctl --user -u puzzleos-keep-awake.service`**. Likely
  reason: the service failed. Run that command.
- **the tile stays off**. Likely reason: the service did not claim its D-Bus name `org.puzzleos.KeepAwake`; the tile
  follows that name.
- **exit code 2 of the service**. Likely reason: neither power management nor screen saver could be inhibited (no Plasma
  session).

## Your own shortcut

No key is assigned. To set one, open System Settings, Keyboard, Shortcuts, press **Add New**, choose **Command or
Script**, enter `keep-awake toggle` and then give it a key.

## Related

- [Memory, swap and battery](memory-and-battery.md)
- [Quick Settings](quick-settings.md)
