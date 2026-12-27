#!/usr/bin/env python3
"""DAV's helper with a made-up sound system (pactl and parec are fakes). SPDX-License-Identifier: Apache-2.0
python3 tests/dav/test_dav.py [PUZZLE-DAV]   without an argument it is built with cargo"""
import http.client
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "../../build_files/dav")
FAKE = r'''#!/usr/bin/env python3
import math, os, struct, sys, time
D = os.path.dirname(os.path.abspath(sys.argv[0]))
if sys.argv[0].endswith("pactl"):
    if "subscribe" in sys.argv:
        old = None
        while True:
            now = open(D + "/playing").read()
            if old is not None and now != old:
                print("Event 'change' on sink-input #1", flush=True)
            old = now
            time.sleep(.05)
    for i, l in enumerate(open(D + "/playing").read().split("\n")):
        if l:
            print("Sink Input #%d\n\tCorked: no\n\t\tapplication.name = \"%s\"" % (i, l))
    sys.exit()
open(D + "/heard", "a").write(" ".join(a for a in sys.argv if a.startswith(("--monitor", "--device"))) + "\n")
n = 0
while True:
    sys.stdout.buffer.write(b"".join(struct.pack("<h", int(12000 * math.sin(6.2832 * 440 * (n + k) / 24000) * (1 + math.sin((n + k) / 3000)) / 2)) for k in range(800)))
    sys.stdout.buffer.flush()
    n += 800
    time.sleep(.033)
'''
bad = 0


def check(name, ok, more=""):
    global bad
    bad += not ok
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, "" if ok else more))


tmp = tempfile.mkdtemp(prefix="dav-")
prog = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tmp, "t/release/puzzle-dav")
if len(sys.argv) < 2:
    subprocess.run(["cargo", "build", "--release", "--locked", "--offline", "--quiet"], cwd=SRC, check=True,
                   env=dict(os.environ, CARGO_TARGET_DIR=os.path.join(tmp, "t")))
b, run = os.path.join(tmp, "bin"), os.path.join(tmp, "run")
os.makedirs(b), os.makedirs(run)
for n in ("pactl", "parec"):
    with open(os.path.join(b, n), "w") as f:
        f.write(FAKE)
    os.chmod(os.path.join(b, n), 0o755)


def play(*apps):
    with open(os.path.join(b, "p"), "w") as f:
        f.write("\n".join(apps))
    os.rename(os.path.join(b, "p"), os.path.join(b, "playing"))


def start(folder=run):
    e = {"PATH": b + ":" + os.environ["PATH"], "XDG_RUNTIME_DIR": folder}
    r = subprocess.run([prog, "start"], env=e, capture_output=True, text=True, timeout=10)
    return r.stdout.split()


def get(port, path, host=None, timeout=5):
    c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        c.request("GET", path, headers={"Host": host} if host else {})
        return c.getresponse().read().decode()
    except (http.client.HTTPException, OSError):
        return None
    finally:
        c.close()


def bars(app, seconds=1.5):
    seq, top, end = "0", 0, time.time() + seconds
    while time.time() < end:
        a = get(port, "/next?key=%s&seq=%s&app=%s" % (key, seq, app), timeout=.6)
        if a:
            seq, v = a.split(";")
            top = max([top] + [int(x) for x in v.split(",")])
    return top


def heard():
    try:
        with open(os.path.join(b, "heard")) as f:
            return f.read().split("\n")[-2]
    except (OSError, IndexError):
        return ""


try:
    play()
    port, key = start()
    check("a second start finds the first helper", start() == [port, key])
    check("only this user can read the key", os.stat(os.path.join(run, "puzzle-dav")).st_mode & 0o777 == 0o600)
    check("without the key: nothing", get(port, "/apps") is None and get(port, "/apps?key=" + "0" * 32) is None)
    check("a website under another name: nothing", get(port, "/apps?key=" + key, host="example.com:" + port) is None)
    check("quiet: no bars, and no recording is started", bars("auto") == 0 and heard() == "", heard())
    play("Firefox", "Spotify")
    check("bars move with music", bars("auto") > 50)
    check("automatic takes the music app, not the browser", heard() == "--monitor-stream=1", heard())
    check("the list has both", get(port, "/apps?key=" + key) == "Firefox\nSpotify")
    check("one app can be chosen", bars("Firefox") > 50 and heard() == "--monitor-stream=0", heard())
    check("everything", bars("everything") > 50 and heard() == "--device=@DEFAULT_MONITOR@", heard())
    play()
    time.sleep(1)
    n = subprocess.run(["pgrep", "-f", os.path.join(b, "parec")], capture_output=True, text=True).stdout.split()
    check("when the music stops, so does the listening", n == [], n)
    play("Spotify")
    bars("auto", .8)
    time.sleep(31)
    n = subprocess.run(["pgrep", "-f", os.path.join(b, "parec")], capture_output=True, text=True).stdout.split()
    check("widget gone: helper and listening end by themselves", n == [] and get(port, "/apps?key=" + key) is None, n)
    play()
    port, key = start()
    other = os.path.join(tmp, "other")
    os.makedirs(other)
    p2 = start(other)
    check("a second user gets an own helper and key", p2[0] != port and p2[1] != key and get(p2[0], "/apps?key=" + key) is None)
    for pid in subprocess.run(["pgrep", "-f", "^/proc/self/exe serve"], capture_output=True, text=True).stdout.split():
        with open("/proc/%s/environ" % pid) as f:
            if "XDG_RUNTIME_DIR=" + run + "\0" in f.read():
                os.kill(int(pid), signal.SIGKILL)
    time.sleep(.3)
    p3 = start()
    check("after a crash the next start makes a new one", len(p3) == 2 and p3 != [port, key] and get(p3[0], "/apps?key=" + p3[1]) == "")
finally:
    me = b.encode()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/environ" % pid, "rb") as f:
                if b"PATH=" + me + b":" in f.read():
                    os.kill(int(pid), signal.SIGKILL)
        except OSError:
            pass
    shutil.rmtree(tmp, ignore_errors=True)
print("dav: %s" % ("PASS" if not bad else "%d FAILED" % bad))
sys.exit(bool(bad))
