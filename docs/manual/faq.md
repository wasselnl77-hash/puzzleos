# Questions and answers

Short answers, each with a link to the page that explains it.

## Basics

**Is PuzzleOS ready for daily use?**
It is a pre-release. One laptop has used it every day. Keep backups. See [What PuzzleOS is](what-is-puzzleos.md).

**Is it Fedora?**
It is built on Fedora's KDE atomic desktop through Universal Blue, with PuzzleOS additions. `/etc/os-release` says
PuzzleOS and keeps `ID=fedora`. See [How the system works](how-it-works.md).

**What does it cost, and who makes it?**
It is free (Apache License 2.0) and made by one maintainer. There is no paid support.

**How much disk and memory do I need?**
At least 24 GB of disk. Idle memory was 1.3 to 1.4 GB; plan with 4 GB of memory or more. It started in a
virtual machine with 2.4 GB, but nobody has used it on a real computer with less than 7 GB yet. See
[Before you install](before-you-install.md).

**Does it run on BIOS computers, ARM computers or 32-bit?**
No. It needs UEFI and x86-64.

**Does it have a web browser?**
Yes, Firefox. It is downloaded at the first start with a network. See [Your first hour](first-hour.md).

## Installing

**Can I install next to Windows or Linux?**
No. The installer erases the whole disk you choose. See [Install PuzzleOS, screen by screen](install.md).

**Can I try it without installing?**
The repository can build a graphical live ISO (the README describes it), but the project now treats it as a test tool,
and it is not covered here. The console ISO only installs.

**How long does the install take?**
About 15 minutes in a virtual machine. The download is about 3.5 GB.

**Can I install without internet?**
No. The system is downloaded during the install.

**Does it work with Secure Boot?**
Yes, tested on one HP laptop and in a virtual machine. NVIDIA with Secure Boot is untested. See
[Security, signatures and who you trust](security.md#secure-boot).

**Why is my disk missing in the installer?**
See [Troubleshooting](troubleshooting.md#the-installer-shows-no-disk).

**Can I use a password with ä or ß in the installer?**
No: the installer's text fields take plain ASCII only. Choose a password without such characters.

## Software

**How do I install a program?**
Discover, or `flpkg install NAME`. See [Installing software](installing-software.md).

**Why does `sudo dnf install` fail?**
The system is read-only on purpose. See [Installing software](installing-software.md#why-not-dnf-install).

**Can I install a `.rpm`, `.deb` or AppImage?**
An `.rpm` or `.deb` is installed into a system, which this one does not allow. Use `flpkg install --from=apt` or
`--from=dnf` for the package name, or a Flatpak. An AppImage is a single file that you can make executable and run from
your
home folder; AppImages were not tested here.

**Where is Steam?**
Install it as a Flatpak. See [Games](gaming.md).

**Can I use Docker?**
Podman is installed; Docker is not. See [Programming on PuzzleOS](development.md).

**Can I change system files?**
Yes, with `pry`, which is made hard on purpose. See [pry](pry.md).

## Updates and safety

**When do updates happen?**
They download daily around 04:00 and start at the next restart. See [Updates and going back](updates.md).

**How do I go back after a bad update?**
`sudo bootc rollback`, then restart. See [Updates and going back](updates.md#going-back).

**Are updates signed?**
`latest` is accepted only with the maintainer's signature. See [Security, signatures and who you trust](security.md).

**Does it send data about me?**
PuzzleOS adds no telemetry. See [What talks to the internet](privacy.md).

**Does a rollback bring back deleted files?**
No. Use Put for files. See [Getting files back with Put](put.md).

## Files

**I deleted a file. Can I get it back?**
Probably, if it existed for an hour: open Put. See [Getting files back with Put](put.md).

**Is Put a backup?**
No. It is on the same disk. See [Backups](backups.md).

**Why did the free space not grow when I deleted big files?**
Snapshots keep them, up to four weeks. See [Getting files back with Put](put.md#what-it-costs-on-disk).

## Desktop

**Where is the taskbar? Can I move the panel?**
It is on the left. Right-click it to edit like in any Plasma desktop. See [The desktop](desktop.md).

**How do I change the volume or Wi-Fi?**
Click the arrow at the top of the panel. See [Quick Settings](quick-settings.md).

**How do I stop the laptop from sleeping?**
Keep awake. See [Keep awake](keep-awake.md).

**Can I change the accent colour?**
The default is `#9a4fcf`. Changing it was not tested. See [Wallpaper, colours and the terminal](look.md).

**Where is the on-screen keyboard, or file content search?**
They are off by default and can be turned on. See [The desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on).

**Which keyboard shortcuts does the terminal have?**
kitty's defaults. See [Wallpaper, colours and the terminal](look.md#the-terminal-kitty).

## Help

**Where do I report a problem?**
https://github.com/wasselnl77-hash/puzzleos/issues. See also [Troubleshooting](troubleshooting.md) and
[Known problems](known-problems.md).

**Where are the exact commands and files?**
In the reference pages, starting with [flpkg](ref-flpkg.md), and the [Glossary](glossary.md) for words.

**How do I help?**
See [Contributing](contributing.md).
