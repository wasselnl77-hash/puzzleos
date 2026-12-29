# Services and timers

This page lists every systemd unit and timer that PuzzleOS adds or turns on, and the timers of the base system that
decide when updates happen. It also shows how to look at them and how to turn them off.

Words used here: a **service** is a program that systemd runs. A **timer** starts a service at a set time. A **path**
unit starts a service when a file changes. A **user** unit runs inside your login session; the others run for the
whole computer. See the [glossary](glossary.md).

## Looking at units

```
systemctl list-timers
systemctl status put-auto.timer
systemctl cat put-auto.timer
journalctl -u put-auto.service
systemctl --user list-timers
journalctl --user -u puzzleos-keep-awake.service
```

`systemctl cat` shows the real unit files, including the drop-in files that change them. Reading never needs a
password. Changing a system unit needs `sudo`.

## Turning units off

The units live in `/usr`, which is read-only, but enabling and disabling only makes links in `/etc`, which is
writable. These changes survive updates.

```
sudo systemctl disable --now put-auto.timer
sudo systemctl enable --now put-auto.timer
sudo systemctl mask put-update.path
sudo systemctl unmask put-update.path
```

`disable` stops it from starting at boot. `mask` makes it impossible to start, even by another unit. `--now` also
stops it right away. To turn off a user unit, leave out `sudo` and add `--user`.

> **Careful:** turning off the Put timer means no snapshots of your files, and turning off the update path means no
> snapshot before an update. Nothing warns you afterwards. Check `put status` once in a while.

## What PuzzleOS adds

### Put

| Unit | Enabled | Runs | What it does |
|---|---|---|---|
| `put-auto.timer` | yes | every hour | Starts `put-auto.service`. |
| `put-auto.service` | by the timer | root | `put-helper auto`: a snapshot, then cleaning. |
| `put-update.path` | yes | root | Watches `/run/ostree/staged-deployment`. |
| `put-update.service` | by the path | root | `put-helper update`: a snapshot before the update. |

- `put-auto.timer`: `OnCalendar=hourly`, `Persistent=true` (a missed hour is made up at the next start),
  `RandomizedDelaySec=120`. It is part of `timers.target`.
- `put-auto.service`: `Type=oneshot`, `Nice=19`, idle I/O scheduling, so it does not get in your way. It only runs if
  `/var/home` exists.
- `put-update.path`: `PathChanged=/run/ostree/staged-deployment`. The file is in `/run`, so it is gone after the
  restart that applies the update. It is part of `paths.target`.
- `put-update.service`: `Type=oneshot`. It only runs if the staged file and `/var/home` exist.

Details of what they do: [put](ref-put.md).

### Unstick

| Unit | Enabled | Runs | What it does |
|---|---|---|---|
| `unstick-boot.service` | yes | root | At startup and at shutdown: keeps the boot entry right and starts the count. |
| `unstick-ok.timer`, `unstick-ok.service` | yes | root | Every 2 minutes until this start has worked, then copies a newer spare piece to `/boot` and stops. |
| `unstick-held.path`, `unstick-held.service` | yes | root | Removes a staged version that did not start before. |
| `unstick.target`, `unstick-screen.service` | by the boot entry | root | The text screen, used only while there is no spare piece on `/boot`. It asks for your password. |
| `unstick-session.service` (user) | with the desktop | you | Notes when a session began and ended. |

All are short jobs (`Type=oneshot`): nothing keeps running. See [Unstick](unstick.md). `unstick auto off` is the way
to stop the automatic going back.

### First-start Flatpak install

`puzzleos-flatpak-preinstall.service` (enabled, `WantedBy=multi-user.target`) installs the Flatpak apps in
`/usr/share/flatpak/preinstall.d/` (Firefox, Okular, Gwenview, Mission Center) once the computer is online.

- `Wants` and `After` `network-online.target`. `Type=oneshot`.
- It runs `/usr/libexec/puzzleos-flatpak-preinstall`. If `/var/lib/puzzleos/flatpak-preinstall.sha` exists, it does
  nothing. Otherwise it makes sure the `flathub` remote exists for the system installation, runs
  `flatpak preinstall -y --system`, installs any app of the list that is still missing (after an interrupted
  download), and writes that file.
- If it fails (no network at the first start), systemd tries again every 5 minutes without a limit
  (`Restart=on-failure`, `RestartSec=300`, `StartLimitIntervalSec=0`).
- It installs once per system. An update never adds apps, and an app you removed is not put back.

To look at it: `systemctl status puzzleos-flatpak-preinstall.service`.

The apps arrive after you have logged in, and Plasma only looks for icons in folders that existed when it started. So
`/usr/lib/tmpfiles.d/puzzleos-flatpak-exports.conf` makes the folders Flatpak puts its menu entries and icons in
(under `/var/lib/flatpak/exports/share`) at every boot. It is not a service; nothing keeps running.

### Keep awake

