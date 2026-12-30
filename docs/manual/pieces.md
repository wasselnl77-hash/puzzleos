# Building your own system from pieces

This page shows how to pick pieces, build your own PuzzleOS image on a running PuzzleOS, switch to it and come back. The
complete list of commands, keys and files is in [Pieces: recipe, pieces and the pz commands](ref-pieces.md).

> **Careful:** This is new. Building, switching, a second build and going back worked in virtual machines, and one
> Cinnamon system was built and started on a real laptop. Do not use it on a computer you need tomorrow.

## What you need

- A running PuzzleOS with the `pz` commands, a network connection, and about 20 GB of free disk space. `pzmk` checks the
  space before it starts and stops if it is not enough.
- Time. The first build downloads about 6 GB. A second build with the same base took under a minute on the test
  computer.

Nothing changes on the running system until you run `pzsw`. After that the old system stays in the boot menu.

## 1. Look at the pieces

```
pzls
```

```
NAME    KIND     MEMORY  IN RECIPE  FROM  SUMMARY
bash    shell    -       yes              bash, the shell Base already has.
dev     extra    -                        Compilers, build tools, debuggers and a text editor of your choice.
fish    shell    -                        fish as the login shell of new users.
...
tiny    desktop  -       yes              labwc with a solid bar on the left in the PuzzleOS look, for weak computers.
zsh     shell    -                        zsh as the login shell of new users.
```

![The tiny desktop](img/tiny.png)

`MEMORY` stays `-` until someone has measured the piece. `pzcat tiny` shows everything a piece contains: packages,
services and every file it puts on the system.

## 2. Write the recipe

```
sudo pzinit
```

It asks for a desktop, a shell and extra pieces, and for `cinnamon`, `xfce` and `gnome` whether you want the PuzzleOS
look. Where one answer is recommended, it is the first. For scripts:

```
sudo pzinit --desktop tiny --shell bash
```

```
wrote /etc/puzzle/recipe:
  recipe 1
  desktop tiny
  shell bash
next: 'pzdump' shows what it leads to, 'sudo pzmk' builds it.
```

The recipe is a plain text file. It holds only names of pieces that exist. A line it does not understand stops
everything and names the line number. `sudo pzadd gaming` and `sudo pzrm gaming` change it. `pzadd` tells you what a
piece needs and refuses pieces that cannot live together.

### More desktops, and your own programs

