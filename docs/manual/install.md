# Install PuzzleOS, screen by screen

This page walks through the console installer in the order of its screens, with the texts you will see and what each
choice does. Read [Before you install](before-you-install.md) first: the installer can erase a whole disk.
Using only free space, next to another system, is new in 0.6; the ISOs of 0.5 and older always erase the
disk. It has its own page: [Install next to Windows](next-to-windows.md).

The installer is a text program (`puzzle install base`). It is used with the keyboard only.

## Keys

| Key | What it does |
|---|---|
| Up, Down | move in a list (the letters `k` and `j` do the same) |
| Page Up, Page Down, Home, End | move faster in a long list |
| Enter | choose, or accept what you typed |
| Esc | go back one step |
| a letter | jump to the next entry that starts with it (not for `j` and `k`, which move) |
| Backspace, Ctrl+U | in a text field: delete one character, or the whole line |

At the top of every screen the installer shows `PuzzleOS installer` and the step, for example `step 4 of 10`. Under
each screen a line names the keys that work there.

> **Careful:** Text fields accept only the printable ASCII characters (letters without accents, digits and the usual
> signs). A character such as `ä`, `ß` or `é` is refused with a message and not added. Choose passwords without such
> characters. From 0.6 on, a password in which a key was refused is not taken at all and has to be typed again. The 0.5
> installer drops the key and goes on: if your new password does not work there, try it without that character.

## 1. Start the stick

1. Start the computer from the USB stick in UEFI mode.
2. A boot menu appears for 5 seconds with three entries. The first starts automatically:
   - `PuzzleOS console`
   - `PuzzleOS console (also on the serial port)`
   - `PuzzleOS console (safe graphics mode)`, which adds `nomodeset`. Use it if the screen stays black or garbled.
3. The system starts into a text console and logs in as `root` by itself. No password is asked. You see the P> logo
   and this text:

```
PuzzleOS

  puzzle install base     the ready-made desktop: a few questions, done in 15 to 40 minutes
  puzzle install          build your own system by hand, piece by piece
  puzzle install manual   the same with nothing done for you: a Containerfile, podman, bootc
  puzzle wifi             connect to Wi-Fi (the installer asks too)
  puzzle help             all commands

root@puzzleos ~ #
```

4. Type this and press Enter:

```
puzzle install base
```

![The first screen](img/console.png)

Notes on that screen:

- `puzzle install` without `base` prints the steps of the manual installation and does nothing else. They are on the
  page [Install by hand](install-by-hand.md).
- `puzzle install manual` is the installation where nothing is done for you: [Install manual](install-manual.md).
  `puzzle install` leaves that mode again.
- `puzzle help` prints a short list of the commands. Of this handbook, the pages of `puzzle install manual`, of
  [Install by hand](install-by-hand.md) and of [Install with an AI agent](install-with-ai.md) are on the stick.
- New in 0.6 and experimental: you can let an AI agent install for you, tried once in a virtual machine:
  [Install with an AI agent](install-with-ai.md).
- Ctrl+Alt+F2 to F6 open more consoles: log in as `root`, there is no password on the stick.
- Before any question, the command checks that this stick carries a signature rule for the PuzzleOS image. If not it
  prints `Refusing to install: this console image has no signature rule ...` and changes nothing.

## 2. Language (step 1)

Fourteen entries, from English (United States) to Turkish, for example English (United Kingdom), Deutsch (Deutschland),
Français, Español, Italiano, Nederlands, Polski. The highlight starts on **English (United States)**. This sets the
system language (`LANG`). This is the first question, asked in English and German at once. With one of the three
German entries every screen after it is in German; with any other entry the installer stays in English. The texts on
this page are the English ones. German is new in 0.6.

Your choice also moves the highlight in the next lists: it suggests a keyboard and a time zone that fit the language.
They
are only suggestions, and once you have chosen a keyboard, changing the language no longer moves them.

## 3. Hello (step 2)

The text says it installs PuzzleOS Base, that it takes 15 to 40 minutes, most of it for the download, that you
need an internet connection, and that Esc goes one step back. Press Enter.

(If the installer was started with the hidden test option `--image`, a red warning says the image is installed without
the signature check. Do not use that option for a normal install.)

## 4. Keyboard (step 3)

The installer asks for the keyboard this early, because every password after this is typed with it. The list has 19
entries:
German (QWERTZ), US English, UK English, German without dead keys, Swiss German, French (AZERTY), Spanish, Italian,
Dutch, Polish, Portuguese, Portuguese (Brazil), Swedish, Norwegian, Danish, Finnish, Czech, Turkish and Russian.

- The highlight starts on the keyboard that fits your language. Check it.
- The layout takes effect on the console at once (`loadkeys`), so you can test it in the next screens.
- The same layout is written into the installed system: for the console, for Plasma, and for the disk passphrase
  prompt at start.

## 5. Network (step 4)

If the computer is already online, this step is skipped. "Online" means it can open a connection to `ghcr.io` on
port 443 within 5 seconds.

