# Installing apps

If your desktop has an app store (on GNOME it is called **Software**), search there for an app and press Install.

Without one, open a terminal and type `flpkg install NAME`, for example `flpkg install vlc`. flpkg is PuzzleOS's
"one command for all software": it first looks on **Flathub**, a large collection of apps for every Linux system, and
if the program is not there it can fetch it from Ubuntu, Arch or Fedora instead. Those run inside a small container
that flpkg sets up for you after asking (it tells you how much it downloads first), so your system stays untouched.
`flpkg search NAME` looks a program up, `flpkg list` shows what you installed, `flpkg remove NAME` takes it away and
`flpkg upgrade` updates everything. `flpkg help` shows all commands.

If flpkg says that something it needs is missing, add its piece and restart:

`sudo pzadd flpkg`, then `sudo pzmk`, then `sudo pzsw`
