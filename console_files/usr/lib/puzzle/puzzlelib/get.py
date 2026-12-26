"""pzget: a browser or an AI program into the live system. Nothing of it is on the stick. It says what it fetches, from
where, how large, what using it sends away, checks what the maker publishes, and asks first."""
import base64
import errno
import hashlib
import json
import os
import platform
import re
import shutil
import time

from . import wifi
from .aibox import FETCH_USER, Box

MB = 1000 * 1000
AI_DIR = "/var/lib/puzzle-ai"
STORAGE = "/var/lib/containers"
MODE_FILE = "/run/puzzle/mode"
CLAUDE_BASE = "https://downloads.claude.ai/claude-code-releases"
CLAUDE_KEY = "/usr/share/puzzle/ai/claude-code.asc"
CLAUDE_FPR = "31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE"
OC_LATEST = "https://opencode.ai/update/api/latest/cli/npm"
OC_PACKAGE = "@opencode/cli-linux-x64-baseline"
NPM = "https://registry.npmjs.org/"
# the npm registry's signing key, https://registry.npmjs.org/-/npm/v1/keys (read 2026-12-25)
NPM_KEYID = "SHA256:DhQ8wR5APBvFHLF/+Tc+AYvPOdTpcIDqOhxsBHRwC7U"
NPM_KEY = ("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEY6Ya7W++7aUPzvMTrezH6Ycx3c+HOKYCcNGybJZSCJq/fd7Qa8uuAKtdIkUQtQiEKERhAmE5lM"
           "MJhP8OkDOa2g==")
BROWSER_PACKAGES = ["cage", "firefox", "dejavu-sans-fonts"]
# Estimates where the source does not say. Files of the browser: dnf's metadata of Fedora 45 on 2026-12-25.
BROWSER_DOWNLOAD, BROWSER_FILES = 270 * MB, 920 * MB
RUNNING = {"browser": 700 * MB, "claude": 600 * MB, "opencode": 500 * MB}   # memory while it works: not measured
AGENT_FILES = {"claude": 330 * MB, "opencode": 270 * MB}
CLAUDE_MIN_TOTAL = 3500 * MB                                                # the maker asks for 4 GB
NAMES = ("browser", "opencode", "claude")
# Versions are not signed, so an older signed release would pass every check. This file, written when the stick is
# built (build_floor), names the oldest ones taken; after DEAD_DAYS it says too little and nothing is fetched.
FLOOR = "/usr/share/puzzle/ai/minimum.json"
VERSION = r"\d{1,4}\.\d{1,4}\.\d{1,6}"
OLD_DAYS, DEAD_DAYS = 90, 180
FIREFOX_POLICY = {"policies": {"DisableTelemetry": True, "DisableFirefoxStudies": True, "DisableFirefoxAccounts": True,
                               "PasswordManagerEnabled": False, "OfferToSaveLogins": False, "DontCheckDefaultBrowser": True,
                               "OverrideFirstRunPage": "", "OverridePostUpdatePage": "", "DisableDeveloperTools": True,
                               "DisableRemoteImprovements": True}}

SENDS = {
    "browser": "Firefox (Mozilla). Its telemetry is switched off here.\n"
               "  Every site you open sees your address.",
    "claude": "Anthropic gets all you type, what the program reads here (disk\n"
              "  names and sizes, hardware, the recipe, command output) and your account\n"
              "  data. With a Pro or Max plan your privacy setting decides whether it\n"
              "  trains models and is kept 30 days or 5 years. A paid plan or API credit is\n"
              "  needed (the free claude.ai plan has no Claude Code). Telemetry and\n"
              "  auto-update are switched off here.",
    "opencode": "Whoever runs the model you pick (and OpenCode, if it is its own)\n"
                "  gets everything you type and what the program reads here (disk names and\n"
                "  sizes, hardware, the recipe, command output). Its free models ask for an\n"
                "  OpenCode account, and several keep what you send and train on it; other\n"
                "  models cost money: opencode.ai/docs/zen.",
}


class Stop(Exception):
    pass


def number(version):
    return tuple(int(x) for x in version.split("."))


