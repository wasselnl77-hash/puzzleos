"""pzck for a system made in `puzzle install manual`. It only reads and judges; it says what is wrong, not how to fix it."""
import glob
import json
import os
import re
import stat
import sys
import tempfile

from . import inst, kernelck
from .icodes import Diag

HAND = "/etc/puzzle/hand"
ORIGIN = "ostree-image-signed:containers-storage:localhost/puzzleos-custom:current"
LOCAL = "localhost/puzzleos-custom"


def hand_module():
    """The same reading of the Containerfile that pzup uses in the installed system."""
    if inst.PZ_LIB not in sys.path:
        sys.path.insert(0, inst.PZ_LIB)
    from pzlib import hand
    return hand


def manual_mode(env):
    return os.path.exists(env.p(inst.MODE_FILE))


def manual(env, dep):
    return manual_mode(env) or os.path.lexists(dep["dir"] + HAND + "/Containerfile")


def within(root, path):
    """path (absolute, inside the system rooted at root) with its links followed inside that system."""
    parts, done, hops = [x for x in path.split("/") if x], "", 0
    while parts:
        part = parts.pop(0)
        if part == "..":
            done = os.path.dirname(done)
            continue
        here = done + "/" + part
        if os.path.islink(root + here) and hops < 40:
            hops += 1
            to = os.readlink(root + here)
            if to.startswith("/"):
                done = ""
            parts = [x for x in to.split("/") if x not in ("", ".")] + parts
        else:
            done = here
    return root + (done or "/")


def program(root, name):
    for d in ([""] if name.startswith("/") else ["/usr/bin/", "/usr/sbin/", "/usr/libexec/"]):
        p = within(root, d + name)
        if os.path.isfile(p) and os.stat(p).st_mode & 0o111:
            return True
    return False


# ---------------------------------------------------------------- the signature policy (containers-policy.json)
def repo_of(ref):
    ref = ref.split("@")[0]
    head, _, last = ref.rpartition("/")
    return (head + "/" if head else "") + last.split(":")[0]


def scopes(ref):
    yield ref
    parts = repo_of(ref).split("/")
    for i in range(len(parts), 0, -1):
        yield "/".join(parts[:i])
    host = parts[0].split(".")
    for i in range(1, len(host)):
        yield "*." + ".".join(host[i:])
    yield ""


def rules(pol, ref, transport="docker"):
    t = (pol.get("transports") or {}).get(transport) or {}
    for s in scopes(ref):
        if s in t:
            return t[s]
    return pol.get("default")


def signed(r):
    kinds = [x.get("type") for x in r if isinstance(x, dict)] if isinstance(r, list) else []
    return "sigstoreSigned" in kinds and "reject" not in kinds


def bad_keys(root, r):
    """The key files a rule names that are not there or are not public keys."""
    out = []
    for x in r:
        if not isinstance(x, dict) or x.get("type") != "sigstoreSigned":
            continue
        paths = [x["keyPath"]] if x.get("keyPath") else list(x.get("keyPaths") or [])
        if not paths and not x.get("keyData") and not x.get("fulcio"):
            out.append("the rule names no key")
        for p in paths:
            if not inst.fingerprint(inst.read(within(root, str(p)))):
                out.append(str(p))
    return out


def policy_at(path):
    try:
        d = json.loads(inst.read(path) or "")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def pulled(env):
    if not inst.mount_of(env, inst.STORAGE):          # podman would remember the wrong thing (pzlib/host.py)
        return []
    rc, out = env.run(["podman", "images", "--format", "{{.Repository}}:{{.Tag}}"])
    return [x for x in out.split() if rc == 0 and "." in x.split("/")[0] and not x.startswith("localhost/")
            and not x.endswith(":<none>")]


