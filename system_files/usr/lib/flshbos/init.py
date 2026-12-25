#!/usr/bin/python3 -I
"""Process 1 of the spare piece. It loads drivers, unlocks and mounts read-only, asks for a name and password and only
then starts flsh. Whatever goes wrong: ask again, or restart. Never a shell. SPDX-License-Identifier: Apache-2.0"""
import ctypes
import fcntl
import getpass
import json
import os
import signal
import sys
import termios
import time
import traceback

sys.path.insert(0, "/usr/lib/flshbos")
import auth  # noqa: E402
import disk  # noqa: E402

RUN = "/run/flshbos"
TRIES = 5
FIXED = ("usbhid", "hid_generic", "xhci_pci", "ehci_pci", "ohci_pci", "uhci_hcd", "usb_storage", "uas", "ahci", "nvme",
         "vmd", "sd_mod", "sdhci_pci", "sdhci_acpi", "mmc_block", "virtio_pci", "virtio_blk", "virtio_scsi", "dm_crypt",
         "btrfs", "ext4", "vfat", "nls_cp437", "nls_iso8859_1", "i2c_hid_acpi", "intel_lpss_pci")
WHY = ("it started by itself: the new version did not start twice, and the previous one did not either.\n"
       "nothing was changed. restart from here to try puzzleos again,\n"
       "or press Esc at startup and pick it in the menu.")
PRESS = "press a key to go on. switched off without one, the computer tries puzzleos again first."


def write(path, text, mode=0o644):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, mode)


def basics():
    for kind, where, opts in (("proc", "/proc", "nosuid,nodev,noexec"), ("sysfs", "/sys", "nosuid,nodev,noexec"),
                              ("devtmpfs", "/dev", "nosuid,mode=0755"), ("tmpfs", "/run", "nosuid,nodev,mode=0755"),
                              ("tmpfs", "/tmp", "nosuid,nodev,mode=1777,size=64m")):
        os.makedirs(where, exist_ok=True)
        if not os.path.ismount(where):
            disk.run(["/usr/bin/mount", "-t", kind, "-o", opts, kind, where])
    if os.path.isdir("/sys/firmware/efi/efivars"):
        disk.run(["/usr/bin/mount", "-t", "efivarfs", "-o", "ro,nosuid,nodev,noexec", "efivarfs",
                  "/sys/firmware/efi/efivars"])
    os.makedirs(RUN, mode=0o700, exist_ok=True)
    for name, value in (("kernel/sysrq", "0"), ("kernel/printk", "1 4 1 3"), ("kernel/dmesg_restrict", "1"),
                        ("fs/suid_dumpable", "0"), ("kernel/ctrl-alt-del", "0"),
                        ("dev/tty/legacy_tiocsti", "0")):
        try:
            write("/proc/sys/" + name, value)
        except OSError:
            pass


def coldplug(run=disk.run, top="/sys/devices", rounds=10, pause=1.0):
    run(["/usr/bin/modprobe", "-a", "-q"] + list(FIXED))
    seen = set()
    for i in range(rounds):
        found = set()
        for dp, _, files in os.walk(top):
            if "modalias" in files:
                try:
                    with open(dp + "/modalias", encoding="ascii", errors="replace") as f:
                        found.add(f.read().strip())
                except OSError:
                    pass
        new = sorted(a for a in found - seen if a and not a.startswith("-"))
        if new:
            run(["/usr/bin/modprobe", "-a", "-b", "-q", "--"] + new)
        elif i >= 3:
            return
        seen |= found
        time.sleep(pause)


def console_path(active="/sys/class/tty/console/active", screen="/sys/class/graphics/fb0"):
    """The screen, if there is one: a serial console= word of the installed system must not hide the spare piece."""
    try:
        with open(active, encoding="ascii") as f:
            names = f.read().split()
    except OSError:
        names = []
    if not names or "tty0" in names or os.path.exists(screen):
        return "/dev/tty1"
    return "/dev/" + names[-1]


