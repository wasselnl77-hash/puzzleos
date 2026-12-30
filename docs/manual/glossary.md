# Glossary

Words from the handbook that a beginner may not know, in alphabetical order. Each entry is short. Words in *italics*
have their own entry.

## A

- **AC power:** the charger. A laptop is "on AC" when the charger is connected.
- **Anaconda:** the installer program of Fedora. The older graphical PuzzleOS ISOs use it. The console ISO does not.
- **Artifact:** a file that a *workflow* run keeps for you to download, as a zip file.
- **Atomic system:** a system that is replaced as a whole when it is updated, instead of package by package. Either
  the new system is complete and starts, or the old one stays. PuzzleOS is an atomic system.
- **Attestation:** in *pry*, the proof that you read the warning. You copy a short value out of the notice and give it
  back to the command.

## B

- **Base image:** the image that another image is built on. The base of PuzzleOS is `ghcr.io/ublue-os/kinoite-main`.
- **Boot entry:** one line of the boot menu: one system that the computer can start. After an update there are two:
  the new one and the previous one.
- **bootc:** the program that installs and updates a system that is delivered as a container image. `bootc switch`
  changes which image you follow, `bootc rollback` goes back.
- **Box:** in this handbook, a *Distrobox* container that `flpkg` made, named `puzzleos-apt`, `puzzleos-pacman` or
  `puzzleos-dnf`.
- **btrfs:** a file system that can take *snapshots* and compress data. PuzzleOS uses it for the whole disk.

## C

- **Channel:** a name for the stream of builds that a system follows: `latest` (tested, signed) or `testing`.
  Technically a *tag*.
- **Command line:** typing commands in a terminal instead of clicking. Also called the shell.
- **Console:** a screen with text only and no windows. The installer ISO starts in one.
- **Container:** a program or a whole small system that runs separately from the rest, with its own files. *Podman*
  runs them. A *box* is one.
- **cosign:** the program that makes and checks the signatures of container images.

## D

- **D-Bus:** the way programs on a computer talk to each other. Quick Settings and *Keep awake* use it.
- **Deployment:** one complete system on the disk, ready to start. `rpm-ostree status` lists them: the one running, a
  waiting update, the previous one.
- **Digest:** the fingerprint of an image, written `sha256:` and then 64 characters. A *tag* can move to another digest;
  a digest never changes.
- **Discover:** the app store of KDE. In PuzzleOS it installs from *Flathub*.
- **Distrobox:** a tool that runs another Linux (Ubuntu, Arch, Fedora) in a container, as if it were part of your
  desktop. `flpkg` uses it.
- **Dolphin:** the file manager of KDE.
- **Drop-in file:** a small file that changes part of a *systemd unit* without replacing the whole unit. `systemctl cat`
  shows both.

## E

- **EFI system partition (ESP):** the small partition that the computer's firmware reads to find a system to start. The
  installer makes it 600 MiB, labelled `EFI`.
- **ext4:** a common Linux file system. The `/boot` partition uses it.

## F

- **fastfetch:** a program that prints your system's name, kernel and hardware next to a logo.
- **Fedora:** the Linux distribution that PuzzleOS is based on, version 45.
- **Flathub:** the main store of Flatpak apps.
- **Flatpak:** a way to install desktop apps that bring their own libraries and are kept apart from the system.
  PuzzleOS apps come from Flatpak.
- **flpkg:** PuzzleOS's command for installing software. It looks on *Flathub* and in *boxes*.
- **Fork:** (1) On GitHub, your own copy of a repository. (2) `pry fork`: makes what you changed
  with *pry* part of your own system.

## G

- **Gate:** one condition that `pry` checks before it opens the system. There are nine; the first that fails stops the
  command.
- **GHCR:** the GitHub Container Registry, `ghcr.io`, where the PuzzleOS image is stored.
- **GitHub Actions:** GitHub's service that runs the workflows of a repository: builds, tests, releases.
- **GPT:** the modern partition table of a disk.

## H

- **Help Center:** PuzzleOS's own app with the basics, in the panel.
- **Hotfix:** a level of *pry*: `/usr` stays writable across restarts, until the next system update.

## I

- **Image:** a system packed as one file set (a *container image*). Building an image means making that package.
- **Inhibitor:** a request to the system "do not sleep" or "do not lock". *Keep awake* holds several.
- **ISO:** a file with the content of an installation stick or disc. You write it to a USB stick.

## J

- **journal, journalctl:** the log of systemd. `journalctl -u NAME` shows the messages of one service.

## K

- **KDE Plasma:** the desktop of PuzzleOS. Plasma 6.
- **Keep awake:** PuzzleOS's tool that stops sleep, screen-off and lock until you turn it off.
- **Kernel:** the core of the operating system. A *kernel argument* is a setting handed to it at start.
- **Kinoite:** Fedora's atomic edition with KDE Plasma.
- **kitty:** the terminal program of PuzzleOS.

## L

- **latest:** the channel of tested and signed builds. Installed systems follow it.
- **Look-and-Feel package:** a KDE package that sets the whole look: panel, colours, wallpaper. PuzzleOS's is
  `org.puzzleos.base`.
- **loose:** a level of *pry*: `/usr` is writable until the next restart.
- **LUKS:** the standard way to encrypt a Linux disk. The installer uses LUKS2.

