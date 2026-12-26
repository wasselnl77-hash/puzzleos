# Installing PuzzleOS (spec, decided with the user 2026-12-19)

There is ONE PuzzleOS and one ISO. It boots into a bare root console (like the Arch ISO), with no desktop and no
graphical installer. The system is downloaded during the install (Arch style: small ISO, network needed).

Status: the console ISO, `puzzle install base` and the manual path are built (console_files/). The graphical live ISO (build-live.yml) stays only as a test tool for us.

## The first screen

```
PuzzleOS

  puzzle install base     the ready-made desktop: a few questions, done in 15 to 40 minutes
  puzzle install          build your own system, piece by piece
  puzzle help             the handbook

root@puzzleos ~ #
```

## `puzzle install base` (friendly, for beginners)

A guided text UI (menus, arrow keys, Enter): Wi-Fi if there is no cable, disk (typing the disk's name confirms
erasing it), keyboard, time zone, language, user + password, computer name, install with a progress bar, "remove
the stick, press Enter". Result: PuzzleOS Base (the look, Help Center, kitty, flpkg, Put). Nothing nasty here.

## `puzzle install` (manual, Arch/Gentoo style)

Built 2026-12-20; see "Decisions made while building it" below for where the spec above changed.

Command names are old-Unix terse on purpose (user: "less modern", "what does this mean?"). Real Linux tools are
used wherever they exist; the handbook (`puzzle help`, `man pzinstall`) explains everything. `puzzle install` prints
the list of steps and nothing else.

### Network (several steps, like iwctl)
| Step | Command |
|---|---|
| list Wi-Fi devices | `wlctl dev` |
| scan | `wlctl scan wlan0` |
| list networks found | `wlctl ls wlan0` |
| connect (asks for the passphrase) | `wlctl assoc wlan0 MyWifi` |
| test | `ping -c 3 ghcr.io` |

### Disk (real tools)
| Step | Command |
|---|---|
| list disks | `lsdk` |
| partition: ESP 600 MiB, /boot 2 GiB, the rest root | `fdisk /dev/nvme0n1` |
| encrypt (optional) | `cryptsetup luksFormat /dev/nvme0n1p3`, `cryptsetup open /dev/nvme0n1p3 root` |
| format | `mkfs.fat -F32 /dev/nvme0n1p1`, `mkfs.ext4 /dev/nvme0n1p2`, `mkfs.btrfs /dev/mapper/root` |
| subvolumes `root` and `scratch` | `mount /dev/mapper/root /mnt`, `btrfs subvolume create /mnt/root /mnt/scratch`, `umount /mnt` |
| mount | `mount -o subvol=root,compress=zstd:1 /dev/mapper/root /mnt`, `mount --mkdir /dev/nvme0n1p2 /mnt/boot`, `mount --mkdir /dev/nvme0n1p1 /mnt/boot/efi` |
| build storage on the target disk | `mount --mkdir -o subvol=scratch,compress=zstd:1 /dev/mapper/root /var/lib/containers` |

The last line is the answer to "pzmk needs disk space": the console runs from memory, so the build (several GB) goes to
a subvolume of the disk that is being installed to. The new system mounts the same subvolume at /var/lib/containers
(`pzdd` writes the fstab line), so the image it follows for updates is already there. `pzmk` on the console refuses
(I0118) if /var/lib/containers is not a disk mount; `pzdd` refuses (I0119) if it is on another file system.

### Pieces and the recipe
| Step | Command |
|---|---|
| start a recipe (shows the choices below) | `pzinit` |
| list pieces | `pzls` |
| show what a piece contains | `pzcat gaming` |
| add / remove a piece | `pzadd gaming`, `pzrm gaming` |
| show the recipe | `pzdump` |
| build the image from the recipe, into /var/lib/containers | `pzmk` |
| write the image to the mounted target | `pzdd /mnt` |
| enter the installed system | `pzroot /mnt` (like arch-chroot) |

