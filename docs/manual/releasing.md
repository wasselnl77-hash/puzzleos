# Releasing

This page explains how a build of PuzzleOS becomes the one that installed systems follow, how it is signed, what is
kept secret, and how to go back. It is written for the person who releases; if you only use PuzzleOS, read
[Updates and going back](updates.md) and [Security, signatures and who you trust](security.md) instead. The tags and
version strings are explained on [Versions and channels](ref-versions.md).

## The idea

- Every build lands under `testing`. Nobody follows `testing` by default. (A *tag* is a name for one build, see
  [Versions and channels](ref-versions.md#tags).)
- Installed systems follow `latest` and accept it only with a signature.
- The signature is made on the maintainer's own computer with a private key that never leaves it. GitHub only attaches
  the signature and moves the tag.
- So someone who gets into the GitHub account can push images, but cannot make installed systems accept them: they
  have no private key.

> **Rule:** never put the private key (`cosign.key`) or its password on GitHub: not in the code, not in a secret, not in
> a workflow, not in a chat or an issue. `.gitignore` lists `cosign.key` so it cannot be committed by accident. The
> public key (`cosign.pub`) is meant to be public: it is in the repository.

## The tool

`tools/release.sh` runs **on the maintainer's computer** (PuzzleOS has `skopeo`, `cosign` and `python3`). It is never
run by a workflow.

```
tools/release.sh keygen          once: make the key pair (you choose the password)
tools/release.sh [TAG]           sign TAG (default: testing) and promote it
tools/release.sh check [TAG]     is TAG (default: latest) signed with our key?
```

| Variable | Default | Meaning |
|---|---|---|
| `PUZZLEOS_IMAGE` | `ghcr.io/wasselnl77-hash/puzzleos` | The image. Use another one for a fork. |
| `PUZZLEOS_KEYDIR` | `~/.config/puzzleos-signing` | Where the key pair lives. |
| `PUZZLEOS_PUB` | `puzzleos.pub` in the repository | The public key the release is checked against. |
| `PUZZLEOS_YES` | unset | If set, skips both safety checks: that this computer runs the image, and the question "Did you test this image?". |
| `GITHUB_TOKEN` | unset | A token that may start workflows. Otherwise the script reads a token file named in it. |

The script needs `skopeo`, `cosign`, `jq`, `rpm-ostree` and Python 3 (the promotion step on GitHub also uses
`openssl`). An image name that starts with `localhost:` makes it talk to a local test registry over plain HTTP and run
the promotion directly; the test suite uses that.

## Once: make the key

```
tools/release.sh keygen
```

- It refuses if `cosign.key` already exists in the key folder: systems trust that key, keep it.
- It creates the folder (mode 700), runs `cosign generate-key-pair` (asks for a password twice: "Nobody can recover
  it"), makes the private key readable only by you (600) and copies `cosign.pub` to
  `system_files/etc/pki/containers/puzzleos.pub`.
- Then: **back up `cosign.key` somewhere safe that is not GitHub**, remember the password, and commit the public key.

The next image build then puts the public key into the system and `build.sh` writes the policy rule that needs it (see
[Files](ref-files.md#identity-and-signatures)). Without the file in the repository, the build only warns that updates
are not verified.

> **If the key or its password is lost:** nobody can sign a new `latest` that installed systems accept. There is no
> recovery. Making a new key means a new public key in a new image that people install again. Moving systems from an
> old key to a new key without a reinstall (a release signed with the old key that carries the new public key) has not
> been tried.

## A release, step by step

1. **Push to `main`.** `build.yml` builds the image and pushes it as `testing` and as `testing-SHA` (SHA is the short
   code of the commit). Wait for the run to finish (Actions tab).
2. **Test exactly that build.** On the computer that will sign it (`release.sh` checks that it runs this very image),
   switch to the fixed tag and restart:

   ```
   sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:testing-SHA
   ```

   `testing` moves with every push and every daily rebuild, so it may not be what you tested by the time you release
   it. Use the `testing-SHA` tag. Test: start, Wi-Fi, sound, sleep, memory, the tools. There is no automatic test of the
   finished image.
3. **Release that tag:**

   ```
   tools/release.sh testing-SHA
   ```

   It prints what it is about to do:

   ```
   Release ghcr.io/wasselnl77-hash/puzzleos:testing-SHA
     new latest: sha256:...
     now latest: sha256:...
     version:    testing.YYYYMMDD-SHA  built 2026-...
   ```

   If the computer runs another image, it stops with `release: this computer runs ..., not sha256:...` and tells you
   what to do. Then it asks `Did you test this image? Type yes to sign it:`. Anything but `yes` stops with
   `release: stopped, nothing changed`. If the image is already `latest` and signed, it stops with
   `release: this image is already latest and signed`.
4. **Type the key's password** when `cosign` asks. The signature is made on your computer, for the digest, with no
   upload and no transparency log (`--tlog-upload=false`). The script then sends GitHub three things: the digest,
   the signature and the signed text (both base64). They are public data.
5. **GitHub promotes** (`promote.yml`, "Promote to latest"). On the Actions tab you see it run. It:
   - checks the signature with OpenSSL against the public key in the repository,
   - checks that the signed text names exactly this digest,
   - attaches the signature to the image in the registry (the tag `sha256-DIGEST.sig`),
   - runs `cosign verify` as the last check, and stops if it does not pass, **without moving `latest`**,
   - copies the image **by digest** to `latest-YYYYMMDD` and `latest`, so what was signed is what becomes `latest`, even
     if a new build finishes at that moment,
   - checks that `latest` now has the digest.
   Nothing is rebuilt. The summary of the run says `latest is now sha256:..., signed`.
6. **Check:** after a minute, `tools/release.sh check` prints `ghcr.io/wasselnl77-hash/puzzleos:latest = sha256:...`
   and `signed with our key`, or fails with `NOT signed with our key`.
7. Installed systems fetch it at their next update (see [Services and timers](ref-services.md)): the daily 4:00 timer
   or 1 hour after a start.
8. **Put the signing computer back on `latest`.** It still follows the fixed `testing-SHA` tag, which never changes, so
   it would get no more updates:

   ```
   sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
   ```

Releasing regularly matters: `latest` gets Fedora's security fixes only when a new build is released.

Errors of the script:

- `release: no key yet: run tools/release.sh keygen`
- `release: the key in DIR does not match FILE`: the key folder and the repository hold different public keys.
- `release: this computer runs ..., not sha256:...`: switch to the image and restart first (step 2).
- `release: signing failed, nothing changed`
- a HTTP error from GitHub when sending the request: the token is missing, wrong or has no right to start workflows.

## The first signed release, and existing systems

Systems that follow `latest` through an unverified origin do not check the signature (see
[Versions and channels](ref-versions.md#the-origin-signed-or-not)). After the first signed release, a system that was
set up before has to run once:

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
```

Systems made by the console installer already do this.

## Going back

There are two different things.

- **A system goes back:** `sudo bootc rollback` and a restart. See [Versions and channels](ref-versions.md#going-back).
  This is every person's own decision and does not need a release.
- **The release goes back:** `latest` is moved to an older build so that every system follows it. Release the older
  tag, with the date of the release you want:

  ```
  PUZZLEOS_YES=1 tools/release.sh latest-YYYYMMDD
  ```

  `PUZZLEOS_YES=1` is needed unless this computer runs that older image; without it the script refuses. It also skips
  the question, so check the tag twice. Any tag works: a dated `latest-YYYYMMDD`, or a `testing-SHA`. It goes through
  the same steps. A build that was released before already has a signature, and it is signed again. Systems see that
  `latest` has a new digest and take it as an update, so they move back too. This has not been tried.

Nothing deletes a bad build from the registry. The tags stay; only `latest` moves.

## What reaches GitHub

| Thing | Where | Secret? |
|---|---|---|
| The image | `ghcr.io` | no |
| The signature of a digest | `ghcr.io`, tag `sha256-DIGEST.sig` | no |
| The public key | the repository and every system | no |
| The private key `cosign.key` | the maintainer's computer only | **yes** |
| Its password | the maintainer's head | **yes** |
| A token that starts the promote workflow | the maintainer's computer only | **yes** |

The workflows use only the built-in `GITHUB_TOKEN` that GitHub gives each run, to write to `ghcr.io`.

## The GitHub release page

The page at https://github.com/wasselnl77-hash/puzzleos/releases with the ISO files is made by hand. No workflow
creates a release or attaches files to it. The ISO is built by [build-console.yml](build.md). Getting it onto the page
is not automated; the file name is chosen when it is uploaded. The ISO downloads `latest` while it installs, so an older
ISO installs the current system. What the installer itself can do is that of the day the ISO was built.

## Tested

`tests/signing/test-signing.sh` runs `release.sh` and the policy against a throwaway registry and key: see
[Testing](testing.md). That test has not been run for this handbook. The real release path was used for the releases
0.2, 0.3, 0.4 and 0.5. A refused update (a `latest` with a bad signature on a real system) was not tried.