def human(n):
    return "%.1f GB" % (n / 1000 / MB) if n >= 1000 * MB else "%d MB" % (n // MB)


def room(name, files, download, run, total, available, space, on_disk):
    """(memory needed, bytes that must fit into the live system, why it does not fit or None)."""
    here = files + (0 if on_disk else download)
    need = here + run
    if name == "claude" and total < CLAUDE_MIN_TOTAL:
        return need, here, "Claude Code asks for 4 GB of memory; this computer has %s" % human(total)
    if available < need:
        return need, here, "it needs about %s of free memory and only %s is free" % (human(need), human(available))
    if space < here + 100 * MB:
        return need, here, "the live system has room for %s of files and it needs %s" % (human(space), human(here))
    return need, here, None


class Get:
    def __init__(self, box=None, space=None, machine=None, now=None):
        self.now = now or time.time
        self.box = box or Box()
        self.space = space or self._space
        self.machine = machine or platform.machine()

    def _space(self):
        s = os.statvfs(self.box.p("/var/lib"))
        return s.f_bavail * s.f_frsize

    def memory(self):
        m = dict(re.findall(r"^(\w+):\s+(\d+) kB", self.box.read("/proc/meminfo"), re.M))
        return int(m.get("MemTotal", 0)) * 1024, int(m.get("MemAvailable", 0)) * 1024

    def disk(self):
        """A directory on a prepared disk for what is only downloaded, or None."""
        rc, out = self.box.run(["findmnt", "-n", "-o", "FSTYPE", "-M", STORAGE])
        return STORAGE + "/pzget" if rc == 0 and out.strip() in ("btrfs", "ext4", "xfs") else None

    def work(self, for_fetch_user):
        where = self.disk() or AI_DIR + "/work"
        shutil.rmtree(self.box.p(where), ignore_errors=True)
        os.makedirs(self.box.p(where), mode=0o755)
        if for_fetch_user:
            self.must(["chown", FETCH_USER + ":" + FETCH_USER, self.box.p(where)])
        return where

    def must(self, argv, show=False):
        rc, out = self.box.run(argv, show=show)
        if rc != 0:
            raise Stop("%s failed (exit %d): %s" % (argv[0], rc, out.strip()[-600:]))
        return out

    def fetch(self, url, where, name, limit):
        """https only, as a user that owns nothing."""
        dest = self.box.p(where + "/" + name)
        rc, out = self.box.run(["setpriv", "--reuid=" + FETCH_USER, "--regid=" + FETCH_USER, "--clear-groups",
                                "curl", "--proto", "=https", "--proto-redir", "=https", "--tlsv1.2", "-fsSL",
                                "--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "120",  # a line that went quiet
                                "--max-filesize", str(limit), "-o", dest, url])
        if rc != 0 or os.path.islink(dest) or not os.path.isfile(dest):
            raise Stop("could not fetch %s: %s" % (url, out.strip()[-300:] or "nothing arrived"))
        return dest

    def text(self, url, where, name):
        with open(self.fetch(url, where, name, 4 * MB), encoding="utf-8", errors="replace") as f:
            return f.read(4 * MB)

    def floor(self, name):
        """The oldest version of this program the stick accepts."""
        try:
            d = json.loads(self.box.read(FLOOR))
            built, least = int(d["built"]), d[name]
            if not re.fullmatch(VERSION, least):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise Stop("this stick does not say which versions are too old. Nothing was fetched")
        age = int((self.now() - built) // 86400)
        if age < -2:
            raise Stop("this computer's clock is before the day the stick was built. Set the clock; nothing was fetched")
        if age > DEAD_DAYS:
            raise Stop("this stick is %d days old and no longer knows which versions have known faults. Make a new stick, "
                       "or install without an AI: puzzle install. Nothing was fetched" % age)
        if age > OLD_DAYS:
            self.box.say("This stick is %d days old. It only refuses versions older than what existed when it was built; "
                         "a newer stick is safer. After %d days it fetches no AI program." % (age, DEAD_DAYS))
        return least

    # ------------------------------------------------------------ what the makers publish
    def claude_release(self, where):
        version = self.text(CLAUDE_BASE + "/stable", where, "version").strip()
        if not re.fullmatch(VERSION, version):
            raise Stop("the maker's site gave no version number")
        manifest = self.fetch("%s/%s/manifest.json" % (CLAUDE_BASE, version), where, "manifest.json", MB)
        sig = self.fetch("%s/%s/manifest.json.sig" % (CLAUDE_BASE, version), where, "manifest.sig", MB)
        home = self.box.p(AI_DIR + "/gnupg")
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home, mode=0o700)
        gpg = ["gpg", "--homedir", home, "--batch", "--no-autostart"]
        self.must(gpg + ["--import", self.box.p(CLAUDE_KEY)])
        # checked and read: one copy that the download user cannot change any more
        with open(manifest, "rb") as f:
            body = f.read(MB)
        fixed = home + "/manifest.json"
        with open(fixed, "wb") as f:
            f.write(body)
        rc, out = self.box.run(gpg + ["--status-fd", "1", "--verify", sig, fixed])
        status = [l.split()[1:] for l in out.splitlines() if l.startswith("[GNUPG:] ")]
        words = {s[0] for s in status if s}
        signer = [s for s in status if s and s[0] == "VALIDSIG"]
        if rc != 0 or words & {"BADSIG", "ERRSIG", "EXPKEYSIG", "REVKEYSIG", "EXPSIG"} or \
                not signer or signer[0][-1] != CLAUDE_FPR:
            raise Stop("the signature of Anthropic's list of checksums is NOT good. Nothing was installed.")
        try:
            m = json.loads(body)
            p = m["platforms"]["linux-x64"]
            checksum, size = p["checksum"], int(p["size"])
            ok = m["version"] == version and re.fullmatch(r"[0-9a-f]{64}", checksum) and 0 < size < 1500 * MB
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise Stop("Anthropic's signed list does not name this version for this computer. Nothing was installed.")
        return {"version": version, "url": "%s/%s/linux-x64/claude" % (CLAUDE_BASE, version),
                "algo": "sha256", "sum": checksum, "size": size, "files": size, "download": 0,
                "check": "sha256 from the list Anthropic signed, GPG key on this stick:\n  %s" % CLAUDE_FPR}

    def opencode_release(self, where):
        try:
            version = json.loads(self.text(OC_LATEST, where, "latest"))["version"]
            if not re.fullmatch(VERSION, version):
                raise ValueError
            d = json.loads(self.text(NPM + OC_PACKAGE.replace("/", "%2f") + "/" + version, where, "package.json"))
            integrity = d["dist"]["integrity"]
            unpacked = int(d["dist"]["unpackedSize"])
            digest = base64.b64decode(integrity[len("sha512-"):], validate=True)
            sig = next(s["sig"] for s in d["dist"]["signatures"] if s["keyid"] == NPM_KEYID)
            if not integrity.startswith("sha512-") or len(digest) != 64 or d["name"] != OC_PACKAGE or \
                    d["version"] != version or not 0 < unpacked < 1500 * MB:
                raise ValueError
            sig = base64.b64decode(sig, validate=True)
        except (ValueError, KeyError, TypeError, StopIteration):
            raise Stop("the maker's package information is not what was expected. Nothing was installed.")
        pem, msg, sigf = (self.box.p(AI_DIR + "/npm." + x) for x in ("pem", "msg", "sig"))
        os.makedirs(os.path.dirname(pem), exist_ok=True)
        with open(pem, "w") as f:
            f.write("-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n" % NPM_KEY)
        with open(msg, "w") as f:
            f.write("%s@%s:%s" % (OC_PACKAGE, version, integrity))
        with open(sigf, "wb") as f:
            f.write(sig)
        if self.box.run(["openssl", "dgst", "-sha256", "-verify", pem, "-signature", sigf, msg])[0] != 0:
            raise Stop("the signature of the package's checksum is NOT good. Nothing was installed.")
        return {"version": version, "url": "%s%s/-/%s-%s.tgz" % (NPM, OC_PACKAGE, OC_PACKAGE.split("/")[1], version),
                "algo": "sha512", "sum": digest.hex(), "size": None, "files": unpacked, "download": unpacked // 2,
                "check": "sha512 of the maker's npm package, signed by the npm registry, NOT by\n"
                         "  the maker: it catches a damaged or swapped download, not a break-in at\n"
                         "  the maker's npm account"}

    def browser_release(self, where):
        cmd = self.dnf(where) + ["--assumeno", "install"] + BROWSER_PACKAGES
        out = self.box.run(cmd)[1]

        def said(pattern, else_):
            m = re.search(pattern % r"([\d.]+) ([KMG])i?B", out)
            return int(float(m.group(1)) * 1024 ** ("KMG".index(m.group(2)) + 1)) if m else else_
        return {"version": "", "download": said("Need to download %s", BROWSER_DOWNLOAD),
                "files": said("After this operation, %s extra", BROWSER_FILES),
                "check": "Fedora's package signatures, checked by dnf"}

    def dnf(self, where):
        return ["dnf5", "--setopt=install_weak_deps=False", "--setopt=pkg_gpgcheck=True", "--setopt=keepcache=False",
                "--setopt=cachedir=" + self.box.p(where)]

    # ------------------------------------------------------------ into the live system
    def place(self, src, dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            os.rename(src, dst)
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
            shutil.copyfile(src, dst)
        self.must(["chown", "root:root", dst])
        os.chmod(dst, 0o755)

    def checked(self, path, rel):
        h = hashlib.new(rel["algo"])
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != rel["sum"] or (rel["size"] and os.path.getsize(path) != rel["size"]):
            os.unlink(path)
            raise Stop("the download does not match the published checksum. It was deleted; nothing was installed.")

    def install(self, name, rel, where):
        binary = self.box.p(AI_DIR + "/bin/" + name)
        if name == "browser":
            # before the packages: a browser that is there never is one without its policy
            policy = self.box.p("/etc/firefox/policies/policies.json")
            os.makedirs(os.path.dirname(policy), exist_ok=True)
            with open(policy, "w") as f:
                json.dump(FIREFOX_POLICY, f)
            self.must(self.dnf(where) + ["-y", "install"] + BROWSER_PACKAGES, show=True)
            return
        self.box.say("Fetching %s. Nothing is shown until it is here." % name)
        got = self.fetch(rel["url"], where, "download", 1500 * MB)
        self.must(["chown", "root:root", self.box.p(where)])
        os.makedirs(self.box.p(AI_DIR + "/bin"), mode=0o755, exist_ok=True)
        part = binary + ".part"
        if name == "claude":
            self.place(got, part)
            self.checked(part, rel)
        else:
            tgz = self.box.p(AI_DIR + "/opencode.tgz") if not where.startswith(STORAGE) else self.box.p(where + "/oc.tgz")
            self.place(got, tgz)
            self.checked(tgz, rel)
            self.must(["tar", "-xzf", tgz, "-C", os.path.dirname(tgz), "--no-same-owner", "package/bin/opencode"])
            out = os.path.dirname(tgz) + "/package/bin/opencode"
            if os.path.islink(out) or not os.path.isfile(out):
                raise Stop("the package holds no program. Nothing was installed.")
            self.place(out, part)
            os.unlink(tgz)
            shutil.rmtree(os.path.dirname(tgz) + "/package", ignore_errors=True)
        os.replace(part, binary)

    def installed(self, name):
        if name == "browser":
            return all(os.path.exists(self.box.p("/usr/bin/" + x)) for x in ("firefox", "cage"))
        return os.path.exists(self.box.p(AI_DIR + "/bin/" + name))

    # ------------------------------------------------------------ the command
    def rest(self, name):
        """(files still to come after this one, memory when the programs run): the sign-in needs both at once."""
        browser = name == "browser" or self.installed("browser")
        more = 0
        if name == "browser":
            here = [a for a in AGENT_FILES if self.installed(a)]
            agent = here[0] if here else "opencode"
            more = 0 if here else AGENT_FILES[agent]
        else:
            agent = name
            if name == "claude" and not browser:      # it cannot do without a browser; OpenCode can
                browser, more = True, BROWSER_FILES
        return more, RUNNING[agent] + (RUNNING["browser"] if browser else 0)

    def listing(self):
        total, free = self.memory()
        self.box.say("pzget fetches into the live system, which is in memory (%s, %s free).\n"
                     "Nothing of it is on the stick." % (human(total), human(free)))
        for name, what in (("browser", "Firefox, to sign in: Fedora packages, about 270 MB to fetch"),
                           ("opencode", "OpenCode, an AI agent: about 270 MB, registry.npmjs.org"),
                           ("claude", "Claude Code, an AI agent: about 320 MB, needs 4 GB of memory")):
            self.box.say("  %-9s %s%s" % (name, what, "  [fetched]" if self.installed(name) else ""))

    def get(self, name):
        if os.path.exists(self.box.p(MODE_FILE)) and name != "browser":
            raise Stop("`puzzle install manual` is on: there is no AI in it. `pzget browser` works, to read and to sign in "
                       "to a network. `puzzle install` leaves the mode.")
        if self.machine != "x86_64":
            raise Stop("this only knows 64-bit Intel and AMD computers")
        if self.installed(name):
            self.box.say("%s is already here. Start it with: pzai %s" % (name, name))
            return
        least = None if name == "browser" else self.floor(name)
        if not wifi.is_online():
            raise Stop("no internet. Plug in a cable or run `puzzle wifi`, then try again. Nothing was fetched")
        where = self.work(name != "browser")
        try:
            rel = getattr(self, name + "_release")(where)
            if least and number(rel["version"]) < number(least):
                raise Stop("the maker's site offers %s %s, older than %s, the oldest this stick takes. Someone may be "
                           "handing out an old version with known faults. Nothing was installed" % (name, rel["version"], least))
            total, free = self.memory()
            on_disk = where.startswith(STORAGE)
            more, run = self.rest(name)
            need, here, why = room(name, rel["files"] + more, rel["download"], run, total, free, self.space(), on_disk)
            if why and why.startswith("the live system has room"):
                # the live system may use only part of the memory for files; there is enough, so allow it more
                self.box.run(["mount", "-o", "remount,size=75%", "/run"])
                need, here, why = room(name, rel["files"] + more, rel["download"], run, total, free, self.space(), on_disk)
            self.box.say("\n%s %s" % (name, rel["version"]))
            self.box.say("  from:    %s" % rel.get("url", "Fedora's package repositories: " + " ".join(BROWSER_PACKAGES)))
            self.box.say("  size:    about %s of files in memory%s" % (human(rel["files"]),
                         "" if not rel["download"] else ", about %s to fetch%s" % (human(rel["download"]), " (kept on the disk)" if on_disk else "")))
            self.box.say("  memory:  %s in this computer, %s free; about %s needed for\n"
                         "           the browser and the AI program, fetched and running"
                         % (human(total), human(free), human(need)))
            self.box.say("  check:   " + rel["check"])
            self.box.say("  sends:   " + SENDS[name])
            if why:
                raise Stop("it does not fit: " + why + ". Nothing was installed. Without an AI: puzzle install base")
            if name != "browser":
                self.box.say("  careful: an AI makes mistakes. The disk you give it can lose everything.")
            if not self.box.yes("\nFetch it now?"):
                raise Stop("nothing was installed")
            self.install(name, rel, where)
            self.box.say("%s is here. Next: pzai %s" % (name, name))
        finally:
            shutil.rmtree(self.box.p(where), ignore_errors=True)


def build_floor(get=None, now=None):
    """While the stick is built: raise the versions in FLOOR to what the makers publish now, and date the file."""
    get = get or Get()
    with open(get.box.p(FLOOR)) as f:
        d = json.load(f)
    for name in ("claude", "opencode"):
        where = get.work(True)
        try:
            version = getattr(get, name + "_release")(where)["version"]
            if number(version) > number(d[name]):
                d[name] = version
        except (Stop, OSError) as e:
            get.box.say("WARNING: the oldest %s this stick takes stays %s: %s" % (name, d[name], e))
        finally:
            shutil.rmtree(get.box.p(where), ignore_errors=True)
    shutil.rmtree(get.box.p(AI_DIR), ignore_errors=True)
    d["built"] = int(now or time.time())
    with open(get.box.p(FLOOR), "w") as f:
        json.dump(d, f)
    get.box.say("oldest versions this stick takes: %s" % json.dumps(d))


HELP = """pzget - a browser or an AI program into the live system, for `pzai`.

  pzget --list       what can be fetched and what is here
  pzget browser      Firefox, to sign in with
  pzget claude       Claude Code (needs a paid account)
  pzget opencode     OpenCode

Each says where it comes from, how large it is and how it is checked, and asks
first. Handbook: less /usr/share/doc/puzzle/install-with-ai.md"""


def main(argv, get=None):
    get = get or Get()
    if argv == ["--list"]:
        get.listing()
        return 0
    if argv in (["help"], ["-h"], ["--help"]):
        get.box.say(HELP)
        return 0
    if len(argv) != 1 or argv[0] not in NAMES:
        get.box.say("usage: pzget browser | pzget opencode | pzget claude | pzget --list")
        return 2
    if not os.path.exists(get.box.p("/etc/puzzle/live")):
        get.box.say("pzget: only on the PuzzleOS console stick")
        return 1
    if not get.box.root and os.geteuid() != 0:
        get.box.say("pzget: run it as root")
        return 1
    try:
        get.get(argv[0])
        return 0
    except (Stop, OSError) as e:
        get.box.say("pzget: %s" % e)
        return 1
    except (KeyboardInterrupt, EOFError):
        get.box.say("\npzget: stopped. Nothing was installed.")
        return 1
