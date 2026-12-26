# Installing apps

Open **Discover** from the taskbar. It is the software shop of PuzzleOS: search for an app, then press Install.

Most apps come from **Flathub**, a large collection of apps for every Linux system. They are installed next to the
system, not inside it, so they never break an update.

To remove an app, open Discover, go to "Installed" and press Remove.

**Firefox** (web), **Okular** (PDF), **Gwenview** (pictures) and **Mission Center** (processor, memory and disks) are downloaded
at the first start with internet. Give them a few minutes.

## Something Discover does not have

Open the terminal (kitty) and type `flpkg install NAME`, for example `flpkg install vlc`. flpkg is PuzzleOS's
"one command for all software": it first looks on Flathub, and if the program is not there it can fetch it from
Ubuntu, Arch or Fedora instead. Those run inside a small container that flpkg sets up for you after asking (it
tells you how much it downloads first), so your system stays untouched. Programs from a container appear in the
menu like any other app. `flpkg list` shows what you installed, `flpkg remove NAME` takes it away and
`flpkg upgrade` updates everything. `flpkg help` shows all commands.

## Windows programs

A `.exe` or `.msi` file from Windows is not installed like an app. Look for a Linux program first. If you need the
Windows one, type `flpkg install bottles`, then open the file: PuzzleOS asks before anything runs. Not every program
works, and games with anti-cheat in the Windows kernel do not. A Windows program can read and change the files it gets to,
so run only programs you trust.
