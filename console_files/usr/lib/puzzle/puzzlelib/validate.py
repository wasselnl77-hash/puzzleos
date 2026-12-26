"""Input checks. Everything the user types is checked here before it reaches a command line or a file."""
import re

from .l10n import tr

RESERVED_USERS = {
    "root", "daemon", "bin", "sys", "sync", "games", "man", "lp", "mail", "news", "uucp", "proxy", "nobody",
    "wheel", "adm", "sudo", "polkit", "sshd", "systemd-network", "systemd-resolve", "dbus", "gdm", "sddm",
}
MIN_PASSWORD = 4


class InputError(ValueError):
    """Message is meant to be shown to the user as it is."""


def check_user_name(name):
    if not isinstance(name, str) or not name:
        raise InputError(tr("Please type a user name."))
    if len(name) > 32:
        raise InputError(tr("The user name can have at most 32 characters."))
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*", name):
        raise InputError(tr("Use only small letters a-z, digits, - and _, and start with a letter."))
    if name in RESERVED_USERS:
        raise InputError(tr("'%s' is used by the system. Please pick another name.") % name)
    return name


def check_host_name(name):
    if not isinstance(name, str) or not name:
        raise InputError(tr("Please type a computer name."))
    if len(name) > 63:
        raise InputError(tr("The computer name can have at most 63 characters."))
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", name):
        raise InputError(tr("Use only small letters, digits and -, and do not start or end with -."))
    return name


def check_password(pw):
    if not isinstance(pw, str) or len(pw) < MIN_PASSWORD:
        raise InputError(tr("The password needs at least %d characters.") % MIN_PASSWORD)
    if any(c in pw for c in "\n\r\0"):
        raise InputError(tr("The password cannot contain a line break."))
    return pw


def check_time_zone(tz, known=None):
    if not isinstance(tz, str) or not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+){0,2}", tz) or ".." in tz:
        raise InputError("That is not a valid time zone.")
    if known is not None and tz not in known:
        raise InputError("Unknown time zone.")
    return tz


def check_locale(loc):
    if not isinstance(loc, str) or not re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}\.UTF-8", loc):
        raise InputError("That is not a valid language setting.")
    return loc


def check_keymap(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", name):
        raise InputError("That is not a valid keyboard layout.")
    return name


def check_x11(layout, variant=""):
    if not re.fullmatch(r"[a-z]{2,3}", layout or ""):
        raise InputError("That is not a valid keyboard layout.")
    if variant and not re.fullmatch(r"[a-z0-9_-]{1,30}", variant):
        raise InputError("That is not a valid keyboard variant.")
    return layout, variant


def check_image_ref(ref):
    # registry/path[:tag]; no spaces, no leading dash (it must never be read as an option)
    if not isinstance(ref, str) or not re.fullmatch(r"[a-z0-9][a-zA-Z0-9._/-]*(:[A-Za-z0-9_][A-Za-z0-9._-]{0,127})?", ref):
        raise InputError("That is not a valid image reference.")
    return ref


def check_disk_path(dev):
    if not isinstance(dev, str) or not re.fullmatch(
            r"/dev/(vd[a-z]+|sd[a-z]+|xvd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)", dev):
        raise InputError("%r is not a whole disk this installer is willing to write to." % (dev,))
    return dev
