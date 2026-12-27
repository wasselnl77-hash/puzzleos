# What talks to the internet

This page lists what contacts the network on a PuzzleOS computer, when and why, how you can see it, and what PuzzleOS
itself does **not** do. It is based on a search of the PuzzleOS files and on checks of one installed system.

## PuzzleOS adds no telemetry

The PuzzleOS files contain no analytics, no usage counter and no crash reporter. The only web addresses in them are
Flathub (for `flpkg` and the apps of the first start) and the PuzzleOS registry on `ghcr.io` (updates and
the installer). Help Center pages contain one link, to the issue tracker, that only opens when you click it. Put, Quick
Settings, Keep awake and `pry` work only on your computer.

What the base system and the apps do on their own is listed below.

## What contacts the network

| | Where | When | Why |
|---|---|---|---|
| **System update** | `ghcr.io` (GitHub's registry) | daily around 04:00, and when you run `bootc upgrade` | new image and its signature |
| **System Flatpak update, user Flatpak update** | `dl.flathub.org` | 2 minutes after start, daily around 04:00 | new versions of apps |
| **First-start install** | `dl.flathub.org` | first start with a network, retried every 5 minutes until it works | Firefox, Okular, Gwenview, Mission Center |
| **`flpkg` install and search** | Flathub, `docker.io`, `registry.fedoraproject.org`, Ubuntu, Arch or Fedora mirrors | only when you run it | find and download programs |
| **Discover** | Flathub | when you open it | the store catalogue |
| **Network check** | `http://fedoraproject.org/static/hotspot.txt` | every 5 minutes while connected | NetworkManager asks whether the connection really reaches the internet (Fedora's default) |
| **Name announcement** | local network | while connected | Avahi (mDNS) and LLMNR tell the local network the computer's name |
| **KDE Connect** | local network | while it runs | finds your phone |
| **Installer** | `ghcr.io` | during the install | the image |
| **`puzzle get`** | the server in the link you give it | only when you run it with a link | fetch a shared puzzle |

**News.** When you open the app Updates, it loads the news and their pictures from the PuzzleOS web site (GitHub Pages).
The daily look for updates does not load them.

Each request tells the server at least your IP address. Update requests to GitHub and Flathub are plain downloads;
PuzzleOS does not add a user ID to them.

The Fedora network check is an unencrypted request. It reveals that a computer on your connection uses NetworkManager's
Fedora setting. To turn it off, put this into a file in `/etc/NetworkManager/conf.d/` (for example
`50-no-check.conf`) and restart NetworkManager. This was not tested here.

```
[connectivity]
enabled=false
```

**Weekly counter.** A timer `rpm-ostree-countme.timer` is enabled, as in other Fedora atomic systems. Fedora's counter
sends a
request to the repositories that ask for it. On the laptop checked, no repository file contained the `countme` setting,
so it should send nothing. This was not checked on the network.

**Time.** On the laptop checked, automatic time setting was off, so no time server was contacted. If you turn on
automatic
time in System Settings, the computer contacts time servers. See
[Troubleshooting](troubleshooting.md#the-clock-is-wrong).

## Apps you install

Flatpak apps and container programs do what they were written to do. A browser, Spotify, Discord and Steam contact their
servers. PuzzleOS does not limit or watch them. Look at an app's permissions with `flatpak info --show-permissions
APP-ID`.

## See it yourself

| Question | Command |
|---|---|
| what listens | `ss -tulpn` |
| who is connected now | `ss -tupn` |
| when the update timers run | `systemctl list-timers` |
| what the update service did | `journalctl -u rpm-ostreed-automatic.service` |

## What stays on your computer

- Your files, settings and Put snapshots stay local. Put never uploads.
- The installer's log (`/var/log/puzzle-install.log`) is on the stick's memory and holds no passwords.
- Wi-Fi passwords are saved in NetworkManager's files, as in any Linux system.
- The installer sends no information about your answers anywhere. It only downloads.

## Related

- [Security, signatures and who you trust](security.md)
- [Services and timers](ref-services.md)