## M

- **Man page:** a manual page, read with `man NAME`.
- **Metered connection:** a network that charges by the amount of data, like some mobile hotspots. The daily look for
  updates skips it.
- **Mission Center:** the system monitor that PuzzleOS installs from Flathub.
- **Mock:** a pretend version of a part of the system, used in tests so that they run anywhere.
- **Mount:** to make a disk or file system appear at a place in the folder tree.

## N

- **Negative control:** a test of the tests. A script breaks the program on purpose, one rule at a time, and the tests
  must fail each time.
- **NetworkManager:** the service that manages Wi-Fi and cable connections.
- **Nonce:** a number used once. `pry explain` makes one so that a script can confirm without a terminal.

## O

- **Origin:** where an image comes from. `rpm-ostree status` shows it before the image name. It tells whether the
  signature policy is applied.
- **ostree:** the technology under *bootc* and *rpm-ostree* that stores several complete systems on a disk and shares
  their common files.
- **Overlay:** a writable layer over read-only files. `pry` uses one for `/usr`.

## P

- **Panel:** the bar at the left edge of the PuzzleOS desktop.
- **Partition:** a part of a disk that is used on its own. The installer makes three: boot files, `/boot`, and the
  rest.
- **Piece:** a small folder that describes one thing you can put into your own system: a desktop, a shell or extras.
  See [Pieces](pieces.md).
- **Pin (a deployment):** keep a system on disk and never clean it up: `ostree admin pin`.
- **Pin (a snapshot):** keep a *Put* snapshot for good.
- **pkexec, polkit:** the part of the system that decides whether a program may do something that needs more rights, and
  asks for a password when it must. *Put* uses it.
- **Podman:** the program that runs *containers*, without a background service that has more rights than you.
- **Promote:** to make a tested build the new `latest`. Done by `promote.yml`.
- **pry:** the deliberately difficult tool that makes `/usr` writable.
- **Puzzle:** one of several systems kept side by side on a computer, chosen at startup. See
  [the puzzle menu](pieces.md#the-puzzle-menu).
- **pz commands:** `pzinit`, `pzmk`, `pzsw` and the others: they write a *recipe*, build from it and switch to the
  result.
- **Put:** PuzzleOS's tool that takes *snapshots* of your files and puts old versions back.

## Q

- **qcow2:** the file format of a virtual machine's disk (for QEMU).
- **QML:** the language of the windows of Qt and Plasma. Put's window and Quick Settings are written in it.
- **Quick Settings:** the panel button at the top that opens volume, brightness, Wi-Fi and more.

## R

- **Rechunk:** cut an image into many layers so that an update downloads only what changed.
- **Recipe:** the text file that says which *pieces* your own system is made of.
- **Registry:** a server that stores container images. `ghcr.io` is one.
- **Rollback:** go back to the previous system: `sudo bootc rollback` and restart.
- **Root:** the administrator account, which may change everything. Also `/`, the top of the folder tree.
- **RPM:** the package format of Fedora.
- **rpm-ostree:** the program that shows and updates an *atomic* Fedora system.

## S

- **Secure Boot:** a feature of the computer's firmware that starts only software signed by a trusted key.
- **SELinux:** a security layer of Fedora that limits what programs may touch.
- **Service:** a program that systemd runs in the background.
- **Signature:** a mark made with a private key that proves who made an image and that it was not changed. Anyone with
  the public key can check it.
- **Snapshot:** a frozen copy of a folder at one moment. With *btrfs* it takes almost no room until files change.
- **Staged:** downloaded and prepared, waiting for the restart. An update is staged.
- **Subvolume:** a part of a *btrfs* file system that can be mounted and snapshotted on its own. `/var/home` is one.
- **sudo:** runs one command with administrator rights, after your password.
- **Swap:** disk or memory space that the system uses when RAM is full. PuzzleOS uses *zram* for it.
- **systemd:** the program that starts and watches all services.

## T

- **Tag:** a name for one build of an image, such as `latest` or `testing-6386a15`. A tag can move.
- **Timer:** a systemd unit that starts a service at set times.
- **Titanoboa:** the tool that turns a container image into a bootable ISO.
- **Tray:** the row of small icons in the panel.

## U

- **UEFI:** the firmware of current computers, the program that starts before any system. PuzzleOS needs it; the old
  BIOS is not supported.
- **Unit:** one thing that systemd manages: a service, a timer, a path.
- **Universal Blue:** a project that adds codecs and drivers to Fedora's atomic images. PuzzleOS is built on its image.
- **`/usr`:** the folder with the programs and libraries of the system. It is read-only on PuzzleOS.

## V

- **`/var`:** the folder with data that changes: logs, caches, apps, and your home folders. Updates never touch it.
- **VM (virtual machine):** a pretend computer inside a window. Safe for trying things.

## W

- **Wayland:** the way the desktop draws windows. Plasma on PuzzleOS runs on it.
- **wheel:** the group of users who may use `sudo`. The installer puts your account in it.
- **Workflow:** a recipe that GitHub runs: a build, a test, a release.

## Z

- **zram:** swap space that lives compressed in memory. Fast, and it saves RAM on small machines.
- **zstd:** a fast compression method. Used for zram and for the btrfs file system.
