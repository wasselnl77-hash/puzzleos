# Install manual: reference

The commands of [Install manual](install-manual.md) at a glance: what each is for, the options used there, and what a
mistake looks like. The diagnostics of `pzck` are listed at the end. On the stick: `man NAME` for the tools that have a
page, `NAME --help` for most.

## Network and clock

| Command | What it is for | Options used | A mistake looks like |
|---|---|---|---|
| `rfkill` | radio switches | `list`, `unblock wifi` | the interface cannot be brought up |
| `ip` | interfaces, addresses, routes | `link`, `link set X up`, `addr`, `addr add`, `route` | no `default` route |
| `iw` | the Wi-Fi card | `dev X scan`, `dev X link` | `Not connected` |
| `wpa_passphrase` | writes a Wi-Fi configuration | network name, then the passphrase | passphrase under 8 characters |
| `wpa_supplicant` | joins the network | `-B`, `-i`, `-c` | handshake fails, `iw` stays unconnected |
| `dhcpcd` | gets an address from the router | the interface | it times out |
| `resolvectl` | name servers | `status`, `dns X ADDRESS` | no `DNS Servers` line |
| `ping` | is the server there | `-c 3` | `Name or service not known`: no name server |
| `date` | shows or sets the clock | `-u`, `-s "..."` | certificate errors later |
| `chronyd` | sets the clock from time servers | `-q 'pool ... iburst'` | `No suitable source` |

## Disk

| Command | What it is for | Options used | A mistake looks like |
|---|---|---|---|
| `lsdk` | lists the disks | none | the wrong disk |
| `fdisk` | partitions | keys `g`, `n`, `t`, `p`, `w` | `bootc` finds no EFI partition |
| `cryptsetup` | encryption | `luksFormat`, `open` | `No key available with this passphrase` |
| `mkfs.fat`, `mkfs.ext4`, `mkfs.btrfs` | file systems | `-F32` | `pzck` reports the target unusable |
| `btrfs` | subvolumes | `subvolume create` | `mount` cannot find the subvolume |
| `mount`, `umount` | attaches file systems | `-o`, `--mkdir`, `--bind`, `--rbind`, `-t` | files land in memory |
| `blkid` | UUIDs | device names | the system waits at start for a disk that is not there |

## Trust, build and write

