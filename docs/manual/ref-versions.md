# Versions and channels

This page lists the image tags PuzzleOS uses, what the version strings mean, how an image becomes the one installed
systems follow, how the signature is checked, and the commands to see your version, change channel and go back. The
guide for everyday use is [Updates and going back](updates.md). How a release is made is on
[Releasing](releasing.md).

## Tags

PuzzleOS is published as one image in the GitHub container registry: `ghcr.io/wasselnl77-hash/puzzleos`. A tag is a
name for one build of it.

| Tag | What it is | Signed |
|---|---|---|
| `latest` | The tested build. Installed systems update from here. | Yes, and checked |
| `latest-YYYYMMDD` | A dated copy of what `latest` was on that day. | The same build as `latest` was |
| `testing` | The newest build. Every change and the daily rebuild land here. | No |
| `nvidia-testing`, `nvidia-testing-SHA` | `testing` with NVIDIA's own driver, see [NVIDIA graphics](nvidia.md). New in 0.9. | No |
| `testing-SHA` | One build of `testing`, by commit (for example `testing-6386a15`). The daily rebuild does not move it. | No |
| `testing-YYYYMMDD` | The last `testing` build of a day. | No |
| `testing-YYYYMMDD-SHA` | One build, by date and commit. | No |
| `YYYYMMDD`, `YYYYMMDD-SHA` | Short forms of the same builds. | No |

- All tags of one build are the same image: they point to the same *digest* (the `sha256:...` fingerprint of the
  image). A tag can move to another digest, a digest never changes.
- `testing` moves with every push. To test something and then release exactly that, use `testing-SHA`: it stays put.
- Older tags of the form `latest-SHA`, `latest-YYYYMMDD-SHA` and plain dates remain in the registry from the time
  before the two channels existed. Do not use them.
- Next to a signed image, the registry holds a small signature object in a tag named `sha256-DIGEST.sig`. Only the
  digest of a released `latest` has one.

Which tags exist: `skopeo list-tags docker://ghcr.io/wasselnl77-hash/puzzleos`.

## The channels

- **latest.** What you get from the installer, and what a normal system follows. A build gets there only after the
  maintainer tested it on a real laptop and signed it ([Releasing](releasing.md)). It also takes Fedora's security fixes
  only when a new build is released, so releases happen regularly.
- **testing.** Untested. Use it to help test, not as your daily system. A broken build can be undone with a rollback.

## Version strings

| Where | Example | Meaning |
|---|---|---|
| `rpm-ostree status`, Version | `testing.20261219-6386a15` | The build: built under `testing`, date, commit. |
| image label `org.opencontainers.image.version` | `testing.20261219-6386a15` | The same text. |
| `/etc/os-release`, `VERSION` | `45.20261219.0 (KDE)` | Fedora version, build date, a counter. |
| `/etc/os-release`, `PRETTY_NAME` | `PuzzleOS Base 45` | The name; 45 is the Fedora version. |
| `VARIANT_ID` | `puzzleos-base` | The edition. |

- The text `testing.` in a Version does **not** mean you are on the testing channel. It is the name of the build; a
  build is copied to `latest` without being built again, so its version still says `testing`.
- **"PuzzleOS 0.9"** is the name of this pre-release in the handbook and on the download page. It is not the version
  of the system: `rpm-ostree status` and `/etc/os-release` do not say "0.9". Find out what you run from the build
  version and the digest: `rpm-ostree status`.
  The image released as 0.9 (2026-12-31) has the version `testing.20261231-e50045c`, the one of 0.8 (2026-12-29)
  `testing.20261229-987ac0c`, the one of 0.7 (2026-12-27)
  `testing.20261227-fa996e6`, the one of 0.6 (2026-12-27) `testing.20261227-76bd7d4`, the one of 0.5 (2026-12-25)
  `testing.20261225-cf49133`, the one of 0.4 (2026-12-24) `testing.20261220-f8d0d5c`. `latest` moves with later
  releases.

## Seeing what you run

```
rpm-ostree status
```

Shows the deployments (the systems on your disk): the one you booted (marked with a dot), a staged update if there
is one, and the previous one. For each: the origin (below), the digest, the version, and whether it is pinned.
Example with personal parts removed:

```
State: idle
AutomaticUpdates: stage; rpm-ostreed-automatic.timer: no runs since boot
Deployments:
● ostree-image-signed:docker://ghcr.io/wasselnl77-hash/puzzleos:latest
                   Digest: sha256:402430d1...63385
                  Version: testing.20261219-6386a15 (2026-12-19T08:17:39Z)

  ostree-unverified-registry:ghcr.io/wasselnl77-hash/puzzleos:testing-6386a15
                   Digest: sha256:402430d1...63385
                  Version: testing.20261219-6386a15 (2026-12-19T08:17:39Z)
```