`pzls` lists `plasma`, `gnome`, `cinnamon`, `xfce`, `cosmic`, `sway`, `niri`, `tiny` and `none` (no desktop, a text
login). The `MEMORY` column is what each uses two minutes after login, measured in a virtual machine with 2 GB.
Each desktop keeps its own look; only `plasma`, `tiny`, `sway` and `niri` use the PuzzleOS bar and colours, and
`cinnamon`, `xfce` and `gnome` if you add the [piece `look`](#cinnamon-xfce-and-gnome-the-piece-look). The
PuzzleOS wallpaper is set in all of them except `cosmic`. The keyboard layout of the installed system is used in all.

### Coal and Drunk

Two pieces are programs by the maker of PuzzleOS. Nobody gets them without asking. New in 0.9.

- `sudo pzadd coal` adds **Coal**, a small programming language for fast programs and operating systems. The programs it
  makes need no library, so they are small: parts of PuzzleOS are written in it ([DAV](dav.md) and the
  [Quick Settings of the small desktops](quick-settings.md#on-tiny-sway-and-niri)). Start with
  `coal new hello` and `coal run hello/main.coal`. The guide is `/usr/lib/coal/docs/GUIDE.md`. To try the
  examples, copy them first (`cp -r /usr/lib/coal/examples ~/coal-examples`), because Coal puts the finished program
  next to its source and `/usr` is read-only. Starting a kernel made with it needs QEMU, which is not in the piece.
- `sudo pzadd drunk` adds **Drunk**, a launcher that runs Roblox at a lower resolution and stretches it over the screen,
  for more FPS on weak graphics. It brings Sober from Flathub, the program that runs Roblox. For the stretching,
  install one more part yourself and take the newest version it offers:

  ```
  flatpak install flathub org.freedesktop.Platform.VulkanLayer.gamescope
  ```

Both are downloaded from GitHub while your system is built. If the file there is not the one we checked, the build
stops.

### Your own programs

Programs that are not pieces go into the recipe by name:

```
sudo pzadd --package htop
sudo pzadd --flatpak org.gimp.GIMP
sudo pzrm --package htop
```

`pzmk` looks the names up (Fedora repositories, Flathub) before it builds anything and names the ones that do not
exist. Only names are accepted, never options, paths, URLs or `*`. In the puzzle screens the step "Anything else?"
takes the same names, separated by spaces; a name that does not exist is shown and asked again, and `?gimp` searches.

### Windows programs

The piece `windows` (new in 0.6) adds Wine, winetricks and Bottles. Only a few small programs were tried, in a virtual
machine. See [Windows programs](windows-programs.md) for what it can and cannot do.

### Moving the panel to the left

A puzzle starts with that desktop's own panel, where that desktop puts it. `tiny`, `sway` and `niri` use the PuzzleOS
bar, which is on the left already. With the piece `look` on Cinnamon, Xfce or GNOME, open
[Welcome](welcome.md) and choose `Left` under `Bar position`. By hand, as your own user, without `sudo`:

**Cinnamon.** Right-click an empty part of the panel, choose `Move`, then pick the left edge. Or:

```
gsettings set org.cinnamon panels-enabled "['1:0:left']"
```

**Xfce.** Right-click the panel, `Panel`, `Panel Preferences`. On the `Display` tab set `Mode` to `Vertical`, turn
`Lock panel` off and drag the panel to the left edge. Or, for the first panel:

```
xfconf-query -c xfce4-panel -p /panels/panel-1/mode -n -t uint -s 1
xfconf-query -c xfce4-panel -p /panels/panel-1/position -n -t string -s "p=6;x=0;y=0"
xfce4-panel -r
```

**COSMIC.** Settings, `Desktop`, `Panel`, `Behavior and positions`, `Position on screen`: `Left`. Or:

```
mkdir -p ~/.config/cosmic/com.system76.CosmicPanel.Panel/v1
echo Left > ~/.config/cosmic/com.system76.CosmicPanel.Panel/v1/anchor
```

**GNOME** cannot move its top bar by itself. The extension Dash to Panel can, and the piece `look` installs it: it is
used by the [PuzzleOS look](welcome.md).

None of these steps has been tried on a puzzle yet. The names were checked against the Cinnamon 6.8.4 package and, for
Xfce and COSMIC, only partly against their source code.

## 3. See the plan, then build

```
pzmk --plan
```

```
plan:
  base:      ghcr.io/ublue-os/base-main:latest (signed by Universal Blue), tools from
             ghcr.io/wasselnl77-hash/puzzleos:latest
  pieces:    lean, tiny, bash
  packages:  20 to install, 0 to remove
  Flatpaks:  none   services: greetd.service
  disk:      about 4.2 GiB needed, 348.4 GiB free

changed since the last build:
  - first build from this recipe
```

`pzmk --plan` builds nothing. Without `--plan`, `pzmk` shows this and asks `Build this now? [y/N]`. If a piece has a
`build.sh`, or is one of your own, the plan says so before you answer. Then it downloads the base (the signature rule of
the system decides if it is accepted), builds, and checks the result:

```
sudo pzmk
```

```
checking the built image
  [ok] the kernel is there
  [ok] SELinux policy and labels are there
  [ok] the signature policy rejects unsigned images and knows the PuzzleOS key
  [ok] NetworkManager is installed and enabled
  [ok] a desktop session is there
  [ok] a login screen is enabled
  [ok] the pz commands are there, so you can go on
  [ok] the services of the pieces are enabled
  [ok] bootc container lint passes
built localhost/puzzleos-custom:current and it passed its checks. The running system was not changed.
next: sudo pzsw
```

If the build or a check fails, the image is thrown away and the last good one stays. The log is
`/var/lib/puzzle/last-build.log`. The Containerfile it used is `/var/lib/puzzle/build/Containerfile`: a normal file
you can build by hand.

## 4. Switch

```
sudo pzsw
```

This stages the new system with `bootc switch`. It does not reboot. Reboot when you are ready. The system you had
stays in the boot menu. A system built from a recipe only gets security fixes when it is rebuilt. Since 0.8 nothing
does that behind your back: the app Updates (or `puzzle updates`) tells you when there is a newer base, and builds
when you say so. `puzzle updates auto on` turns on a weekly timer (`puzzle-up.timer`) that does it by itself.

## 5. Go back

```
sudo pzback
```

It switches to the official image, with the signature check, turns the timer off and deletes the built images to free
disk space. Your recipe stays, so `pzmk` and `pzsw` can bring your system back. If the new system does not boot, pick
the old entry in the boot menu.

While the official system is still in the boot menu, going back downloads nothing or only what is new: 0 MB in 53
seconds in a virtual machine, with the same version on the disk and on the server. `pzup` replaces the older of the
two systems when it updates yours. If the official one is gone by then, `pzback` downloads it again, about 3.6 GB.

## Update

`sudo pzup` pulls the base again and builds only if the recipe, a piece or the base changed. `sudo pzup --check` only
tells. The app Updates does the same with a button.

## Your own piece

A piece is a folder in `/etc/puzzle/pieces/NAME/` with a `piece.toml`:

```
name = "mine"
summary = "My tools."
kind = "extra"
packages = ["htop", "ripgrep"]
```

Then `sudo pzadd mine`. Optional parts are a `files/` tree copied into the system and a `build.sh`.

> **Careful:** a piece can run code as root while the image is built. `pzls` marks your pieces `yours` and `pzmk` names
> the ones that run a `build.sh`. Read a piece with `pzcat` before you build it. A piece from someone else, or one an AI
> wrote, deserves the same care.

## Share a puzzle

`puzzle share` writes a puzzle to one text file that holds names only, and `puzzle get` shows somebody else's file and
asks before it saves it as a new recipe. See [Share a puzzle](share.md).

## Free disk space

- `sudo pzback` deletes the built images.
- `sudo podman image prune` removes unused layers. `sudo podman rmi localhost/puzzleos-custom:current` removes the
  built image.
- `sudo podman rmi ghcr.io/ublue-os/base-main:latest` removes the downloaded base (6 GB). The next build downloads it
  again.
- Old system versions: `bootc status` shows them; the one you do not boot is removed after a later update.

## The puzzle menu

![The boot menu with two puzzles, New puzzle and Manage puzzles](img/puzzle-menu.png)

![The list of puzzles](img/puzzles.png)

You can keep several systems ("puzzles") on one computer and choose one when it starts. They share your home folder,
your accounts and passwords, the hostname, language, keyboard and network connections. Everything else (installed
system, settings in `/etc`) belongs to the puzzle.

```
$ sudo pzkeep base          # in the system that runs now
kept the running system as the puzzle 'base'. It stays in the boot menu as 'PuzzleOS base'.
$ sudo pznew tiny --recipe tiny.recipe   # the recipe of a second puzzle (or answer the questions)
$ sudo pzmk --puzzle tiny   # build it
$ sudo pzsw --puzzle tiny --keep-default   # into the boot menu now, behind the first one
$ pzmenu
puzzle  state    age     note
base    default, running  0 days
tiny    -         0 days

menu: shown for 120 seconds, then the default starts
```

- Run `pzkeep` first. A system that was not kept drops out of the boot menu when the next update is staged; `pzsw` warns
  about it.
- `sudo pzmenu --default NAME` chooses what starts when nobody chooses. `--ask SECONDS` shows the menu for that long;
  `--no-ask` hides it (hold F4 at startup to see it). `pzmenu --json` is for programs.
- A recipe made with `pznew` or `puzzle get` and not built yet is listed as `not built yet`. In the screens, press
  Enter on it to build or remove it.
- `sudo pzdrop NAME` removes a puzzle after asking. The running one and the last one cannot be removed.
- A puzzle is updated while it runs: start it and run `sudo pzup`. `pzmenu` warns when a puzzle is older than 14 days.
- Passwords are carried by `pzsync`, which runs at startup, after every change in `/etc` and at shutdown. The newest
  password wins and nobody is ever removed or locked out. A user whose number is already used by another user in that
  puzzle is not carried there (it is reported in the journal). A user you delete in one puzzle is not brought back
  there and not given to new ones, but stays in the others until you delete it there too. Admin rights you take away
  and Wi-Fi networks you delete are gone in all of them.
- `pzsw` warns when the running system is not kept: after the next update it would disappear from the menu.
- Password storage: plasma, gnome, cinnamon and xfce bring a service that keeps passwords for programs. tiny, sway,
  niri, cosmic and none do not, on purpose: adding one is your part. The packages are `oo7-daemon` (the service) and
  `pam_oo7` (unlocks it with your login password), so `package oo7-daemon` and `package pam_oo7` in the recipe. Then
  start `oo7-daemon.service` as a user service at login, and add `pam_oo7.so` to the `auth` and `session` lines of
  your login's file in `/etc/pam.d` (`greetd` for tiny, sway and niri, `login` for none). We have tested oo7 in
  cinnamon and xfce only. Keep a text console open while you edit PAM
  files: a mistake there can lock you out.
- Browsers: the home folder is shared, but desktops keep saved passwords in different services (KWallet in Plasma,
  another one elsewhere). A browser that finds no key for its saved logins may make a new one and log you out of
  websites, in the other puzzle too. To be safe, use a browser profile of its own in each puzzle with a different
  desktop. This follows from how Chromium browsers store logins; we have not tested every browser.

### The puzzle screens

You do not have to type commands. `Puzzles` in the application menu opens the same screens as the boot menu does.
It asks for your password in the terminal, because making or changing a puzzle needs an administrator. Starting a
puzzle needs no password: choose it in the boot menu.

- **Your puzzles** lists every puzzle with its state (running, starts first, starts next), its age and, only when it
  is known, "update ready". Enter opens one puzzle, `n` makes a new one, the last line sets how long the boot menu
  waits.
- **New puzzle** asks for a name, the desktop (with its memory use), the shell, the extras (tick boxes) and "Anything
  else?" (names of programs), then shows what it will cost
  (download and disk space) and builds it. The build runs apart from the screen: you can leave and come back, and the
  list shows "being built". At the end it says "It is in the boot menu now". The puzzle that started before still
  starts first. If the build fails, nothing is changed and the screen says so.
- **A puzzle** can be started by default, renamed (only the title in the boot menu changes), changed (pieces, then a
  rebuild), updated (only the running puzzle: a puzzle is updated while it runs), exported to a recipe file, given a
  recipe from a file, or removed (it asks first; never the running or the last one).
- There is no "move up or down": GRUB cannot reorder the entries. The puzzle that starts by default is always
  the first.

The boot menu gets two more entries, **New puzzle** and **Manage puzzles**, as soon as one puzzle is kept. They start
the first puzzle in text mode (no desktop), ask for the name and password of an administrator on the first console and
open the screens. When you leave them the computer restarts into the normal boot menu. This does not depend on how GRUB
looks or on Secure Boot. In text mode you need a cable or a Wi-Fi network that was saved before.

## Understanding it

- **Why root podman.** `bootc` looks for the local image in the root image storage. An image built as a normal user is
  in your home folder and bootc does not find it. So `pzmk` builds as root.
- **Signatures.** The base images are pulled by tag, and the system's `policy.json` decides: Universal Blue's
  signature for its base, the PuzzleOS signature for `ghcr.io/wasselnl77-hash/puzzleos:latest`. The build then uses
  the digest that was pulled (`--pull=never`), recorded in `/var/lib/puzzle/build/lock.json`. The image you built is
  local and is not signed.
- **Why only three programs.** The `pz` commands start `podman`, `bootc` and `systemctl` by full path, without a
  shell, and a recipe value is always a quoted string in the Containerfile.

### Cinnamon, Xfce and GNOME: the piece `look`

These three desktops come as their makers ship them. You decide whether they also get the PuzzleOS look: `pzinit`,
`pznew` and the puzzle screens ask, and neither answer is preselected on the command line. Later:

```
sudo pzadd look
sudo pzmk
sudo pzsw
```

The piece brings the themes, [Welcome](welcome.md) and the Help Center. `sudo pzrm look` takes it out again. Press
**Undo the PuzzleOS look** in Welcome *before* you do that, or your settings keep naming themes that are gone.

It makes the system bigger (worked out with `dnf5` from the packages of 2026-12-26, rounded; `gnome` without its base
image, so roughly):

| Desktop | Added by `look` | Most of it |
|---|---|---|
| `cinnamon` | about 250 MB | Qt for Welcome and the Help Center, Breeze icons |
| `xfce` | about 250 MB | the same, and two panel plugins |
| `gnome` | about 310 MB | the same, and Dash to Panel |

On another desktop the piece is refused. If you change from one of the three to another desktop, take `look` out first.

## What was and was not tested

In a virtual machine with 2 GB of memory and no graphics chip, on 2026-12-20: one PuzzleOS system was switched from
desktop to desktop with `bootc switch` (images built by `pzmk` and served from a local registry). Memory is `free -m`
two minutes after login, with one terminal open.

| Desktop | Login screen | Desktop | Terminal | Keyboard `de` | MB in use |
|---|---|---|---|---|---|
| `sway` | yes | yes | yes | yes | 583 |
| `xfce` | yes | yes | yes | yes | 610 |
| `cinnamon` | yes | yes | yes | yes | 846 |
| `cosmic` | yes | yes | yes | yes | 1186 |
| `gnome` | yes | yes | yes | layout set; typing not shown | 1155 |
| `none` | yes | text | yes | yes | 414 |
| `niri` | yes | black screen | not seen | not seen | not measured |

`niri` starts but shows nothing in a machine without a graphics chip, so it is marked untested; it may work on real
hardware. On 2026-12-19: `tiny` (503 MB) and Plasma (909 MB), and `pzback` to the signed official system.

Making a puzzle from the boot menu ("New puzzle", tiny with zsh) took 19 minutes there, downloads included, and it
started with the same account. The menu and the screens look the same with Secure Boot on.

On one real laptop (HP, AMD graphics), also on 2026-12-20: `cinnamon` with `office`, `flpkg` and `put` was built from
"New puzzle", started from the boot menu, and the first system still worked afterwards.

Not tested: the other desktops on a real computer, battery and sleep in a puzzle, starting `gaming`, `office`,
`bluetooth` and `printing` (they build and pass the checks, they were not run), and the weekly update by timer.
