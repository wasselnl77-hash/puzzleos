# pzinstall-errors(7): the diagnostics of the manual installation

## DESCRIPTION

Every diagnostic of the manual installation has a code, a page and a place in the sequence of steps.

- `I0001`  malformed invocation (any)
- `I0002`  not running as root (any)
- `I0010`  no wireless device (wlctl)
- `I0011`  network not in the scan results (wlctl)
- `I0012`  association failed (wlctl)
- `I0104`  trust anchor not established (pzkey)
- `I0106`  signing key of the console differs from the key of the new system (pzkey)
- `I0111`  target is not a mount point (pzdd, pzroot, pzarg, pzck, pzseal)
- `I0112`  no built image (pzdd)
- `I0113`  recipe changed since the build (pzdd)
- `I0118`  build storage is not on a disk file system (pzmk, pzdd)
- `I0119`  build storage and target are on different file systems (pzdd)
- `I0121`  root file system of the target is not btrfs (pzdd)
- `I0122`  /boot of the target is not a separate ext4 file system (pzdd)
- `I0123`  /boot/efi of the target is not a FAT file system (pzdd)
- `I0124`  target is not empty (pzdd)
- `I0130`  bootc install failed (pzdd)
- `I0140`  no deployment found at the target (pzroot, pzarg, pzck)
- `I0151`  recipe of the new system differs from the recipe that was built (pzck)
- `I0217`  kernel command line does not resolve a root (pzarg, pzck)
- `I0223`  no bootable entry references the deployed kernel (pzck)
- `I0226`  no firmware boot entry loads the boot loader (pzck)
- `I0331`  no principal can elevate (pzck)
- `I0332`  no account has a usable password (pzck)
- `I0351`  fstab entry does not resolve (pzck)
- `I0360`  put is in the recipe, /var/home is not a subvolume (pzck)
- `I0490`  verification stale (seal window elapsed) (pzseal)
- `I0491`  no passing verification (pzseal)
- `I0492`  state changed since verification (pzseal)
- `I0495`  target could not be released (pzseal)

The page of a code is `pzinstall-CODE`(7), for example `pzinstall-I0217`(7), and /usr/share/doc/puzzle/pzinstall-CODE.md.
