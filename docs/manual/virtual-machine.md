# Try it in a virtual machine

A virtual machine (VM) is a pretend computer in a window. Nothing on your real disk changes, so it is the safest way
to look at PuzzleOS.

> **Careful:** PuzzleOS was tested only with QEMU/KVM, the program behind virt-manager and GNOME Boxes. VirtualBox,
> VMware and Hyper-V are **not tested**.

## What the VM needs

| Setting | Value |
|---|---|
| Processor type | 64-bit (x86-64). A 32-bit VM cannot start it. |
| Firmware | **UEFI** (also called EFI). With "BIOS" it does not start. This is off by default in many programs. |
| System type, if asked | Linux, Fedora (64-bit) |
| Memory | 4 GB, so your real computer should have 8 GB or more |
| Processor cores | 2 or more |
| Disk | 40 GB or more. The installer does not list disks under 24 GB. |
| Internet | on: the installer downloads the system (3.5 GB) |

Secure Boot may be on or off.

## virt-manager (Linux)

1. Install virt-manager, libvirt, dnsmasq and the UEFI firmware for QEMU. On Arch Linux:

```
sudo pacman -S virt-manager qemu-desktop libvirt dnsmasq edk2-ovmf
sudo systemctl enable --now libvirtd
sudo usermod -aG libvirt $USER
```

2. Log out and in again, then open virt-manager.
3. **Create a new virtual machine**, choose **Local install media** and the PuzzleOS ISO. If it does not recognise the
   system, choose Fedora.
4. Give it 4096 MB of memory, 2 processors and a 40 GB disk.
5. On the last page tick **Customize configuration before install**. Under **Overview**, set **Firmware** to UEFI. It
   cannot be changed later. Then choose **Begin Installation**.
6. Go on with [Install PuzzleOS, screen by screen](install.md). "Erase this disk" means the disk of the VM, a file.

If it says that the network `default` is not active: `sudo virsh net-start default`.

## VirtualBox (not tested)

Choose the type Linux, Fedora (64-bit), and turn on EFI in the settings of the VM under **System**.

"Kernel driver not installed (rc=-1908)" is about the computer VirtualBox runs on, not about PuzzleOS: VirtualBox's own
driver is missing there. No VM starts until that is repaired.

## What is different from a real computer

- No graphics card is passed through, so animations may stutter and games are not a fair test.
- Battery, brightness, Wi-Fi and Bluetooth are missing.
- The service `mcelog` shows as failed. It reads hardware errors, which a VM does not have.