def keyboard(name, console=None, run=disk.run):
    tail = ["-C", console] if console else []
    return run(["/usr/bin/loadkeys"] + tail + ["-u", name])[0] == 0


def ask(prompt, hidden=False):
    """A line, or "" for Enter, Ctrl+D and Ctrl+C. There is nothing to break out to."""
    try:
        return (getpass.getpass(prompt) if hidden else input(prompt)).strip("\r\n")
    except (EOFError, KeyboardInterrupt, UnicodeError):
        print()
        return ""


def power(how):
    os.sync()
    for p in ("/mnt/var/home", "/mnt/var", "/mnt/sysroot/boot", "/mnt/sysroot"):
        disk.run(["/usr/bin/umount", "-l", p])
    os.sync()
    ctypes.CDLL(None).reboot(0x4321fedc if how == "poweroff" else 0x01234567)
    time.sleep(60)


def choices(console, state, extra=()):
    """What is possible without a password: keyboard, try again, restart, power off. state: {"keymap": name}"""
    print("  k  change the keyboard layout (now: %s)" % state["keymap"])
    for key, text in extra:
        print("  %s  %s" % (key, text))
    print("  r  restart\n  p  power off\n  Enter  go on")
    a = ask("  choose: ").strip().lower()
    if a == "r":
        power("reboot")
    elif a == "p":
        power("poweroff")
    elif a == "k":
        name = ask("  layout, for example de, de-nodeadkeys, us, uk, fr: ").strip()
        if name and not name.startswith("-") and keyboard(name, console):
            state["keymap"] = name
        elif name:
            print("  I do not know that layout.")
    return a


def open_screen(want, console, state, devices=disk.devices, unlock=disk.unlock, opener=disk.open_system, ask=ask,
                menu=choices):
    skipped, known = set(), ""
    while True:
        devs = devices()
        locked = [d for d in disk.locked(devs) if d["UUID"] not in skipped]
        if locked:
            dev = locked[0]
            if known and unlock(dev, known):
                continue
            print("  Disk %s is encrypted. Keyboard: %s." % (dev.get("DEVNAME", ""), state["keymap"]))
            pw = ask("  Disk passphrase (just Enter for choices): ", True)
            if not pw:
                if menu(console, state, (("s", "skip this disk"),)) == "s":
                    skipped.add(dev["UUID"])
            elif unlock(dev, pw):
                known = pw
            else:
                print("  That did not open it. Wrong passphrase, or wrong keyboard layout?")
            continue
        try:
            return opener(want, devs)
        except (disk.Error, OSError) as ex:  # a damaged disk: say so and wait, do not spin
            print("  %s" % ex)
            skipped.clear()
            menu(console, state)


def failures(add=0, path=RUN + "/failures"):
    try:
        with open(path, encoding="ascii") as f:
            n = int(f.read())
    except (OSError, ValueError):
        n = 0
    if add:
        write(path, str(n + add), 0o600)
    return n + add


def login(lay, console, state, ask=ask, check=auth.check, menu=choices, count=failures, restart=power,
          wait=time.sleep):
    """Returns the account only for a right password. Five wrong ones restart the computer."""
    while True:
        if count() >= TRIES:
            print("  Too many wrong tries. Restarting.")
            wait(10)
            restart("reboot")
            return None
        name = ask("  Name (just Enter for choices): ").strip()
        if not name:
            menu(console, state)
            continue
        password = ask("  Password: ", True)
        count(1)
        who = check(lay.accounts + "/etc", lay.accounts + "/usr/lib", name, password)
        if who:
            count(-1)  # this try only: an own account must not buy more guesses at another
            return who
        wait(2)
        print("  Wrong name or password.\n")


def accounts_file(who, etc="/etc"):
    name, uid, gid = who[:3]
    write(etc + "/passwd", "root:x:0:0:root:/root:/usr/bin/flsh\n%s:x:%d:%d::/tmp/home-%d:/usr/bin/flsh\n"
          % (name, uid, gid, uid))
    write(etc + "/group", "root:x:0:\n%s:x:%d:\n" % (name, gid))


