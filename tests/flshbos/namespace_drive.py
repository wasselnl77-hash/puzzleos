"""For namespace.sh: the real init.main() as process 1 of the built tree, typed at through a pseudo terminal.
Only three things are replaced: mounting of /proc and drivers, the console's name, and kill(-1) sparing this script.
SPDX-License-Identifier: Apache-2.0"""
import os, pty, sys, json, time, select, signal, fcntl, termios, subprocess, re
sys.path.insert(0, "/usr/lib/flshbos")
import disk
from importlib.machinery import SourceFileLoader
import importlib.util
loader = SourceFileLoader("init", "/init")
init = importlib.util.module_from_spec(importlib.util.spec_from_loader("init", loader))
loader.exec_module(init)
S = "/root/target"
for a in (["--bind", S, "/mnt/sysroot"], ["--bind", S + "/boot", "/mnt/sysroot/boot"], ["--bind", S + "/ostree/deploy/default/var", "/mnt/var"]):
    os.makedirs(a[2], exist_ok=True)
    subprocess.run(["mount"] + a, check=True)
for m in ("/mnt/var", "/mnt/sysroot/boot", "/mnt/sysroot"):
    subprocess.run(["mount", "-o", "remount,bind,ro", m], check=True)
deploy = disk.deploy_dirs("/mnt/sysroot")[0]
lay = disk.Layout(sysroot="/mnt/sysroot", var="/mnt/var", home="/mnt/var", deploy=deploy, stateroot="default",
                  bound=["/mnt/var", "/mnt/sysroot", "/mnt/sysroot/boot"])
os.makedirs(init.RUN, mode=0o700, exist_ok=True)
init.write(init.RUN + "/layout.json", json.dumps(lay.dump()), 0o600)
master, slave = pty.openpty()
name = os.ttyname(slave)
driver = os.fork()
if driver:
    os.close(master)
    real = os.kill
    def all_but_the_test(pid, sig):
        if pid != -1: return real(pid, sig)
        for p in os.listdir("/proc"):
            if p.isdigit() and int(p) not in (1, driver):
                try: real(int(p), sig)
                except OSError: pass
    init.os.kill = all_but_the_test
    init.basics = init.coldplug = lambda *a, **k: None
    init.console_path = lambda: name
    init.why = lambda want: init.WHY
    signal.signal(signal.SIGUSR1, lambda *a: os._exit(0))
    init.main()
    os._exit(1)
buf = b""
log = []
def pump(t):
    global buf
    end = time.time() + t
    while time.time() < end:
        r, _, _ = select.select([master], [], [], 0.1)
        if r:
            try: d = os.read(master, 4096)
            except OSError: return
            buf += d
def idle():
    n = len(buf); pump(2.0); return len(buf) == n
def expect(text, t=20):
    global buf
    end = time.time() + t
    while time.time() < end:
        clean = re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r", b"", buf)
        prompt = text.startswith("spare:") or text == "[y/N]"
        if text.encode() in clean and (not prompt or idle() and (text == "[y/N]" and clean.rstrip(b" ").endswith(b"[y/N]") or text != "[y/N]" and re.search(rb"spare:[^\n]*[$#] ?$", clean))):
            seg = clean.decode("utf-8", "replace"); log.append(seg); buf = b""; return seg
        pump(0.2)
    print("".join(log)[-1500:]); print("---- waiting for %r, got:" % text); print(buf.decode("utf-8", "replace")[-2000:]); sys.stdout.flush(); os.kill(1, signal.SIGUSR1); os._exit(1)
def send(x):
    time.sleep(0.4); os.write(master, x.encode())
def ok(name, cond, extra=""):
    print(("ok    " if cond else "FAIL  ") + name, "" if cond else extra[-800:])

