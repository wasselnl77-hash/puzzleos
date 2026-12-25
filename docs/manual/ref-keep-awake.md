# keep-awake

`keep-awake` stops the computer from sleeping, turning the screen off or locking, until you turn it off. This page
lists every command, what exactly it holds, exit codes, files and the service behind it. The guide is
[Keep awake](keep-awake.md).

It is one Python script, `/usr/bin/keep-awake`, written for KDE Plasma 6. It runs as you and needs no password.

> **Careful:** While it is on, closing the lid does not suspend the laptop. A laptop in a bag stays awake and warm.
> Turn it off before you pack.

## Synopsis

```
keep-awake [toggle]
keep-awake on
keep-awake off
keep-awake status
keep-awake reset
keep-awake help
keep-awake daemon
```

| Command | What it does | Prints |
|---|---|---|
| `toggle` (the default without an argument) | Turns it on if it is off, off if it is on. | A desktop notification. |
| `on` | Turns it on. Does nothing if it is already on. | A desktop notification. |
| `off` | Turns it off. Does nothing if it is already off. | A desktop notification. |
| `status` | Tells which state it is in. | `on` or `off` on standard output. |
| `reset` | Puts the lid setting back after an unclean end (see [The lid](#the-lid)). | Nothing. |
| `help`, `-h`, `--help` | Prints the short description. | The help text. |
| `daemon` | The part that holds the locks. Started by the service, not by you. | Nothing. |

"On" means that the user service `puzzleos-keep-awake.service` is running. `on`, `off` and `toggle` start or stop
that service with `systemctl --user`.

Notifications are short-lived: "Keep awake is on" with "No sleep, screen-off or lock until you turn it off.", or
"Keep awake is off" with "Sleep and screen-off work as usual again." If starting or stopping failed, the notification
says `It could not be switched: see journalctl --user -u puzzleos-keep-awake.service`.

## What it holds while it is on

The daemon takes four things and gives them all back when it ends, however it ends.

| What | Through | Effect |
|---|---|---|
| Power inhibit | `org.freedesktop.PowerManagement.Inhibit` (PowerDevil) | No dimming, no screen-off, no suspend. |
| Screen saver inhibit | `org.freedesktop.ScreenSaver.Inhibit` (KWin) | No automatic lock. |
| Login manager lock | logind `Inhibit`, `sleep:idle:handle-lid-switch`, `block` | Blocks sleep and idle actions. |
| Lid setting | PowerDevil's own configuration | Closing the lid does nothing (see below). |

If neither of the first two can be taken, the daemon exits with code 2 and the service fails. If the logind lock
fails, the daemon continues and prints `logind inhibit failed` to the journal. The inhibitors appear in
`systemd-inhibit --list` under the name "Keep awake".

The daemon also owns the session bus name `org.puzzleos.KeepAwake`. It claims it last, so that its appearance tells
the Quick Settings tile that everything is ready. If another daemon already owns it, the new one exits at once with
code 0.

## The lid

PowerDevil handles the lid itself, so inhibiting alone would not stop sleep on closing the lid. While it is on,
`keep-awake` writes `LidAction=0` (do nothing) into the three profiles `AC`, `Battery` and `LowBattery` of
`~/.config/powerdevilrc` (group `SuspendAndShutdown`) and tells PowerDevil to reload. The values from before are saved
in `~/.local/state/puzzleos-keep-awake-lid.json`. When it ends, they are written back and that file is deleted.

If the computer lost power or the session was killed hard, the file stays. At the next login the autostart entry
`/etc/xdg/autostart/puzzleos-keep-awake-reset.desktop` runs `keep-awake reset`, which restores the lid setting
(only if Keep awake is not on).

## The tray icon

While it is on, a tray icon (`system-suspend-inhibited`, tooltip "Keep awake: Click to turn it off") is shown through
the StatusNotifierItem protocol. A click turns Keep awake off. If no tray exists, the daemon says `tray unavailable` in
the journal and works anyway.

## Where it appears

- The **Keep awake** tile in [Quick Settings](quick-settings.md). It watches the bus name above and switches the
  service.
- The menu entry **Keep awake** (`/usr/share/applications/keep-awake.desktop`, runs `keep-awake toggle`).
- The command line.

You can give `keep-awake toggle` a keyboard shortcut in System Settings, Keyboard, Shortcuts.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success. Also `status`, `reset`, `help`. |
| 1 | `on`, `off` or `toggle` could not start or stop the service. |
| 2 | (`daemon` only) neither the power inhibit nor the screen saver inhibit could be taken. |
| 64 | Unknown command, or more than one argument. The help text is printed. |

## The service

`/usr/lib/systemd/user/puzzleos-keep-awake.service`:

| Setting | Value |
|---|---|
| `Type` | `dbus`, `BusName=org.puzzleos.KeepAwake` |
| `ExecStart` | `/usr/bin/keep-awake daemon` |
| `ExecStopPost` | `-/usr/bin/keep-awake reset` (puts the lid setting back after a crash) |
| `PartOf`, `After` | `graphical-session.target` |
| `[Install]` | none: it is never enabled, it only runs when asked |

Because it is part of the graphical session, it ends when you log out. A restart or a crash can never leave Keep awake
half on: the inhibitors belong to the daemon's connections and vanish with it.

```
systemctl --user status puzzleos-keep-awake.service
journalctl --user -u puzzleos-keep-awake.service
systemd-inhibit --list
```

## Files

| File | Purpose |
|---|---|
| `/usr/bin/keep-awake` | The program. |
| `/usr/lib/systemd/user/puzzleos-keep-awake.service` | The service. |
| `/etc/xdg/autostart/puzzleos-keep-awake-reset.desktop` | Runs `keep-awake reset` at login (hidden). |
| `/usr/share/applications/keep-awake.desktop` | The menu entry. |
| `~/.local/state/puzzleos-keep-awake-lid.json` | The lid settings from before. Only while it is on, or after a crash. |
| `~/.config/powerdevilrc` | Changed while it is on, changed back after. |

Its test is `tests/keep-awake/test-keep-awake.sh`; it needs a running Plasma session (see [Testing](testing.md)).