def check_trust(env, dep, images):
    out = []
    user = env.p("/root/.config/containers/policy.json")
    host_path = user if os.path.exists(user) else env.p("/etc/containers/policy.json")
    host = policy_at(host_path)
    for ref in sorted(set(images) | set(pulled(env))):
        r = rules(host, ref)
        if not signed(r):
            out.append(Diag("I0511", loc=host_path, notes=["%s is judged by: %s" % (ref, json.dumps(r)[:100])]))
        elif bad_keys(env.root, r):
            out.append(Diag("I0513", loc=host_path, notes=["%s: %s" % (ref, ", ".join(bad_keys(env.root, r)))]))
    d = dep["dir"]
    path = d + "/etc/containers/policy.json"
    new = policy_at(path)
    default = [x.get("type") for x in (new.get("default") or []) if isinstance(x, dict)]
    if default != ["reject"]:
        out.append(Diag("I0512", loc=path, notes=["default: %s" % (", ".join(default) or "none")]))
    for ref in images:
        r = rules(new, ref)
        if not signed(r):
            out.append(Diag("I0512", loc=path, notes=["%s is judged by: %s" % (ref, json.dumps(r)[:100])]))
            continue
        if bad_keys(d, r):
            out.append(Diag("I0513", loc=path, notes=["%s: %s" % (ref, ", ".join(bad_keys(d, r)))]))
        if not attachments(d, ref):
            out.append(Diag("I0514", loc=d + "/etc/containers/registries.d",
                            notes=["no use-sigstore-attachments: true for %s" % repo_of(ref)]))
    store = (new.get("transports") or {}).get("containers-storage") or {}
    local = store.get("", new.get("default"))
    if not isinstance(local, list) or any(isinstance(x, dict) and x.get("type") == "reject" for x in local):
        out.append(Diag("I0515", loc=path, notes=["transports.containers-storage: %s" % (json.dumps(store)[:80])]))
    return out


def attachments(root, ref):
    """Is there a registries.d entry that tells where the signatures of this repository are."""
    on = {}
    for f in sorted(glob.glob(root + "/etc/containers/registries.d/*.yaml")):
        key, section = None, None
        for line in (inst.read(f) or "").splitlines():
            s = line.split(" #")[0].rstrip()
            if not s.strip() or s.lstrip().startswith("#"):
                continue
            ind = len(s) - len(s.lstrip())
            if ind == 0:
                section = s.strip().rstrip(":")
                key = "" if section == "default-docker" else None
            elif section == "docker" and s.endswith(":"):
                key = s.strip().rstrip(":").strip("\"'")
            elif key is not None:
                k, _, v = s.strip().partition(":")
                if k == "use-sigstore-attachments":
                    on[key] = v.strip() == "true"
    for s in scopes(ref):
        if s in on:
            return on[s]
    return False


# ---------------------------------------------------------------- the Containerfile and the image
def check_containerfile(env, dep):
    """(diagnostics, images the Containerfile starts from)"""
    H = hand_module()
    d = dep["dir"]
    f = d + HAND + "/Containerfile"
    if not os.path.isfile(f) or os.path.islink(f):
        return [Diag("I0501", loc=f, notes=["no plain file there"])], []
    out = []
    try:
        bad = H.untrusted(d, 0 if not env.root else os.getuid())
    except Exception as e:
        bad = [str(e)]
    if bad:
        out.append(Diag("I0502", loc=d + HAND, notes=["not root-owned or writable by group or others: " + ", ".join(bad[:4])]))
    images, sources = H.read_uses(inst.read(f) or "")
    unnamed = [x for x in images if "$" in x]
    if unnamed:
        out.append(Diag("I0504", loc=f, notes=["no value is known for the variable in: " + " ".join(unnamed[:4])]))
    gone = H.missing_sources(d + HAND, sources)
    if gone:
        out.append(Diag("I0503", loc=f, notes=["copied from the directory of the Containerfile and not in it: " + " ".join(gone[:6])]))
    return out, images


def check_image(env, path, dep):
    d = dep["dir"]
    out = []
    missing = []
    if not glob.glob(d + "/usr/lib/modules/*/vmlinuz"):
        missing.append("no kernel below /usr/lib/modules")
    if not program(d, "bootc"):
        missing.append("no bootc")
    if missing:
        out.append(Diag("I0522", loc=d, notes=missing))
    origin = inst.read(d + ".origin") or ""
    m = re.search(r"^container-image-reference=(.*)$", origin, re.M)
    if not m or m.group(1).strip() != ORIGIN:
        out.append(Diag("I0521", loc=d + ".origin", notes=["follows: %s" % (m.group(1) if m else "nothing"), "expected: " + ORIGIN]))
    lacks = []
    if not program(d, "pzup"):
        lacks.append("no /usr/bin/pzup")
    if not os.path.isfile(within(d, "/usr/lib/puzzle/pz/pzlib/hand.py")):
        lacks.append("the pz tools of the image cannot build from a Containerfile")
    unit = inst.read(within(d, "/usr/lib/systemd/system/puzzle-up.service")) or ""
    if HAND + "/Containerfile" not in unit:
        lacks.append("no puzzle-up.service that runs for a Containerfile")
    if not os.path.islink(d + "/etc/systemd/system/timers.target.wants/puzzle-up.timer"):
        lacks.append("puzzle-up.timer is not enabled")
    if lacks:
        out.append(Diag("I0523", loc=d, notes=lacks))
    return out


