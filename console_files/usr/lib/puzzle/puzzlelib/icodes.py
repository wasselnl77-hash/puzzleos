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
    Code("I0351", "fstab entry does not resolve", "pzck", "fstab of the new system and blkid"),
    Code("I0360", "put is in the recipe, /var/home is not a subvolume", "pzck", "recipe and fstab of the new system"),
    Code("I0490", "verification stale (seal window elapsed)", "pzseal", "CLOCK_BOOTTIME against /run/puzzle/ck.json"),
    Code("I0491", "no passing verification", "pzseal", "/run/puzzle/ck.json (written by pzck)"),
    Code("I0492", "state changed since verification", "pzseal", "sha256 over the state files named in pzseal(8)"),
    Code("I0495", "target could not be released", "pzseal", "exit status of umount and cryptsetup close"),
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
