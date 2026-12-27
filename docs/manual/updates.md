# Updates and going back

This page explains how the system updates, how to install one, how to go back to the previous version, and how
PuzzleOS decides whether an update is genuine.

## How updates work

The system is one image. An update does not change files in place. It downloads the new image next to the current one,
and at the next restart the computer starts from the new one. The old one stays on the disk.

**You decide when.** *New in 0.8.* PuzzleOS looks for updates and tells you, but installs nothing until you say so.

> **Careful:** security fixes wait too. Open Updates once a week, or turn on the switch "Install updates by themselves".

## The app Updates

Open "Updates" from the menu. It shows:

- **PuzzleOS:** whether there is a new version, from which day, and how much of it this computer has to download.
- **Your apps from Flathub:** the version you have and the new one. Each has its own button.
- **Parts that apps need:** shared pieces such as graphics drivers for Flatpak. "Install all" takes them along.

"Install all" does everything in this order: parts, apps, system. You can close the window, it goes on and tells you
when it is done. "Stop" ends it; what was finished stays. The new system never replaces the running one while you
work: it starts at the next restart, and "Restart" asks like the menu does, so open programs can save.

Two switches at the bottom:

| Switch | At first | What it does |
|---|---|---|
| Tell me about updates | on | Once a day PuzzleOS looks. You get one notice for a new system version, and at most one a week if only apps are newer. Not on a metered connection. |
| Install updates by themselves | off | The way it was before 0.8: every day in the background. The system part still starts at the next restart. Turning it on or off asks for your password. |

The page **News** shows what the maker of PuzzleOS has to tell: new versions and other projects. It is loaded from the
PuzzleOS web site when you open the app, as plain text and pictures. A link opens in your browser only when you press
it.

In a terminal, and on systems without the window:

```
puzzle updates
puzzle updates install
puzzle updates news
puzzle updates auto on
puzzle updates notice off
```

The first only looks. `auto` and `notice` are the two switches.

- **Coming from 0.7 or older:** the update to 0.8 still installs itself, it is the last one that does. If you had
  turned the timers off yourself, they stay off.
- **A system built from pieces or by hand** is built again from your recipe instead of downloaded. Updates shows
  "Build again" and asks for your password. A weekly timer that an older version turned on stays on; the switch shows
  it.
- `flpkg` containers (Ubuntu, Arch, Fedora) update only when you run `flpkg upgrade`.
- As soon as a new system is ready, Put takes a snapshot of your home folder called "before update to VERSION" and keeps
  it for 14 days. See [Getting files back with Put](put.md).

The system, apps and your files are separate. An update never touches your home folder or your Flatpak apps.

## By hand

To check whether a new image exists, without downloading it:

```
sudo bootc upgrade --check
```

To download and prepare it now:

```
sudo bootc upgrade
```

Then restart. The option `--apply` of the same command restarts for you if a new image was staged.

To see the state of things:

```
rpm-ostree status
```

A shortened result looks like this:

```
State: idle
AutomaticUpdates: stage; rpm-ostreed-automatic.timer: no runs since boot
Deployments:
● ostree-image-signed:docker://ghcr.io/wasselnl77-hash/puzzleos:latest
                   Digest: sha256:...
                  Version: ... (...)
```

The dot marks the version you are running. A second block above it, if present, is a staged update that starts at
the next restart. A block below it is the previous version.

## Going back

> **Careful:** Going back changes the system only. Your files and apps stay as they are. If the new version changed
> something in your home folder (a program upgraded its settings), going back does not undo that. Put can.

There are two ways you choose yourself, and one for when you cannot. The first two bring the previous system back:

**From the terminal**

```
sudo bootc rollback
```

Then restart. The command makes the previous version the one that starts next. If an update was staged and not yet
started, `rollback` discards it. To undo a rollback, run the same command again.

**From the boot menu**

1. Restart.
2. The boot menu is normally hidden. To see it, hold F4 (on many laptops Fn+F4) from the moment you switch on. Esc
   works too, but tap it only once: a second Esc closes the menu again and leaves you at a line that says `grub>`. If
   that happens, type `normal` and press Enter: PuzzleOS starts, and you can restart and try again.
