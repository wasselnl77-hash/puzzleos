#!/usr/bin/env python3
"""puzzle-quick on a pretend desktop, with made-up sound, Wi-Fi, battery and power commands. SPDX-License-Identifier: Apache-2.0
python3 tests/quick/test_quick.py [PUZZLE-QUICK [FOLDER FOR PICTURES]]   without an argument it is built with $COAL (or coal)"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from desktop import Desktop  # noqa: E402

FAKE = r'''#!/bin/sh
D=$(dirname "$0"); n=$(basename "$0"); echo "$n $*" >> "$D/log"
case "$n $1" in
"wpctl get-volume") cat "$D/volume" ;;
"wpctl set-volume") echo "Volume: $(echo "$3" | sed 's/%//; s/^\(.\)$/0\1/; s/^\(..\)$/0.\1/; s/^100$/1.00/')" > "$D/volume" ;;
"wpctl set-mute") v=$(cut -d' ' -f1,2 "$D/volume"); [ "$3" = 1 ] && v="$v [MUTED]"; echo "$v" > "$D/volume" ;;
"nmcli radio") [ -n "$3" ] && { [ "$3" = on ] && echo enabled > "$D/radio" || echo disabled > "$D/radio"; } || cat "$D/radio" ;;
"nmcli -t") case "$3" in TYPE,NAME) cat "$D/known" ;; *) cat "$D/nets" ;; esac ;;
"nmcli --wait") sleep .3; [ "$6" = Broken ] || echo "Device 'wlan0' successfully activated with 'x'." ;;
esac
'''
bad = 0


def check(name, ok, more=""):
    global bad
    bad += not ok
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, "" if ok else more))


tmp = tempfile.mkdtemp(prefix="quick-")
prog = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tmp, "puzzle-quick")
shots = sys.argv[2] if len(sys.argv) > 2 else None
if len(sys.argv) < 2:
    subprocess.run([os.environ.get("COAL", "coal"), "build", os.path.join(HERE, "../../build_files/coal/quick.coal"), "-o", prog, "--own", "--any"], check=True)
b, root = os.path.join(tmp, "bin"), os.path.join(tmp, "root")
os.makedirs(b)
for n in ("wpctl", "nmcli", "busctl", "kitty", "systemctl", "loginctl", "swaylock"):
    with open(os.path.join(b, n), "w") as f:
        f.write(FAKE)
    os.chmod(os.path.join(b, n), 0o755)


def put(path, text):
    path = os.path.join(tmp, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


put("bin/volume", "Volume: 0.45\n")
put("bin/radio", "enabled\n")
put("bin/known", "802-11-wireless:Home\n802-11-wireless:Broken\n802-3-ethernet:Wired\n")
put("bin/nets", "*:87:WPA2:Home\n :72:WPA2:Broken\n :60::Café\\: free\n :44:WPA2 WPA3:A very long name of a network!\n :30:WPA2:Neighbour\n :12:WPA2:Attic\n :9:WPA2:Cellar\n")
put("root/sys/class/backlight/intel/max_brightness", "400\n")
put("root/sys/class/backlight/intel/brightness", "200\n")
put("root/sys/class/power_supply/BAT0/capacity", "83\n")
put("root/sys/class/power_supply/BAT0/status", "Charging\n")
put("root/sys/class/net/wlan0/wireless/x", "")


def log():
    with open(os.path.join(b, "log")) as f:
        return f.read().split("\n")


def start(lang="C.UTF-8", where=root):
    put("bin/log", "")
    d = Desktop([prog], env={"PATH": b + ":" + os.environ["PATH"], "PUZZLE_ROOT": where, "LANG": lang, "LC_ALL": "", "XDG_SESSION_ID": "7"})
    d.read(.2)
    d.enter(1, 1)
    wait(d, 1)
    return d


def wait(d, seconds):
    end = time.time() + seconds
    while time.time() < end and not d.gone:
        d.read(.05)


def shot(d, name):
    if shots:
        os.makedirs(shots, exist_ok=True)
        d.png(os.path.join(shots, name + ".png"))


try:
    d = start()
    check("title and name for the desktop", (d.title, d.app) == ("Quick Settings", "org.puzzleos.quick"), (d.title, d.app))
    shot(d, "1-start")
    rss = [x for x in open("/proc/%d/status" % d.program.pid) if x.startswith("VmRSS")][0].split()[1]
    print("     %s kB in memory" % rss)
    before = len(log())
    d.move(280, 64)
    d.button(1)
    d.move(300, 64)
    d.button(0)
    wait(d, .8)
    sets = [x for x in log()[before - 1:] if "set-volume" in x]
    check("the volume follows the mouse", sets and sets[-1] == "wpctl set-volume @DEFAULT_AUDIO_SINK@ 84%", sets)
    d.wheel(10)
    wait(d, .6)
    check("the wheel makes it quieter", open(b + "/volume").read() == "Volume: 0.79\n", (open(b + "/volume").read(), log()))
    d.click(320, 34)
    wait(d, .8)
    check("mute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1" in log(), log())
    shot(d, "2-muted")
    d.click(300, 132)
    wait(d, .6)
    lit = [x for x in log() if x.startswith("busctl")]
    check("brightness goes through logind", lit and lit[-1].startswith("busctl call org.freedesktop.login1 /org/freedesktop/login1/session/auto org.freedesktop.login1.Session SetBrightness ssu backlight intel "), lit)
    top = 20 + 68 + 68 + 44
    d.click(100, top + 80 + 15)
    wait(d, .1)
    shot(d, "3-joining")
    wait(d, .8)
    check("an open network joins at once", "nmcli --wait 25 device wifi connect Café: free" in log(), log())
    d.click(100, top + 40 + 15)
    wait(d, 1)
    shot(d, "4-failed")
    check("a known one that fails says so", "nmcli --wait 25 device wifi connect Broken" in log(), log())
    d.click(100, top + 120 + 15)
    wait(d, .4)
    check("a new one with a password opens NetworkManager's window", "kitty --class=puzzle-popup nmtui-connect A very long name of a network!" in log(), log())
    d.click(100, top + 15)
    wait(d, .4)
    check("the connected one is left", "nmcli connection down id Home" in log(), log())
    for _ in range(4):
        d.wheel(10)
    wait(d, .2)
    shot(d, "5-scrolled")
    d.click(320, top - 26)
    wait(d, 1.2)
    check("Wi-Fi off", "nmcli radio wifi off" in log())
    shot(d, "6-off")
    low = d.size[1] - 40
    d.click(320, low)
    wait(d, .3)
    shot(d, "7-sure")
    check("one click does not turn it off", not [x for x in log() if "poweroff" in x])
    wait(d, 5.2)
    d.click(320, low)
    wait(d, .3)
    check("nor two that are far apart", not [x for x in log() if "poweroff" in x])
    d.click(320, low)
    wait(d, .3)
    check("two do", "systemctl poweroff" in log())
    d.click(140, low)
    d.click(140, low)
    wait(d, .3)
    check("log out ends this session", "loginctl terminate-session 7" in log(), log())
    d.key(1)
    wait(d, .5)
    check("esc closes it, without a mistake", d.gone and d.program.wait(3) == 0, d.program.poll())
    left = subprocess.run(["pgrep", "-f", b], capture_output=True, text=True).stdout.split()
    check("nothing goes on afterwards", left == [], left)
    put("bin/radio", "enabled\n")
    d = start("de_DE.UTF-8")
    check("German", d.title == "Schnelleinstellungen", d.title)
    shot(d, "8-german")
    d.click(60, d.size[1] - 40)
    time.sleep(.5)
    check("locking closes the window", d.gone and "swaylock -f" in log(), (d.gone, log()))
    os.makedirs(tmp + "/empty")
    d = start(where=tmp + "/empty")
    shot(d, "9-desktop-pc")
    check("a computer without battery, brightness and Wi-Fi gets a small window", d.size[1] == 148 and not [x for x in log() if x.startswith("nmcli")], (d.size, log()))
    d.close()
    check("the desktop can close it", d.program.wait(3) == 0)
finally:
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/environ" % pid, "rb") as f:
                if b"PATH=" + b.encode() + b":" in f.read():
                    os.kill(int(pid), 9)
        except OSError:
            pass
    shutil.rmtree(tmp, ignore_errors=True)
print("quick: %s" % ("PASS" if not bad else "%d FAILED" % bad))
sys.exit(bool(bad))
