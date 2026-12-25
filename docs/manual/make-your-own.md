# Make your own version

This page shows how to make your own system image from PuzzleOS: fork the repository, change the names, make your own
signing key, add packages and files, build it on GitHub, switch a computer to it, and keep it updated. PuzzleOS is made
for this: the image is built from a few plain files that you can change.

> **Not tested end to end.** Nobody has yet built a fork, switched a computer to it and updated it for this handbook.
> The steps come from reading the files of the repository, and each one says which file to open. If one does not work,
> please report it (see [Contributing](contributing.md)).

Building your own system "piece by piece" with a recipe is possible without editing the repository: see
[Pieces](pieces.md) on a running system, [Install by hand](install-by-hand.md) from the stick, or a `Containerfile` of
your own with [Install manual](install-manual.md). Making your own
*version* of PuzzleOS, with your own image and key, still means editing the repository.

## What you need

- A GitHub account. The images are built by GitHub Actions and stored in GitHub's container registry (`ghcr.io`). No
  server of your own.
- A computer with PuzzleOS (or another Fedora atomic system) to try the image on. A virtual machine does it too.
- `git`. For the signing key: `cosign`, `skopeo` and `python3` (all in PuzzleOS).
- Patience for the first build: it downloads the base image and installs packages.

## 1. Fork

On https://github.com/wasselnl77-hash/puzzleos press **Fork**. In your fork open the **Actions** tab and allow
workflows. Clone it to your computer.

`build.yml` then builds the image on every push to `main` and every day. It needs no secrets: it uses the token that
GitHub gives every run.

## 2. Change the names

Search for the owner name to find the places:

```
grep -rn wasselnl77-hash --exclude-dir=.git .
```

The ones that matter, in order:

- `image-template.env`: `IMAGE_NAME` (your image's name, lower case), `REPO_ORGANIZATION` (your GitHub name), the
  description and keywords.
- `build_files/build.sh`: the `os-release` lines (`NAME`, `PRETTY_NAME`, `HOME_URL`, `BUG_REPORT_URL`, `VARIANT`) and
  the signing step: the image name after `jq --arg s`.
- `build_files/puzzleos-registry.yaml`: the registry path of your image (`ghcr.io/YOU/NAME`).
- `tools/release.sh`: the default `IMAGE`, and the repository in the `api.github.com/repos/...` address.
- `.github/workflows/promote.yml`: it builds the image path with the fixed name `puzzleos`. Change it if your image is
  called otherwise.
- `disk_config/iso.toml`: the image that the Anaconda ISO switches to.
- `console_files/build.sh` and `console_files/usr/lib/puzzle/puzzlelib/engine.py`: the official image of the console
  installer (`OFFICIAL_IMAGE`) and its signing rule. Only if you make your own installer ISO.
- `NOTICE` and `LICENSE`: keep them (see [Licence](#licence)). Add your own name and say what you changed.

Also the Plasma packages have `Website` entries and the polkit policy has a vendor URL; and `README.md` and the
handbook speak of PuzzleOS. The parts of the system that say "PuzzleOS" (name, wallpaper, logo, Help Center texts) are
yours to change or remove. `ID=fedora` in `os-release` must stay (see [What is in the image](ref-image.md)).

Names in the tests (`tests/install/test_install.py`, `tests/signing/test-signing.sh`) mention the image; update them
or the tests fail.

## 3. Make your own signing key

Without your own key, your systems would trust the PuzzleOS key and your image could never be `latest`. So:

```
tools/release.sh keygen
```

- It makes the key pair in `~/.config/puzzleos-signing` (change with `PUZZLEOS_KEYDIR`) and copies the public half to
  `system_files/etc/pki/containers/puzzleos.pub`. Rename that file if you like, and change the paths in `build.sh`.
- **Back up the private key outside GitHub and never upload it or its password.** See [Releasing](releasing.md).
- Commit the public key. The next build puts it into the image and adds the rule that your `:latest` needs it.

The rule in `build.sh` is for the tag `latest` of your image only. Other tags are not checked.

## 4. Add packages

Open `build_files/build.sh`. The packages are installed in one place:

```
dnf5 install -y kitty python3-pyqt6 distrobox btrfs-progs dolphin jetbrains-mono-fonts power-profiles-daemon fastfetch
```

Add yours to that line, or make a second `dnf5 install -y NAME` line next to it. To take one out, use
`dnf5 remove -y --no-autoremove NAME` (see how `tuned` is removed above it).

- Packages come from Fedora and RPM Fusion (enabled in the base). Other repositories can be added in the script
  before the install.
- Packages that write into `/opt` need the line `RUN rm /opt && mkdir /opt` in the `Containerfile`; it is there,
  commented
  out, with the reason.
- The loop that installs retries up to three times, because a mirror sometimes serves a damaged file.
- Desktop apps are better installed from Flathub than baked into the image. To have an app on every new system, add a
  `.preinstall` file to `system_files/usr/share/flatpak/preinstall.d/` (see `puzzleos.preinstall` there, and
  [Services and timers](ref-services.md)).

Another base image is possible: change the `FROM` line of the `Containerfile`. Universal Blue lists its images. The
rest of the scripts assume KDE Plasma and Fedora.

## 5. Add files and settings

Everything under `system_files/` is copied over `/` of the image, keeping the path.

- A file at `system_files/etc/foo.conf` becomes `/etc/foo.conf`. A user can still change it.
- A file at `system_files/usr/bin/mytool` becomes `/usr/bin/mytool` (read-only). Make it executable: add it to the
  `chmod +x` line in `build.sh`, because the copy can lose the executable bit.
- Services: add `systemctl enable NAME` in the "Services" part of `build.sh`, and the unit file under
  `system_files/usr/lib/systemd/system/`.
- Kernel arguments: a file in `system_files/usr/lib/bootc/kargs.d/`, like `10-puzzleos.toml`.
- KDE settings for everybody: `kwriteconfig6 --file /etc/xdg/FILE ...` in `build.sh`, like the accent colour.
- The look: the Plasma packages under `system_files/usr/share/plasma/` and the wallpaper. Regenerate the wallpaper with
  `branding/facets.py`.
- Add a check at the end of `build.sh` (see "Check the lean set") so that a change in the base cannot undo your choice
  without the build failing.

Where every existing file lives and how users override it: [Files, settings and where they live](ref-files.md).

## 6. Build

Push to `main`. The Actions tab shows the **Build container image** run. When it is green, your image exists as
`ghcr.io/YOU/NAME:testing` and the other tags (see [Versions and channels](ref-versions.md)).

**Make the package public** or computers cannot pull it without a login: on GitHub open your profile, **Packages**, the
image, **Package settings**, and change the visibility to public.

To build on your own computer first: [Building the image and the ISOs](build.md).

## 7. Switch a computer to it

On a PuzzleOS or other Fedora atomic computer (a virtual machine is safer for the first time):

```
sudo bootc switch ghcr.io/YOU/NAME:testing
```

Restart. The new system starts; the old one stays as the rollback entry. Your files are kept. To follow a released,
signed `latest` of your own image, after your first release (below):

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/YOU/NAME:latest
```

To go back to PuzzleOS:

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
```

or `sudo bootc rollback` right after the first restart. See [Versions and channels](ref-versions.md#going-back).

An image you built locally with Podman lives in your own container storage, not in root's. The `Justfile` copies it
to root's storage for the disk builder (the recipe `_rootful_load_image`, with `podman image scp`). For
`sudo bootc switch --transport containers-storage localhost/NAME:testing` you would do the same by hand. That route is
not tested. A developer mode (`pzdev`) that automates it is planned and not built.

## 8. Release your `latest`

Your own `latest` works the same way as PuzzleOS's: test a `testing-SHA` build, then `tools/release.sh testing-SHA`
(with your changes to `tools/release.sh` and `promote.yml` from step 2). Read [Releasing](releasing.md), and start the
token step carefully: the token must be allowed to start workflows in your repository.

Until you release, follow `testing` or a `testing-SHA` tag.

## 9. Keep it updated

- **The base.** `build.yml` rebuilds every day at 10:05 UTC from the newest Universal Blue base, so Fedora's fixes
  reach your `testing` daily. They reach `latest` only when you release, so release regularly. Computers update
  themselves at 4:00 (see [Services and timers](ref-services.md)).
- **PuzzleOS's changes.** Add the original as a second remote and merge:

  ```
  git remote add upstream https://github.com/wasselnl77-hash/puzzleos
  git fetch upstream
  git merge upstream/main
  ```

  Expect conflicts in the files you renamed. The tests tell you if something broke.
- **The actions in the workflows** are pinned to exact versions; Renovate and Dependabot (set up in `.github/`) open
  pull requests to move them when you enable them in your fork.

## 10. Your own installer ISO

The console ISO in `console_files/` installs `OFFICIAL_IMAGE` and checks its signature with the key it carries. For
your own: change the names in `engine.py`, `console_files/build.sh` and `iso.yaml`, put your public key in, run
**Build console ISO**. See [puzzle](ref-puzzle.md). Not tested for a fork.

## Licence

PuzzleOS's own files are under the Apache License 2.0. You may use, change and share them, also commercially. You must:

- keep `LICENSE` and `NOTICE`,
- mark the files you changed,
- not suggest that the original authors made or approve your version. The licence does not give you the name PuzzleOS
  or its logo: use your own name and logo.

The software inside the image (Fedora, KDE, the kernel) has its own licences, which stay as they are.