def check_login_screen(dep):
    d = dep["dir"]
    etc = d + "/etc/systemd/system"
    if not glob.glob(etc + "/*.wants/greetd.service") and \
            os.path.basename(os.readlink(etc + "/display-manager.service") if os.path.islink(etc + "/display-manager.service") else "") != "greetd.service":
        return []
    want = []
    conf = inst.read(d + "/etc/greetd/config.toml") or ""
    want += [m.split()[0] for m in re.findall(r"""^\s*command\s*=\s*["']([^"']+)""", conf, re.M)]
    want += [l.split()[0] for l in (inst.read(d + "/etc/greetd/environments") or "").splitlines()
             if l.strip() and not l.startswith("#")]
    gone = [w for w in want if not program(d, w)]
    if gone or not conf:
        return [Diag("I0524", loc=d + "/etc/greetd", notes=["greetd is enabled; not there or not executable: " +
                                                             (" ".join(gone) or "/etc/greetd/config.toml")])]
    return []


def check_login(env, dep):
    """An ordinary account that can log in: a password, a shell that exists, a home folder of its own."""
    users, _ = inst.accounts(dep)
    shells, homes = {}, {}
    for line in (inst.read(dep["dir"] + "/etc/passwd") or "").splitlines():
        f = line.split(":")
        if len(f) >= 7:
            homes[f[0]], shells[f[0]] = f[5], f[6]
    why = []
    for name, v in users.items():
        if not 1000 <= v["uid"] <= 59999 or not inst.usable(v.get("hash")):
            continue
        shell = shells.get(name) or "/bin/sh"
        home = homes.get(name) or ""
        real = dep["var"] + "/home/" + home[len("/var/home/"):] if home.startswith("/var/home/") else \
            dep["var"] + "/home/" + home[len("/home/"):] if home.startswith("/home/") else within(dep["dir"], home or "/nonexistent")
        if os.path.basename(shell) in ("nologin", "false") or not program(dep["dir"], shell):
            why.append("%s: the shell %s is not a program of the new system" % (name, shell))
        elif not os.path.isdir(real):
            why.append("%s: the home folder %s does not exist" % (name, home))
        elif not env.root and os.stat(real).st_uid != v["uid"]:
            why.append("%s: %s belongs to uid %d" % (name, home, os.stat(real).st_uid))
        else:
            return []
    return [Diag("I0333", loc=dep["dir"] + "/etc/passwd", notes=why or ["no account with uid 1000 or above has a password"])]


# ---------------------------------------------------------------- tables
def fstab_lines(dep):
    return [l.split() for l in (inst.read(dep["dir"] + "/etc/fstab") or "").splitlines()
            if len(l.split()) >= 4 and not l.lstrip().startswith("#")]


def check_tables(env, t, path, dep):
    out = []
    f = dep["dir"] + "/etc/fstab"
    lines = fstab_lines(dep)
    store = inst.mount_of(env, inst.STORAGE)
    if not store:
        out.append(Diag("I0118", loc=inst.STORAGE, notes=["findmnt -M %s: not a mount point" % inst.STORAGE]))
    else:
        have = [x for x in lines if x[1].rstrip("/") == inst.STORAGE]
        sub = "subvol=" + (store["subvol"] or "")
        ok = [x for x in have if x[0].lower() == "uuid=%s" % (store.get("uuid") or "").lower() and x[2] == store.get("fstype")
              and (not store["subvol"] or any(o.replace("subvol=/", "subvol=") == sub for o in x[3].split(",")))]
        if not ok:
            out.append(Diag("I0352", loc=f, notes=["the image was built in UUID %s %s, mounted at %s" % (store.get("uuid"), sub, inst.STORAGE),
                                                   "fstab has: " + (" ".join(have[0]) if have else "no line for " + inst.STORAGE)]))
    mine = [x for x in lines if x[2] == "btrfs" and x[0].lower() == "uuid=%s" % (t.uuid or "").lower()]
    if mine:
        rc, text = env.run(["btrfs", "subvolume", "list", path])
        names = set(re.findall(r" path (\S+)$", text, re.M))
        for x in mine:
            for o in x[3].split(","):
                if o.startswith("subvol=") and rc == 0 and o[7:].strip("/") not in names:
                    out.append(Diag("I0351", loc=f, snippet=[(" ".join(x), o, "no such subvolume")]))
    return out


