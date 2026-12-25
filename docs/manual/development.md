# Programming on PuzzleOS

The system is read-only and has git, but no compilers and no other language toolchains. This page shows how to get a
working development environment without touching the system image: containers with Distrobox (a tool that runs another
Linux next to yours), a few commands through `flpkg`, and tools that live in your home folder.

## What the system has

Checked on an installed 0.4 system (not repeated on 0.5):

| Tool | State |
|---|---|
| `python3` | present (the version of the Fedora release) |
| `git`, `wget` | present |
| `bash`, `vim`, `nano`, `curl`, `jq`, `rsync`, `tar`, `zstd`, `zip`, `unzip` | present |
| `podman` and `distrobox` | present; `toolbox` is also installed |
| `flatpak` | present |
| `gcc`, `make` | **not** present |
| Docker | not present. Podman is the container tool. |

`python3` is for the system's own tools. For your own projects, use a virtual environment (`python3 -m venv`) in your
home folder, or a container.

## A single command: flpkg

```
flpkg install --from=dnf btop
```

The first time, `flpkg` asks before it creates a Fedora container (about 75 MB to download) and then installs `btop` in
it. It puts a launcher named `btop` into `~/.local/bin`, so the command works in any terminal, and it sees your home
folder. The same works with `--from=apt` and `--from=pacman`. See [Installing software](installing-software.md).

This is the right tool for single commands. A meta package such as `build-essential` has no command of its own, so
nothing is exported. For a full compiler environment use your own container.

## A development container

Make a container that you control:

```
distrobox create --name dev --image registry.fedoraproject.org/fedora:45
```

Enter it:

```
distrobox enter dev
```

Inside, you are in your home folder and have `sudo` without a password. Install what you need with the container's own
package manager:

```
sudo dnf install gcc make git
```

Other images work too (`docker.io/library/ubuntu:24.04`, `docker.io/library/archlinux:latest`). The first `enter`
installs a few helper packages inside the container, which takes a minute.

- The container is separate from the system: nothing you install there changes PuzzleOS, and an update of PuzzleOS does
  not change the container.
- The container shares your home, display, sound and devices (see https://distrobox.it/). It is not a security boundary.
- Remove it with `distrobox rm dev`. Everything installed inside is gone, your project files in `~` are not.
- Use `distrobox list` to see all containers, including the ones `flpkg` made (`puzzleos-apt`, `puzzleos-pacman`,
  `puzzleos-dnf`).
- To start a program of the container from the menu, run `distrobox-export --app NAME` inside it.

Containers live in `~/.local/share/containers`, which is large and is part of Put snapshots; keep projects outside it.

## Language toolchains in your home folder

Installers that work without root, such as `rustup`, `nvm` or `pyenv`, put their files into your home folder and work on
PuzzleOS. Many of them need a C compiler and linker to build programs, and the system has none, so run them **inside a
container** that has the compiler. Which of these were tested on PuzzleOS: none.

## An editor

VSCodium and others exist as Flatpaks (Discover or `flpkg install`). Kate and Vim are in the image. A Flatpak editor
sees a sandboxed system: its terminal runs inside the sandbox, not on the host. To build with the container's tools,
use the container's terminal or `distrobox enter` from a host terminal.

## Podman

Podman runs rootless:

```
podman run --rm -it docker.io/library/alpine:latest sh
```

Some tools talk to a Docker-compatible socket. The image enables the system's `podman.socket`, which only root can
use. For your own user, turn on your own socket:

```
systemctl --user enable --now podman.socket
```

It is at `$XDG_RUNTIME_DIR/podman/podman.sock`. Neither this nor rootless networking and storage for all cases was
tested here.

## Changing the system itself

The read-only system can be opened for changes with `pry`, which is deliberately difficult and documented in
[pry](pry.md). For building your own PuzzleOS image, see [A tour of the repository](repo-tour.md) and
[Building the image and the ISOs](build.md).

## Related

- [Installing software](installing-software.md)
- [Memory, swap and battery](memory-and-battery.md)
