"""Plan, space check, build, checks of the built image, tags. Everything that starts a program goes through host.run()."""
import re
import json
import os
import time

from . import consts as C
from . import gen
from . import puzzles as Z
from . import recipe as R
from . import resolve
from . import store
from .errors import PzError

GiB = 1 << 30
H_OK = type("R", (), {"rc": 0, "out": "", "err": ""})()
# Estimates used BEFORE anything is pulled (measured on 2026-12-19 with base-main and the tools image, see ref-pieces.md).
PULL_ESTIMATE = {"base": 7 * GiB, "tools": 8 * GiB}
PULL_DOWNLOAD = {"base": 3.3 * GiB, "tools": 3.3 * GiB}   # compressed, measured 2026-12-20
WORK_SPACE = 3 * GiB            # layers of the build itself, the commit, headroom
PER_PACKAGE = 60 << 20          # unpacked size, on average
SYSROOT_EXTRA = 1 * GiB

CHECK_SCRIPTS = [
    ("the kernel is there", "test -n \"$(ls /usr/lib/modules/*/vmlinuz 2>/dev/null)\""),
    ("SELinux policy and labels are there",
     "grep -q '^SELINUX=enforcing' /etc/selinux/config && test -s /etc/selinux/targeted/contexts/files/file_contexts"),
    ("the signature policy rejects unsigned images and knows the PuzzleOS key",
     "python3 -I -c \"import json;d=json.load(open('/etc/containers/policy.json'));"
     "assert d['default'][0]['type']=='reject';"
     "assert 'ghcr.io/wasselnl77-hash/puzzleos:latest' in d['transports']['docker']\""),
    ("NetworkManager is installed and enabled", "test -x /usr/sbin/NetworkManager && systemctl is-enabled NetworkManager.service"),
    ("the pz commands are there, so you can go on", "test -x /usr/bin/pzmk && test -x /usr/bin/pzback && test -x /usr/bin/pzsw"),
]


SESSION_CHECK = r"""s=$1
for d in /usr/share/wayland-sessions /usr/share/xsessions; do
    f=$d/$s.desktop
    if [ -f "$f" ]; then
        c=$(sed -n 's/^Exec=//p' "$f" | head -1 | cut -d' ' -f1)
        command -v "$c" >/dev/null && exit 0
        echo "the session $s starts $c, which is not installed"; exit 1
    fi
done
if grep -qx -- "$s" /etc/greetd/environments 2>/dev/null && command -v "$s" >/dev/null; then exit 0; fi
echo "there is no login session called $s"; exit 1"""
ANY_SESSION = "ls /usr/share/wayland-sessions/*.desktop /usr/share/xsessions/*.desktop 2>/dev/null | head -1 | grep -q desktop"
LOGIN_SCREEN = ("systemctl list-unit-files --state=enabled --no-legend | grep -E '^(greetd|sddm|plasmalogin|gdm|lightdm|cosmic-greeter)' || "
                "{ echo 'no display manager is enabled'; exit 1; }")
TEXT_LOGIN = r"""test "$(readlink /etc/systemd/system/default.target)" = /usr/lib/systemd/system/multi-user.target || { echo "the system does not start in text mode"; exit 1; }
if systemctl list-unit-files --state=enabled --no-legend | grep -E '^(greetd|sddm|plasmalogin|gdm|lightdm|cosmic-greeter)'; then echo "a display manager is enabled"; exit 1; fi
test -x /usr/sbin/agetty || test -x /usr/bin/agetty || { echo "agetty is missing"; exit 1; }
systemctl cat getty@.service >/dev/null && test -x /usr/bin/fastfetch && test -x /usr/bin/nmtui && test -f /etc/profile.d/pz-none.sh"""


def session_checks(plan):
    if plan.session == "tty":
        return [("a text login exists on the console, with fastfetch and nmtui", ["/bin/bash", "-c", TEXT_LOGIN])]
    if plan.session:
        return [("the login session '%s' exists and starts a program that is installed" % plan.session,
                 ["/bin/bash", "-c", SESSION_CHECK, "pz", plan.session]),
                ("a login screen is enabled", ["/bin/bash", "-c", LOGIN_SCREEN])]
    return [("a desktop session is there", ["/bin/bash", "-c", ANY_SESSION]), ("a login screen is enabled", ["/bin/bash", "-c", LOGIN_SCREEN])]


def storage_dir(host):
    if host.rootless and not host.root:
        return os.path.join(os.environ.get("HOME", "/"), ".local/share/containers")
    return C.STORAGE


def tag(host, name):
    return "%s:%s" % (Z.image_repo(host), name)


def built_id(path):
    try:
        with open(path) as f:
            iid = f.read().strip()
    except OSError:
        iid = ""
    iid = iid[len("sha256:"):] if iid.startswith("sha256:") else iid
    if not re.fullmatch(r"[0-9a-f]{64}", iid):
        raise PzError("podman did not say which image it built, so nothing was changed", 4)
    return iid


def new_iid_file(logp):
    path = logp + ".iid"
    if os.path.lexists(path):
        os.remove(path)
    return path


