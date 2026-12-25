# flshbos, "the spare piece" (2026-12-25, tried in a VM, not on hardware)

A second tiny system on /boot. User idea: when the display or the system is bricked, control PuzzleOS from a terminal
outside it and undo what you did. flsh backup operating system; people read "the spare piece".

## Decisions
- One kernel (the image's signed Fedora kernel, so shim and Secure Boot accept it) and one initramfs, built by
  `build_files/flshbos/mkspare.py` from the image's own packages into `/usr/lib/flshbos/payload`. No root disk of its
  own. Measured on Fedora 45 files (kernel 7.3.9): kernel 19.3 MB, initramfs 29.7 MB (74 MB unpacked: libraries 46,
  Python 10, programs 7.7, drivers 7.2, keymaps, font, locale 2.6).
- Own init, not dracut: process 1 is one Python file (`init.py`). dracut brings systemd, a shell, emergency shells and
  boot words like rd.break; here there is nothing to switch off. No udev: modules are loaded by modalias with kmod.
- Python comes along, so Unstick's code runs unchanged. `outside.py` maps paths onto the mounted system and points
  ostree at it. Nothing of the installed system is executed.
- No shell but flsh, started only after a password (checked with crypt against the default deployment's shadow; not
  root, not system accounts, not locked or expired, not an account whose shell is nologin or false). Wrong tries add
  up until the restart; logging in does not clear them. One set-user-ID program, `spare-root`, with five fixed verbs.
  `rootshell`: wheel only, password again. After each logout all processes are killed
  and /tmp, the only folder a person can write to, is replaced by a new one.
- Everything is mounted ro,nosuid,nodev,noexec and remounted rw only around one change. Ctrl+C, Ctrl+\ and Ctrl+Z
  wait until it is read-only again.
- Where the boot entry names a disk (UUID), only that disk is used: never another system that is plugged in.
- Changes go to the default version. Only if it has no passwords at all, those of an older version count, and it says so.
- SELinux: booted with `selinux=0`. Changed files keep their label (Unstick's writer copies it). New files get one from
  `setfiles` with the installed system's file_contexts; ostree's new boot files get the label of the ones they replace.
- Hibernated (swap signature or HibernateLocation): no journal replay, nothing changed except the start counter on
  /boot. A dirty file system is replayed by the kernel as at any start. A damaged one is mounted read-only and left.
- Keyboard: the running system writes `flshbos.keymap=` into the boot entry from vconsole.conf; all keymaps are inside.
- Console: the screen (tty1) whenever there is one; a serial console only on a machine without.
- Display settings are never applied or needed. `unstick` reads the files only to compare them.
- Update: `sparehost.py`, called when Unstick notes "this start worked". New folder `/boot/flshbos/BUILT/`, fsync,
  checksum read back, rename, then custom.cfg replaced by one rename (the swap). Old folder removed at the next good
  start. Needs 300 MB left over (a system update takes about 260). Same content or older build: nothing is copied.
- Puzzles share it: one `/boot/flshbos`, the newest build wins. An older version without flshbos leaves its entry alone.
- flsh is vendored at the commit in `build_files/flshbos/flsh/VENDORED` (one local change, noted there), compiled in
  its own build stage, and is only in the initramfs. Folder names come from the disk: the prompt is set so that flsh
  never expands one (not `\w`).
- The checksum of the copy on /boot catches a bad write, not a person: whoever can write /boot can change both.

## The counter (grubenv `unstick_try`)
| value | meaning of the next start | becomes |
|---|---|---|
| 0, 1 | the new version | 1, 2 |
| 2, fell | the previous version | fell, fell2 |
| fell2 | the spare piece | spare-try (a key press there writes spare) |
| spare-try | the default: nobody could use the spare piece, so the count starts again | 1 |
| spare | the spare piece, until a start works or a person chooses there | spare |
| retry | the default (set after a choice in the spare piece) | fell |

A start that works, also of an entry picked by hand, empties the counter and ends `spare`. After `back` the old
`Unstick: previous system` entry is removed: ostree has moved the paths it names.

`back` refuses when the other version is newer than the default: it never goes forward; `unstick undo` does.
GRUB counts before the menu shows: switching off there, or choosing something else in it, is counted as a try.

## What the password does not protect
Someone at the computer who can edit the boot entry (`e` in the GRUB menu, not protected) or write the disk gets
around it, as with the installed system: Secure Boot checks the kernel, not the initramfs or the kernel's words. Only
disk encryption protects the files then.

## Not covered
Bluetooth keyboards, keyboards or disks behind Thunderbolt/USB4 docks, a root or /boot on LVM or xfs, LSI Fusion SCSI
(VMware's older default), hardware RAID, multi-disk btrfs, network disks, homed or directory accounts, TPM or FIDO2
unlock, firmware for unusual controllers. A kernel revoked by a later Secure Boot update would no longer start until a newer
spare piece is copied. Non-Plasma puzzles get the same spare piece; its Unstick list is as limited there as Unstick.

## Proven in a virtual machine (2026-12-25)
QEMU/KVM, OVMF with Secure Boot, LUKS2, German layout, 2000 MB, installed with the project's installer engine. Checks
1 to 10 below passed with these limits: 4 put back a system file only; 6 to 8 set the `fstab` line or the counter by
hand; 10 had one puzzle kept with `pzkeep`'s flag (`pzsw --keep-default`) beside the first system. Also: the spare piece boots under Secure Boot; a put-back changes only the file and
Unstick's two records; trap folder names (`$(...)`) stay text; a second, unencrypted PuzzleOS disk is not opened
after skipping the encrypted one; a spare piece that cannot start costs one restart, then PuzzleOS starts again;
power cuts 0.3, 0.6, 0.9, 1.2 and 1.5 s into its update always left one that starts.

Without booting: `tests/flshbos` with `negative-control.sh`, and `namespace.sh`.

Not proven: putting a desktop (home) setting back from the spare piece (no Put snapshot old enough in the VM), any real
hardware (USB and laptop keyboards, NVMe, Intel VMD), a BIOS machine, an unencrypted install,
serial console, a hibernated system, the keyboard choice `k`, and an image built by the repository's own workflow
(the test images were the published testing image plus this tree).

## Virtual machine checks (run 2026-12-25; 11 is open)
Host, a UEFI machine with Secure Boot and a serial log (paths of the OVMF files as on Fedora):

```
cp /usr/share/edk2/ovmf/OVMF_VARS.secboot.fd vars.fd
qemu-img create -f qcow2 vm.qcow2 60G
qemu-system-x86_64 -enable-kvm -m 2048 -smp 2 -machine q35,smm=on \
  -global driver=cfi.pflash01,property=secure,value=on \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/ovmf/OVMF_CODE.secboot.fd \
  -drive if=pflash,format=raw,file=vars.fd -drive file=vm.qcow2,if=virtio \
  -monitor unix:mon.sock,server,nowait -cdrom puzzleos.iso
```

Install with **German keyboard**, disk encryption with a passphrase containing `z y ä - /`, an administrator `anna` and
a normal account `ben`. Build two images from this branch, v1 and a newer v2.

1. First start, log in, wait 3 minutes: `mokutil --sb-state`, `unstick spare`, `sudo ls -lR /boot/flshbos`,
   `sudo cat /boot/grub2/custom.cfg` (one entry "The spare piece", none "Unstick"), `df -h /boot`, `findmnt /boot`
   (ro), `sudo systemctl status unstick-ok.service`.
2. Restart, choose The spare piece (Secure Boot on): passphrase prompt in German layout, `ä`, `z`, `y` work. A wrong
   passphrase is refused. Five wrong passwords restart. Name `root` is refused.
3. As ben: `id -u`; `findmnt -rno TARGET,OPTIONS | grep /mnt` (all ro,nosuid); `look`; `ls /mnt/var/home/anna` (denied); `back`, `rootshell`
   (refused); Ctrl+C, Ctrl+D, Ctrl+Z, Ctrl+Alt+Del, Alt+SysRq at every prompt: never a shell.
4. As anna: change something in Plasma first (refresh rate, panel, keyboard), then in the spare piece `unstick`, put it
   back, `unstick undo`, put it back again, `reboot`. In PuzzleOS: it is back;
   `sudo restorecon -Rnv /etc /var/home /var/lib/unstick /boot /sysroot/ostree` prints nothing new;
   `sudo ausearch -m avc -ts boot`; `findmnt /sysroot /boot`.
5. `sudo bootc switch` to v2, restart, then in the spare piece `back`; restart: v1 runs, `rpm-ostree status`,
   `sudo ostree admin status`, `sudo bootc upgrade --check` still work. Then `unstick undo`.
6. Both deployments broken: on v1, `sudo bootc switch` to v2 and before restarting add the line
   `UUID=00000000-0000-0000-0000-000000000000 /mnt/x ext4 defaults 0 0` to `/etc/fstab` (v2 takes it over). For v1,
   add the same line before the first restart of the sequence, so both stop in emergency mode. Power cycle each time
   (`echo system_reset | socat - unix:mon.sock`). Expected: v2, v2, v1, v1, spare piece, spare piece, with the reason on
   screen. `look` and `unstick` work there; remove the line with `rootshell`; `reboot`, answer yes; v starts.
7. `unstick auto off` in the spare piece: `grub2-editenv list` has no `unstick_try`; restarts and power cycles
   start PuzzleOS. Then, with auto on again and while a new version is being tried, a spare piece that cannot start:
   `sudo truncate -s 100 /boot/flshbos/*/initramfs.img` (`/boot` writable, keep a copy), `grub2-editenv - set
   unstick_try=fell2`, restart. Expected: one kernel panic, a restart after 30 s, PuzzleOS, `unstick_try=1`.
8. Power cut during its update: install a v3 with a changed flshbos, start it, `sudo systemctl stop unstick-ok.timer`,
   log in, then `sudo /usr/libexec/unstick/unstick-helper ok` and on the host, after 0.2, 0.5, 1 and 2 seconds in four
   runs from a snapshot: `echo quit | socat - unix:mon.sock`. Each time: start The spare piece, it must come up; then
   PuzzleOS, log in, wait, `unstick spare` shows v3 and `sudo ls /boot/flshbos` one folder after the next start.
9. Full /boot: `sudo mount -o remount,rw /boot; sudo fallocate -l 1500M /boot/fill`; a newer version keeps the old spare
   piece and `unstick spare` says why. Remove the file.
10. Two kept puzzles: one "The spare piece" entry, one folder.
11. An unencrypted install, and on real hardware: USB and laptop keyboard, NVMe, an Intel VMD machine, a BIOS machine.