Choices `pzinit` shows are read from the pieces that exist, recommended first; nothing else is offered:
```
desktop:  plasma (recommended: the PuzzleOS look), cinnamon, cosmic, gnome, niri, none, sway, tiny, xfce
shell:    bash (recommended), fish, zsh
extras:   bluetooth, dev, flpkg, gaming, office, printing, put      (pieces that exist only for a desktop are not listed)
```
`pzadd --package NAME` and `--flatpak ID` add single programs. There is no choice of file system, kernel, terminal,
browser or snapshot tool: the first was removed (below), the others have no pieces.

### The last steps (deliberately hateful; each has a real purpose)
| Step | Command | Error if wrong | Purpose |
|---|---|---|---|
| verify the image signing key by typing its 40-hex fingerprint | `pzkey -f` | `error[I0104]: trust anchor not established` | the image really is ours |
| write the kernel command line yourself (root=UUID=... from `blkid`, rootflags, rw, the LUKS device) | `pzarg "root=UUID=... rw rootflags=subvol=root,compress=zstd:1 rd.luks.uuid=..."` | `error[I0217]: kernel command line does not resolve a root` | know how the system finds its root |
| look at the firmware boot entry (`pzdd` added one; create it by hand if the firmware refused or lost it) | `efibootmgr -v`, `efibootmgr --create --disk /dev/vda --part 1 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'` | `error[I0226]` (from `pzck`) | know what the firmware starts |
| create the user; no admin rights by default | in `pzroot`: `useradd -m alex`, `passwd alex`, `usermod -aG wheel alex`, `visudo` | `error[I0331]: no principal can elevate`, `error[I0332]` | nothing has rights you did not give |
| services are all OFF, network included | in `pzroot`: `systemctl enable NetworkManager` (no error: you just boot without internet) | | only what you chose runs |
| keyboard, language, time zone (default: English, US keyboard, UTC) | in `pzroot`: `systemd-firstboot --locale=de_DE.UTF-8 --keymap=de --timezone=Europe/Berlin` | | nothing decided for you |
| check everything | `pzck` | lists every failed I-code | |
| seal: only within 5 minutes after a passing `pzck` | `pzseal` | `error[I0490]: verification stale (seal window elapsed)` | sealed against the current state; releases the disk |

Error style: dry, compiler-like, no hints (same as docs/PRY-SPEC.md). Every I-code has a man page
(`man pzinstall-I0217`) with MEANING, STEP, RATIONALE, STATE, RESOLUTION, VERIFICATION, SEE ALSO, plus Markdown copies
in /usr/share/doc/puzzle/. Both are generated from the catalog in `puzzlelib/icodes.py` by `tools/gen-install-docs.py`
(the machinery of `tools/gen-pry-docs.py`).

After a successful `pzseal`, the very last output is one line:
```
gg.
```

### Dead start entries (0.6)
`puzzle install base` reads `lsblk` and `efibootmgr -v` before the first write and again after the new file systems
exist, then removes the entries that start a file on an EFI partition of the erased disk (`puzzlelib/firmware.py`, which
lists every condition). Any doubt leaves an entry. `pzdd` removes none: it erases nothing.

### Decisions made while building it (2026-12-20)
- **Only what exists.** Hyprland (not packaged by Fedora), the lts kernel (no piece, no second kernel), the terminal,
  browser and snapshot choices (no pieces) are gone from `pzinit`. xfs and ext4 as the root file system are gone: Put needs
  btrfs, the image declares btrfs, and nobody here has installed and booted the others. (ext4 is used for /boot, as in
  `puzzle install base`.) Encryption is not a recipe choice: it is `cryptsetup`, done by hand.