def check_crypttab(env, t, dep):
    if not t.luks:
        return []
    f = dep["dir"] + "/etc/crypttab"
    rows = [l.split() for l in (inst.read(f) or "").splitlines() if l.split() and not l.lstrip().startswith("#")]
    out, named = [], False
    for x in rows:
        src = x[1] if len(x) > 1 else ""
        if src.lower() == "uuid=%s" % (t.luks["uuid"] or "").lower() or src == t.luks["dev"]:
            named = True
        elif src.startswith("UUID=") and not inst.blkid_uuid_exists(env, src[5:]):
            out.append(Diag("I0354", loc=f, snippet=[(" ".join(x), src, "no such device")]))
    if not named:
        out.append(Diag("I0354", loc=f, notes=["the root is inside %s (UUID %s); no line names it" % (t.luks["dev"], t.luks["uuid"])]))
    return out


# ---------------------------------------------------------------- SELinux labels
def mislabeled(env, dep):
    """What setfiles would change, asked with -n: nothing is written. None if it could not be asked."""
    pol = os.path.join(dep["dir"], inst.POLICY)
    if not os.path.exists(pol):
        return None
    bins = sorted(glob.glob(os.path.normpath(os.path.join(os.path.dirname(pol), "../../policy/policy.*"))))
    sf = ["setfiles", "-n", "-v"] + (["-c", bins[-1]] if bins else [])
    out = []

    def ask(root, *what):
        rc, text = env.run(sf + ["-r", root, pol] + list(what))
        if rc != 0:
            out.append("setfiles exited with status %d below %s" % (rc, what[0]))
        out.extend(re.sub(r"^Would relabel %s" % re.escape(root), "", l) for l in text.splitlines() if l.startswith("Would relabel "))

    ask(dep["dir"], dep["dir"] + "/etc")
    for sub, prefix in ((dep["var"], "/var"), (env.p(inst.STORAGE), "/var/lib/containers")):
        if prefix == "/var" and not os.path.isdir(sub + "/home"):
            continue
        tmp = tempfile.mkdtemp(prefix="pzck-", dir=env.p("/run") if os.path.isdir(env.p("/run")) else None)
        at = tmp + prefix
        try:
            os.makedirs(at)
            if env.run(["mount", "--bind", sub, at])[0] == 0:
                if prefix == "/var":
                    ask(tmp, at + "/home")
                else:
                    ask(tmp, "-e", at + "/storage", "-e", at + "/tmp", at)      # storage: podman labels what it writes
        finally:
            env.run(["umount", at])
            try:
                for d in sorted((x[0] for x in os.walk(tmp)), key=len, reverse=True):
                    os.rmdir(d)
            except OSError:
                pass
    return out


def check_labels(env, dep):
    out = mislabeled(env, dep)
    if not out:
        return []
    return [Diag("I0530", loc=dep["dir"], notes=["%d paths with another label than the policy of the new system gives them" % len(out)]
                 + [x.strip()[:110] for x in out[:4]])]


def checks(env, t, path, dep):
    out, images = check_containerfile(env, dep)
    out += check_trust(env, dep, images)
    out += check_image(env, path, dep)
    out += check_login_screen(dep)
    out += check_login(env, dep)
    out += check_tables(env, t, path, dep)
    out += check_crypttab(env, t, dep)
    out += kernelck.checks(env, t, dep)
    if re.search(r"/put-auto\.timer$", "\n".join(glob.glob(dep["dir"] + "/etc/systemd/system/timers.target.wants/*")), re.M):
        if not any(x[1] == "/var/home" and "subvol=" in x[3] for x in fstab_lines(dep)):
            out.append(Diag("I0360", loc=dep["dir"] + "/etc/fstab", notes=["put-auto.timer is enabled", "fstab: no /var/home entry with subvol="]))
    return out + check_labels(env, dep)


def state_files(env, dep):
    """What pzseal compares on top of the usual files."""
    d = dep["dir"]
    out = sorted(glob.glob(d + "/etc/containers/registries.d/*")) + [d + ".origin", env.p("/etc/containers/policy.json")]
    for root, dirs, fs in os.walk(d + HAND):
        dirs.sort()
        out += [os.path.join(root, n) for n in sorted(fs)]
    return out