def make_plan(host, recipe=None):
    recipe = recipe or store.load_recipe(host)
    from . import pieces as P
    pieces, errors = P.load_all(host)
    return recipe, resolve.resolve(recipe, pieces, errors)


def own_ref(host):
    """The PuzzleOS image this system follows: somebody on a testing build gets the tools of that build, not older ones."""
    r = host.run([C.BOOTC, "status", "--json"])
    try:
        img = ((json.loads(r.out).get("spec") or {}).get("image") or {}) if r.rc == 0 else {}
    except ValueError:
        return None
    ref = img.get("image") or ""
    name = C.OFFICIAL.rsplit(":", 1)[0]
    return ref if img.get("transport") == "registry" and re.fullmatch(re.escape(name) + r":[A-Za-z0-9_][A-Za-z0-9._-]{0,127}", ref) else None


def follow(host, lock):
    """The channel under a PuzzleOS system of your own: the one this system follows, or the last build was made from.
    Only channels that move: a system that stays on one build for ever would never get an update."""
    ref = own_ref(host) or ((lock or {}).get("base") or {}).get("ref") or ""
    return ref if re.fullmatch(re.escape(C.OFFICIAL.rsplit(":", 1)[0]) + r":(testing|nvidia|nvidia-testing)", ref) else None


def pull_refs(plan, tools_image, base=None):
    refs = {"base": base if base and plan.base == C.BASE_PUZZLEOS else plan.base_ref}
    if plan.base == C.BASE_UBLUE:
        refs["tools"] = tools_image or C.OFFICIAL
    return refs


def image_exists(host, ref):
    return host.run([C.PODMAN, "image", "exists", ref]).rc == 0


def image_size(host, ref):
    r = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Size}}", ref])
    try:
        return int(r.out.strip()) if r.rc == 0 else None
    except ValueError:
        return None


def space_needed(host, plan, refs):
    need = WORK_SPACE + PER_PACKAGE * len(plan.packages)
    for what, ref in sorted(refs.items()):
        if not image_exists(host, ref):
            need += PULL_ESTIMATE[what]
    return need


def estimate(host, plan, refs):
    """What a build will cost, before anything is pulled: bytes to download and bytes of disk."""
    down = C.DOWNLOAD_PER_PACKAGE * len(plan.packages)
    for what, ref in sorted(refs.items()):
        if not image_exists(host, ref):
            down += PULL_DOWNLOAD[what]
    return {"download": down, "space": space_needed(host, plan, refs) + SYSROOT_EXTRA}


def check_space(host, plan, refs):
    need = space_needed(host, plan, refs)
    free = host.free_bytes(storage_dir(host))
    if free < need:
        raise PzError("not enough disk space to build: %.1f GiB free in %s, about %.1f GiB needed. Free space first "
                      "(see 'Freeing disk space' in the pieces guide), or choose fewer pieces. Nothing was changed."
                      % (free / GiB, C.STORAGE, need / GiB), 1)
    return need, free


def pull_and_lock(host, plan, refs, say):
    lock = {}
    for what, ref in sorted(refs.items()):
        if what == "tools" and ref.startswith("localhost/") and image_exists(host, ref):
            say("using the local tools image %s (testing only)" % ref)
            r = H_OK
        else:
            say("pulling %s (the signature policy of this system decides whether it is accepted)" % ref)
            r = host.run([C.PODMAN, "pull", "--quiet", ref])
        if r.rc != 0:
            raise PzError("could not pull %s, so nothing was built. %s\nIf it says a signature is missing, the image is "
                          "not signed; pz never builds from an unsigned image." % (ref, r.err.strip()[-400:]), 4)
        d = host.run([C.PODMAN, "image", "inspect", "--format", "{{.Digest}}", ref])
        digest = d.out.strip()
        if d.rc != 0 or not C.RE_DIGEST.fullmatch(digest):
            raise PzError("could not read the digest of %s" % ref, 4)
        lock[what] = {"ref": ref, "digest": digest}
    lock.setdefault("tools", None)
    return lock


def missing_names(host, rec):
    """Names of the recipe's own packages and Flatpak apps that the enabled repositories / Flathub do not have."""
    return lookup(host, rec.packages, rec.flatpaks)


def lookup(host, packages, flatpaks):
    out = []
    if packages:
        r = host.run([C.DNF5, "repoquery", "--available", "--queryformat", "%{name}\\n"] + list(packages), timeout=600)
        if r.rc != 0:
            raise PzError("could not look the packages up in the repositories, so nothing was built: %s" % (r.err.strip()[-200:] or "no answer"), 4)
        have = set(r.out.split())
        out += ["package " + x for x in packages if x not in have]
    for f in flatpaks:
        r = host.run([C.FLATPAK, "remote-info", "--system", "flathub", f], timeout=120)
        if r.rc != 0:
            if "Nothing matches" in r.err or "not found" in r.err.lower():
                out.append("flatpak " + f)
            else:
                raise PzError("could not look %s up on Flathub, so nothing was built: %s" % (f, r.err.strip()[-200:] or "no answer"), 4)
    return out


RE_TERM = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{1,39}")


