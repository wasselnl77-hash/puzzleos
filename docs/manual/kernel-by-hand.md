# A kernel of your own

This optional chapter of [Install manual](install-manual.md) replaces Fedora's kernel with one that you take from
kernel.org, configure, compile and sign yourself. The tables are in [the reference](ref-kernel-by-hand.md).

> **Careful:** **Not tested yet.** Nobody has followed this page from start to end. The commands were checked against
> the documentation and against a running PuzzleOS, but no kernel was built, signed or started with them.

## Read this first

- **Nobody updates this kernel for you.** The weekly rebuild copies the kernel you built. Security holes in it stay
  until you build a newer one. See [A new version](#11-a-new-version).
- The rest of the system still updates every week, from your `Containerfile`.
- With Secure Boot you add your own key to the computer. Whoever gets the private half can sign a kernel that your
  computer then starts.
- Going back is planned before you start: [step 1](#1-keep-a-way-back), [step 10](#10-going-back).

## What you need

- A system made with [Install manual](install-manual.md), started and working. Do this there, not on the stick.
- Mains power and a night.
- Free space in `/var/lib/containers`. The 40 GB minimum disk of the manual installation is not enough.

| What | Size or time | Where the number comes from |
|---|---|---|
| Source download | 150 to 163 MB | measured: size of the 6.12, 6.18 and 7.3 files on kernel.org |
| Unpacked source | about 2 GB | estimate, not measured |
| Free space for the build | 50 GB | estimate, not measured; with debug information much more |
| Fedora's kernel folder | 426 MB, 239 MB of it initramfs | measured on PuzzleOS 45 |
| Modules in Fedora's configuration | about 4900 | counted in the configuration of 7.3.9 |
| Compile time, 4 cores | several hours, maybe a night | estimate, not measured |
| Memory | 1.5 to 2 GB for each compile job | rule of thumb, not measured |

## 1. Keep a way back

The system keeps the version that runs and the one before it. After two rebuilds with your kernel, both have your
kernel, and Fedora's is gone. *Pinning* a version tells the system never to delete it.

```
sudo ostree admin pin booted
sudo ostree admin status
```

`booted` means the version that runs now, which has Fedora's kernel. `status` lists the versions and marks the pinned
one. Do this now, while Fedora's kernel runs. Not tested together with `bootc`.

## 2. Choose a version

```
curl -s https://www.kernel.org/releases.json | jq -r '.releases[] | "\(.moniker) \(.version) \(.iseol)"'
uname -r
```

The first command lists what kernel.org maintains: the kind, the version, and `true` if it is at its end of life. The
second shows what you run. The page [kernel.org/category/releases.html](https://www.kernel.org/category/releases.html)
explains the kinds and lists the *longterm* series with the date each one ends.

- **mainline** is the newest release. **stable** gets fixes for a few months, then you must move to the next one.
- **longterm** gets fixes for years. Take a longterm series: you build by hand, so every forced move costs a night.
- The list may call a series `stable` that the page already names as longterm. The page decides.
- Take **6.12 or newer**. This system mounts its root with mount options that 6.6 does not have (`lowerdir+`,
  `datadir+`), and opens its file system image without a loop device, which needs 6.12.
- The closer the series is to the one you run, the better Fedora's configuration fits it.

Below, `VERSION` is the full number you chose, like `6.18.0`, and `vX.x` is its first number (`v6.x`, `v7.x`).

## 3. Get the source and check it

Work as your own user, in a folder of your own.

```
mkdir -p ~/kernel-source
cd ~/kernel-source
curl -LO https://cdn.kernel.org/pub/linux/kernel/vX.x/linux-VERSION.tar.xz
curl -LO https://cdn.kernel.org/pub/linux/kernel/vX.x/linux-VERSION.tar.sign
```

`.tar.xz` is the source, compressed. `.tar.sign` is a signature. It is **over the `.tar`, not over the `.xz`**: one
signature serves every way of compressing the same release. So you unpack first and check the result. Do nothing else
with the file until the check passes.

### The keys

```
gpg --locate-keys torvalds@kernel.org gregkh@kernel.org sashal@kernel.org
gpg --fingerprint torvalds@kernel.org gregkh@kernel.org sashal@kernel.org
```

`--locate-keys` asks kernel.org's key directory over an encrypted, certificate-checked connection. A key that arrived
is not yet a key you trust: compare the *fingerprint*, all 40 characters. Open
[kernel.org/category/signatures.html](https://www.kernel.org/category/signatures.html) in a browser and compare there.
As a second place, this is what that page said when this handbook was written:

| Who | Signs | Fingerprint |
|---|---|---|
| Linus Torvalds | mainline | `ABAF 11C6 5A29 70B1 30AB E3C4 79BE 3E43 0041 1886` |
| Greg Kroah-Hartman | stable and longterm | `647F 2865 4894 E3BD 4571 99BE 38DB BDC8 6092 693E` |
| Sasha Levin | stable and longterm | `E27E 5D8A 3403 A2EF 6687 3BBC DEA6 6FF7 9777 2CDC` |

### The check

```
unxz linux-VERSION.tar.xz
gpg --verify linux-VERSION.tar.sign linux-VERSION.tar
```

Look for two things: `Good signature`, and a `Primary key fingerprint` that is one of those above. `gpg` also warns
that the key is not certified. That means you have not marked it as trusted in `gpg`: your comparison is the trust.
`BAD signature` or another fingerprint means stop, delete the files and download again.

## 4. The configuration

Everything from here is in one folder that belongs to root. It is not `/etc/puzzle/hand`: that folder is copied into
every system image.

```
sudo mkdir /var/lib/containers/kernel
sudo cp ~/kernel-source/linux-VERSION.tar /var/lib/containers/kernel/
```

### The build tools

You compile inside containers, so no compiler and no source lands in the system you run. Write
`/var/lib/containers/kernel/Containerfile.kernel` with an editor (`sudo nano ...`). It has four stages. The first one
holds the tools and the source:

```
FROM ghcr.io/ublue-os/base-main:latest AS tools
```

The same base your system trusts already, so your signature policy accepts it.

```
RUN dnf5 install -y gcc make flex bison bc gawk diffutils findutils kmod hostname cpio rsync tar xz zstd
RUN dnf5 install -y openssl openssl-devel elfutils-libelf-devel ncurses-devel perl-interpreter python3 sbsigntools
```

The compiler and helpers the kernel build asks for, the headers it builds its own tools with, `ncurses-devel` for the
configuration menu and `sbsigntools` for signing.

```
ARG VERSION
ADD linux-$VERSION.tar /src/
WORKDIR /src/linux-$VERSION
```

`ARG` takes the version from the command line. `ADD` unpacks your checked `.tar`. `WORKDIR` is where the next commands
run. Build just this stage:

```
cd /var/lib/containers/kernel
sudo podman build --target tools --build-arg VERSION=VERSION -t localhost/kernel-tools -f Containerfile.kernel .
```

### A starting point

A kernel has thousands of options. You do not answer them all: you start from a file and change it.

**Fedora's configuration** (recommended): everything this computer and the next one need. Large and slow to build.

```
sudo cp /usr/lib/modules/$(uname -r)/config /var/lib/containers/kernel/config
```

**A small one**: keeps only the drivers that are loaded now. Plug in every device you own first (USB sticks, printer,
headset), or its driver is missing later. Copy Fedora's file as above, and also save the list of loaded modules:

```
lsmod | sudo tee /var/lib/containers/kernel/lsmod.txt
```

### Change it

```
sudo podman run --rm -it --security-opt label=disable -v /var/lib/containers/kernel:/k localhost/kernel-tools
```

You are in the source folder, in a container that disappears when you leave. `-v` shows your folder there as `/k`.

```
cp /k/config .config
make olddefconfig
```

`olddefconfig` adapts the file to this version: options it does not know are dropped, new ones get their default. Run
this only for the small configuration:

```
make localmodconfig LSMOD=/k/lsmod.txt
```

Then the menu. `/` searches for an option, `?` explains it, the space bar changes it.

```
make menuconfig
```

Change at least these:

- `LOCALVERSION` (General setup): `-own1`. It becomes part of the version name, so yours is never confused with
  another kernel. Count up each time you build the same version again.
- Kernel default lockdown mode (Security options): **Integrity**. Fedora's kernel locks itself down when Secure Boot is
  on. That is a Fedora change which the kernel.org source does not have, so without this line your kernel does not.
- Debug information (Kernel hacking, compile-time checks): **Disable debug information**. It saves most of the disk
  space and much memory. The price: no BTF, so tools that need it, such as some BPF programs, do not work.

Now check that the options this system cannot start without are still there. Each one and its reason is in
[the table](ref-kernel-by-hand.md#options-the-system-needs). This shows most of them:

```
grep -E '^CONFIG_(BTRFS_FS|DM_CRYPT|EROFS_FS|OVERLAY_FS|SECURITY_SELINUX|BLK_DEV_NVME)=' .config
```

`=y` is built into the kernel, `=m` is a module (a file loaded when needed), both work. A missing line means off.
Save the result and leave:

```
cp .config /k/config
exit
```

## 5. Your signing key

Secure Boot starts only what is signed by a key the computer knows. Your kernel needs your key. The private half:

- stays in `/var/roothome/kernel-key` (on your encrypted disk, readable by root) or on a USB stick in a drawer;
- **never** goes into an image, a `Containerfile` folder, a git repository or a cloud folder. An image has layers: a
  file deleted in a later step is still inside, and everyone who gets the image can read it.

```
sudo mkdir -m 700 /var/roothome/kernel-key
sudo openssl req -new -x509 -newkey rsa:2048 -noenc -days 3650 -subj "/CN=puzzlebox kernel key/" \
  -addext "extendedKeyUsage=codeSigning" \
  -keyout /var/roothome/kernel-key/MOK.key -out /var/roothome/kernel-key/MOK.pem
```

`req -new -x509` makes a key and a certificate that signs itself. `rsa:2048` is the usual kind and length for Secure
Boot. `-noenc` leaves the key without a passphrase, because the build cannot ask you for one: protect the file
instead. `-days` is how long the certificate says it is valid. `extendedKeyUsage=codeSigning` says what it is for.
`MOK.key` is the private key, `MOK.pem` the public certificate. MOK means *machine owner key*.

Make a second copy of the certificate in the binary form that step 8 needs, and give the build the public one:

```
sudo openssl x509 -in /var/roothome/kernel-key/MOK.pem -outform DER -out /var/roothome/kernel-key/MOK.der
sudo cp /var/roothome/kernel-key/MOK.pem /var/lib/containers/kernel/
```

## 6. Build and sign

Add three more stages to `Containerfile.kernel`, below the first one.

### Compile

```
FROM tools AS build
COPY config .config
RUN make olddefconfig
ARG JOBS=2
```

`JOBS` is how many files compile at once. Use the number of cores, but no more than your memory in GB divided by two.
With 4 cores and 8 GB that is 3 or 4. The next instruction is one long `RUN`:

```
RUN make -j"$JOBS" && \
    make modules_install INSTALL_MOD_PATH=/out/usr INSTALL_MOD_STRIP=1 && \
    K=$(make -s kernelrelease) && M=/out/usr/lib/modules/$K && \
    install -m 0644 arch/x86/boot/bzImage $M/vmlinuz && \
    install -m 0644 .config $M/config && \
    install -m 0644 System.map $M/System.map && \
    rm -f $M/build $M/source certs/signing_key.pem
```

- `make -j` compiles the kernel and the modules.
- `modules_install` puts the modules below `/out/usr/lib/modules`, `INSTALL_MOD_STRIP=1` removes debugging symbols
  before they are signed.
- `kernelrelease` is the full version name. `bzImage` is the kernel itself: an image expects it as `vmlinuz` in the
  folder of its version, with its `config` beside it.
- **Modules** are signed by a second key that the kernel build makes for itself, whose public half is built into this
  kernel. `certs/signing_key.pem` is its private half. It is deleted *in the same instruction*, so it is in no layer.
  Nobody can sign another module for this kernel afterwards, you included.

### Sign the kernel

```
FROM build AS sign
COPY MOK.pem /tmp/MOK.pem
RUN --mount=type=secret,id=mokkey \
    M=/out/usr/lib/modules/$(make -s kernelrelease) && \
    sbsign --key /run/secrets/mokkey --cert /tmp/MOK.pem --output /tmp/vmlinuz $M/vmlinuz && \
    sbverify --cert /tmp/MOK.pem /tmp/vmlinuz && \
    install -m 0644 /tmp/vmlinuz $M/vmlinuz
```

A *build secret* is a file that is visible to one `RUN` and is saved in no layer. `sbsign` adds your signature,
`sbverify` checks it against the certificate. Never use `COPY` for the private key.

### The result

```
FROM scratch
COPY --from=sign /out/ /
```

An empty image with your kernel folder and nothing else. No compiler, no source, no key.

### Run it

```
cd /var/lib/containers/kernel
sudo systemd-inhibit --what=sleep:idle:handle-lid-switch nice -n 19 podman build \
  --build-arg VERSION=VERSION --build-arg JOBS=3 --memory=5g \
  --secret id=mokkey,src=/var/roothome/kernel-key/MOK.key \
  -t localhost/own-kernel:VERSION-own1 -f Containerfile.kernel .
```

`systemd-inhibit` keeps the computer awake, `nice -n 19` lets your other programs go first, `--memory` limits what the
build may take (swap is allowed on top; use about two thirds of your memory). If the compiler is `Killed`, lower
`JOBS`. A build that stops in the compile
step starts that step again from the beginning. `VERSION-own1` is the name you will write down in step 7: put your own
`LOCALVERSION` at the end.

## 7. Into your system

Your system's `Containerfile` now takes the finished kernel from that image. It does not compile: the weekly rebuild
copies the same files. Save the old file first:

```
sudo cp /etc/puzzle/hand/Containerfile /var/lib/containers/kernel/Containerfile.before
sudo nano /etc/puzzle/hand/Containerfile
```

Add this as the **first** line. `localhost/` means an image on this computer: nothing is downloaded. The last `FROM`
of the file stays your system.

```
FROM localhost/own-kernel:VERSION-own1 AS kernel
```

The next lines go **after** every `dnf5` line: a package installed later can bring Fedora's kernel back. First remove
Fedora's. An image holds exactly one kernel.

```
RUN rpm -qa kernel kernel-core 'kernel-modules*' | xargs -r rpm -e --nodeps && rm -rf /usr/lib/modules/*
```

`rpm -e --nodeps` removes the packages even though other packages name them. `dnf5` is not used here: it may refuse to
remove a kernel with the same version as the one that runs. Then yours:

```
COPY --from=kernel /usr/ /usr/
```

Then the *initramfs*, the small system that runs before the disk is open. It has to be made for your kernel.

```
RUN K=$(ls /usr/lib/modules) && depmod -a "$K" && \
    DRACUT_NO_XATTR=1 dracut --force --no-hostonly --reproducible --zstd --add ostree \
    /usr/lib/modules/$K/initramfs.img "$K" && chmod 0600 /usr/lib/modules/$K/initramfs.img
```

- `depmod` writes the index of which module needs which.
- `dracut` makes the initramfs. `--no-hostonly` includes drivers for any computer, not only the one that builds,
  `--add ostree` the part that finds your system inside the disk. The image's own `dracut` settings add the rest.
- `DRACUT_NO_XATTR=1` keeps it from copying file attributes that a container build does not have.

The last line of the file stays the check, which also fails if there are two kernels:

```
RUN bootc container lint
```

### Ask for your key first

```
mokutil --sb-state
sudo mokutil --import /var/roothome/kernel-key/MOK.der
```

`--import` asks twice for a password that you invent now. It is used once, at the next start. MokManager may not know
your keyboard layout, so digits avoid surprises. Nothing is enrolled yet, the key waits:

```
mokutil --list-new
```

Do not restart now. With Secure Boot on, the next command refuses a kernel whose key is neither enrolled nor waiting.

### Build and stage it

```
sudo pzup
```

If the image holds a kernel that is not Fedora's, or more than one, `pzup` checks it before it uses the image:

- only one kernel, with its modules;
- the options [the system needs](ref-kernel-by-hand.md#options-the-system-needs), in its `config` file;
- with Secure Boot on: the kernel is signed, the computer trusts that key or has it waiting, the modules are signed;
- the private key that signed the kernel is not in the image (only unencrypted RSA keys in files ending `.key`, `.pem`,
  `.priv` or `.pk8` are recognised), and no private key is beside the `Containerfile`.

It asks the running computer about Secure Boot, the keys and the disk. A failed check prints a code and the file it is
about; [the table](ref-kernel-by-hand.md#what-is-checked) says what each code means. The image is thrown away and the
running system is unchanged. While your key is only waiting, `pzup` passes and reminds you to confirm it.

The weekly update runs the same checks. If it fails them, you get **no updates** until you fix the cause:
`systemctl status puzzle-up.service` shows it.

## 8. Enroll your key

Restart. Before the boot menu, a blue screen says `Press any key to perform MOK management`. You have 10 seconds; if
you miss them, run `sudo mokutil --import` again. Then:

1. **Enroll MOK**
2. **View key 0**, and see that it is your name
3. **Continue**, then `Enroll the key(s)?` **Yes**
4. Type the password
5. **Reboot**

This step needs you at the keyboard. No program can do it for you, which is its point.

> **Careful:** A kernel that is unsigned, or signed with a key that is not enrolled, does not start while Secure Boot
> is on. The boot loader reports a signature error. Choose the pinned older entry, or see [step 10](#10-going-back).
> With Secure Boot off, any kernel starts and nothing is checked.

If your disk unlocks by itself with the TPM chip, a new key or kernel may make it ask for the passphrase again. Have
the passphrase ready.

## 9. Start and look

```
uname -r
sudo mokutil --test-key /var/roothome/kernel-key/MOK.der
cat /sys/kernel/security/lockdown
modinfo -F signer nvme
journalctl -k -p err
```

`uname -r` shows your version with `-own1`. `--test-key` says whether the certificate is enrolled. In the lockdown
line the word in brackets is the mode: `[integrity]`. `modinfo` names who signed a module (`nvme` is an example, take
one that `lsmod` lists). `journalctl -k -p err` lists what the kernel complained about. Try Wi-Fi, sound, sleep, the
camera: a missing driver only shows when you use the device.

Extra modules that Fedora or Universal Blue build for Fedora's kernel are not in your kernel.

## 10. Going back

**For one start.** Restart. The boot menu is normally hidden; press Esc a few times right after switching on. Choose
the older entry. The pinned one has Fedora's kernel, signed by Fedora.

**The previous version.** `sudo bootc rollback`, then restart. After several rebuilds the previous version also has
your kernel.

An older version has its own `/etc`, with the `Containerfile` of that time. If you stay on it, its weekly update
builds what that file says, so after the pinned entry that is Fedora's kernel again.

**For good**, back to Fedora's kernel: put the saved file back, or delete the lines you added in step 7 and keep
`RUN bootc container lint`.

```
sudo cp /var/lib/containers/kernel/Containerfile.before /etc/puzzle/hand/Containerfile
sudo pzup
```

Restart. If you changed the file in other ways since step 7, edit it instead of copying. The weekly updates bring
Fedora's kernel fixes again. Then the pin can go: `sudo ostree admin status` shows the numbers, counted from 0.

```
sudo ostree admin pin --unpin NUMBER
```

## 11. A new version

Nothing tells you. Look yourself, every week or two, and whenever you read of a kernel hole:

```
curl -s https://www.kernel.org/releases.json | jq -r '.releases[] | "\(.moniker) \(.version) \(.iseol)"'
uname -r
```

If your series has a higher number, build it. If it says `true`, move to another series. Then:

1. [Get and check](#3-get-the-source-and-check-it) the new source. The keys are already there.
2. Build the tools stage with the new `VERSION`, open the container, `cp /k/config .config`, `make listnewconfig` (the
   options that are new), `make olddefconfig`, `cp .config /k/config`.
3. [Build](#run-it) with a new name, `localhost/own-kernel:NEWVERSION-own1`.
4. Change the `FROM localhost/own-kernel:...` line to the new name and run `sudo pzup`.

Change the name every time. `pzup` rebuilds when the `Containerfile` changes; it does not notice that an image with
the same name has new content. Keep the images you might return to; `sudo podman image rm NAME` removes one. The half
finished layers of a build are removed by the weekly clean-up, so the next build compiles everything again.

Your kernel exists only as that local image. If it is deleted (`podman system prune -a`), `pzup` fails until you build
it again. Keep `Containerfile.kernel` and `config` somewhere else as well.

## 12. Take the key out again

First go [back to Fedora's kernel](#10-going-back) and restart: without the key your kernel no longer starts with
Secure Boot on.

```
sudo mokutil --delete /var/roothome/kernel-key/MOK.der
```

Choose a one-time password, restart, press a key at the blue screen, then **Delete MOK**, **Continue**, **Yes**, the
password, **Reboot**. After that:

```
sudo rm -r /var/roothome/kernel-key
```

If you lost `MOK.der`, `sudo mokutil --export` writes the enrolled certificates to files in the current folder.

## Not tested

Everything on this page as a sequence. In particular: that a kernel configured like this compiles with the tools of
Fedora 45, that the initramfs of step 7 starts this system, the checks of `pzup` on a really built image, the
enrollment on real firmware, the lockdown mode, the pinned entry with `bootc`, every number marked as an estimate, and
any computer other than a virtual one. See [the reference](ref-kernel-by-hand.md#what-is-checked) for what the checks
can and cannot notice.
