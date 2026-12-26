"""Network helpers: are we online, list Wi-Fi networks, connect. Uses NetworkManager (nmcli).
The Wi-Fi password is never put on a command line: it goes into a NetworkManager connection file (mode 0600, in RAM
on the live system) which NetworkManager then loads."""
import os
import socket
import subprocess
import uuid

from .l10n import tr


def is_online():
    if os.environ.get("PUZZLE_FORCE_ONLINE"):
        return True
    try:
        socket.create_connection(("ghcr.io", 443), timeout=5).close()
        return True
    except OSError:
        return False


def _nmcli(*args, timeout=60):
    return subprocess.run(["nmcli"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          universal_newlines=True, timeout=timeout)


def split_terse(line):
    """nmcli -t escapes ':' and '\\' inside fields with a backslash."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur += ch
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def wifi_device():
    r = _nmcli("-t", "-f", "DEVICE,TYPE", "device")
    for line in r.stdout.splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1] == "wifi":
            return f[0]
    return None


def parse_networks(text):
    """Lines of `nmcli -t -f SSID,SIGNAL,SECURITY device wifi list` -> strongest first, no duplicates."""
    best = {}
    for line in text.splitlines():
        f = split_terse(line)
        if len(f) < 3 or not f[0]:
            continue
        ssid, sig, sec = f[0], int(f[1] or 0) if f[1].isdigit() else 0, f[2]
        if ssid not in best or sig > best[ssid]["signal"]:
            best[ssid] = {"ssid": ssid, "signal": sig, "security": sec}
    return sorted(best.values(), key=lambda n: -n["signal"])


def scan():
    dev = wifi_device()
    if not dev:
        return None, []
    _nmcli("device", "wifi", "rescan", "ifname", dev, timeout=20)
    r = _nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", dev, "--rescan", "no")
    return dev, parse_networks(r.stdout)


def keyfile_text(ssid, password, security, dev):
    if "\n" in ssid or "\n" in (password or ""):
        raise ValueError("line break in name or password")
    lines = ["[connection]", "id=puzzle-" + ssid, "uuid=%s" % uuid.uuid4(), "type=wifi", "interface-name=%s" % dev,
             "", "[wifi]", "mode=infrastructure", "ssid=%s" % ssid, ""]
    if security and security not in ("--", ""):
        sae = "SAE" in security and "WPA2" not in security
        lines += ["[wifi-security]", "key-mgmt=%s" % ("sae" if sae else "wpa-psk"), "psk=%s" % password, ""]
    lines += ["[ipv4]", "method=auto", "", "[ipv6]", "method=auto", ""]
    return "\n".join(lines)


def connect(dev, ssid, password, security, directory="/etc/NetworkManager/system-connections"):
    """Returns (ok, message)."""
    name = "puzzle-" + "".join(c if c.isalnum() else "_" for c in ssid)
    path = os.path.join(directory, name + ".nmconnection")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(keyfile_text(ssid, password, security, dev))
    _nmcli("connection", "reload")
    r = _nmcli("connection", "up", "puzzle-" + ssid, timeout=60)
    if r.returncode != 0:
        os.unlink(path)
        _nmcli("connection", "reload")
        return False, tr("Could not connect. Is the password right?")
    return True, tr("Connected.")
