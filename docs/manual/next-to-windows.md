# Install next to Windows

This page is for a computer that runs Windows and should keep it. PuzzleOS takes only free space that you make for it
with Windows' own disk tool. **This is version 0.6 and not released yet: the 0.5 ISO erases the whole disk.**

> **Careful:** This was tested once with Windows 11 in a virtual machine (Secure Boot on, no BitLocker): nothing was
> written to the partitions of Windows, and both systems started. Nobody has done it on a real computer yet. Until
> somebody has, expect problems, and do it only if you could live with losing what is on the disk.

## Decide whether to do it at all

Do not do it if:

- the computer holds the only copy of something you need,
- it is a work or school computer, or somebody else's,
- you have no second computer or phone to read this page on,
- you cannot get the BitLocker recovery key (step 2) although Windows is encrypted.

Easier ways: a second computer, a second disk with PuzzleOS alone on it, or a virtual machine.

## What the installer does, and what it never does

- It adds three partitions in **unallocated space** (space that belongs to no partition): an EFI partition of its own
  (600 MiB), one for the kernels (2 GiB) and one for the system (the rest).
- It never shrinks, moves, formats or opens for writing a partition it did not make. It does not write the partition
  table anew: it only adds entries to it.
- It does not write to Windows' EFI partition. It adds a start entry named PuzzleOS to the firmware (the start-up
  software of the computer), puts it first and removes none.
- The installed system does not use the swap or home partition of another Linux on the same disk.
- **Everything in the unallocated space is overwritten**, also what a partition that once was there still holds. If
  you deleted a partition by mistake and hope to get it back, do not install here.

## 1. Full backup

Copy everything you cannot lose to a disk that you unplug afterwards. A full disk image is better than copied files.
Make a Windows install stick too (Microsoft offers a tool for it). Check that the copy opens on another computer.

## 2. The BitLocker recovery key

BitLocker (in Windows Home called **device encryption**) locks the Windows disk. Many computers have it on without
ever asking you. After a change to the start-up of the computer, and installing PuzzleOS is one, Windows may ask for
a **recovery key** of 48 digits. Without it the Windows files are lost.

1. In Windows, open the Start menu, type `cmd`, choose **Run as administrator** and type:

```
manage-bde -status
manage-bde -protectors -get C:
```

2. If the first says protection is on, write down the **Numerical Password** that the second shows. That is the key.
   You may also find it at `https://account.microsoft.com/devices/recoverykey`.
3. Keep it on paper or on your phone, not only on this computer.

## 3. Make free space, with Windows' own tool

1. Press the Windows key and X, choose **Disk Management**.
2. Right-click the big Windows partition (usually **C:**) and choose **Shrink Volume**.
3. Type how much to take away, in MB. PuzzleOS needs at least 26 GB (`26500`); 60 GB or more (`61440`) is better.
4. Press **Shrink**. A black bar labelled **Unallocated** appears. Leave it like that: do not make a new volume there.

If Windows offers less than you need, files it cannot move are in the way. Turning off hibernation (next step) often
helps; restart and try again. Do not use other tools to force it.

If the disk is shown as **Dynamic**, or uses **Storage Spaces**, or is an old **MBR** disk, the installer refuses it.
In a command prompt, `diskpart` then `list disk` shows a `*` in the `Gpt` column for disks that are fine.

## 4. Turn fast startup off and shut down fully

With fast startup, "Shut down" only half shuts Windows down. In the administrator command prompt:

```
powercfg /h off
shutdown /s /t 0
```

The first turns off hibernation and fast startup, the second shuts down fully. Do not use sleep or hibernate before
the install.

## 5. Install

1. Make the PuzzleOS stick and start from it, as in [Before you install](before-you-install.md). Secure Boot can stay
   on.
2. Follow [Install PuzzleOS, screen by screen](install.md).
3. At the disk screen choose your disk, then **Use only the free space: everything else stays** (it is the default).
4. Read the **Before and after** screen. Every Windows partition must say `not touched`. Take a photo of it, with the
   sector numbers at the end.
5. If you see **Erase this disk?** instead, the free space cannot be used. The screen before it said why. Press Esc.

If the install stops or the power goes, start the stick again and run `puzzle install base`. It finds its own
unfinished partitions and offers to remove them. Your other partitions stay as they were.

The start entry comes last. If only that fails (**Installed, without a start entry**), or the power goes just then,
PuzzleOS is complete on the disk: do not install again, start it as under
[When something is wrong](#when-something-is-wrong).

## Choose the system at start

At every start a menu shows for 10 seconds:

- **PuzzleOS ...** starts by itself.
- **Windows** starts Windows. It is there only if the installer found Windows' EFI partition.

You can always use the firmware's own boot menu too (a key right after switching on, often F9, F11, F12 or Esc) and
choose **Windows Boot Manager** or **PuzzleOS**.

Secure Boot: our menu starts only signed programs, and Windows' loader is signed by Microsoft. Starting it from our
menu with Secure Boot on worked in a virtual machine and has **not been tested** on real computers. The firmware's
boot menu does not depend on our menu.

The clock: Windows keeps the hardware clock in local time, PuzzleOS in UTC, so one of them may be a few hours off
after you switch. On PuzzleOS, `sudo timedatectl set-local-rtc 1` makes it use local time as well.

## When something is wrong

| What you see | What to do |
|---|---|
| Windows asks for the BitLocker recovery key | Type it. If it asks only when started from our menu, start Windows from the firmware's boot menu. |
| The computer starts only Windows | Open the firmware's boot menu and choose PuzzleOS. In the firmware settings, put PuzzleOS first. A Windows update can change the order. |
| There is no PuzzleOS entry | In the firmware, "boot from file": the new EFI partition, `EFI/fedora/shimx64.efi`. Or see below. |
| The computer starts only PuzzleOS | Choose **Windows** in our menu, or **Windows Boot Manager** in the firmware's boot menu. |
| Our menu has no Windows entry | Use the firmware's boot menu. The entry is made during the install, from the disks that are there then. |
| The installer sees no disk | See [Troubleshooting](troubleshooting.md#the-installer-shows-no-disk). Do not change RST or RAID settings without knowing how Windows takes it. |

To make a lost firmware entry again, start the PuzzleOS stick, type `lsdk` to find the 600 MB EFI partition, then
(here disk `nvme0n1`, partition 5):

```
efibootmgr --create --disk /dev/nvme0n1 --part 5 --label PuzzleOS --loader '\EFI\fedora\shimx64.efi'
```

PuzzleOS does not open the Windows partition by itself. If you open it in the file manager, do so only after Windows
was shut down fully.

## Remove PuzzleOS again and give the space back

> **Careful:** Deleting the wrong partition destroys Windows. Have the backup and the BitLocker key at hand.

1. Start Windows. In the firmware settings, put **Windows Boot Manager** first.
2. In an administrator command prompt, start `diskpart` and type:

```
list disk
select disk 0
list partition
```

3. The three PuzzleOS partitions lie one after another in the space you freed: one of 600 MB, one of 2048 MB and a
   big one. Windows' own EFI partition is usually much smaller (100 to 260 MB). **Never delete that one.**
4. For each of the three, with its number instead of `5`:

```
select partition 5
detail partition
delete partition override
```

5. In **Disk Management**, right-click C: and choose **Extend Volume**. This works if the unallocated space is directly
   behind C:.
6. The firmware may still list PuzzleOS. An entry without its partition does nothing. You can delete it in the
   firmware settings, if yours offers that.
