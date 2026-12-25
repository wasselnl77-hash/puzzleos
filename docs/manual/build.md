# Building the image and the ISOs

This page shows how to build the PuzzleOS image on your own computer, what each GitHub workflow does, and what the
different ISOs are. If you only want to install PuzzleOS, you do not need any of this: use the ISO from the
[download page](https://wasselnl77-hash.github.io/puzzleos/download.html) (or the
[releases](https://github.com/wasselnl77-hash/puzzleos/releases)) and read [Install PuzzleOS](install.md).

> **Not tested for this handbook:** the recipes below were read from the `Justfile` and the workflows. The maintainer
> builds on GitHub; a local build was not run while writing this page. Say so in an issue if one fails.

## What you need

- A computer with `podman`, `just` and `git`. They are all in the PuzzleOS image. Elsewhere, install them with your
  package manager.
- Room: the base image alone is several GB, and the build keeps layers. Plan for tens of GB of free disk.
- Time and a network connection: the first build downloads the base image.
- For ISOs and disk images: `sudo`, because the disk image builder needs a rootful container.
- For `just lint` and `just format`: `shellcheck` and `shfmt` (not in the image).

## Build the image locally

```
git clone https://github.com/wasselnl77-hash/puzzleos
cd puzzleos
just build
```

`just build` runs `podman build` on the `Containerfile`:

- it pulls the newest base (`--pull=newer`),
- it tags the result `puzzleos:testing` (name and tag come from `image-template.env`),
- if your working copy is clean, it adds *labels* (notes stored in the image) with the commit: source, documentation,
  version `testing.YYYYMMDD-SHA`. If it is not clean (you edited something), those labels are left out.

You can name the image and the tag: `just build myimage mytag`.

Then look at it, or run a shell in it:

```
podman images
podman run --rm -it localhost/puzzleos:testing bash
```

What the build does inside is in [What is in the image](ref-image.md). `bootc container lint` is the last step and fails
the build if the image breaks a rule for bootable images.

### Recipes

`just` without arguments lists them.

| Recipe | What it does |
|---|---|
| `just build [IMAGE] [TAG]` | Builds the image with Podman. |
| `just rechunk [IMAGE] [TAG]` | Re-cuts the image into many layers (`chunkah`), so updates download less. |
| `just ostree-rechunk` | The same with rpm-ostree's chunker (the older way). |
| `just generate-build-tags` | Prints the tags a build gets (see below). |
| `just build-qcow2`, `build-raw`, `build-iso` | Make a virtual disk (qcow2, raw) or an Anaconda ISO from the image. |
| `just rebuild-qcow2`, `rebuild-raw`, `rebuild-iso` | Build the image first, then the disk. |
| `just run-vm-qcow2`, `run-vm-raw`, `run-vm-iso` | Run the result in a virtual machine (see below the table). |
| `just spawn-vm` | Run a qcow2 image with `systemd-vmspawn`. |
| `just check`, `just fix` | Check or fix the formatting of the `Justfile`. |
| `just lint`, `just format` | `shellcheck` or `shfmt` on every `.sh` file. |
| `just clean` | Delete the `output/` folder and temporary files. |

`just run-vm-...` starts QEMU in a container and shows the machine in your browser on port 8006 (or the next free
port), with 4 CPU cores, 8 GB RAM and a 64 GB disk. Make sure your computer has that much RAM to give.

`just build-iso` and `build-qcow2` write to `output/`. The ISO is `output/bootiso/install.iso`. They run
`sudo podman run ... bootc-image-builder` with `--rootfs=btrfs`. The disk settings are in `disk_config/`: the qcow2 has
a root of at least 20 GiB, and the Anaconda ISO runs `bootc switch --mutate-in-place` to
`ghcr.io/wasselnl77-hash/puzzleos:latest` at the end, so a system installed from it follows the released `latest`, not
your local build.

## Tags of a build

`just generate-build-tags` (also used by GitHub) makes these tags for a clean working copy with tag `testing`:

```
testing-SHA   testing-DATE-SHA   DATE-SHA   DATE   testing   testing-DATE
```

SHA is the short commit code, DATE is the day as `YYYYMMDD`. With uncommitted changes, only `DATE`, `testing` and
`testing-DATE` are made. They are all the same image. The daily rebuild on GitHub also leaves out the tags with SHA in
them, so `testing-SHA` stays the image that was built when the commit was pushed. What the tags mean:
[Versions and channels](ref-versions.md).

## The workflows

They live in `.github/workflows/`. To start one by hand: open the repository on GitHub, the **Actions** tab, choose the
workflow, **Run workflow**. Results that are files are **artifacts** at the bottom of the run's page (a zip file).

### build.yml: Build container image

- **When:** every push to `main` (except changes only to `README.md`), every day at 10:05 UTC, on every pull request,
  and by hand.
- **Where:** an `ubuntu-26.04` runner, after freeing disk space.
- **What:** `just check`, then `just build`, `just rechunk`, makes the tags, and (not for pull requests, only on
  `main`) logs in to `ghcr.io` and pushes. It pushes one tag, then copies the others by digest with
  `skopeo copy --preserve-digests`, so every tag of a build is exactly the same image.
- **Result:** the image under `testing` and the other tags of the list above. Not `latest`.
- Builds of the same branch do not run at once; a new push cancels the one running.

### tests.yml: Tests

- **When:** every push and pull request to `main`.
- **What:** checks the syntax of every script, then runs the tests that need no PuzzleOS system: flpkg, the package
  hint, the first apps, Put, pry and its generated pages, the pieces, the handbook and website, the installer and the
  installation by hand. See [Testing](testing.md).

### promote.yml: Promote to latest

- **When:** only when `tools/release.sh` starts it, with a digest, a signature and a payload as inputs. Never by hand.
- **What:** checks the signature with the public key from the repository, attaches it to the image in the registry,
  checks again with `cosign verify`, and copies the image by digest to `latest` and `latest-YYYYMMDD`.
- See [Releasing](releasing.md).

### build-console.yml: Build console ISO

- **When:** by hand. Input: the runner (`ubuntu-24.04` or `ubuntu-26.04`).
- **What:** builds `console_files/Containerfile` with `podman build --cap-add sys_admin` (dracut, which makes the boot
  files, needs it), turns it into an ISO with Titanoboa (a tool that makes bootable ISOs from container images, pinned
  to one commit), renames it and writes a checksum.
- **Result:** the artifact `puzzleos-console` with `puzzleos-console-x86_64.iso` and a `.sha256` file.
- Check the download: `sha256sum -c puzzleos-console-x86_64.iso.sha256`.

### build-live.yml: Build live ISO

- **When:** by hand. Inputs: the image tag to put on the ISO (default `latest`) and the runner.
- **What:** builds `live_files/` on top of that PuzzleOS image, makes an ISO with Titanoboa that also carries the image
  for the installer.
- **Result:** the artifact `puzzleos-live` with `puzzleos-live-x86_64.iso` and a `.sha256` file.
- A test tool: it was run in a virtual machine only.

### build-disk.yml: Build disk images

- **When:** by hand (inputs: the platform, and upload to S3 storage or not). The file also names pull requests that
  change its settings. Only `amd64` is of use: no `arm64` image of PuzzleOS is built.
- **What:** builds `qcow2` and `anaconda-iso` from `ghcr.io/wasselnl77-hash/puzzleos:latest` with the disk image
  builder. It runs on `ubuntu-24.04` because on 26.04 the builder's mounts are refused.
- **Result:** artifacts with the disk images. The S3 upload needs secrets that are not set.

Artifacts are kept for the default time of the repository's settings.

## The ISOs

| ISO | Built by | Size | What it is |
|---|---|---|---|
| Console ISO | `build-console.yml` | about 1.2 GB | The installer, text only. **Install from this.** |
| Anaconda ISO | `build-disk.yml`, `just build-iso` | about 4.7 GB | The first, graphical installer. Not recommended. |
| Live ISO | `build-live.yml` | about 4 GB | The desktop from a stick, plus an installer. A test tool. |

How the console ISO installs: [puzzle](ref-puzzle.md). The ISOs for a release are on the release page; the file
names there are chosen by the maintainer when releasing.

## The live ISO, step by step

A test tool, not the way to install. It is not on the release page; you make it yourself.

1. Run **Build live ISO** (above) and download the artifact `puzzleos-live`.
2. Check the file: `sha256sum -c puzzleos-live-x86_64.iso.sha256`.
3. Write it to a USB stick (Fedora Media Writer or `dd`; this erases the stick) and start it in UEFI mode. The boot
   menu says **Try or Install PuzzleOS**; the second entry, with **Safe Graphics Mode**, is for a black screen.
4. You are logged in as `liveuser` on the PuzzleOS desktop. Nothing you change is saved: it is gone after a restart.
5. **Install PuzzleOS** on the desktop starts Fedora's installer (Anaconda). It puts the image that is on the stick
   onto the disk, so the installation needs no internet. Updates come from `latest` afterwards.

The ISO is large because it carries the whole system twice: once to run and once to install. It is built the way the
Aurora project builds its ISOs. Its live-only parts are in `live_files/` and never reach an installed system.

## The shaders of the animated wallpaper

After you edit a shader in `system_files/usr/share/plasma/wallpapers/org.puzzleos.facets.animated/`, run
`tools/compile-shaders.sh` and commit the compiled `.qsb` files too. Using the wallpaper:
[Wallpaper, colours and the terminal](look.md#the-animated-wallpaper).

## After a local build

To try your own build on a real system, see [Make your own version](make-your-own.md). To go back afterwards:
[Versions and channels](ref-versions.md#going-back).