def search(host, term, limit=8):
    """A short search for the 'Anything else?' screen. Returns lines 'package NAME  summary' / 'flatpak ID  name'; may be empty."""
    if not RE_TERM.fullmatch(term):
        raise PzError("search words are letters, digits and . _ + - (at least 2)")
    out = []
    r = host.run([C.DNF5, "repoquery", "--available", "--latest-limit=1", "--queryformat", "%{name}\\t%{summary}\\n", "*%s*" % term], timeout=120)
    if r.rc == 0:
        rows = sorted({tuple(x.split("\t", 1)) for x in r.out.splitlines() if "\t" in x}, key=lambda t: (t[0] != term, len(t[0]), t[0]))
        out += ["package %s  %s" % t for t in rows[:limit]]
    r = host.run([C.FLATPAK, "search", "--columns=application,name", term], timeout=60)
    if r.rc == 0:
        for line in r.out.splitlines()[:4]:
            if "\t" in line and C.RE_FLATPAK.fullmatch(line.split("\t")[0]):
                out.append("flatpak %s  %s" % tuple(line.split("\t", 1)))
    return out


def run_checks(host, plan, img, say):
    """Runs the checks inside the built image. Returns [(name, ok, detail)]."""
    results = []
    checks = [(n, ["/bin/bash", "-c", s]) for n, s in CHECK_SCRIPTS] + session_checks(plan)
    if plan.services:
        checks.append(("the services of the pieces are enabled", ["/bin/bash", "-c", "systemctl is-enabled " + " ".join(plan.services)]))
    for name, argv in checks:
        r = host.run([C.PODMAN, "run", "--rm", "--network=none", img] + argv)
        results.append((name, r.rc == 0, (r.out + r.err).strip()[-200:]))
    r = host.run([C.PODMAN, "run", "--rm", "--network=none", img, "/usr/bin/bootc", "container", "lint"])
    results.append(("bootc container lint passes", r.rc == 0, (r.out + r.err).strip()[-300:]))
    return results


def build(host, plan, recipe, refs, say, stream=True, assume_yes=True):
    """The whole build. Returns the new state['built'] dict. A failure leaves :current untouched."""
    rsha = R.digest(recipe)
    lock = pull_and_lock(host, plan, refs, say)
    text = gen.containerfile(plan, lock, rsha, host.puzzle)
    bdir = host.path(Z.build_dir(host))
    trusted = 0 if host.is_root else None
    gen.stage_context(host, plan, bdir, text, trusted)
    lock_doc = {"recipe_sha256": rsha, "base": lock["base"], "tools": lock["tools"],
                "pieces": {p.name: p.sha256 for p in plan.order}, "tool_list": "image"}
    store.save_json(host, Z.lock_file(host), lock_doc)
    logp = host.path(Z.log_file(host))
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    iidf = new_iid_file(logp)
    say("building %s (this takes a while; the log is %s)" % (tag(host, C.TAG_NEXT), Z.log_file(host)))
    with open(logp, "w") as log:
        r = host.run([C.PODMAN, "build", "--pull=never", "--layers=false", "--iidfile", iidf, "--tag", tag(host, C.TAG_NEXT),
                      "--file", bdir + "/Containerfile", bdir], stream=stream, log=log)
        if r.rc != 0:
            host.run([C.PODMAN, "rmi", "--ignore", tag(host, C.TAG_NEXT)])
            raise PzError("the build failed (podman exit %d). Your last good image is unchanged. Log: %s" % (r.rc, Z.log_file(host)), 4)
    iid = built_id(iidf)
    say("checking the built image")
    results = run_checks(host, plan, iid, say)
    for name, ok, detail in results:
        say("  [%s] %s" % ("ok" if ok else "FAILED", name))
    bad = [n for n, ok, _ in results if not ok]
    if bad:
        host.run([C.PODMAN, "rmi", "--ignore", tag(host, C.TAG_NEXT)])
        raise PzError("the built image did not pass its checks (%s). It was thrown away; your last good image is unchanged. "
                      "Detail: %s" % ("; ".join(bad), "; ".join(d for _, ok, d in results if not ok and d)[:300]), 4)
    # promote: current becomes the new image, the old one is dropped, dangling layers are freed
    if image_exists(host, tag(host, C.TAG_CURRENT)):
        host.run([C.PODMAN, "tag", tag(host, C.TAG_CURRENT), tag(host, C.TAG_PREVIOUS)])
    t = host.run([C.PODMAN, "tag", iid, tag(host, C.TAG_CURRENT)])
    if t.rc != 0:
        raise PzError("could not name the built image: " + t.err.strip(), 4)
    host.run([C.PODMAN, "rmi", tag(host, C.TAG_NEXT)])
    host.run([C.PODMAN, "rmi", "--ignore", tag(host, C.TAG_PREVIOUS)])
    host.run([C.PODMAN, "image", "prune", "--force"])
    return {"time": int(time.time()), "recipe_sha256": rsha, "plan": plan.to_data(), "lock": lock_doc,
            "checks": [{"name": n, "ok": ok} for n, ok, _ in results], "image": tag(host, C.TAG_CURRENT)}