def clear(run=disk.run, top="/tmp"):
    """The one folder a logged-in person can write to is new for each login. Detached, never deleted file by file:
    what a root shell mounted in there stays untouched."""
    run(["/usr/bin/umount", "-l", top])
    run(["/usr/bin/mount", "-t", "tmpfs", "-o", "nosuid,nodev,mode=1777,size=64m", "tmpfs", top])


def fresh_home(path, uid, gid):
    """A new, empty folder. It fails if anything is there already: never one somebody else put there."""
    os.mkdir(path, 0o700)
    os.chown(path, uid, gid, follow_symlinks=False)


def start_shell(who, lay, serial, execute=os.execve):
    name, uid, gid, home, _ = who
    write(RUN + "/session.json", json.dumps({"name": name, "uid": uid, "gid": gid, "home": home}), 0o600)
    accounts_file(who)
    mine = "/tmp/home-%d" % uid
    fresh_home(mine, uid, gid)
    try:
        real = disk.real_home(lay, home)
    except disk.Error:
        real = mine
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
    if os.getuid() == 0 or os.geteuid() == 0:
        raise disk.Error("that would have been a root shell")
    os.chdir(mine)
    execute("/usr/bin/flsh", ["flsh", "-i"], {"PATH": "/usr/bin", "HOME": mine, "USER": name, "SPARE_HOME": real,
                                             "LC_ALL": "C.UTF-8",
                                             "TERM": "vt100" if serial else "linux"})


def layout():
    try:
        with open(RUN + "/layout.json", encoding="utf-8") as f:
            return disk.Layout(**json.load(f))
    except (OSError, ValueError):
        return None


def clock(lay, target="/etc/localtime"):
    """The installed system's time zone, so that the times in the list are the person's."""
    try:
        with open(disk.inside(lay.deploy, "etc/localtime"), "rb") as f:
            data = f.read(1 << 20)
        with open(target, "wb") as f:
            f.write(data)
    except (OSError, disk.Error):
        pass


def session(console, want):
    """One login, in a process of its own that owns the console."""
    os.setsid()
    fd = os.open(console, os.O_RDWR)
    fcntl.ioctl(fd, termios.TIOCSCTTY, 1)
    for n in (0, 1, 2):
        os.dup2(fd, n)
    if fd > 2:
        os.close(fd)
    termios.tcflush(0, termios.TCIFLUSH)  # nothing typed ahead by whoever was here before
    signal.signal(signal.SIGINT, signal.default_int_handler)
    for sig in (signal.SIGQUIT, signal.SIGTSTP, signal.SIGTTOU):
        signal.signal(sig, signal.SIG_IGN)
    virtual = console.startswith("/dev/tty") and not console.startswith("/dev/ttyS")
    state = {"keymap": want.get("keymap", "us")}
    if not keyboard(state["keymap"], console if virtual else None):
        state["keymap"] = "us"
    lay = layout()
    if not lay:
        lay = open_screen(want, console if virtual else None, state)
        write(RUN + "/layout.json", json.dumps(lay.dump()), 0o600)
    if lay.frozen:
        print("  PuzzleOS is asleep on the disk (hibernated). I only read. Start it once and shut it down properly.")
    elif lay.damaged:
        print("  I only read: %s." % lay.damaged)
    if lay.accounts != lay.deploy:
        print("  The default version has no passwords: those of an older version count here.")
    clock(lay)
    who = login(lay, console if virtual else None, state)
    if who:
        for sig in (signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP, signal.SIGTTOU):
            signal.signal(sig, signal.SIG_DFL)
        print()
        start_shell(who, lay, not virtual)