`puzzleos-keep-awake.service` is a **user** unit. It is **not enabled**: it runs only while Keep awake is on, and ends
at logout. The autostart entry `/etc/xdg/autostart/puzzleos-keep-awake-reset.desktop` runs `keep-awake reset` at login.
See [keep-awake](ref-keep-awake.md).

### Notice after an update

The autostart entry `/etc/xdg/autostart/puzzle-changes-notice.desktop` runs `puzzle changes _notice` at login. It says
once when an update changed something big, and ends (new in 0.6). See
[puzzle changes](ref-changes.md#the-notice).

## Other units PuzzleOS turns on

The image build runs `systemctl enable` for these two as well:

| Unit | Why |
|---|---|
| `podman.socket` | Lets tools talk to Podman (it runs the `flpkg` boxes). Podman starts only when asked. |
| `power-profiles-daemon.service` | The power mode. It replaces `tuned` (see [the image](ref-image.md)). |

## Updates: the timers of the base that matter

They come from the base image. Since 0.8 PuzzleOS ships them **turned off**: the app Updates looks once a day
(`puzzle-updates.timer`, a user timer, 10 minutes after login and then daily; it installs nothing) and installs when you
say so. Its switch "Install updates by themselves", or `puzzle updates auto on`, turns the first three on.

| Unit | Enabled | When | What it does |
|---|---|---|---|
| `rpm-ostreed-automatic.timer` | no | 1 hour after boot, daily at 4:00 | Starts the system update. |
| `flatpak-system-update.timer` | no | 2 min after boot, daily at 4:00 | Updates system-wide Flatpaks. |
| `flatpak-user-update.timer` (user) | no | 2 min after login, daily at 4:00 | Updates your Flatpaks. |
| `bootc-fetch-apply-updates.timer` | no | | Not used. |

All have `RandomizedDelaySec=10m` (a random delay of up to 10 minutes) and `Persistent=true` (a missed run happens at
the next start). The base sets the 4:00 time.

**The system update.** `rpm-ostreed-automatic.service` runs
`rpm-ostree upgrade --quiet --trigger-automatic-update-policy`. The policy in `/etc/rpm-ostreed.conf` is
`AutomaticUpdatePolicy=stage`: the new system is downloaded and prepared in the background, and takes over at the next
restart. It is never applied while you work. A staged update also triggers Put's `put-update.path`.

**Metered connections.** Both `rpm-ostreed-automatic.service` and `flatpak-system-update.service` start only if
NetworkManager says the connection is not metered (value "no" or "guess no"). On a mobile hotspot marked as metered,
nothing is downloaded automatically.

**Containers.** `flpkg-idle.timer` (user, new in 0.8) looks every 10 minutes and stops the boxes of `flpkg` in which
nothing runs. It touches no other container. See [flpkg stop-idle](ref-flpkg.md#stop-idle).

**Flatpak.** The app Updates and `flpkg upgrade` remove unused runtimes after an update.
`flatpak-system-update.service` first removes unused runtimes
(`flatpak --system uninstall --unused`), then updates, then runs `flatpak --system repair`.

To check or run an update yourself:

```
rpm-ostree status
systemctl list-timers rpm-ostreed-automatic.timer
puzzle updates
puzzle updates install
```

Fedora's security fixes reach you only through updates.

The update path, rollback and signatures are explained in [Updates and going back](updates.md) and
[Versions and channels](ref-versions.md).

## Other timers you will see

`systemctl list-timers` also shows timers that are normal on Fedora and not PuzzleOS's:

- `fstrim.timer` (weekly, tells the disk which blocks are free), `logrotate.timer`, `systemd-tmpfiles-clean.timer`,
  `unbound-anchor.timer`, `raid-check.timer`, `dnf-makecache.timer` (listed, but not active).
- `rpm-ostree-countme.timer` (enabled; 5 minutes after boot, then every 3 days): runs `rpm-ostree countme`, which
  lets Fedora count how many systems use its update servers. It is Fedora's, not ours. To turn it off:
  `sudo systemctl disable --now rpm-ostree-countme.timer`. See [What talks to the internet](privacy.md).
- For your user: `drkonqi-coredump-cleanup.timer`. Fedora's `grub-boot-success.timer` does not run: see below.

## Services PuzzleOS makes quiet

These are not units, but they change what runs after login:

- KDE Connect's daemon and Discover's update notifier are not started at login (`Hidden=true` autostart entries).
- `/etc/xdg/autostart/org.puzzleos.welcome.desktop` runs `puzzle-welcome --first-login`, which ends at once unless it
  is the first login on this desktop ([Welcome](welcome.md)). It is not a service and does not stay running.
- The on-screen keyboard is off.
- File search keeps names only.
- `grub-boot-success.timer` does not start (`/usr/lib/systemd/user/grub-boot-success.timer.d/50-puzzleos.conf`). It
  would tell GRUB after two minutes that the start went well, by writing to `/boot`. On an atomic system `/boot` is
  read-only, so it failed at every login, and the boot menu of PuzzleOS does not read that flag. Going back after a
  failed start is the job of [Unstick](unstick.md), which has its own count.

See [Files](ref-files.md#system-wide-defaults-written-by-the-image-build).
