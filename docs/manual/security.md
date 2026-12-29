# Security, signatures and who you trust

This page says what protects a PuzzleOS computer, what you have to trust, what listens on the network, and where the
protections stop. It describes the system as built; it is not a security audit, and none has been done as far as the
project documents.

## Who you trust

Using PuzzleOS, you trust these parties, in this order of importance:

| Party | For what |
|---|---|
| The PuzzleOS maintainer | what is in the image, and when a build becomes `latest` |
| Fedora and the Fedora Remix Atomic Desktops | the base system, kernel, Plasma, security fixes |
| Universal Blue | the `kinoite-main` base image, codecs and drivers |
| KDE | the desktop |
| The sources of programs you add | Flathub app authors, Ubuntu, Arch, Fedora mirrors |
| GitHub | hosts the code, the build, the image registry (`ghcr.io`) and the ISO downloads |

PuzzleOS is the work of one person. Review it as such.

### The key fingerprints

For [Install manual](install-manual.md#5-trust): the first 40 hexadecimal digits of the SHA-256 of the DER form of each
public key. This page is on the web site; the keys are on the stick. They must say the same.

| Key file | Whose | Fingerprint |
|---|---|---|
| `puzzleos.pub` | PuzzleOS | `727d8032b4542549925bedd4a3cdc46040f03bd7` |
| `ublue-os.pub` | Universal Blue | `efaae036a5afefcfe2c64686db0311ab64e57ae7` |
| `ublue-os-backup.pub` | Universal Blue | `075ff5584b59c5f65ca634e535125792611b29ae` |

Universal Blue publishes its key as `cosign.pub` in its repository `ublue-os/main`.

## Signed updates

Installed systems take the `latest` image only if it has a signature that matches the **maintainer's public key**. The
key
is `/etc/pki/containers/puzzleos.pub`; the rule is in `/etc/containers/policy.json` (type `sigstoreSigned`, for
`ghcr.io/wasselnl77-hash/puzzleos:latest` only); the signature lives next to the image in the registry.

- The **private key** is on the maintainer's computer, protected by a password. It is not on GitHub.
- A person with access to the GitHub account can push images, but cannot make an update that installed systems accept.
- The signing is done by `tools/release.sh` on the maintainer's computer. GitHub only attaches the signature.

What this does **not** cover:

- The `testing` tag has no signature rule. Do not follow it unless you mean to.
- A system installed before the signing rule must run `sudo bootc switch --enforce-container-sigpolicy
  ghcr.io/wasselnl77-hash/puzzleos:latest` once. Until then it does not check. See
  [Updates and going back](updates.md#systems-installed-before-the-signing-rule).
- If the maintainer's computer or key is compromised, so is every update. Nothing in the system can detect that.
- There is no separate key for the ISO. The ISO contains the same public key. You trust the place you downloaded it
  from.
  If the release page lists a checksum, check it.

## The installer's checks

Before it erases a disk, the installer (a) checks that the image can be reached, (b) checks that a signature for that
exact image exists, and (c) refuses to start if the console image has no signature rule. The signature itself is then
checked while the image is downloaded. The installed system follows `latest` from the first start.

## Secure Boot

Fedora's boot chain is signed: the first-stage loader (shim), GRUB and the kernel. With Secure Boot on, the firmware
checks that chain. Tested: the installed system on one HP laptop, and the ISO in a virtual machine. NVIDIA's driver
needs a key that you add yourself, see [NVIDIA graphics](nvidia.md). Not tested: Ventoy sticks (which need Secure Boot
off, or Ventoy's key approved).

Secure Boot protects the boot chain. It does not protect your files, and it does not check the image; the signature
policy above does that.

## Disk encryption

If you chose encryption at install, the main partition is LUKS2. See [Install PuzzleOS, screen by screen](install.md).

- It protects the data when the computer is off and gets lost.
- The EFI and boot partitions are not encrypted. Someone with physical access can change them. This is the usual limit
  without a TPM-based setup, and PuzzleOS has none.
- There is one passphrase and no recovery key.
- Put snapshots are inside the encrypted partition, so they are encrypted as well.

## The read-only system

`/usr` cannot be changed while the system runs normally, which blocks the usual way malware makes itself permanent in
system programs. It does not protect your files, your account or the programs in your home. `pry` can open `/usr`:
see [pry](pry.md). While it is open, new terminals print a notice (`pry: /usr is writable ...`), and `fastfetch`
shows `open: /usr is writable`.

## Accounts and administrator rights

The first user is in the `wheel` group and uses `sudo` with their own password. No separate `root` password is set by
the
installer. Choose a strong password: it is also what protects `sudo`.

`SELinux` is in enforcing mode (checked on an installed system), as in Fedora.

Put's helper runs as root through `pkexec`. Taking, pinning, unpinning and renaming snapshots need no password for the
logged-in user, deleting asks for the administrator password. The helper takes no paths from the caller; every argument
is
checked.

## What listens on the network

Checked on one installed laptop, as an example; yours may differ:

| Port | What | Reachable from |
|---|---|---|
| 53 (127.0.0.x) | local DNS cache | only this computer |
| 631 | printing (CUPS) | only this computer |
| 5353 UDP | mDNS (Avahi): announces the computer name on the local network | the local network |
| 5355 | LLMNR (name lookup) | the local network |
| 1716 | KDE Connect, only while it runs | the local network |

SSH is **not** running (the service is installed but disabled). To see what listens on your computer:

```
ss -tulpn
```

The firewall (firewalld) is on, with Fedora Workstation's default zone `FedoraWorkstation`. That zone allows ssh and all
ports from 1025 up, for TCP and UDP, which suits desktop use but means a program that listens on a high port is
reachable from your network. To see the zone:

```
firewall-cmd --list-all
```

**KDE Connect** does not run until you open it. While it runs it listens on port 1716, and it pairs only with devices
you approve. Accounts made with PuzzleOS 0.1 start it at login through its tray widget; see [The
desktop](desktop.md#what-was-turned-off-and-how-to-turn-it-on) for how to stop that.

## Programs you install

- **Flatpak apps** run in a sandbox with the permissions of their package. Review them with Flatseal or
  `flatpak info --show-permissions APP-ID`.
- **Containers** (`flpkg` boxes, Distrobox) share your home folder and devices. A program in a box can read and change
  all your files. Treat them like programs you install on any normal system.
- The signature of Flatpak apps is the signature of Flathub; PuzzleOS adds no review.

## Shared puzzles

A [shared puzzle](share.md) is a file from somebody else that ends in a system built with root rights. `puzzle get`
accepts names only: no scripts, no files, no other software sources, and the base image is the signed one this
computer chooses. It shows the whole file and asks. It cannot tell whether a program is good: a package from Fedora or
an app from Flathub can still do damage, and every package may run code as root while the system is built. The file is
not signed, so a link does not prove who wrote it. Only build puzzles from people you trust.

## Reporting a problem

Report bugs at https://github.com/wasselnl77-hash/puzzleos/issues . The project documents no private channel for
security reports yet. For a flaw that could be abused, open an issue that says you have a security report and gives no
detail, and wait for a way to send it.

## Related

- [How the system works](how-it-works.md)
- [What talks to the internet](privacy.md)
- [Releasing](releasing.md)