a = expect("Name (just Enter for choices):")
ok("says why it started by itself", "started by itself" in a, a)
send("anna\n"); expect("Password:"); send("wrong\n")
a = expect("Name (just Enter for choices):")
ok("wrong password refused, no shell", "Wrong name or password" in a and "spare:" not in a, a)
send("root\n"); expect("Password:"); send("correct horse\n")
a = expect("Name (just Enter for choices):")
ok("root cannot log in", "Wrong name or password" in a, a)
send("\x03"); a = expect("choose:")
send("\n"); expect("Name (just Enter for choices):")
ok("Ctrl+C at the name gives the choices, not a shell", "spare:" not in a, a)
send("ben\n"); expect("Password:"); send("correct horse\n")
a = expect("spare:~$")
ok("greeting", "this is the spare. puzzleos is not running." in a, a)
send("id -u; id -G\n"); a = expect("spare:~$")
ok("the shell is ben, not root", "\n1001\n1001" in a, a)
send("echo x > /mnt/var/home/ben/Documents/x; look; ls /mnt/var/home/anna\n"); a = expect("spare:")
ok("read-only, own files visible, others not", "Read-only file system" in a and "Documents" in a and "Permission denied" in a, a)
send("cd /\n"); expect("spare:/$")
send("back\n"); a = expect("spare:/$")
ok("back needs an administrator", "needs an administrator" in a, a)
send("rootshell\n"); a = expect("spare:/$")
ok("root shell needs an administrator", "needs an administrator" in a, a)
send("/usr/bin/spare-root sh\n"); a = expect("spare:/$")
ok("spare-root knows only its own verbs", "type help" in a, a)
send("python3 /usr/lib/flshbos/spare.py 0 rootshell\n"); a = expect("spare:/$")
ok("the python code does nothing without the wrapper", "type help" in a, a)
send("mkdir -p /tmp/home-1000/.config/flsh; echo 'echo PLANTED' > /tmp/home-1000/.config/flsh/flshrc\n"); expect("spare:/$")
send("sleep 300 &\n"); expect("spare:/$")
send("exit\n"); a = expect("Name (just Enter for choices):")
ok("exit goes to the login, not anywhere else", True)
ok("background jobs of the last person are killed", not any(b"sleep" in open("/proc/%s/cmdline" % p, "rb").read() for p in os.listdir("/proc") if p.isdigit() and os.path.exists("/proc/%s/cmdline" % p)))
send("anna\n"); expect("Password:"); send("correct horse\n"); a = expect("spare:~$")
ok("nothing planted by the last person runs", "PLANTED" not in a, a)
send("unstick list\n"); a = expect("spare:~$")
ok("unstick list runs from outside", "changed" in a and "Traceback" not in a, a)
print("      " + "\n      ".join(a.strip().splitlines()[1:8]))
send("back\n"); a = expect("[y/N]")
ok("back says which versions", "default now: 2026-12-20" in a and "previous:    2026-12-10" in a, a)
send("y\n"); a = expect("spare:~$", 60)
ok("back made the previous version the default", "system is at 2026-12-10" in a and "Traceback" not in a, a)
def status():
    return subprocess.run(["ostree", "admin", "--sysroot=/mnt/sysroot", "status"], capture_output=True, text=True).stdout
st = status(); first = st.split("Version:")[1].split()[0]
ok("real ostree agrees: 45.1 is first", first == "45.1", st)
m = [l for l in open("/proc/self/mountinfo") if " /mnt/" in l]
ok("everything is read-only again", m and all("ro" in l.split()[5].split(",") for l in m), "".join(m))
env = open("/mnt/sysroot/boot/grub2/grubenv").read()
ok("a choice was made: the spare piece is no longer the default, two new tries", "unstick_try=retry\n" in env, env)
send("back\n"); a = expect("spare:~$")
ok("back twice does not go forward again", "already the older one" in a, a)
send("unstick undo\n"); a = expect("spare:~$", 60)
st = status(); first = st.split("Version:")[1].split()[0]
ok("unstick undo takes it back", first == "45.2" and "2026-12-20 starts again" in a, a + st)
send("rootshell\n"); expect("again:"); send("nope\n"); a = expect("spare:~$")
ok("root shell asks the password again", "wrong password" in a, a)
send("rootshell\n"); expect("again:"); send("correct horse\n"); a = expect("#", 20) if False else expect("spare:")
send("id -u\n"); a = expect("spare:")
ok("administrator gets a root shell", "\n0" in a, a)
# folder names come from the disk: neither the prompt nor Tab may run one
send("mkdir -p '/tmp/w/$(id>>ran)' '/tmp/c/~$(id>>ran)'; cd /tmp/w/*ran*\n"); expect("spare:")
ok("the prompt does not run a folder name", not os.path.exists("/tmp/w/$(id>>ran)/ran"))
send("cd /tmp/c\n"); expect("spare:")
send("ls "); pump(1); send("\t"); pump(1); send("\t"); pump(1); send("\t"); pump(1); send("\x15\n"); expect("spare:")
ok("Tab does not run a folder name", not os.path.exists("/tmp/c/ran"))
send("cd /\n"); expect("spare:")
send("exit\n"); expect("spare:~$")
send("id -u\n"); a = expect("spare:~$")
ok("and is back to themselves after it", "1000" in a, a)
sys.stdout.flush()
os.kill(1, signal.SIGUSR1)