3. Choose the older entry.

This works even when the new version does not reach the desktop. It lasts for that start only; run
`sudo bootc rollback` afterwards if you want to keep the older version.

**With Unstick**

`unstick` lists the system version as one of the changes when it differs from the last session that worked. Picking it
does the same as a rollback, and the version you left is not installed again by itself. `unstick undo` takes it back.

**By itself, when a new version does not start**

If a newer version that has never started properly fails twice in a row, the third start takes the previous version
and you are told at the next login. The details, and how to switch this off (`unstick auto off`), are in
[Unstick](unstick.md#when-a-new-version-does-not-start). Tried in a virtual machine, not on a real computer.

If there is only one version on the disk, there is nothing to go back to.

## What changed?

*New in 0.6.* When something acts weird after an update, this shows what is different:

```
puzzle changes
```

It compares the running system with the one that was there before, and lists the kernel, the desktop and the browser
first. On a real laptop, after an update:

```
since the update of yesterday 20:22 (testing.20261220-f8d0d5c -> testing.20261225-cf49133)
  kernel        7.3.9 -> 7.3.10, boot loader 2.12-83 -> 2.12-84
  desktop       no change
  graphics      no change
  sound         no change
  network       no change
  our programs  Unstick (new), flpkg changed, pry changed, puzzle tools changed,
                Help Center changed, spare piece (new)
  security      the change notes name 16 security holes (CVE): --all
  added         1 program: Unstick
  removed       none
  and 6 smaller parts: --all
  not in this list: apps from Flathub, such as Firefox (see: flatpak history)
  acting weird? unstick
```

`puzzle changes --next` compares the running system with the update that waits for the next start.

It changes nothing, needs no `sudo` and no internet. Apps from Flathub, Firefox among them, are not in the list:
`flatpak history` shows when they changed. A line in the list says that something changed, not that it causes your
problem.

After an update that changed the kernel, the graphics or the desktop, one notification at your next login names what
changed. `puzzle changes notice off` turns it off. Every option is in [puzzle changes](ref-changes.md).

## Is an update genuine?

Installed systems take updates from `ghcr.io/wasselnl77-hash/puzzleos:latest` and accept that image only if it carries
the maintainer's signature. A different image with the same name is refused. In `rpm-ostree status` the line starts
with `ostree-image-signed:` when the signature is checked, and with `ostree-unverified-registry:` when it is not.

The `testing` image, which is built from every change and is not tested, has no such rule. The channels are explained
in [Versions and channels](ref-versions.md), and the signature in
[Security, signatures and who you trust](security.md).

## Switching from another Fedora atomic system

If you already run a Fedora atomic desktop (Silverblue, Kinoite or a Universal Blue image), you can switch to PuzzleOS
without reinstalling. Your files and Flatpak apps stay.

> **Careful:** Switching replaces the system image. Packages you added with `rpm-ostree install` are not part of
> PuzzleOS, and `bootc` cannot update a system that has them. Remove them first with `rpm-ostree reset`. This route was
> not tested here with each of those systems; the previous image stays as a rollback.

1. Switch, then restart:

   ```
   sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:latest
   ```

2. In PuzzleOS, switch on the signature check, then restart once more:

   ```
   sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
   ```

Two steps are needed because your old system does not know the PuzzleOS key. The key and the rule arrive with the first
switch, so that first download is not checked against our signature.

### Systems installed before the signing rule

If your PuzzleOS was installed before the signing rule existed, it follows `latest` without checking the signature.
Run the second command above once. After that, `rpm-ostree status` shows `ostree-image-signed:`.

## The testing channel

`sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:testing` follows the untested builds. Go back with the command
above. See [Versions and channels](ref-versions.md) before you do this.

## Related

- [Troubleshooting](troubleshooting.md#after-an-update-something-is-wrong)
- [Security, signatures and who you trust](security.md)