If not, a menu offers:

| | What happens |
|---|---|
| **Connect to a Wi-Fi network** | scans, lists networks (name, signal in %, `open` or `locked`), you pick one |
| **I connected a cable: check again** | tests the connection again |
| **Skip (I know what I do)** | continues without a connection. The install then stops at its first step, before the disk is touched. |

Wi-Fi details:

- For a locked network you type the password (shown as `*`). The installer saves the connection in
  `/etc/NetworkManager/system-connections/` on the stick's running system, and tries to connect for up to 60 seconds.
- Messages: `Connected.`, `Could not connect. Is the password right?` (the saved connection is removed again),
  `Connected to Wi-Fi but no internet. Try another network.`, `No Wi-Fi card found. Plug in a network cable, then choose
  'check again'.`, `No Wi-Fi networks found. Move closer to the router and try again.`
- Not supported: hidden networks, company networks with a user name (WPA-Enterprise), and networks that need a
  web page login first (they count as "no internet").
- The saved Wi-Fi connection is **not** copied to the installed system. You connect again after the first start.
- Wi-Fi in the installer has not been tested on real hardware. Plug in a cable if you can.
- Outside the installer, `puzzle wifi` lists the networks with numbers and asks for the number and the password.

## 6. Disk (step 5)

The list shows whole disks that may be erased, with name, size and model. A disk is left out if it is smaller than
24 GB, read-only, in use (mounted), a virtual device, or the stick you started from. Disks connected by USB are marked
`(USB)`. If nothing is left the installer
says `I found no disk I may install to` and goes back; nothing was changed.

To find the right one, unplug every other USB drive first. The computer's own disk is usually called `nvme0n1` or `sda`,
and its size matches what the computer was sold with. If you are not sure, press Esc and stop here.

If the disk has a sound GPT partition table and at least 24 GiB of unallocated space in one piece, you are asked
**How should PuzzleOS go on this disk?** (new in 0.6):

| Choice | Result |
|---|---|
| **Use only the free space: everything else stays** (default) | PuzzleOS adds three partitions there, see below |
| **Erase the whole disk** | the screen described further down |

With free space, two screens follow. **Before and after** lists the partitions as they are and as they will be, each
old one marked `not touched`; it explains the BitLocker recovery key and the firmware's start list. Page through it
with Enter, and take a photo of it. **Add PuzzleOS in the free space?** then asks; the highlight starts on
**No, go back**. If there are several pieces of free space large enough, you are asked before the largest is used.

If the free space cannot be used, **Only the whole disk** says why: an MBR or hybrid table, a damaged table or a
backup that does not match, overlapping partitions, a Windows dynamic disk or Storage Spaces, a part of the disk in
use, too little unallocated space, no free entry in the table, or a start without UEFI. Press Esc to keep the disk.

If the disk holds partitions of an install that did not finish, **Unfinished installation** offers to remove exactly
those. After a power cut it may offer to **Repair the table**: it makes the two copies of the partition table equal.

The screen for erasing shows:

- the disk, its size and model,
- up to four lines of what is on it now (partitions, file systems and labels),
- the sentence `EVERYTHING on it will be erased and cannot be brought back.`

To go on you must **type the name of the disk**, for example `nvme0n1` or `sda`, exactly as shown, and press Enter.
A different text gives `Not erased: That was not the name. Nothing was changed.` Esc returns to the list.

Nothing is written to the disk during these screens. The first change happens when you start the install at the end.
If the disk to be erased is then not as it was (a disk plugged in or out changes the names), nothing is written.

## 7. Encrypt the disk? (step 6)

| Choice | Result |
|---|---|
| No (default) | the disk is not encrypted |
| Yes, lock the disk with a passphrase | you type a passphrase twice; the third partition becomes LUKS2 |

What you must know before saying yes:

- You type the passphrase at **every start**, before the desktop appears.
- If you forget it, the files are gone for good. There is no recovery key and no second way in.
- Passphrase: at least 4 characters, ASCII only. Use a longer one in practice.
- It protects the data if the computer is lost or stolen while off. It does not protect a running, unlocked computer.
- The boot partition is not encrypted (see [Before you install](before-you-install.md)).

If the two entries do not match you see `The two did not match. Try again.`

## 8. Time zone (step 7)

First the region (Europe, America, Asia, ... and `UTC`), then the city. The list comes from the system's zone table,
so you pick the city next to you. The highlight starts on the city that fits your language. Choosing `UTC` skips the
city question.

## 9. Your account (step 8)

Three questions in a row:

1. **User name.** Small letters a to z, digits, `-` and `_`, starting with a letter, at most 32 characters. Names the
   system uses (`root`, `wheel`, `nobody` and a few more) are refused with a message.
2. **Password**, typed twice. At least 4 characters, ASCII only. You use it to log in and for administrator tasks.
3. **Computer name.** Small letters, digits and `-`, not starting or ending with `-`, at most 63 characters. Default
   `puzzleos`. This is the name on the network.

