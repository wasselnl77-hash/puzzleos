# Troubleshooting

This page lists problems by what you see, with the cause and the steps. Known unfixed problems are on
[Known problems](known-problems.md). If your problem is not here, ask at
https://github.com/wasselnl77-hash/puzzleos/issues and say what you did, what you expected and what happened.

For a system report, run these two commands and paste the result:

```
rpm-ostree status
```

```
journalctl -b -p warning --no-pager | tail -50
```

## The screen is black or something is wrong after a setting

Restart, choose **The spare piece** in the boot menu, log in with your name and password, type `unstick` and pick the
change to put back. In a working desktop, type `unstick` in a terminal. See [The spare piece](spare-piece.md) and
[Unstick](unstick.md). Unstick was tried in a virtual
machine, the spare piece not yet, and neither on a real computer.

## PuzzleOS does not start at all

Choose **The spare piece** in the boot menu. `unstick` shows changes, `back` makes the previous version the default.
If the menu or `/boot` is damaged, or the disk is dead, only a USB stick helps.

## I am on the previous version although I updated

Run `unstick`. If the new version did not start twice in a row, it says so, and `unstick undo` tries it again. See
[When a new version does not start](unstick.md#when-a-new-version-does-not-start).

## The computer does not boot from the stick

- Check that the computer starts in **UEFI** mode and that the stick is chosen in the boot menu of the computer (a
  function key right after power on).
- With **Secure Boot** on, a plain-written ISO works in a virtual machine. A **Ventoy** stick needs Secure Boot off, or
  Ventoy's key approved when the blue screen of the key tool appears.
- If the screen stays black after the PuzzleOS boot menu, restart and choose `PuzzleOS console (safe graphics mode)`.

## The installer shows no disk

The list leaves out any disk that is smaller than 24 GB, in use (mounted), read-only, a virtual device, or the stick you
started from. In the console:

```
lsblk
```

If a disk of enough size appears with a folder under MOUNTPOINTS, type `umount` and that folder (for example
`umount /mnt`) and start the installer again. The stick you started from cannot be installed to.

If `lsblk` shows only your stick and no disk of the computer at all, the firmware may run the disk in a RAID mode (Intel
RST or VMD). It can often be switched to AHCI in the firmware settings. Windows on that disk may not start any more
after the switch, so save your files first. This case was not tested with PuzzleOS.

## The installer says nothing was installed

The first check failed and the disk was not touched. The text under the message names the reason:

| | What to do |
|---|---|
| **`PuzzleOS could not be reached. Is the internet connection working?`** | check the cable or Wi-Fi; try `ping -c 3 ghcr.io` |
| **`The current PuzzleOS release is not signed, so it will not be installed.`** | the maintainer has not released a signed image yet. Do not work around it; report it. |
| **`Refusing to install: this console image has no signature rule`** | this ISO was built without the key. Get a released ISO. |

## The installation stopped in the middle

Read the log before you restart (`less /var/log/puzzle-install.log`; `q` leaves). The installer has already unmounted
the
disk. Run `puzzle install base` again. If the same step fails twice, report it with the last 20 lines of the log.

## Wi-Fi in the installer does not connect

- Check the password: only ASCII characters can be typed in the installer.
- Hidden networks and company networks (WPA-Enterprise) are not supported. Use a cable or a phone hotspot.
- A network that asks for a login on a web page counts as "no internet".
- Wi-Fi in the installer was not tested on real hardware.

## The computer does not start after the install

1. Remove the USB stick and check the boot order in the firmware: the new entry (named `PuzzleOS`; installed with 0.4 it
   is named `Fedora`) should come first.
2. With encryption, a passphrase prompt appears with the boot splash. It uses the keyboard layout you chose in the
   installer, so type the passphrase the way you did there.
3. Press Esc during the boot splash to see the messages.
4. Choose the older entry in the boot menu if there is one (only after an update).

## I forgot the disk passphrase or my password

The disk passphrase cannot be recovered. There is no recovery key. For the login password there is no documented reset
path in this handbook.

## Quick Settings does not open

- Click the arrow once and wait a moment; the popup is built once and kept ready.
- If a tile is missing, its hardware is missing (see [Quick
  Settings](quick-settings.md#what-to-do-if-something-is-missing)).
- If the arrow button itself is gone, the widget may have been removed from the panel. Right-click the panel, choose
  edit mode, add the widget "Quick Settings".
- Restart the panel: `systemctl --user restart plasma-plasmashell.service`. This was not tested here.

## There is no sound, or the wrong output

Open Quick Settings and click the output you want. With four or more outputs, open the **Sound output** page by clicking
the name below the volume slider. Check that the volume is not muted (the speaker icon is greyed).

## The clock is wrong

Automatic time setting may be off. That happened on a computer installed with our old graphical installer. Turn it on:

```
sudo timedatectl set-ntp true
```

Check the time zone in System Settings, Date and Time, too. If the clock is wrong, secure web pages and signature checks
can fail.

## A program from flpkg will not start

- A command from a container is in `~/.local/bin`. Open a **new** terminal, or run `export PATH=$PATH:~/.local/bin`.
- Test the container: `distrobox enter puzzleos-apt` (or `-pacman`, `-dnf`). If that fails, run `distrobox list` and
  `podman ps -a`.
- Run `flpkg list` to see what flpkg recorded.
- For a Flatpak: `flatpak run APP-ID` in a terminal shows the error.

## A browser does not find a folder or an unpacked extension

Browsers from Flathub see only a few folders, usually Downloads. An extension loaded from another folder ("Load
unpacked") disappears at the next start. Either move its folder to Downloads, or let the browser read that one folder,
then restart it and load the extension again:

```
flatpak override --user --filesystem=/var/home/anna/my-extension:ro com.brave.Browser
```

## `dnf install` says it cannot install here

That is on purpose. See [Installing software](installing-software.md#why-not-dnf-install).

## Firefox, Okular, Gwenview or Mission Center is missing

They are installed in the background after the first start with a network. Wait a few minutes, check `flatpak list
--app`. If the computer was offline, it retries every 5 minutes. To see the service:

```
systemctl status puzzleos-flatpak-preinstall.service
```

## Put says it cannot be used

Run `put status`. It names the reason. The usual one on a system not installed by the PuzzleOS installer is that
`/var/home` is not its own btrfs subvolume. Put only works with the layout in
[Before you install](before-you-install.md). The table of messages is in
[Getting files back with Put](put.md#when-put-says-it-cannot-be-used).

## The disk is full but I deleted files

Put keeps deleted files: automatic snapshots up to four weeks, manual and pinned ones longer. See [Getting files back
with Put](put.md#what-it-costs-on-disk). Check:

```
put list
```

and delete old snapshots with `put delete N` (it asks for the administrator password), or let Put do it when less than
10
percent is free. Also check `~/.local/share/containers` and `~/.var/app`:

```
du -sh ~/.local/share/containers ~/.var/app
```

For folders with big files that change often (games, virtual machine disks) you can [leave them out of
Put](put.md#leave-a-folder-out).

## After an update something is wrong

1. Roll back: `sudo bootc rollback` and restart, or choose the older entry in the boot menu. See
   [Updates and going back](updates.md).
2. If your files changed, Put has a snapshot "before update to VERSION" for 14 days. See [Getting files back with
   Put](put.md).
3. Report it with `rpm-ostree status` output.

## An update does not arrive

```
sudo bootc upgrade --check
```

Updates are staged daily and applied at the next restart; if you never restart, you never get it. Updates only follow
`latest`, which moves when the maintainer promotes a build. A system installed before the signing rule needs the
one-time
switch in [Updates and going back](updates.md#systems-installed-before-the-signing-rule).

## A game controller is not found

The Steam Flatpak page says that most controllers need udev rules on the host, which Flatpak cannot install, and
PuzzleOS
does not ship them. Whether this is the cause was not tested. See [Games](gaming.md).

## The computer feels slow or hot

- Open Mission Center to see what uses the processor and memory.
- Keep awake on with the lid closed makes a laptop run hot in a bag: turn it off. See [Keep awake](keep-awake.md).
- The animated wallpaper uses the GPU: set the wallpaper back to the static one.
- Check the power mode in Quick Settings; Performance uses more power.
- Check the memory with `free -m`; zram swap is described in [Memory, swap and battery](memory-and-battery.md).

## The panel or desktop looks wrong after a change

Type `unstick`: it lists what changed and puts back the one you pick ([Unstick](unstick.md)).

The panel is made once for a new user and then belongs to you. A new user account gets the standard layout.

## The terminal prints `pry: /usr is writable`

The system was opened with `pry`. It stays that way until the next restart (for `loose`) or the next update (for
`hotfix`). See [pry](pry.md).
