# NVIDIA graphics (test version)

*New in 0.9.* The normal PuzzleOS runs NVIDIA cards with the open driver that Fedora ships. This page is about the
second version, which has NVIDIA's own driver. It says which cards it is for, how to switch, what to do with Secure
Boot, and how to go back.

> **Careful:** Nobody has run this version with a real NVIDIA card yet. It was only tried in a virtual machine without
> one. It is not signed with the PuzzleOS key. Do not try it on a computer you need tomorrow, and keep
> [backups](backups.md).

## Is it for your card?

| Card | This version |
|---|---|
| GeForce RTX 20, 30, 40, 50 and GTX 16 | Yes |
| GeForce GTX 10 (for example GTX 1060) and older | No. Stay on the normal PuzzleOS |

These are the cards that the driver supports according to Universal Blue, who build it. To see which card you have:

```
lspci | grep -i nvidia
```

## Switch to it

1. Install the normal [PuzzleOS](install.md) first, if you have not. Restart, log in, and wait two minutes.
2. In a terminal:

```
sudo bootc switch ghcr.io/wasselnl77-hash/puzzleos:nvidia-testing
```

3. Restart. Your files and apps stay.
4. Look whether the driver runs:

```
puzzle nvidia
```

It names your card, the driver, Secure Boot, and `Running: yes` or `no`. If it is `no`, it says why.

5. Apps from Flathub, Steam too, need their own copy of the driver. This should fetch it (not tried yet):

```
flatpak update
```

## With Secure Boot

Secure Boot lets a driver start only if it knows the key the driver is signed with. Universal Blue sign this one with
theirs, so you add that key once.

> **Careful:** From then on Secure Boot accepts everything signed with this key, not only this driver. You can take the
> key back at any time, see below. If you do not want that, use the normal PuzzleOS.

1. Stay logged in for two minutes first. Two restarts that come sooner look like failed starts, and
   [Unstick](unstick.md) brings the version before back.
2. In a terminal:

```
puzzle nvidia key
```

3. It asks for your password, and then for a new one that is used only once. Digits are easiest, because the keyboard is
   a US one in the next step. Type it twice.
4. Restart. A blue screen comes and waits only **10 seconds**. Press a key at once.
5. Choose **Enroll MOK**, **Continue**, **Yes**, type the password, and choose **Reboot**.

If you missed the blue screen, nothing is lost: start again at 2.

To take the key back, type this and confirm it on the same blue screen:

```
sudo mokutil --delete /etc/pki/akmods/certs/akmods-ublue.der
```

## If the driver does not run

The desktop should start all the same, but slowly, and with one screen only. `puzzle nvidia` says what is missing.
What the kernel says:

```
journalctl -k -b | grep -iE 'nvidia|nvrm'
```

If you see no picture at all, restart, open the boot menu (hold F4, on many laptops Fn+F4) and choose the version
before. See [Updates and going back](updates.md).

## Go back to the normal PuzzleOS

```
sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest
```

Then restart. The open driver is back by itself, because everything that switches it off is inside the NVIDIA version.

## Help us test

[Write to us](https://github.com/wasselnl77-hash/puzzleos/issues), also if everything works. Please add:

- what `puzzle nvidia` prints, and whether it is a laptop with two graphics chips
- does the desktop feel smooth, do several screens work, does it wake up after sleep
- a game or two: which ones, and do they start

## How it is made

It is the finished PuzzleOS image with one more layer (`Containerfile.nvidia`). The driver comes from Universal Blue,
ready-made for exactly the kernel in the image. If they have none for a new kernel yet, no new NVIDIA version is made
until they do. It is about 1.7 GB bigger on the disk. The driver itself is NVIDIA's: its kernel part is open source, the
rest is not.