Other ways: `sudo bootc status` (the same, more detail), `cat /etc/os-release`, and
`skopeo inspect docker://ghcr.io/wasselnl77-hash/puzzleos:latest` for what the channel offers now (look at `Digest`
and the label `org.opencontainers.image.version`).

## The origin: signed or not

The first word of an origin tells whether the signature rule is used.

| Origin starts with | Meaning |
|---|---|
| `ostree-image-signed:docker://` | The signature policy of the system is enforced for this image. |
| `ostree-unverified-registry:` | Loaded without that check. |

A system made by the PuzzleOS installer has the first kind. A system you switched with a plain
`bootc switch REF` has the second kind. Use `--enforce-container-sigpolicy` (below) to get the first.

## How the signature is checked

1. The maintainer signs the digest of a tested image with a private key that never leaves their computer
   (see [Releasing](releasing.md)).
2. The public key is in every system: `/etc/pki/containers/puzzleos.pub`.
3. `/etc/containers/policy.json` has a rule for `ghcr.io/wasselnl77-hash/puzzleos:latest`: type `sigstoreSigned`, with
   that key, for exactly that tag. The base policy rejects an image by default but accepts other names of this
   registry, so **only the tag `latest` is checked**: `testing`, `testing-SHA` and `latest-YYYYMMDD` are accepted
   without a signature check.
4. `/etc/containers/registries.d/puzzleos.yaml` tells the tools where to find the signature: in the registry, next to
   the image.
5. When an update of an `ostree-image-signed` system is downloaded, the tools check the signature against the key. No
   valid signature: the update is refused.

The signature is made without a transparency log. The check needs only the key. The rule was tested against a
throwaway registry with `skopeo` (`tests/signing/`); a real update that was refused has not been tried.

To check by hand, on any computer with `cosign`:

```
cosign verify --key /etc/pki/containers/puzzleos.pub --insecure-ignore-tlog=true \
  ghcr.io/wasselnl77-hash/puzzleos:latest
```

`tools/release.sh check` does the same for the maintainer.

## Changing channel

Run these in a terminal. They need your password. Restart afterwards to start the new system (the new image is
prepared first and your running system is not touched).

To follow `latest`, with the signature rule:

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
```

To follow `testing` (no signature rule applies to that tag):

```
sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:testing
```

To stay on one exact build, for example to test it before it is released:

```
sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:testing-6386a15
```

The system then keeps updating from that tag. The daily rebuild leaves `testing-SHA` alone, so such a system gets no
updates until you switch back to `latest`.

> **Careful:** after a switch, the old system stays as the rollback entry. Your files and settings are kept. A
> change of channel never touches `/var`, so your home folder stays as it is. If the new system has a bug in
> something you need, switch back, or roll back (below).

A system that has another Fedora Atomic desktop and should become PuzzleOS needs two steps: first without
`--enforce-container-sigpolicy`, because it does not have our key yet, then once with it. See
[Updates and going back](updates.md#switching-from-another-fedora-atomic-system).

## Updating by hand

```
sudo bootc upgrade
sudo rpm-ostree upgrade
```

Either downloads the newest image of the tag you follow and prepares it ("staged"); it starts at the next restart.
`sudo bootc upgrade --check` only looks. `sudo bootc upgrade --apply` also restarts when there is something new.
The app Updates does the same with a button (see [Updates and going back](updates.md)).

## Going back

Three ways, from the lightest.

1. **At the boot menu.** The previous system is an entry in the boot menu. Choose it. The menu is hidden when the last
   start went well: hold F4 (or Fn+F4) right after switching on. This changes nothing for good; the next normal
   start boots the newest system again.
2. **For good: roll back.**

   ```
   sudo bootc rollback
   ```

   Then restart. The previous system becomes the one that starts, and the current one becomes the rollback entry. A
   staged, not yet applied update is thrown away. `sudo rpm-ostree rollback` does the same. Run it again to undo it.
3. **To an exact older build.** Switch to its tag, for example a dated copy of `latest`:

   ```
   sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:latest-20261218
   ```

   Dated tags are not checked against the signature (see above). Use this only for a build you know.

Going back never touches your files. The system keeps only a few deployments on the disk (the booted one, the
previous one, a staged one); an older one is not available unless it was pinned (`sudo ostree admin pin N`).
Before an update, Put takes a snapshot of your home folders, which you can use to undo changes your files went through
(see [Getting files back with Put](put.md)).

## What is not here

- No tags with release numbers such as `0.5`: builds are named by date and commit.
- No separate stable and security channel: there is `latest` and `testing`.
- No per-package pinning. An update replaces the whole system.
