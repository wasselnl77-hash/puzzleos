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
    ("a desktop session is there", "ls /usr/share/wayland-sessions/*.desktop /usr/share/xsessions/*.desktop 2>&1 | head -3 | grep -q desktop"),
    ("a login screen is enabled",
     "systemctl list-unit-files --state=enabled --no-legend | grep -E '^(greetd|sddm|plasmalogin|gdm|lightdm)' || "
     "{ echo 'no display manager is enabled'; exit 1; }"),
    ("the pz commands are there, so you can go on", "test -x /usr/bin/pzmk && test -x /usr/bin/pzback && test -x /usr/bin/pzsw"),
]


def storage_dir(host):
    if host.rootless and not host.root:
        return os.path.join(os.environ.get("HOME", "/"), ".local/share/containers")
    return C.STORAGE


def tag(host, name):
    return "%s:%s" % (Z.image_repo(host), name)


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


def pull_refs(plan, tools_image):
    refs = {"base": C.OFFICIAL if plan.base == C.BASE_PUZZLEOS else C.UBLUE_BASE}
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


def run_checks(host, plan, say):
    """Runs the checks inside the built image. Returns [(name, ok, detail)]."""
    results = []
    img = tag(host, C.TAG_NEXT)
    checks = list(CHECK_SCRIPTS)
    if plan.services:
        checks.append(("the services of the pieces are enabled",
                       "systemctl is-enabled " + " ".join(plan.services)))
    for name, script in checks:
        r = host.run([C.PODMAN, "run", "--rm", "--network=none", img, "/bin/bash", "-c", script])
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
                "pieces": {p.name: p.sha256 for p in plan.order}}
    store.save_json(host, Z.lock_file(host), lock_doc)
    logp = host.path(Z.log_file(host))
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    say("building %s (this takes a while; the log is %s)" % (tag(host, C.TAG_NEXT), Z.log_file(host)))
    with open(logp, "w") as log:
        r = host.run([C.PODMAN, "build", "--pull=never", "--layers=false", "--tag", tag(host, C.TAG_NEXT), "--file", bdir + "/Containerfile",
                      bdir], stream=stream, log=log)
        if r.rc != 0:
            host.run([C.PODMAN, "rmi", "--ignore", tag(host, C.TAG_NEXT)])
            raise PzError("the build failed (podman exit %d). Your last good image is unchanged. Log: %s" % (r.rc, Z.log_file(host)), 4)
    say("checking the built image")
    results = run_checks(host, plan, say)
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
    t = host.run([C.PODMAN, "tag", tag(host, C.TAG_NEXT), tag(host, C.TAG_CURRENT)])
    if t.rc != 0:
        raise PzError("could not name the built image: " + t.err.strip(), 4)
    host.run([C.PODMAN, "rmi", tag(host, C.TAG_NEXT)])
    host.run([C.PODMAN, "rmi", "--ignore", tag(host, C.TAG_PREVIOUS)])
    host.run([C.PODMAN, "image", "prune", "--force"])
    return {"time": int(time.time()), "recipe_sha256": rsha, "plan": plan.to_data(), "lock": lock_doc,
            "checks": [{"name": n, "ok": ok} for n, ok, _ in results], "image": tag(host, C.TAG_CURRENT)}
