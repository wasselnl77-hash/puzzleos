# Questions and answers

Short answers, each with a link to the page that explains it.

## Basics

**Is PuzzleOS ready for daily use?**
It is a pre-release. It runs on two laptops. Keep backups. See [What PuzzleOS is](what-is-puzzleos.md).

**Is it Fedora?**
It is built on Fedora's KDE atomic desktop (a system that is updated as one whole image) through the Universal Blue
project, with PuzzleOS additions. `/etc/os-release` says
PuzzleOS and keeps `ID=fedora`. See [How the system works](how-it-works.md).

**What does it cost, and who makes it?**
It is free (Apache License 2.0) and made by one maintainer. There is no paid support.

**How much disk and memory do I need?**
At least 24 GB of disk. Idle memory was 1.3 to 1.4 GB; plan with 4 GB of memory or more. It started in a
virtual machine with 2.4 GB, but nobody has used it on a real computer with less than 7 GB yet. See
[Before you install](before-you-install.md).

**Does it run on BIOS computers, ARM computers or 32-bit?**
No. It needs a 64-bit Intel or AMD computer that starts with UEFI. See
[Before you install](before-you-install.md).

**Will my Windows programs run?**
Some might. Look for a Linux version or a similar app in Discover first. Bottles, or the `windows` piece, can try to
run a `.exe`. Only a few small programs were tried with the piece, in a virtual machine, and Bottles was not:
[Windows programs](windows-programs.md).
Windows games run through Steam (not tested here, see [Games](gaming.md)).

**Does it have a web browser?**
Yes, Firefox. It is downloaded at the first start with a network. See [Your first hour](first-hour.md).

## Installing

**Can I install next to Windows or Linux?**
Yes, since 0.6, if you make free space first: the installer can use only unallocated space. The ISOs of 0.5 and older
erase the whole disk you choose. It was tested with Windows 11 in a virtual machine, never on a real computer. Next to
another Linux it was not tried in a virtual machine or on a real computer.
See [Install next to Windows](next-to-windows.md).

**Can I try it without installing?**
Not with the download from the releases page: that ISO only installs. The source code can also build a "live" ISO
that runs from the stick (the README describes it), but it is a test tool and this handbook does not cover it.
You can install it in a [virtual machine](virtual-machine.md) instead: nothing on your real disk changes.

**How long does the install take?**
About 15 minutes in a virtual machine. The installer says 15 to 40 minutes, most of it for the download of about
3.5 GB.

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
Open Discover, search and press Install. Or type `flpkg install NAME` in a terminal. See
[Installing software](installing-software.md).

**Why does `sudo dnf install` fail?**
The system is read-only on purpose. See [Installing software](installing-software.md#why-not-dnf-install).

**Can I install a `.rpm`, `.deb` or AppImage?**
Not the classic way: a downloaded `.rpm` or `.deb` file cannot simply be opened and installed. Look for the same
program in Discover, or install it by name with `flpkg install --from=apt NAME` or `--from=dnf NAME`. An AppImage is a
single file that you can make executable and run from your home folder; AppImages were not tested here.

**Where is Steam?**
Install it as a Flatpak. See [Games](gaming.md).

**Can I use Docker?**
Podman is installed; Docker is not. See [Programming on PuzzleOS](development.md).

**Can I change system files?**
Settings in `/etc`, yes, with `sudo`. The programs of the system are read-only; changing them takes `pry`, which is
made hard on purpose. See [pry](pry.md).

## Updates and safety

**When do updates happen?**
They download daily around 04:00 and start at the next restart. See [Updates and going back](updates.md).

**How do I go back after a bad update?**
In a terminal, type `sudo bootc rollback`, then restart. See [Updates and going back](updates.md#going-back).

**Are updates signed?**
Yes. An installed system takes a new `latest` version only if it carries the maintainer's signature. See
[Security, signatures and who you trust](security.md).

**Does it send data about me?**
PuzzleOS adds no telemetry. See [What talks to the internet](privacy.md).

**Does a rollback bring back deleted files?**
No. Use Put for files. See [Getting files back with Put](put.md).

## Files

**I deleted a file. Can I get it back?**
Probably, if it existed for an hour or more: open Put. See [Getting files back with Put](put.md).

**Is Put a backup?**
No. It is on the same disk. See [Backups](backups.md).

**Why did the free space not grow when I deleted big files?**
Put's snapshots still hold them: the automatic ones for up to four weeks, manual and pinned ones longer. See
[Getting files back with Put](put.md#what-it-costs-on-disk).

## Desktop

**Where is the taskbar? Can I move the panel?**
It is on the left. Right-click an empty part of it and choose **Show Panel Configuration**. See
[The desktop](desktop.md).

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