The account is a member of the `wheel` group, which is the administrator group. The installer sets no separate
password for `root`.

## 10. Ready to install (step 9)

![The summary before anything is erased](img/installer.png)

A summary lists: disk (will be erased), encryption yes or no, keyboard, time zone, language, user, computer.

- **Install PuzzleOS now** starts the install.
- **Go back and change something** returns one step.

## 11. The installation (last step)

The screen shows a stage name, a bar with a percentage, and a line of detail. Do not switch the computer off.

| | What it does |
|---|---|
| **Checking that PuzzleOS can be downloaded** | asks the server for the image and for its signature. **This runs before the disk is touched.** |
| **Preparing the disk, Partitioning the disk** | wipes old signatures, writes the new partition table |
| **Checking the disk, Adding the partitions in the free space** | instead of the line above, next to another system (0.6): saves the old table in memory, adds three entries, checks that the others are unchanged |
| **Formatting the boot partitions** | FAT32 and ext4 |
| **Removing dead start entries** | entries of the firmware that started something on the disk you just erased; see below |
| **Encrypting the disk, Unlocking the disk** | only with encryption |
| **Creating the file system** | btrfs with subvolumes `root` and `home`, compression zstd level 1 |
| **Mounting the new system** | mounts everything under `/mnt` |
| **Downloading PuzzleOS** | the image goes to the new disk, not into memory. The line shows `x of y GB` and an estimate of the minutes left. If nothing moves for two minutes, or the connection breaks, the installer starts the download again by itself, up to ten times, and keeps the parts it already has. |
| **Installing PuzzleOS** | `bootc install to-filesystem`, with the signature check for the official image |
| **Installing the boot loader** | the start files, on the EFI partition of the chosen disk only |
| **Setting up your account** | user, name, language, keyboard, time zone, `/var/home` |
| **Finishing** | unmounts and closes everything |
| **Adding the start entry** | a firmware start entry named PuzzleOS |

Your firmware keeps a list of start entries. An entry that started a system on the disk you erased is dead: what it
pointed to is gone. The installer removes such an entry, so that the list does not fill up when you install again. It
does so only when it is certain: the entry names a file on an EFI partition of the erased disk, by that partition's id,
and no other partition of the computer has the same id (a copied disk has the same ids as its original: then nothing
is removed). Entries of other disks stay, whatever their name. So do the entries the firmware made itself (their line
starts with `PciRoot` or similar), entries on old-style (MBR) disks, and everything if the list cannot be read. You may
therefore still see a dead entry. PuzzleOS 0.5 and older remove none of these.

The bar follows the time the stages usually take: about 40 percent for the download, the rest for the install
stage. New in 0.7: while it installs, the line shows `part 45 of 128` and an estimate of the minutes left. In
0.6 and older the bar stands still at 56 percent for many minutes; that is normal, wait. The estimates are guesses from
what is done so far.

The first stage is the safety check. If the network is down, the server cannot be reached, or the image has no
signature, you get `Nothing was installed` with the reason, and the disk is untouched.

When it finishes you see `PuzzleOS is installed`. Remove the USB stick, then press Enter. The computer restarts.

## If it stops

| | What it means | What to do |
|---|---|---|
| **`Nothing was installed`** | the first check failed (no network, server unreachable, image not signed) | nothing was changed. Fix the connection, run `puzzle install base` again. |
| **`Installed, without a start entry`** | the firmware did not take the new entry | PuzzleOS is on the disk. Remove the stick and type `reboot`. If it does not start, choose the disk in the firmware's boot menu, or "boot from file" (`EFI/fedora/shimx64.efi`). |
| **`The installation stopped` with an error and a few lines of output** | a later step failed | the installer unmounts and closes the disk by itself, so it is offered again. Run `puzzle install base` again. |
| **The screen is black after the boot menu** | graphics problem | restart and choose the safe graphics entry |
| **No disk in the list** | all disks are too small or in use | see [Troubleshooting](troubleshooting.md#the-installer-shows-no-disk) |

The full log of the failed run is in `/var/log/puzzle-install.log`. That file lives in memory on the stick's system, so
it is gone after a restart. Read it before you restart: type `less /var/log/puzzle-install.log` at the console prompt
(press `q` to leave). The log has the commands and their output, never passwords.

After an error the installer leaves to the console prompt. Before the install stage nothing is written to any disk,
so you can switch the computer off at any screen up to "Ready to install" without a trace.

## After the restart

1. If you chose encryption, a passphrase prompt appears with the boot splash. Type the passphrase.
2. The login screen shows the PuzzleOS wallpaper. Log in with the user name and password you chose.
3. Plasma's first-run wizard does not appear; the installer already answered its questions.
4. On the first start with a network, **Firefox**, **Okular**, **Gwenview** and **Mission Center** are downloaded in the
   background. Their icons work
   after that.

Continue with [Your first hour](first-hour.md). If the computer does not start, see
[Troubleshooting](troubleshooting.md#the-computer-does-not-start-after-the-install).