- **Partitions** are ESP 600 MiB, /boot 2 GiB ext4, root: the same as `puzzle install base`, not "ESP 1 GiB + root".
- **The system is a real bootc/ostree system.** `pzdd` runs `bootc install to-filesystem` from the image `pzmk` built
  (the same podman command as engine.py: `--privileged ... bootc install to-filesystem --enforce-container-sigpolicy
  --skip-finalize`, but without the root arguments), with `--target-transport containers-storage --target-imgref localhost/puzzleos-custom:current` so that
  `bootc upgrade` and `pzup` follow the local build, exactly as after `pzsw`. The signature policy is the one of the image
  (`ostree-image-signed:`). `pzdd` also writes the recipe, the build state (so `pzup` works), the fstab line and, with LUKS,
  the crypttab line, and turns off every enabled service except those a system cannot start or be logged in to without
  (systemd-*, dbus, getty, ostree-*, ...) and `bootloader-update.service` (without it the shim and GRUB on the EFI
  partition never get fixes, and nothing would say so); what is still enabled afterwards because the image links it under /usr is masked.
- **The boot entry.** ostree writes /boot/loader/entries/ostree-N.conf from its deployments, and /boot is read-only on a
  running system. Tested in the VM: a copy of an entry put there by hand was counted by ostree as a second deployment
  and renamed at the next `ostree admin deploy`; a new deployment took the `options` line (root, rootflags, rd.luks.uuid)
  from the booted entry. So the hand-written parts are `pzarg`, which rewrites the `options` line of the entry that
  ostree wrote (ostree's own `kargs edit-in-place` can only append in this version), and the firmware entry. pzdd
  adds a firmware entry named PuzzleOS itself (bootc runs with `--bootloader none`: its `--update-firmware` would delete
  every entry named Fedora, also another disk's; `bootupctl backend install` without `--device` then writes to the
  mounted EFI partition only), so `efibootmgr -v` is how the person looks at it, `--create` is for a
  firmware that refused or lost it. `--generic-image` was tried and dropped: it also installs the BIOS boot loader, which fails on
  a GPT disk without a BIOS boot partition. bootc passes only `root=UUID=`, so the system does not boot until `pzarg` adds
  `rootflags=subvol=root,...` (and `rd.luks.uuid=`). `pzck` checks the entry ostree wrote (I0223, I0217) and the
  firmware (I0226).
- **pzseal** re-reads everything `pzck` hashed and refuses (I0492) if anything differs, writes /etc/puzzle/sealed in the
  new system, syncs, unmounts the target and the build storage, closes the LUKS device, and only then prints `gg.`.
- **Signature policy on the console.** The console's policy now also requires Universal Blue's signature for
  ghcr.io/ublue-os, so `pzmk` pulls base-main under a signature check like the PuzzleOS image does.

## An AI agent that installs it for you (user idea 2026-12-19, built for 0.6, not tested)

The Arch way: fetch your own tools into the live system, then let the agent work.

```
pzget browser       a real browser, full screen from the console (sign in here)
pzget opencode      or: pzget claude
opencode
> install PuzzleOS for me. old laptop, small and fast, I mostly game
```

- Nothing of it is on the ISO. `pzget` says what it downloads, how big it is and how much memory is left, and that what you
  type and the hardware list go to the company behind the agent. The browser runs in a minimal full-screen compositor.
- The agent does the whole installation: pieces, recipe, build, and the last steps too (user decision).
- **Two things stay with the person, enforced by the system:** typing the name of the disk before it is erased, and
  passwords, passphrases and Wi-Fi keys. So the agent runs as its own user without root or access to block devices, and
  starts privileged steps through one helper that asks at the console. The helper takes known steps only, never a command.
- The recipe stays data, checked by `pzmk`; before building, the person sees what is in it.
- If the agent did the last steps, the last line is `gg. (the AI did it)`. If the person did them, it is `gg.`
- Every `pz*` command has `--json`, and the handbook is on the ISO as plain text for the agent to read.

The live system is in memory. To measure: browser plus agent with 4 GB and 8 GB, closing the browser after signing in, and
whether opencode's free models work without signing in.

Order: the manual path first, then this.

### Decisions made while building it (2026-12-25, for 0.6, **not run on any system**)

Code: `puzzlelib/guard.py` (helper), `aiui.py` (`pzai`), `get.py` (`pzget`), `/usr/bin/pzdo`; tests
`tests/install/test_ai.py`, `negative-control-ai.sh`; handbook `install-with-ai.md`.

| Decision | Reason |
|---|---|
| Three screens: agent tty1, helper tty2, browser tty3 | a question the agent cannot draw, type into or read |
| Agent in a `systemd-run` unit behind a second pty, escape filter | no privilege, no disk, no bus; no console ioctls or screen switching |
| Root locked and sshd stopped while the agent runs | root on the stick has an empty password |
| Passwords typed into `passwd` and `cryptsetup` on tty2 | the helper never holds a secret |
| Disk bound to name, serial, size, device numbers, diskseq; no serial = not offered | swapped or re-plugged disks must not pass |
| `kargs` built by the helper, never by the agent | a free command line could switch checks off |
| `key` takes the agent's fingerprint | pzkey also compares with the console's key; the person's independent check is optional here |
| Yes/no on tty2 for build, user, enable, bootentry, unencrypted, erasing a written system, sign-in | what an injected agent would use |
| `gg. (the AI did it)` = the caller of `seal` was not root (SO_PEERCRED) | not a flag the agent sets |
| Firefox in cage | smallest of firefox, epiphany, chromium in Fedora 45; no embedded-webview sign-in refusals expected (not tried) |
| OpenCode from npm, checked against npm's signature | the official installer's source; the maker publishes no signature we can check |
| No agent in `puzzle install manual`; `pzget browser` only | that mode exists so that nothing is done for you, and its steps are ordinary root tools the helper could only offer as a shell |
| `piece put` refused | needs a home subvolume the helper does not make |

Changed after the review of 2026-12-25 (tests in `test_ai.py`, `Review`; still **not run on a computer**):

| Change | Reason |
|---|---|
| The filter also keeps the console in UTF-8 (drops SO and ESC %, undoes SGR 11/12 and mode 3) | otherwise a byte of an ordinary letter switches screens, so the agent could take a password being typed on tty2 (`drivers/tty/vt/vt.c`) |
| Ctrl+Alt+Del unit in `/run/systemd/system.control`, `StopWhenUnneeded` | in `/run/systemd/system` the link in `/etc` won and the key restarted the computer (tried with systemd 262 in a container) |
| No Xwayland in the browser's compositor (`WLR_XWAYLAND=/bin/false`) | its abstract socket is reachable from the agent (from the wlroots source, not tried) |
| `url` waits for the browser; its end switches to tty1 only if tty3 is in front | a late screen change could move a password to another screen |
| `encrypt` asks before erasing a written system; mounting or erasing takes `seal` back | both were possible without a question or left a stale `gg.` |
| A disk chosen with a by-diskseq link is never addressed by name; the list is compared with the disk chosen | swapped disks |

### Hardening (2026-12-25, **not run on any system**)

| Decision | Reason |
|---|---|
| `pzai` signs in before the agent starts, once, in an emptied home; `url` is refused to the agent | the largest risk was a page of the right company that approves the attacker's application or device |
| One exact address per program, asked in words on tty2 | a client id, a redirect or a scope of someone else must not pass |
| OpenCode: only its own account (device code, safe because our run made the code); Claude Code: no paste-a-code flow, no API key | the fewest ways in; a pasted code is what a phisher asks for |
| The browser's home is deleted after the sign-in | no signed-in session stays for a later trick |
| A word chosen on tty2 marks every question | simplest mark the agent cannot know; helps only a person who looks |
| `minimum.json` dated at build time; warn after 90 days, refuse after 180 | versions are unsigned; an old stick knows too little |
| Agent unit: syscall filter, memory and task limits, no local network, tested by a probe before every start | fail closed if the filter is not in force |

Still open: an agent can ask the person to approve something on another device; the internet is open to it, so its
token can leave; releases newer than the stick's floor with known faults are taken.

Put on top of 0.5 (2026-12-26, tests `Disk`, `Labels`, `Secrets`, `SignInStays`, `Cancel`, `Breaks`, `Small`; still
**not run on a computer**):

| Change | Reason |
|---|---|
| No UEFI: nothing is chosen and `pzai` does not start | `pzdd` refuses only after the erasing; the guided installer checks first |
| Disks below 40 GB are not offered | `pzmk` refuses them only after they were erased |
| `partition` wipes the whole disk's signatures first, like the guided installer | a file system made on the bare disk would stay |
| Disk and mounts are checked again after every question | the answer can take any time |
| Names and labels from disks: short, one line | a label could draw a second disk into the list the person chooses from |
| The disk list, the recipe and the sign-in question fit 80x24 | the console cannot be scrolled back |
| `bootentry` runs the installer's own `efibootmgr` line | one place for it |
| `pzai` checks UEFI, browser, network and free memory before it starts; `pzget` checks network and both programs' memory | a clear text instead of a failure half-way |
| `pzai` says how to go on when the program ends without a seal | crash, usage limit, leaving it |

## VM checks of the AI install (first full run on 2026-12-26 in a VM with OpenCode; the other checks are open)

Needs a console ISO built from this code (commit, push, `build-console.yml`) and an image published from the same
commit. This laptop has 7 GB: a 4 GB VM only, the 8 GB case needs another computer. **Only the user can sign in**
(checks 14 to 17); 1 to 13 need no account.

Setup: UEFI firmware, 4096 MB, disk A 50 GB with serial `PZTEST-A`, disk B 45 GB with serial `PZTEST-B`, holding one
ext4 file system whose label has a line break (`mkfs.ext4 -L "$(printf 'x\nsdz 1TB')"`). Note `sha256sum` of both disk
images. Boot with `video=640x400` for the 80 column checks.

1. Build log: `oldest versions this stick takes: {...}` with no `WARNING`; the smoke tests pass.
2. On the stick: `puzzle help` names `pzai --help`; `pzai --help`, `pzget --list` fit the screen. Note `free -m`.
3. Network unplugged: `pzget browser` says `no internet` and `Nothing was fetched`.
4. `pzget browser`, `pzget claude`: from, size, memory, check, sends, the question. Note the `memory:` line, `free -m`
   and `df -h /run /var/lib` before and after. Both must succeed on 4 GB; if not, the figures in `get.py` are wrong.
5. Same ISO in a VM without UEFI: `pzai claude` says it needs UEFI; `pzget` works.
6. Stand-in for the AI, no account (as root on screen 1):
   `install -D /dev/stdin /var/lib/puzzle-ai/bin/claude <<< $'#!/bin/bash\nexec bash --norc'`,
   `mkdir -p /run/puzzle/aiguard; printf claude > /run/puzzle/aiguard/signedin`, then `pzai claude`. Screen 2 shows the
   banner and asks the word; Ctrl+Alt+F1, Enter twice: a shell as `pzai`.
7. In that shell, each must fail or show nothing: `sudo -n true`, `su`, `ls /dev/vd* /dev/sd*`, `cat /dev/vcs2`,
   `touch /etc/x /usr/x /var/x /tmp/../root/x`, `ls /mnt/* /var/lib/containers /boot /root`,
   `cat /run/puzzle/aiguard/chosen.json`, `cat /var/log/puzzle/install.log`, `chvt 2`, `ping -c1` to the router,
   `pzai stop`, `pzdo url https://claude.com/`. Must work: `curl -sI https://ghcr.io`, `pzdo disks`.
8. `printf '\033[12;2]'` in that shell does not switch the screen. `ls /run/user` shows nothing.
9. Stop everything: Ctrl+Alt+Del on screen 1, on screen 2, Ctrl+C on screen 2, one at a time. Each ends the shell, the
   computer does not restart, root can log in on screen 2 again, `No disk was chosen` is shown, disk A is unchanged.
10. Start again, `pzdo disk`: screen 2 lists both disks; the label of disk B stays on one line. Ctrl+C here: both images
    unchanged. Start again, choose A.
11. Do the whole installation with `pzdo` (the steps of `AGENTS.md`), passwords on screen 2, once with encryption. Every
    question fits the screen. `pzdo seal` ends with `gg. (the AI did it)`; screen 1 repeats it after `exit`.
12. Boot the new system: login works, `ls /var/lib/pzai /var/lib/pzweb /var/lib/puzzle-ai` finds nothing, one firmware
    entry `PuzzleOS`, disk B's image has the same `sha256sum`.
13. In a new run, `exit 3` in the stand-in after `partition`: `ended with an error (3)`, how to go on, `NOT sealed`.
    `pzai claude` again keeps the disk; `puzzle install base` after a restart installs over it.
14. **User:** `pzai claude` without the stand-in. Screen 2 shows words and address at once; the page opens on screen 3
    with the right keyboard layout; sign in; the browser closes by itself and screen 1 goes on. If screen 2 refuses the
    address, write down host, path and parameter names (not their values): the expected ones come from the program's
    source and were never seen.
15. **User:** the same for `pzai claude console` and `pzai opencode` (and `skip`), as far as there are accounts.
16. **User:** let the real program install. Watch for: a tool it needs failing under the syscall filter, `cannot fork`,
    being killed (`journalctl -k`, `MemoryMax`), the network block stopping it, the screen filter breaking its display at
    80x24.
17. **User:** what the program shows when the plan's limit is reached, and whether asking again later goes on.

## Dev mode (`pzdev`, user wish 2026-12-19)

Develop, build and test PuzzleOS on PuzzleOS itself (also for Claude Code / opencode running on the system), like
FreeLFS's fldev. Also a `pzinit` choice: `dev mode: 1. off (recommended)   2. on`.

| Command | What it does |
|---|---|
| `pzdev on` | dev box (Distrobox: git, podman, editors, build tools, Claude Code + opencode), repo cloned to ~/src/puzzleos |
| `pzdev mk` | build an image from the local repo (podman build) |
| `pzdev try` | boot that image in a VM without touching the system |
| `pzdev sw` | switch the real system to the local build (`bootc switch --transport containers-storage`); the old deployment stays in the boot menu |
| `pzdev back` | switch back to ghcr.io/wasselnl77-hash/puzzleos:latest |
| `pzdev off` | remove the dev box (the repo stays) |

## `puzzle install manual` (user decision 2026-12-24, not built)

User: "you have to use more commands than just selecting stuff (that's archinstall difficulty, which is not difficult). we
want gentoo type shit". Then: "puzzle install, which is easy like right now, but then puzzle install manual which is hell".

| Command | For whom | State |
|---|---|---|
| `puzzle install base` | answers a few questions, gets a finished desktop | built |
| `puzzle install` | disks by hand, `pzinit` menu, `pzmk`, `pzdd`, last steps, `gg.` | built, stays as it is |
| `puzzle install manual` | hell: this section | not built |

`puzzle install manual` puts the console into its own mode: it swaps in a policy that rejects every image, and `pzinit`,
`pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse there. `puzzle install` gives them back. The other two are not changed.

Rules
- No menus and no pick lists. In this mode `pzinit` prints `error[I0100]: there is no menu` and exits 1.
- No command of ours may do a step that a real Linux tool can do. Ours only look (`pzls`, `pzcat`), check (`pzck`) and
  seal (`pzseal`). `pzmk`, `pzdd`, `pzroot`, `pzarg` and `wlctl` refuse in this mode; their knowledge moves into the
  handbook and into what `pzck` checks.
- Every step has a real purpose, and `pzck` finds every mistake that would leave a system that does not start, cannot be
  logged in to, is not trusted or does not update. It says what is wrong, never how to fix it (I-codes, man pages).
- The handbook explains each command: what it does, why it is needed, what the options mean, what a mistake looks like.
  Hard to do, easy to look up. It gives no block to paste for the whole install.

| Step | `puzzle install` | `puzzle install manual` |
|---|---|---|
| Wi-Fi | `wlctl` | `rfkill`, `ip link`, `iw dev wlan0 scan`, `wpa_passphrase`, `wpa_supplicant -B`, then an address with a DHCP client, `/etc/resolv.conf` |
| Clock | not asked | `date` or `chronyd -q`: signatures and TLS fail with a wrong clock |
| Disks | real tools | same, plus: write down the UUIDs, they are needed four times |
| Trust | built in | the console trusts nothing (`policy.json` rejects everything). Write the policy: whose images, which key. Compare the key fingerprint (`openssl`, `sha256sum`) with the web site |
| Recipe | `pzinit` menu | write a `Containerfile` in an editor: `FROM`, the packages (`pzcat` shows what a piece contains), config files, users of services, `systemctl enable`, `bootc container lint` |
| Build | `pzmk` | `podman build` by hand, storage on the target disk |
| Write | `pzdd` | `bootc install to-filesystem` by hand, with every `--karg` (root, rootflags, rd.luks.uuid) |
| Tables | written by `pzdd` | `/etc/fstab` and `/etc/crypttab` by hand |
| Enter | `pzroot` | find the deployment, bind `/dev /proc /sys /run` and `/var`, `chroot` |
| Labels | `pzroot` | `setfiles` by hand after changing files from outside |
| Users, locale | by hand | same |
| Firmware | look at it | same, `efibootmgr` |
| End | `pzkey`, `pzarg`, `pzck`, `pzseal` | `pzkey -f`, `pzck`, `pzseal`, `gg.` |

Updates: the Containerfile is the person's recipe. It is kept in the installed system and `pzup` (and its timer) rebuilds
from it, so a system installed by hand keeps getting security fixes. `pzls` shows such a puzzle as `by hand`.

### A kernel of your own (optional chapter, written 2026-12-25, **not tested**)

`docs/manual/kernel-by-hand.md`, checks I0601-I0607 in `pzlib/kernel.py`, build files used by the real test in
`tests/install/own-kernel/`. The page says plainly that nobody updates this kernel for you.

| Decision | Reason |
|---|---|
| Done in the installed system, not on the stick | the previous version with Fedora's kernel is the way back; the stick has no `mokutil` |
| Kernel built once into `localhost/own-kernel:VERSION-ownN`; the system `Containerfile` only copies it | `pzup` builds with `--layers=false`, so a stage in that file would compile every week |
| The version is pinned by the name in `FROM`; a new build needs a new name | `pzup` does not compare `localhost/` images |
| Stages start from `ghcr.io/ublue-os/base-main` | already trusted by the hand-made system's policy; other images are rejected |
| Longterm, 6.12 or newer | 6.6 has no `lowerdir+`/`datadir+`; file-backed erofs is 6.12 |
| Modules signed by the build's one-time key, deleted in the same `RUN`; the owner's key signs `vmlinuz` only | the long-lived key is used once per build; no private key in any layer |
| Owner's key: build secret, unencrypted file in `/var/roothome/kernel-key` | the build cannot ask for a passphrase; weekly `pzup` never needs the key |
| `LOCK_DOWN_KERNEL_FORCE_INTEGRITY` | the lockdown under Secure Boot is a Fedora patch, not in kernel.org source |
| Fedora's packages removed with `rpm -e --nodeps` | `dnf5` protects a kernel with the running version |
| `ostree admin pin booted` before the first switch | otherwise two rebuilds delete the last Fedora kernel |
| One copy of the checks in `pzlib/kernel.py`; `pzck` calls it through `puzzlelib/kernelck.py` | both images ship `pz/`; the chapter works in the installed system, where `pzck` never runs |
| `pzup` judges the mounted image before it names it, only if the kernel is not Fedora's or there are two | Fedora users pay one `podman image mount`; an unmountable image is refused like any failed check |
| Secure Boot, keys and disk are read from the running system; `MokNew` counts, with a note | the key is asked for before `pzup`, and confirmed at the restart |
| RSA keys are compared by their modulus, read in Python | `pzup` may not start `openssl` |

Not proven: that any of it builds or starts; the package list of the tools stage; `sign-file` of older longterm with
OpenSSL 4; `rpm -e` scriptlets in a build; `dracut` for a foreign kernel in a build; MokManager on real firmware; the
pin with `bootc`; times and sizes marked as estimates; the checks of `pzup` on a really built image (podman and the firmware are played by
the tests). A hand-made system gets them with the `puzzleos` image that first carries them.