def why(want, run=disk.run, devs=None, where="/mnt/boot"):
    """The boot partition is not encrypted: say why we started before asking for anything. Returns (text, unconfirmed):
    unconfirmed while GRUB's "spare-try" stands, which only a key press here turns into "spare"."""
    dev = disk.find_boot(disk.devices() if devs is None else devs, want.get("boot"), where, True, run)
    if not dev:
        return "", False
    rc, out = run(["/usr/bin/grub2-editenv", where + "/grub2/grubenv", "list"])
    words = out.splitlines() if rc == 0 else []
    disk.umount(where, run)
    new = "unstick_try=spare-try" in words
    return WHY if new or "unstick_try=spare" in words else "", new


def any_key(console):
    """Waits for one key, pressed from now on, and takes it."""
    fd = os.open(console, os.O_RDWR | os.O_NOCTTY)
    try:
        old, raw = termios.tcgetattr(fd), termios.tcgetattr(fd)
        raw[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
        raw[6][termios.VMIN], raw[6][termios.VTIME] = 1, 0
        termios.tcsetattr(fd, termios.TCSAFLUSH, raw)
        os.read(fd, 1)
        time.sleep(0.2)
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)  # the rest of an arrow or F key goes too
    finally:
        os.close(fd)


def confirm(want, run=disk.run, devs=None, where="/mnt/boot"):
    """Somebody pressed a key here, so screen and keyboard work: from now on the spare piece stays the default."""
    dev = disk.find_boot(disk.devices() if devs is None else devs, want.get("boot"), where, True, run)
    if not dev:
        return
    disk.umount(where, run)
    try:
        disk.mount(dev["DEVNAME"], where, "rw," + disk.SAFE, run)
        rc, out = run(["/usr/bin/grub2-editenv", where + "/grub2/grubenv", "set", "unstick_try=spare"])
        if rc != 0:
            print("  could not write to the boot menu: %s" % out.strip()[:120])
        os.sync()
        disk.umount(where, run)
    except disk.Error as ex:
        print("  %s" % ex)


def main():
    os.environ.clear()
    # no udev runs here: device-mapper has to make its own nodes
    os.environ.update({"PATH": "/usr/bin", "LC_ALL": "C.UTF-8", "TERM": "linux", "DM_DISABLE_UDEV": "1"})
    os.umask(0o022)
    basics()
    print("\n  the spare piece\n")
    coldplug()
    console = console_path()
    disk.run(["/usr/bin/setfont", "-C", console, "eurlatgr"])
    with open("/proc/cmdline", encoding="utf-8", errors="replace") as f:
        want = disk.params(f.read())
    try:
        with open("/etc/flshbos-version", encoding="utf-8") as f:
            greeting = "  the spare piece, %s\n" % f.read().strip()
    except OSError:
        greeting = ""
    text, unconfirmed = why(want)
    greeting += "".join("  %s\n" % line for line in text.splitlines())
    if unconfirmed:
        with open(console, "w", encoding="utf-8") as tty:
            tty.write("\n" + greeting + "\n  " + PRESS + "\n")
        any_key(console)
        confirm(want)
    while True:
        with open(console, "w", encoding="utf-8") as tty:
            tty.write("\n" + greeting + "\n")
        pid = os.fork()
        if pid == 0:
            try:
                session(console, want)
            except BaseException:  # noqa: nothing may fall through to anywhere
                traceback.print_exc(limit=2)
            os._exit(1)
        while os.wait()[0] != pid:
            pass
        try:
            os.kill(-1, signal.SIGKILL)  # nobody's background job reads the next person's password
        except ProcessLookupError:
            pass
        time.sleep(0.2)
        clear()
        lay = layout()
        if lay:
            for p in (lay.home, lay.var, lay.sysroot + "/boot", lay.sysroot):
                disk.run(["/usr/bin/mount", "-o", "remount,bind,ro" if p in lay.bound else "remount,ro", p])
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except BaseException:  # noqa
        traceback.print_exc()
        print("\n  the spare piece broke. restarting in 20 seconds.")
        time.sleep(20)
        power("reboot")