| Command | What it is for | Options used | A mistake looks like |
|---|---|---|---|
| `openssl` | reads a public key | `pkey -pubin -in FILE -outform DER` | a fingerprint that differs: stop |
| `sha256sum` | hashes | none | |
| `vi`, `nano` | editors | `vi`: `i` to write, Esc, `:wq` | |
| `jq` | reads JSON | `.` | `parse error`: the policy is not JSON |
| `skopeo` | looks at an image without pulling it | `inspect docker://NAME` | rejected by policy |
| `pzls`, `pzcat`, `pzdump` | look at pieces and at the Containerfile | `pzcat NAME` | |
| `podman build` | builds your image | `-t NAME` | a failed step, with its command |
| `podman images`, `podman run` | lists, runs | see the guide | |
| `bootc install to-filesystem` | writes the system to the mounted disk | see [step 8](install-manual.md#8-write-it-to-the-disk) | non-empty target, missing argument |
| `bootupctl backend install` | writes the boot loader to the mounted EFI partition | `--write-uuid` | `No device specified and no mounted ESP found` |

## The new system

| Command | What it is for | Options used | A mistake looks like |
|---|---|---|---|
| `unshare` | a shell with its own mounts | `-m` | |
| `chroot` | makes a folder the `/` of a shell | folder, shell | `failed to run command`: wrong folder |
| `useradd`, `passwd`, `usermod` | accounts | `-m`, `-aG wheel` | nobody can log in or use `sudo` |
| `visudo` | who may use `sudo` | none | |
| `systemd-firstboot` | language, keyboard, time zone | `--force`, `--locale`, `--keymap`, `--timezone` | the passphrase keys are swapped |
| `systemctl` | services | `enable` | a service that never starts |
| `cp`, `chown`, `chmod` | the Containerfile into the system | `-a`, `-R`, `go-w` | `pzup` refuses the file |
| `setfiles` | SELinux labels | `-F`, `-c`, `-r`, `-e`, `-n -v` | login fails although the password is right |
| `efibootmgr` | firmware boot entries | `-v`, `--create` | the computer does not find the system |

## Ours

| Command | What it is for |
|---|---|
| `puzzle install manual` | Enters the mode: policy "reject", no NetworkManager, the helpers refuse. |
| `puzzle install` | Leaves it: the console's policy and NetworkManager come back. |
| `pzkey -f [FINGERPRINT]` | Compares a typed fingerprint with the key the new system demands. |
| `pzck [TARGET]` | Checks the result and lists every failed diagnostic. |
| `pzseal` | Seals within 5 minutes of a passing `pzck`, releases the disk, prints `gg.` |
| `pzup [--check]` | In the installed system: rebuilds from `/etc/puzzle/hand/Containerfile`. |

## Files

| File | What it is |
|---|---|
| `/run/puzzle/mode` | Present on the console while the mode is on. Gone after a restart. |
| `/etc/containers/policy.json` | The signature policy, on the console and in the new system. |
| `/etc/containers/registries.d/` | Where signatures are found. |
| `/etc/pki/containers/` | The public keys. |
| `/etc/puzzle/hand/` | In the new system: your Containerfile and all it copies. Owned by root. |

## The diagnostics

Each code has a page, `man pzinstall-CODE`, also in `/usr/share/doc/puzzle/`.

| Code | Meaning |
|---|---|
| `I0100` | `pzinit`: there is no menu. |
| `I0101` | `pzadd`, `pzrm`: there is no recipe to edit. |
| `I0102` | `pzmk`: nothing builds for you. |
| `I0103` | `pzdd`: nothing is written for you. |
| `I0105` | `pzroot`: nothing enters it for you. |
| `I0107` | `pzarg`: nothing writes the command line for you. |
| `I0108` | `wlctl`: nothing associates for you. |
| `I0109` | This is not the console. |
| `I0110` | The console could not change its mode. |
| `I0104` | `pzkey` has not passed for the key of the new system. |
| `I0111` | The target is not a mount point. |
| `I0118` | The image store is not on a disk. |
| `I0140` | No single deployment at the target. |
| `I0217` | The kernel command line does not lead to the root. |
| `I0223` | No boot entry names the deployment and its kernel. |
| `I0226` | No firmware entry starts the boot loader. |
| `I0331` | Nobody can become administrator. |
| `I0332` | No account has a password. |
| `I0333` | No ordinary account can log in. |
| `I0351` | An fstab line does not resolve. |
| `I0352` | The image store is not mounted in the new system. |
| `I0354` | crypttab does not describe the encrypted root. |
| `I0360` | Put is installed and `/var/home` is not a subvolume. |
| `I0501` | The Containerfile is not in the new system. |
| `I0502` | Another account could rewrite the Containerfile. |
| `I0503` | A file the Containerfile copies is not beside it. |
| `I0511` | An image was pulled without a signature rule. |
| `I0512` | The new system would accept an unsigned image. |
| `I0513` | A signature rule names no public key. |
| `I0514` | The new system does not know where signatures are. |
| `I0515` | The new system rejects its own image store. |
| `I0521` | The new system does not follow the image it was built from. |
| `I0522` | The image is not a bootable bootc image. |
| `I0523` | The new system cannot rebuild itself. |
| `I0524` | The login screen starts a program that is not there. |
| `I0530` | Files carry wrong SELinux labels. |

`pzck` cannot know which policy was in force at the moment you downloaded an image. It judges the policy as it is when
you run it.
