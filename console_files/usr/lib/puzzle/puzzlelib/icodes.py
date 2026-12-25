"""The diagnostics of the manual installation: ONE catalog for the programs, the man pages and the Markdown copies
(tools/gen-install-docs.py renders the pages from it). Style: docs/PRY-SPEC.md, same renderer shape as pry's."""


class Code:
    def __init__(self, code, title, step, state):
        self.code, self.title, self.step, self.state = code, title, step, state


CODES = {c.code: c for c in [
    Code("I0001", "malformed invocation", "any", "argument vector of the process"),
    Code("I0002", "not running as root", "any", "geteuid(2)"),
    Code("I0010", "no wireless device", "wlctl", "nmcli -t -f DEVICE,TYPE device"),
    Code("I0011", "network not in the scan results", "wlctl", "nmcli -t -f SSID,SIGNAL,SECURITY device wifi list"),
    Code("I0012", "association failed", "wlctl", "nmcli connection up"),
    Code("I0100", "there is no menu", "pzinit", "/run/puzzle/mode"),
    Code("I0101", "there is no recipe to edit", "pzadd, pzrm", "/run/puzzle/mode"),
    Code("I0102", "nothing builds for you", "pzmk", "/run/puzzle/mode"),
    Code("I0103", "nothing is written for you", "pzdd", "/run/puzzle/mode"),
    Code("I0105", "nothing enters it for you", "pzroot", "/run/puzzle/mode"),
    Code("I0107", "nothing writes the command line for you", "pzarg", "/run/puzzle/mode"),
    Code("I0108", "nothing associates for you", "wlctl", "/run/puzzle/mode"),
    Code("I0109", "this is not the console", "puzzle install manual", "/etc/puzzle/live"),
    Code("I0110", "the console could not change mode", "puzzle install", "the signature policy of the console and systemctl"),
    Code("I0104", "trust anchor not established", "pzkey",
         "the key file named by the sigstoreSigned rule of the new system's policy.json, and /run/puzzle/key.json"),
    Code("I0106", "signing key of the console differs from the key of the new system", "pzkey",
         "/etc/pki/containers/puzzleos.pub of the console and of the new system"),
    Code("I0111", "target is not a mount point", "pzdd, pzroot, pzarg, pzck, pzseal", "findmnt -M TARGET"),
    Code("I0112", "no built image", "pzdd", "/var/lib/puzzle/state.json and podman image exists"),
    Code("I0113", "recipe changed since the build", "pzdd", "sha256 of /etc/puzzle/recipe against state.json"),
    Code("I0118", "build storage is not on a disk file system", "pzmk, pzdd", "findmnt -M /var/lib/containers"),
    Code("I0119", "build storage and target are on different file systems", "pzdd", "findmnt -M /var/lib/containers and TARGET"),
    Code("I0121", "root file system of the target is not btrfs", "pzdd", "findmnt -M TARGET"),
    Code("I0122", "/boot of the target is not a separate ext4 file system", "pzdd", "findmnt -M TARGET/boot"),
    Code("I0123", "/boot/efi of the target is not a FAT file system", "pzdd", "findmnt -M TARGET/boot/efi"),
    Code("I0124", "target is not empty", "pzdd", "directory listing of TARGET"),
    Code("I0125", "the EFI partition of the target cannot be used", "pzdd", "listing of TARGET/boot/efi/EFI and lsblk"),
    Code("I0126", "the console was not started in UEFI mode", "pzdd", "directory /sys/firmware/efi"),
    Code("I0130", "bootc install failed", "pzdd", "exit status of podman run ... bootc install to-filesystem"),
    Code("I0140", "no deployment found at the target", "pzroot, pzarg, pzck", "TARGET/ostree/deploy/default/deploy/*.0"),
    Code("I0151", "recipe of the new system differs from the recipe that was built", "pzck",
         "sha256 of TARGET deployment /etc/puzzle/recipe against /var/lib/puzzle/state.json"),
    Code("I0217", "kernel command line does not resolve a root", "pzarg, pzck",
         "the options line of the boot entry, blkid, findmnt -M TARGET, cryptsetup status"),
    Code("I0223", "no bootable entry references the deployed kernel", "pzck",
         "TARGET/boot/loader/entries/*.conf and the files they name"),
    Code("I0226", "no firmware boot entry loads the boot loader", "pzck", "efibootmgr -v and TARGET/boot/efi"),
    Code("I0331", "no principal can elevate", "pzck", "passwd, shadow, group and sudoers of the new system"),
    Code("I0332", "no account has a usable password", "pzck", "passwd and shadow of the new system"),
    Code("I0333", "no ordinary account can log in", "pzck", "passwd and shadow of the new system, its shells and home folders"),
    Code("I0351", "fstab entry does not resolve", "pzck", "fstab of the new system, blkid and btrfs subvolume list"),
    Code("I0352", "the image store is not mounted in the new system", "pzck", "fstab of the new system and findmnt -M /var/lib/containers"),
    Code("I0354", "crypttab does not describe the encrypted root", "pzck", "crypttab of the new system, cryptsetup status and blkid"),
    Code("I0360", "put is installed, /var/home is not a subvolume", "pzck", "recipe or enabled timers, and fstab of the new system"),
    Code("I0490", "verification stale (seal window elapsed)", "pzseal", "CLOCK_BOOTTIME against /run/puzzle/ck.json"),
    Code("I0491", "no passing verification", "pzseal", "/run/puzzle/ck.json (written by pzck)"),
    Code("I0492", "state changed since verification", "pzseal", "sha256 over the state files named in pzseal(8)"),
    Code("I0495", "target could not be released", "pzseal", "exit status of umount and cryptsetup close"),
    Code("I0501", "the Containerfile is not in the new system", "pzck", "/etc/puzzle/hand/Containerfile of the new system"),
    Code("I0502", "another account could rewrite the Containerfile", "pzck", "owner and mode of /etc/puzzle and all below hand/"),
    Code("I0503", "the Containerfile copies files that are not beside it", "pzck", "COPY and ADD of the kept Containerfile"),
    Code("I0504", "an image of the Containerfile cannot be named", "pzck", "FROM, COPY --from and ARG of the kept Containerfile"),
    Code("I0511", "an image was pulled without a signature rule", "pzck",
         "policy.json of the console, podman images and FROM of the Containerfile"),
    Code("I0512", "the new system would accept an unsigned image", "pzck", "policy.json of the new system and the Containerfile"),
    Code("I0513", "a signature rule names no public key", "pzck", "the key files that policy.json names"),
    Code("I0514", "the new system does not know where signatures are", "pzck", "/etc/containers/registries.d of the new system"),
    Code("I0515", "the new system rejects its own image store", "pzck", "transports.containers-storage of its policy.json"),
    Code("I0521", "the new system does not follow the image it was built from", "pzck", "the .origin file of the deployment"),
    Code("I0522", "the image is not a bootable bootc image", "pzck", "/usr of the deployment"),
    Code("I0523", "the new system cannot rebuild itself", "pzck", "pzup, puzzle-up.service and puzzle-up.timer of the new system"),
    Code("I0524", "the login screen starts a program that is not there", "pzck", "/etc/greetd of the new system"),
    Code("I0530", "files of the new system carry wrong SELinux labels", "pzck", "setfiles -n -v with the policy of the new system"),
    Code("I0601", "the image holds more than one kernel", "pzck", "the directories in /usr/lib/modules of the new system"),
    Code("I0602", "a kernel is without its modules", "pzck", "modules.dep and the files it lists"),
    Code("I0603", "the kernel was built without something this system starts with", "pzck", "the config beside a kernel of your own"),
    Code("I0604", "the kernel is not signed and Secure Boot is on", "pzck", "the vmlinuz file and the SecureBoot variable of the firmware"),
    Code("I0605", "this computer does not trust the signature of the kernel", "pzck", "the vmlinuz file, MokListRT, MokNew and db"),
    Code("I0606", "modules of the kernel are not signed and Secure Boot is on", "pzck", "the end of a sample of module files"),
    Code("I0607", "a private signing key is inside the image", "pzck", "key files of the new system and the signature of its kernel"),
]}


class Diag(Exception):
    """snippet = [(line, mark, label)]: the mark (a substring of line) gets the carets."""

    def __init__(self, code, title=None, loc=None, snippet=(), notes=()):
        Exception.__init__(self, code)
        self.code = code
        self.title = title or CODES[code].title
        self.loc, self.snippet, self.notes = loc, list(snippet), list(notes)


def render(prog, d, fatal=True):
    out = ["%s: error[%s]: %s" % (prog, d.code, d.title)]
    if d.loc:
        out.append("  --> " + d.loc)
    if d.snippet or d.notes:
        out.append("   |")
    for line, mark, label in d.snippet:
        out.append("   | " + line)
        i = line.find(mark) if mark else -1
        if i >= 0:
            out.append("   | " + " " * i + "^" * len(mark) + (" " + label if label else ""))
        out.append("   |")
    for n in d.notes:
        out.append("   = note: " + n)
    if fatal:
        out.append("error: aborting (%s is fatal)" % d.code)
    return "\n".join(out) + "\n"


def message(code, text):
    """A one line diagnostic for code that has no room for a snippet: error[I0118]: text"""
    return "error[%s]: %s" % (code, text)
