#!/usr/bin/python3
"""Mock-backend tests for pry (no root, no ostree, no sudo). Every check can fail: see negative-control.sh.
Run: python3 tests/pry/test-pry.py      (TEST_LIB / TEST_BIN / TEST_GEN override the code under test)
UPDATE_GOLDEN=1 rewrites tests/pry/golden/*.txt.
SPDX-License-Identifier: Apache-2.0"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.environ.get("TEST_SF", os.path.join(ROOT, "system_files"))
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "usr", "lib", "pry"))
BIN = os.environ.get("TEST_BIN", os.path.join(SF, "usr", "bin", "pry"))
GEN = os.environ.get("TEST_GEN", os.path.join(ROOT, "tools", "gen-pry-docs.py"))
SNIPPET = os.environ.get("TEST_SNIPPET", os.path.join(SF, "etc", "profile.d", "puzzleos-pry.sh"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
import prylib as P  # noqa: E402

CS = "967ec5ddad503c4516aff8005cd17713bca267409de392aba4ddf31bd152304c"
CS2 = "a" * 64
T0 = 1797700000  # an arbitrary "now"
fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="pry-test-")
SENT = "I accept that puzzlebox may break on %s" % P.time.strftime("%Y-%m-%d", P.time.localtime(T0))


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:600]))


def dep(**kw):
    d = {"booted": True, "staged": False, "pinned": True, "unlocked": "none", "checksum": CS, "serial": 0, "osname": "default"}
    d.update(kw)
    return d


class World:
    """A fake machine in tmp/NAME: world.json is the machine, fs/ is the file system, calls.log the state-changing calls."""
    counter = 0

    def __init__(self):
        World.counter += 1
        self.d = os.path.join(tmp, "w%d" % World.counter)
        os.makedirs(os.path.join(self.d, "fs", "etc"))
        self.w = {"wall": T0, "boottime": 5000, "hostname": "puzzlebox", "free_bytes": 50 << 30,
                  "users": {"alice": {"uid": 1000, "gid": 1000, "home": "/home/alice"}, "root": {"uid": 0, "gid": 0, "home": "/root"},
                            "bob": {"uid": 1001, "gid": 1001, "home": "/home/bob"}},
                  "deployments": [dep()],
                  "put": [{"number": 1, "epoch": T0 - 3600, "pinned": True, "kind": "manual"}]}
        self.fs("/etc/machine-id", "1484e0000000000000000000000000aa\n")
        self.fs("/proc/sys/kernel/random/boot_id", "b98cf58d-fac3-4af6-b83a-7bdcdbe4864b\n")
        self.fs("/sys/class/power_supply/ACAD/type", "Mains\n")
        self.fs("/sys/class/power_supply/ACAD/online", "1\n")
        self.fs("/sys/class/power_supply/BAT0/type", "Battery\n")
        self.fs("/sys/class/power_supply/BAT0/capacity", "80\n")
        self.save()

    def fs(self, path, text):
        p = self.d + "/fs" + path
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def read(self, path):
        try:
            return open(self.d + "/fs" + path).read()
        except OSError:
            return None

    def save(self):
        json.dump(self.w, open(self.d + "/world.json", "w"))

    def load(self):
        self.w = json.load(open(self.d + "/world.json"))

    def calls(self):
        try:
            return [json.loads(l) for l in open(self.d + "/calls.log")]
        except OSError:
            return []

    def mutating(self):
        return [c["argv"] for c in self.calls() if c["argv"][:2] != [P.RPM_OSTREE, "status"] and c["argv"][:2] != [P.PUT, "list"]]

    def pry(self, *args, stdin="", tty=False, user="alice", uid="1000", env=None, lib=None):
        self.save()
        e = {"PATH": os.environ["PATH"], "PRY_MOCK": self.d, "PRY_LIB": lib or LIB}
        if user:
            e["SUDO_USER"], e["SUDO_UID"] = user, uid
        if tty:
            e["PRY_TTY"] = "1"
        e.update(env or {})
        r = subprocess.run([sys.executable, "-I", BIN] + list(args), input=stdin, capture_output=True, text=True, env=e)
        self.load()
        return r

    def token(self):
        out = self.pry("--read").stdout
        return re.search(r"reference value of this notice is ([0-9a-f]{6})", out).group(1)

    def ready(self):
        """Everything passes except what a test breaks afterwards; arm is 61 s old."""
        self.pry("arm")
        self.w["boottime"] += 61
        self.save()

    def code(self, r):
        m = re.search(r"error\[(P\d{4})\]", r.stderr)
        return m.group(1) if m else None

    def loose_ok(self):
        self.ready()
        return self.pry("loose", "--attest=" + self.token(), tty=True, stdin=SENT + "\n")


# ======================================================================================================================
# 1. every gate: pass and fail
w = World()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gates: all missing arm -> first failure is gate 5 (arm never run)", w.code(r) == "P0405", r.stderr)
w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gates: all pass -> loose applied", r.returncode == 0 and [P.BOOTC, "usr-overlay"] in w.mutating(), r.stderr + r.stdout)

# gate 1
w = World(); w.ready()
check("gate 1 fail: no token", w.code(w.pry("loose", tty=True, stdin=SENT + "\n")) == "P0103")
check("gate 1 fail: wrong token", w.code(w.pry("loose", "--attest=000000", tty=True, stdin=SENT + "\n")) in ("P0103",))
t = w.token()
w.fs("/etc/machine-id", "other-machine\n")
check("gate 1 fail: token from another machine", w.code(w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n")) == "P0103")
w = World(); t = w.token(); w.ready()
w.fs("/proc/sys/kernel/random/boot_id", "00000000-aaaa-bbbb-cccc-000000000000\n")
check("gate 1 fail: token from another boot", w.code(w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n")) == "P0103")
w = World(); t = w.token(); w.ready(); w.w["wall"] += 86400 * 2; w.save()
check("gate 1 fail: token from another day", w.code(w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n")) == "P0103")
w = World(); t = w.token(); w.ready()
check("gate 1 fail: token of another user (same boot, same day)", w.code(w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n", user="bob", uid="1001")) == "P0103")
w = World(); w.ready(); t = w.token()
check("gate 1 pass: uppercase token accepted", w.code(w.pry("loose", "--attest=" + t.upper(), tty=True, stdin=SENT + "\n")) is None)

# gate 2
w = World(); w.w["deployments"] = [dep(pinned=False), dep(booted=False, pinned=False, checksum=CS2)]; w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 2 fail: booted deployment not pinned", w.code(r) == "P0207" and "candidate deployments considered: 2 (0 pinned)" in r.stderr, r.stderr)
check("gate 2 fail: nothing applied", not w.mutating())
w = World(); w.w["deployments"] = [dep(booted=False, pinned=True, checksum=CS2), dep(pinned=False)]; w.ready()
check("gate 2 fail: another deployment pinned, not the booted one", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) == "P0207")

# gate 3
for name, put, ok in (
        ("pinned and young", [{"number": 1, "epoch": T0 - 3600, "pinned": True}], True),
        ("pinned but 25 h old", [{"number": 1, "epoch": T0 - 25 * 3600, "pinned": True}], False),
        ("young but not pinned", [{"number": 1, "epoch": T0 - 60, "pinned": False}], False),
        ("no snapshots", [], False),
        ("put failed", {"exit": 3, "err": "boom"}, False)):
    w = World(); w.w["put"] = put; w.ready()
    r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
    check("gate 3 %s: %s" % ("pass" if ok else "fail", name), (w.code(r) is None) if ok else w.code(r) == "P0302", r.stderr)
w = World(); w.ready(); w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 3: put runs as the invoking user, not root",
      any(c["argv"][:2] == [P.PUT, "list"] and c["uid"] == 1000 for c in w.calls()))

# gate 4
w = World(); w.w["deployments"] = [dep(booted=False, staged=True, checksum=CS2), dep()]; w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 4 fail: update staged", w.code(r) == "P0211" and "staged: true" in r.stderr, r.stderr)
w = World(); w.w["free_bytes"] = 100 << 20; w.ready()
check("gate 4 fail: not enough space", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) == "P0215")

# gate 5 (and clock changes)
w = World(); w.pry("arm"); w.w["boottime"] += 59; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 5 fail: 59 s after arm", w.code(r) == "P0405" and "elapsed: 59 s" in r.stderr, r.stderr)
w = World(); w.pry("arm"); w.w["boottime"] += 60; w.save()
check("gate 5 pass: 60 s after arm", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) is None)
w = World(); w.pry("arm"); w.w["boottime"] += 10; w.w["wall"] += 7200; w.save()
tok = w.token()
r = w.pry("loose", "--attest=" + tok, tty=True, stdin=SENT + "\n")
check("gate 5 clock: setting the clock FORWARD does not shorten the wait", w.code(r) == "P0405", r.stderr)
w = World(); w.w["put"] = [{"number": 1, "epoch": T0 - 3 * 3600, "pinned": True}]; w.pry("arm"); w.w["boottime"] += 120; w.w["wall"] -= 7200; w.save()
tok = w.token()
sent_back = "I accept that puzzlebox may break on %s" % P.time.strftime("%Y-%m-%d", P.time.localtime(w.w["wall"]))
r = w.pry("loose", "--attest=" + tok, tty=True, stdin=sent_back + "\n")
check("gate 5 clock: setting the clock BACK does not lock the user out", w.code(r) is None, r.stderr)
w = World(); w.pry("arm"); w.w["boottime"] += 120; w.save()
w.fs("/proc/sys/kernel/random/boot_id", "11111111-aaaa-bbbb-cccc-000000000000\n")
check("gate 5 fail: arm from an earlier boot", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) == "P0405")

# gate 6
w = World(); w.ready()
r = w.pry("loose", tty=True, stdin=SENT + "\n", user=None)
check("gate 6 fail: no SUDO_USER (root shell)", w.code(r) == "P0501", r.stderr)
r = w.pry("loose", "--attest=000000", tty=True, stdin=SENT + "\n", user="alice", uid="1001")
check("gate 6 fail: SUDO_UID disagrees with passwd", w.code(r) == "P0501", r.stderr)
r = w.pry("loose", tty=True, stdin=SENT + "\n", user="root", uid="0")
check("gate 6 fail: SUDO_USER=root", w.code(r) == "P0501", r.stderr)
r = w.pry("loose", tty=True, stdin=SENT + "\n", user="nobody-such", uid="1000")
check("gate 6 fail: unknown user", w.code(r) == "P0501", r.stderr)
r = w.pry("loose", tty=True, stdin=SENT + "\n", user="al ice;rm", uid="1000")
check("gate 6 fail: malformed user name", w.code(r) == "P0501", r.stderr)

# gate 7
w = World(); w.fs("/sys/class/power_supply/ACAD/online", "0\n"); w.fs("/sys/class/power_supply/BAT0/capacity", "29\n"); w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 7 fail: battery 29 %, no AC", w.code(r) == "P0603" and "capacity: 29" in r.stderr, r.stderr)
w = World(); w.fs("/sys/class/power_supply/ACAD/online", "0\n"); w.fs("/sys/class/power_supply/BAT0/capacity", "30\n"); w.ready()
check("gate 7 pass: battery 30 %", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) is None)
w = World(); w.fs("/sys/class/power_supply/BAT0/capacity", "5\n"); w.ready()
check("gate 7 pass: 5 % but on AC", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) is None)

# gate 8
w = World(); w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="I accept\n")
check("gate 8 fail: wrong sentence", w.code(r) == "P0108", r.stderr)
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + " \n")
check("gate 8 fail: trailing blank in sentence", w.code(r) == "P0108")
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT.replace("2026", "2025") + "\n")
check("gate 8 fail: yesterday's year", w.code(r) == "P0108")
check("gate 8: nothing applied after failures", not w.mutating())

# gate 9 (hotfix)
w = World(); w.ready()
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 9 fail: hotfix without loose", w.code(r) == "P0417" and "not evaluated" in r.stderr, r.stderr)
w.loose_ok()
w.w["boottime"] += 599; w.save()
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 9 fail: loose only 9 min", w.code(r) == "P0417" and "active: 9 min" in r.stderr, r.stderr)
w.w["boottime"] += 2; w.save()
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("gate 9 pass: loose 10 min -> hotfix applied", r.returncode == 0 and "unlock" in " ".join(w.mutating()[-1]) and r.stdout.endswith("\n\nreturn while you can.\n"), r.stderr + r.stdout)

# ======================================================================================================================
# 2. order and "not evaluated" counts
def broken_all():
    w = World()
    w.w["deployments"] = [dep(pinned=False, staged=True)]
    w.w["put"] = []
    w.w["free_bytes"] = 0
    w.fs("/sys/class/power_supply/ACAD/online", "0\n"); w.fs("/sys/class/power_supply/BAT0/capacity", "1\n")
    w.save()
    return w


w = broken_all()
r = w.pry("loose", tty=True, stdin="x\n")
check("order: everything broken -> gate 1 first, 7 not evaluated (loose)", w.code(r) == "P0103" and "aborting; 7 gate(s) not evaluated (P0103 is fatal)" in r.stderr, r.stderr)
r = w.pry("hotfix", tty=True, stdin="x\n")
check("order: everything broken -> gate 1 first, 8 not evaluated (hotfix)", "aborting; 8 gate(s) not evaluated" in r.stderr, r.stderr)
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 2 next, 6 not evaluated", w.code(r) == "P0207" and "aborting; 6 gate(s) not evaluated" in r.stderr, r.stderr)
w.w["deployments"] = [dep(staged=True)]; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 3 next, 5 not evaluated", w.code(r) == "P0302" and "aborting; 5 gate(s) not evaluated" in r.stderr, r.stderr)
w.w["put"] = [{"number": 1, "epoch": T0 - 5, "pinned": True}]; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 4 next, 4 not evaluated", w.code(r) == "P0211" and "aborting; 4 gate(s) not evaluated" in r.stderr, r.stderr)
w.w["deployments"] = [dep()]; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: space is part of gate 4", w.code(r) == "P0215" and "aborting; 4 gate(s) not evaluated" in r.stderr, r.stderr)
w.w["free_bytes"] = 50 << 30; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 5 next, 3 not evaluated", w.code(r) == "P0405" and "aborting; 3 gate(s) not evaluated" in r.stderr, r.stderr)
w.ready()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 7 (gate 6 passed), 1 not evaluated", w.code(r) == "P0603" and "aborting; 1 gate(s) not evaluated" in r.stderr, r.stderr)
w.fs("/sys/class/power_supply/ACAD/online", "1\n")
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: gate 8 last, 0 not evaluated, never evaluated before the others", w.code(r) == "P0108" and "aborting; 0 gate(s) not evaluated" in r.stderr, r.stderr)
w = World(); w.ready(); w.loose_ok(); w.w["boottime"] += 30; w.save()
w.fs("/sys/class/power_supply/ACAD/online", "0\n"); w.fs("/sys/class/power_supply/BAT0/capacity", "1\n")
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: hotfix: gate 7 before 9, 2 not evaluated", w.code(r) == "P0603" and "aborting; 2 gate(s) not evaluated" in r.stderr, r.stderr)
w.fs("/sys/class/power_supply/ACAD/online", "1\n")
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin="x\n")
check("order: hotfix: gate 9 before 8, 1 not evaluated", w.code(r) == "P0417" and "aborting; 1 gate(s) not evaluated" in r.stderr, r.stderr)

# ======================================================================================================================
# 3. root hardening
import io  # noqa: E402
real_euid = os.geteuid
os.environ["PRY_MOCK"] = "/nonexistent-mock"
check("root: PRY_MOCK is honoured for tests (non-root)", P.mock_dir() == "/nonexistent-mock")
os.geteuid = lambda: 0
check("root: PRY_MOCK is ignored when euid is 0", P.mock_dir() is None)
saved = dict(os.environ)
os.environ.update({"LD_PRELOAD": "x", "PYTHONPATH": "/tmp", "PRY_LIB": "/tmp", "SUDO_USER": "alice", "SUDO_UID": "1000", "HOME": "/tmp"})
P.harden()
check("root: environment is cleared, only SUDO_USER/SUDO_UID and PATH survive",
      sorted(os.environ) == ["PATH", "SUDO_UID", "SUDO_USER"] and os.environ["PATH"] == P.SAFE_PATH, dict(os.environ))
os.geteuid = real_euid
os.environ.clear(); os.environ.update(saved); os.environ.pop("PRY_MOCK", None)
src_lib = open(os.path.join(LIB, "prylib.py")).read() + open(os.path.join(LIB, "forklib.py")).read()
src_bin = open(BIN).read()
check("root: shebang is python3 -I", src_bin.startswith("#!/usr/bin/python3 -I\n"))
check("root: PRY_LIB is only honoured for non-root", 'os.geteuid() != 0 and os.environ.get("PRY_LIB")' in src_bin)
env_keys = set(re.findall(r'os\.environ(?:\.get\(|\[)"([A-Z_]+)"', src_lib))
check("root: the only environment variables read are SUDO_USER, SUDO_UID and the mock-only PRY_MOCK/PRY_TTY",
      env_keys <= {"SUDO_USER", "SUDO_UID", "PRY_MOCK", "PRY_TTY", "PATH"}, env_keys)
check("root: every program is an absolute compiled-in path", all(v[0].startswith("/") for v in P.STATE_CMD.values()) and
      all(x.startswith("/") for x in (P.UMOUNT, P.MOUNT, P.SYSROOT, P.STATE_DIR, P.LOG_FILE)))
check("root: no shell is ever spawned", "shell=True" not in src_lib and "os.system" not in src_lib)
w = World()
r = subprocess.run([sys.executable, "-I", BIN, "arm"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "PRY_MOCK": w.d, "PRY_LIB": LIB})
check("root: the mock hook is harmless to the host: 'arm' wrote only into the mock", os.path.isdir(os.path.join(w.d, "fs")) and not os.path.exists("/var/lib/pry"))
r = subprocess.run([sys.executable, "-I", BIN, "arm"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "PRY_LIB": LIB})
check("root: not root and no mock -> P0502", "error[P0502]" in r.stderr and r.returncode == 1, r.stderr)
st = os.stat(os.path.join(w.d, "fs/var/lib/pry")) if os.path.exists(os.path.join(w.d, "fs/var/lib/pry")) else None
w.pry("arm")
check("root: arm record is mode 0600, marker/log world-readable",
      (os.stat(w.d + "/fs/var/lib/pry/arm.json").st_mode & 0o777) == 0o600 and (os.stat(w.d + "/fs/var/log/pry.log").st_mode & 0o777) == 0o644)
os.symlink("/etc", w.d + "/fs/var/lib/pry2")
os.rename(w.d + "/fs/var/lib/pry", w.d + "/fs/var/lib/pry-real"); os.symlink("pry-real", w.d + "/fs/var/lib/pry")
r = w.pry("arm")
check("root: a symlinked state directory is refused", w.code(r) == "P0802", r.stderr)
w = World(); w.ready()
open(w.d + "/fs/var/lib/pry/arm.json.new", "w").close() if False else None
os.symlink("/tmp/should-not-exist-pry", w.d + "/fs/var/lib/pry/arm.json.new")
r = w.pry("arm")
check("root: a planted symlink is not followed when writing state", not os.path.exists("/tmp/should-not-exist-pry"), r.stderr)
check("root: unknown arguments never become paths", w.code(w.pry("../../etc/passwd")) == "P0001")

# ======================================================================================================================
# 4. nonce: machine callers
w = World(); w.ready()
ex = json.loads(w.pry("--json", "explain").stdout)["result"]
nonce, tok = ex["nonce"], w.token()
r = w.pry("loose", "--attest=" + tok, "--machine", nonce)
check("nonce: valid nonce replaces gate 8 (no tty)", r.returncode == 0 and r.stdout.endswith("\n\nreturn while you can.\n"), r.stderr)
lg = w.pry("log").stdout
check("nonce: never written to the log", nonce not in lg and "<nonce>" in lg, lg)
w2 = World(); w2.ready(); n2 = json.loads(w2.pry("--json", "explain").stdout)["result"]["nonce"]; t2 = w2.token()
r1 = w2.pry("loose", "--attest=" + t2, "--machine", n2)
w2.w["deployments"][0]["unlocked"] = "none"; w2.save()
r2 = w2.pry("loose", "--attest=" + t2, "--machine", n2)
check("nonce: reuse is refused (one use)", r1.returncode == 0 and w2.code(r2) == "P0901", r2.stderr)
w = World(); w.ready(); n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]; t = w.token()
w.w["boottime"] += 601; w.save()
r = w.pry("loose", "--attest=" + t, "--machine", n)
check("nonce: 601 s old -> P0904", w.code(r) == "P0904", r.stderr)
w = World(); w.ready(); n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]; t = w.token()
w.w["boottime"] += 600; w.save()
check("nonce: exactly 600 s old still valid", w.code(w.pry("loose", "--attest=" + t, "--machine", n)) is None)
w = World(); w.ready(); n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]; t = w.token()
w.w["boottime"] += 30; w.w["wall"] += 7200; w.save()
t = w.token()
check("nonce: clock change does not extend the lifetime (BOOTTIME)", w.code(w.pry("loose", "--attest=" + t, "--machine", n)) is None)
w = World(); w.ready(); t = w.token()
r = w.pry("loose", "--attest=" + t)
check("nonce: no tty and no --machine -> P0901", w.code(r) == "P0901", r.stderr)
r = w.pry("loose", "--attest=" + t, "--machine", "deadbeef")
check("nonce: made-up nonce -> P0901", w.code(r) == "P0901", r.stderr)
n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]
r = w.pry("loose", "--attest=" + t, "--machine", n, tty=True, stdin=SENT + "\n")
check("nonce: --machine with a terminal is refused", w.code(r) == "P0001", r.stderr)
w = World(); w.ready(); n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]
w.pry("arm", user="bob", uid="1001"); w.w["boottime"] += 61; w.save()
tb = re.search(r"reference value of this notice is ([0-9a-f]{6})", w.pry("--read", user="bob", uid="1001").stdout).group(1)
r = w.pry("loose", "--attest=" + tb, "--machine", n, user="bob", uid="1001")
check("nonce: a nonce issued to alice is unknown to bob (all other gates pass)", w.code(r) == "P0901" and "unknown" in r.stderr, r.stderr)
store = json.load(open(w.d + "/fs/var/lib/pry/nonces.json"))
check("nonce: stored hashed, not in clear", n not in json.dumps(store) and len(store) == 1)

# ======================================================================================================================
# 5. diff parsing with whiteouts
def overlay_world(state="development"):
    w = World(); w.w["deployments"] = [dep(unlocked=state)]
    base = "/sysroot/ostree/deploy/default/deploy/%s.0" % CS
    upper = "/sysroot/ostree/deploy/default/backing/%s.0/usr-transient/upper" % CS if state != "hotfix" else base + "/.usr-ovl-upper"
    for rel in ("bin/ls", "bin/rm", "lib/keep", "share/old/a", "share/old/b", "share/same/x", "etc-like/f"):
        w.fs(base + "/usr/" + rel, "orig")
    w.fs(upper + "/bin/ls", "patched")                    # M
    w.fs(upper + "/bin/newtool", "new")                   # A
    w.fs(upper + "/bin/rm", "")                           # whiteout (mock sidecar)
    w.fs(upper + "/bin/ghost", "")                        # whiteout of something that never existed
    w.fs(upper + "/share/old/c", "c")                     # opaque dir: new content
    w.fs(upper + "/share/newdir/z", "z")                  # A dir + A file
    os.symlink("ls", w.d + "/fs" + upper + "/bin/lnk")    # A symlink
    sc = {"whiteouts": [w.d + "/fs" + upper + "/bin/rm", w.d + "/fs" + upper + "/bin/ghost"],
          "opaque": {w.d + "/fs" + upper + "/share/old": "y"}, "redirect": {}}
    json.dump(sc, open(w.d + "/overlay.json", "w"))
    w.save()
    return w, upper


w, upper = overlay_world()
r = w.pry("--json", "diff")
doc = json.loads(r.stdout)
ent = {e["path"]: (e["status"], e["type"]) for e in doc["result"]["entries"]}
check("diff: changed file", ent.get("/usr/bin/ls") == ("M", "file"), ent)
check("diff: added file", ent.get("/usr/bin/newtool") == ("A", "file"), ent)
check("diff: whiteout = deleted file", ent.get("/usr/bin/rm") == ("D", "whiteout"), ent)
check("diff: whiteout of a name that does not exist underneath is ignored", "/usr/bin/ghost" not in ent, ent)
check("diff: opaque dir is modified, hidden lower entries are deleted",
      ent.get("/usr/share/old") == ("M", "dir") and ent.get("/usr/share/old/a", ("",))[0] == "D" and ent.get("/usr/share/old/b", ("",))[0] == "D", ent)
check("diff: added dir and symlink", ent.get("/usr/share/newdir") == ("A", "dir") and ent.get("/usr/bin/lnk") == ("A", "symlink"), ent)
check("diff: untouched files are not listed", "/usr/lib/keep" not in ent and "/usr/share/same/x" not in ent, ent)
check("diff: upper directory of loose is the usr-transient one", doc["result"]["upper"].endswith("/backing/%s.0/usr-transient/upper" % CS), doc["result"]["upper"])
txt = w.pry("diff").stdout
check("diff: text output has letters and a summary", "M /usr/bin/ls" in txt and "D /usr/bin/rm" in txt and "A /usr/bin/newtool" in txt and "change(s) against the image (development)" in txt, txt)
w, upper = overlay_world("hotfix")
check("diff: upper directory of hotfix is .usr-ovl-upper", json.loads(w.pry("--json", "diff").stdout)["result"]["upper"].endswith("/%s.0/.usr-ovl-upper" % CS))
w = World()
r = w.pry("diff")
check("diff: nothing open -> P0802", w.code(r) == "P0802", r.stderr)
# real whiteouts (character device 0/0) and the real code path, in a user namespace
real = tempfile.mkdtemp(prefix="pry-real-", dir=tmp)
script = r'''
import os, sys, stat
sys.path.insert(0, %r)
import prylib as P
base = %r
os.makedirs(base + "/lower/bin"); os.makedirs(base + "/upper/bin")
open(base + "/lower/bin/rm", "w").close(); open(base + "/lower/bin/ls", "w").close()
open(base + "/upper/bin/ls", "w").close(); open(base + "/upper/bin/new", "w").close()
os.mknod(base + "/upper/bin/rm", 0o600 | stat.S_IFCHR, os.makedev(0, 0))
h = P.Host()
for e in P.diff_overlay(h, base + "/upper", base + "/lower"):
    print(e[0], e[1], e[2])
''' % (LIB, real)
r = subprocess.run(["unshare", "-Ur", sys.executable, "-I", "-c", script], capture_output=True, text=True, env={"PATH": os.environ["PATH"]})
if r.returncode == 0:
    check("diff: a real character-device 0/0 whiteout is a deletion", "D /usr/bin/rm whiteout" in r.stdout and "M /usr/bin/ls file" in r.stdout and "A /usr/bin/new file" in r.stdout, r.stdout)
else:
    print("SKIP  diff: real whiteout (no user namespaces here): " + r.stderr.strip()[:80])

# ======================================================================================================================
# 6. --json parses everywhere
w = World(); w.ready()
for args in (["--read"], ["arm"], ["explain"], ["log"], ["reset"], ["fork"], ["diff"], ["loose"]):
    r = w.pry("--json", *args, tty=False)
    try:
        d = json.loads(r.stdout)
        ok = isinstance(d, dict) and "ok" in d and (d["ok"] or "diagnostic" in d) and r.stderr == ""
    except ValueError:
        ok = False
    check("json: pry --json %s parses, nothing on stderr" % args[0], ok, r.stdout + r.stderr)
w.w["deployments"] = [dep()]; w.ready()
t = w.token(); n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]
d = json.loads(w.pry("--json", "loose", "--attest=" + t, "--machine", n).stdout)
check("json: success object carries the closing line", d["ok"] and d["closing"] == "return while you can.", d)
d = json.loads(w.pry("--json", "loose", "--attest=" + t, "--machine", n).stdout)
check("json: failure object has code, snippet, notes and gate count", d["ok"] is False and d["diagnostic"]["code"] and "closing" not in d, d)

# ======================================================================================================================
# 7. full success, marker, log, reset
w = World(); w.ready()
t = w.token()
r = w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n")
lines = r.stdout.split("\n")
check("success: the very last line is 'return while you can.', alone, after a blank line", r.stdout.endswith("\n\nreturn while you can.\n") and lines[-2] == "return while you can." and lines[-3] == "", repr(r.stdout))
for vendor, line in (("HP", "SHOW 'EM"), ("Hewlett-Packard", "SHOW 'EM"), ("Acer", "return while you can."), ("HPE", "return while you can.")):
    v = World(); v.fs("/sys/class/dmi/id/sys_vendor", vendor + "\n"); v.ready()
    out = v.pry("loose", "--attest=" + v.token(), tty=True, stdin=SENT + "\n").stdout
    check("success on %s: the last line is %r" % (vendor, line), out.endswith("\n\n" + line + "\n"), repr(out[-80:]))
v = World(); v.fs("/sys/class/dmi/id/sys_vendor", "HP\n"); v.w["deployments"] = [dep(unlocked="hotfix", serial=0), dep(booted=False, unlocked="none", serial=1)]; v.save()
check("reset on HP: the usual line", v.pry("reset", tty=True, stdin="reset\n").stdout.endswith("return while you can.\n"))
check("success: bootc usr-overlay was the call", w.mutating() == [[P.BOOTC, "usr-overlay"]], w.mutating())
mk = w.read("/var/lib/pry/tainted") or ""
check("success: marker written (level, since, boot_id, deployment)", "level=loose" in mk and "deployment=%s.0" % CS in mk and "boot_id=b98cf58d" in mk and "since=%d" % T0 in mk, mk)
check("success: marker is world-readable", (os.stat(w.d + "/fs/var/lib/pry/tainted").st_mode & 0o044) == 0o044)
lg = w.pry("log").stdout
check("log: records who, when, command, result", "uid=1000 user=alice" in lg and '"loose"' in lg and "result=ok" in lg and "result=P0" not in lg.split("loose")[-1][:0] + "", lg)
check("log: attest token is redacted", t not in lg and "<token>" in lg, lg)
r = w.pry("loose", "--attest=" + t, tty=True, stdin=SENT + "\n")
check("success: second loose is refused (already open), no joke", w.code(r) == "P0802" and "return while you can" not in r.stdout + r.stderr, r.stderr)
check("log: failures are logged with their code", "result=P0802" in w.pry("log").stdout)
r = w.pry("reset", tty=True, stdin="")
check("reset: loose -> explains the restart, changes nothing, no joke", r.returncode == 0 and "restart" in r.stdout and not w.mutating()[1:] and "return while you can" not in r.stdout, r.stdout + r.stderr)
r = w.pry("explain"); check("explain: shows unlocked state and a nonce", "unlocked:" in r.stdout and "development" in r.stdout and "nonce:" in r.stdout, r.stdout)

# hotfix after loose: the transition, with replay
w, upper = overlay_world("none")
w.w["deployments"] = [dep()]
w.w["free_bytes"] = 50 << 30
w.save()
w.loose_ok()
w.w["boottime"] += 700
w.save()
# the overlay now has changes; make the loose upper dir real
for rel, txt_ in (("bin/ls", "patched"), ("bin/newtool", "new")):
    w.fs(upper + "/" + rel, txt_)
w.fs("/usr/bin/ls", "orig")
w.fs("/usr/bin/rm", "orig")
sc = {"whiteouts": [w.d + "/fs" + upper + "/bin/rm"], "opaque": {}, "redirect": {}}
json.dump(sc, open(w.d + "/overlay.json", "w"))
w.fs(upper + "/bin/rm", "")
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
calls = w.mutating()
check("hotfix: order of calls is usr-overlay, umount /usr, unlock --hotfix", calls == [[P.BOOTC, "usr-overlay"], P.UMOUNT_USR, P.STATE_CMD["unlock_hotfix"]], calls)
check("hotfix: the changes are replayed into the new overlay (A, M, D)",
      w.read("/usr/bin/newtool") == "new" and w.read("/usr/bin/ls") == "patched" and w.read("/usr/bin/rm") is None, (w.read("/usr/bin/newtool"), w.read("/usr/bin/ls"), w.read("/usr/bin/rm")))
check("hotfix: success ends with the line", r.stdout.endswith("\n\nreturn while you can.\n"), r.stdout + r.stderr)
mk = w.read("/var/lib/pry/tainted") or ""
check("hotfix: marker says hotfix and keeps the open-since of loose", "level=hotfix" in mk and "since=%d" % T0 in mk, mk)
# failure of unlock after umount: loose overlay is put back
w.fs("/var/lib/pry/tainted", "level=loose\nsince=%d\nsince_boottime=1\nboot_id=b98cf58d-fac3-4af6-b83a-7bdcdbe4864b\ndeployment=%s.0\nreset_pending=0\n" % (T0, CS))
w.w["deployments"] = [dep(unlocked="development")]; w.w["fail"] = {" ".join(P.STATE_CMD["unlock_hotfix"]): "ostree: boom"}; w.save()
w.w["boottime"] += 10; w.save()
calls0 = len(w.mutating())
r = w.pry("hotfix", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
after = w.mutating()[calls0:]
check("hotfix: failed unlock -> P0801, loose overlay mounted again, no joke",
      w.code(r) == "P0801" and after[0] == P.UMOUNT_USR and after[-1][:3] == [P.MOUNT, "-t", "overlay"] and "return while" not in r.stdout, (r.stderr, after))

check("hotfix: /usr is detached lazily (a plain umount of a busy /usr always fails)", P.UMOUNT_USR == [P.UMOUNT, "--lazy", "/usr"])
check("--machine=X is the same as --machine X, and the nonce never reaches the log", P.split_eq(["loose", "--machine=abc", "--attest=123456"]) == ["loose", "--machine", "abc", "--attest=123456"])
w = World(); w.pry("loose", "--attest=000000", "--machine=0123456789abcdef0123456789abcdef")
check("--machine=X: the log has no nonce", "0123456789abcdef" not in (w.read("/var/log/pry.log") or "0123456789abcdef"), w.read("/var/log/pry.log"))
# reset of a hotfix
w = World(); w.w["deployments"] = [dep(unlocked="hotfix", serial=0), dict(dep(booted=False, unlocked="none", serial=0), checksum="f" * 64), dep(booted=False, unlocked="none", serial=1)]; w.save()
r = w.pry("reset", tty=True, stdin="reset\n")
check("reset: another version right after the booted one -> P0802, nothing run", w.code(r) == "P0802" and not w.mutating(), r.stderr)
w = World(); w.w["deployments"] = [dep(unlocked="hotfix", serial=0), dep(booted=False, unlocked="none", serial=1)]; w.save()
r = w.pry("reset", tty=True, stdin="no\n")
check("reset: hotfix + wrong confirmation -> P0108, nothing run", w.code(r) == "P0108" and not w.mutating(), r.stderr)
r = w.pry("reset", tty=True, stdin="reset\n")
check("reset: hotfix + confirmation -> bootc rollback, then the joke", w.mutating() == [P.STATE_CMD["rollback"]] and r.stdout.endswith("return while you can.\n"), r.stdout + r.stderr)
w = World(); w.w["deployments"] = [dep(unlocked="hotfix")]; w.save()
check("reset: hotfix without a pristine rollback deployment -> P0802", w.code(w.pry("reset", tty=True, stdin="reset\n")) == "P0802")
w = World(); w.w["deployments"] = [dep(unlocked="hotfix", serial=0), dep(booted=False, unlocked="none", serial=1)]; w.save()
r = w.pry("reset")
check("reset: hotfix without terminal and nonce -> P0901", w.code(r) == "P0901", r.stderr)
n = json.loads(w.pry("--json", "explain").stdout)["result"]["nonce"]
check("reset: hotfix with a machine nonce works", w.pry("reset", "--machine", n).returncode == 0 and w.mutating() == [P.STATE_CMD["rollback"]])
w = World(); check("reset: nothing open -> P0802", w.code(w.pry("reset", tty=True, stdin="reset\n")) == "P0802")
w = World(); w.w["deployments"] = [dep(unlocked="transient")]; w.ready()
check("loose: a read-only overlay made by someone else is refused (P0802)", w.code(w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")) == "P0802")
w = World(); w.ready(); w.w["fail"] = {" ".join(P.STATE_CMD["unlock_loose"]): "bootc: not allowed"}; w.save()
r = w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n")
check("loose: mechanism failure -> P0801 with its message, no marker, no joke", w.code(r) == "P0801" and "bootc: not allowed" in r.stderr and w.read("/var/lib/pry/tainted") is None and "return while" not in r.stdout, r.stderr)
w = World(); r = w.pry("graft")
check("graft: diagnostic that the level is not implemented", w.code(r) == "P0701" and not w.mutating(), r.stderr)

# P0430
w, _ = World(), None
w.fs("/var/lib/pry/tainted", "level=hotfix\nsince=%d\nsince_boottime=1\nboot_id=x\ndeployment=%s.0\nreset_pending=0\n" % (T0 - 31 * 86400, CS))
r = w.pry("arm")
check("P0430: warning after 31 days open, command still succeeds", "warning[P0430]" in r.stderr and r.returncode == 0 and "is not fatal" in r.stderr, r.stderr)
w.fs("/var/lib/pry/tainted", "level=hotfix\nsince=%d\nsince_boottime=1\nboot_id=x\ndeployment=%s.0\nreset_pending=0\n" % (T0 - 29 * 86400, CS))
w.fs("/var/lib/pry/tainted", "level=loose\nsince=%d\n" % (T0 - 31 * 86400))
w.fs("/proc/self/mountinfo", "61 1 0:45 / /usr ro - composefs composefs ro\n")
check("P0430: closed by a restart: no warning, and the marker is gone", "P0430" not in w.pry("arm").stderr and w.read("/var/lib/pry/tainted") is None)
os.unlink(w.d + "/fs/proc/self/mountinfo")
w.fs("/var/lib/pry/tainted", "level=hotfix\nsince=%d\n" % (T0 - 29 * 86400))
check("P0430: no warning after 29 days", "P0430" not in w.pry("arm").stderr)

# profile.d snippet
snip = open(SNIPPET).read()
mi = tempfile.mkstemp(dir=tmp)[1]
def run_snip(mountinfo, interactive=True, marker=None):
    open(mi, "w").write(mountinfo)
    s = snip.replace("/proc/self/mountinfo", mi)
    if marker is not None:
        mkf = tempfile.mkstemp(dir=tmp)[1]; open(mkf, "w").write(marker); s = s.replace("/var/lib/pry/tainted", mkf)
    else:
        s = s.replace("/var/lib/pry/tainted", "/nonexistent/x")
    f = tempfile.mkstemp(dir=tmp)[1]; open(f, "w").write(s)
    cmd = ["bash", "-i", "-c", ". %s" % f] if interactive else ["bash", "-c", ". %s" % f]
    r = subprocess.run(cmd, capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, stdin=subprocess.DEVNULL)
    return "\n".join(l for l in r.stderr.splitlines() if l.startswith("pry:")), r.stdout
NORMAL = "52 1 0:43 / / ro,relatime shared:1 - overlay composefs ro\n49 52 0:38 /x /etc rw - btrfs /dev/x rw\n"
OPEN = NORMAL + "70 52 0:80 / /usr rw,relatime shared:9 - overlay overlay rw,lowerdir=usr\n"
check("profile.d: silent on a normal system", run_snip(NORMAL) == ("", ""))
e, o = run_snip(OPEN, marker="level=hotfix\nsince=1\n")
check("profile.d: one line when an overlay is on /usr (level from the marker)", e.count("\n") == 0 and e.startswith("pry: /usr is writable (hotfix)"), e)
check("profile.d: silent in non-interactive shells", run_snip(OPEN, interactive=False) == ("", ""))
check("profile.d: a bind mount on /usr (not overlay) is silent", run_snip(NORMAL + "70 52 0:80 / /usr ro - ext4 /dev/x ro\n") == ("", ""))

# ======================================================================================================================
# 8. docs: complete both ways, generated from one source, no drift
codes = set(P.CODES)
man7 = {f[len("pry-"):-2] for f in os.listdir(os.path.join(SF, "usr/share/man/man7")) if re.fullmatch(r"pry-P\d{4}\.7", f)}
md = {f[len("pry-"):-3] for f in os.listdir(os.path.join(SF, "usr/share/doc/pry")) if re.fullmatch(r"pry-P\d{4}\.md", f)}
check("docs: every code in the program has a man page", not (codes - man7), codes - man7)
check("docs: every code in the program has a Markdown page", not (codes - md), codes - md)
check("docs: no page without a code in the program", not (man7 - codes) and not (md - codes), (man7 - codes, md - codes))
used = set(re.findall(r'"(P\d{4})"', src_lib))
check("docs: every code the program can raise is in the catalog", used <= codes, used - codes)
check("docs: every catalog code except the reserved ones is raised somewhere (no dead pages)",
      {c for c in codes if P.CODES[c].implemented} <= used, {c for c in codes if P.CODES[c].implemented} - used)
for kind, d, ext in (("man", os.path.join(SF, "usr/share/man/man7"), ".7"), ("md", os.path.join(SF, "usr/share/doc/pry"), ".md")):
    bad = []
    for c in codes:
        text = open(os.path.join(d, "pry-%s%s" % (c, ext))).read()
        for sec in ("MEANING", "GATE", "RATIONALE", "STATE", "RESOLUTION", "VERIFICATION", "SEE ALSO"):
            if (".SH %s\n" % sec if kind == "man" else "## %s\n" % sec) not in text:
                bad.append((c, sec))
    check("docs: every code page (%s) has the 7 sections" % kind, not bad, bad[:5])
for name in ("man8/pry.8", "man7/pry-gates.7", "man7/pry-errors.7"):
    check("docs: %s exists" % name, os.path.exists(os.path.join(SF, "usr/share/man", name)))
errs = open(os.path.join(SF, "usr/share/doc/pry/pry-errors.md")).read()
check("docs: pry-errors lists every code", all(c in errs for c in codes))
r = subprocess.run([sys.executable, "-I", GEN, "--check"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "PRY_LIB_FOR_DOCS": LIB})
check("docs: committed files equal the generator output (one source, no drift)", r.returncode == 0, r.stdout + r.stderr)
check("docs: STATE of every page quotes the catalog (a changed command changes the page)",
      all(P.CODES[c].state in open(os.path.join(SF, "usr/share/doc/pry/pry-%s.md" % c)).read() for c in codes))
for cmdname, argv in P.STATE_CMD.items():
    if cmdname in ("deployments", "put"):
        check("docs: command used for %s appears in a page" % cmdname,
              any(" ".join(argv[1:]) in open(os.path.join(SF, "usr/share/doc/pry/pry-%s.md" % c)).read() for c in codes))
mans_ok = True
for f in os.listdir(os.path.join(SF, "usr/share/man/man7")) + ["../man8/pry.8"]:
    pth = os.path.join(SF, "usr/share/man/man7", f)
    g = subprocess.run(["groff", "-man", "-ww", "-z", pth], capture_output=True, text=True)
    if g.returncode != 0 or g.stderr.strip():
        mans_ok = False
        print("   groff:", f, g.stderr[:100])
check("docs: every man page renders with groff -ww without warnings", mans_ok)

# ======================================================================================================================
# 9. golden diagnostics
GOLD = os.path.join(HERE, "golden")
os.makedirs(GOLD, exist_ok=True)
SENT_ = "x\n"


def golden(name, text):
    p = os.path.join(GOLD, name + ".txt")
    if os.environ.get("UPDATE_GOLDEN"):
        open(p, "w").write(text)
    try:
        want = open(p).read()
    except OSError:
        want = None
    check("golden: " + name, text == want, "\n--- got\n%s--- want\n%s" % (text, want))


def gold_world(**changes):
    w = World(); w.ready(); w.w.update(changes); w.save(); return w


w = gold_world(deployments=[dep(pinned=False), dep(booted=False, pinned=False, checksum=CS2)])
golden("P0207", w.pry("loose", "--attest=" + w.token(), tty=True, stdin=SENT + "\n").stderr)
spec = ("pry: error[P0207]: unsatisfied precondition in instantiation of 'gate<level::loose, 2>'\n"
        "  --> /sysroot/ostree/deploy/default/deploy/%s.0\n   |\n"
        "   | deployment[0] { booted: true, pinned: false, staged: false }\n"
        "   |                               ^^^^^^^^^^^^^ expected `true`\n   |\n"
        "   = note: required by 'level::loose' -> 'gate<2>' -> 'invariant<rollback_reachable>'\n"
        "   = note: candidate deployments considered: 2 (0 pinned)\n"
        "error: aborting; 6 gate(s) not evaluated (P0207 is fatal)\n") % CS
check("golden: P0207 has exactly the shape of the approved spec example", open(os.path.join(GOLD, "P0207.txt")).read() == spec)
w = gold_world(); golden("P0103", w.pry("loose", tty=True, stdin="x\n").stderr)
w = gold_world(deployments=[dep(booted=False, staged=True, checksum=CS2), dep()]); golden("P0211", w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n").stderr)
w = gold_world(put=[{"number": 3, "epoch": T0 - 30 * 3600, "pinned": True}]); golden("P0302", w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n").stderr)
w = World(); w.pry("arm"); w.w["boottime"] += 23; w.save(); golden("P0405", w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n").stderr)
w = gold_world(); w.fs("/sys/class/power_supply/ACAD/online", "0\n"); w.fs("/sys/class/power_supply/BAT0/capacity", "12\n"); golden("P0603", w.pry("loose", "--attest=" + w.token(), tty=True, stdin="x\n").stderr)
w = gold_world(); _e = w.pry("loose", "--attest=" + w.token(), tty=True, stdin="I accept\n").stderr
golden("P0108", _e[_e.index("pry: error"):])
w = gold_world(); golden("P0901", w.pry("loose", "--attest=" + w.token()).stderr)
w = gold_world(); golden("P0501", w.pry("loose", user=None, tty=True, stdin="x\n").stderr)
w = World(); golden("P0701", w.pry("graft").stderr)
w = World(); w.fs("/var/lib/pry/tainted", "level=hotfix\nsince=%d\nsince_boottime=1\nboot_id=x\ndeployment=%s.0\nreset_pending=0\n" % (T0 - 40 * 86400, CS)); golden("P0430", w.pry("arm").stderr)
gd = open(os.path.join(SF, "usr/share/doc/pry/pry-gates.md")).read()
ex = open(os.path.join(GOLD, "P0207.txt")).read().replace(CS, "<checksum>")
check("docs: the failure example in pry-gates is the real output of pry (golden P0207)", ex in gd, ex)
shape_ok = True
for f in os.listdir(GOLD):
    t = open(os.path.join(GOLD, f)).read()
    first = t.splitlines()[0]
    last = t.splitlines()[-1]
    if not re.match(r"pry: (error|warning)\[P\d{4}\]: ", first) or not re.match(r"(error: aborting|warning: continuing)", last) or "help:" in t.replace("help: no help is emitted for this diagnostic", "") or "!" in t:
        shape_ok = False
check("golden: all diagnostics share the compiler shape, no hints, no jokes", shape_ok)
check("golden: at least 10 diagnostics have a golden file", len(os.listdir(GOLD)) >= 10, len(os.listdir(GOLD)))

# ======================================================================================================================
print("\n%d passed, %d failed" % (passes, len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
