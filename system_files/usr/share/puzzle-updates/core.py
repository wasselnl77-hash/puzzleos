"""Updates: what is new, installing it when somebody asks, and the creator news. No window here; needs no root.
Nothing in this file installs anything unless install_*() is called. SPDX-License-Identifier: Apache-2.0"""
import datetime
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../lib/puzzle"))
try:
    from pzl10n import N_, tr
except ImportError:
    def N_(text):
        return text

    def tr(text):
        return text

ROOT = os.environ.get("PUZZLE_ROOT", "")                 # tests: a fake /
NEWS = os.environ.get("PUZZLE_NEWS", "https://wasselnl77-hash.github.io/puzzleos/news/news.json")
MAX_NEWS, MAX_BANNER, MAX_ITEMS = 256 << 10, 3 << 20, 40
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
IMAGE = re.compile(r"[a-z0-9.-]+(:[0-9]+)?(/[a-z0-9._-]+)+(:[A-Za-z0-9._-]+)?")
REF = re.compile(r"(app|runtime)/[A-Za-z0-9._-]+/[A-Za-z0-9_-]+/[A-Za-z0-9._-]+")
SYSTEM_TIMERS = ["rpm-ostreed-automatic.timer", "flatpak-system-update.timer"]
USER_TIMER, OWN_TIMER, NOTICE_TIMER = "flatpak-user-update.timer", "puzzle-up.timer", "puzzle-updates.timer"
OWN_SERVICE = "puzzle-up.service"


class Problem(Exception):
    pass


OFFLINE = re.compile(r"no such host|resolve host|name resolution|name or service not known|network is unreachable|no route to host|"
                     r"connection (refused|timed out)|i/o timeout|no address associated", re.I)


def plain(text):
    """The last line of an error, or simply that there is no internet."""
    return tr("No internet connection.") if OFFLINE.search(text) else (text.strip().splitlines() or [""])[-1][:300]


def p(path):
    return ROOT + path


def config(name, *more):
    base = {"config": os.environ.get("XDG_CONFIG_HOME") or "~/.config",
            "state": os.environ.get("XDG_STATE_HOME") or "~/.local/state",
            "cache": os.environ.get("XDG_CACHE_HOME") or "~/.cache"}[name]
    return os.path.join(os.path.expanduser(base), "puzzleos", *more)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(obj, f)
    os.replace(path + ".new", path)


def env():
    return dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="")


def run(argv, timeout=90):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env(), stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Problem(tr("%s is missing") % argv[0]) from None
    except subprocess.TimeoutExpired:
        raise Problem(tr("%s did not answer in time") % argv[0]) from None
    if r.returncode:
        raise Problem(plain(r.stderr) or tr("%s failed") % argv[0])
    return r.stdout


# ---- the system
def deployments():
    return json.loads(run(["rpm-ostree", "status", "--json"])).get("deployments", [])


def digest_of(d):
    return d.get("container-image-reference-digest") or (d.get("base-commit-meta") or {}).get("ostree.manifest-digest") or ""


def split_ref(ref):
    """'ostree-image-signed:docker://ghcr.io/a/b:latest' -> ('registry', 'ghcr.io/a/b:latest'); own builds -> ('own', ...)"""
    for head in ("ostree-unverified-registry:", "ostree-image-signed:registry:", "ostree-image-signed:docker://",
                 "ostree-unverified-image:registry:", "ostree-unverified-image:docker://"):
        if ref.startswith(head):
            name = ref[len(head):]
            return ("registry", name) if IMAGE.fullmatch(name) else ("other", ref)
    return ("own", ref) if "localhost/puzzleos-custom" in ref else ("other", ref)


def day(text):
    """An ISO time or an epoch -> '2026-12-27' in local time."""
    try:
        t = datetime.datetime.fromtimestamp(text) if isinstance(text, (int, float)) else \
            datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone()
        return t.strftime("%Y-%m-%d")
    except (ValueError, OSError, OverflowError):
        return ""


def remote(name):
    """What the registry has now: digest, day it was made, size of every layer."""
    info = json.loads(run(["skopeo", "inspect", "--no-tags", "docker://" + name]))
    if not DIGEST.fullmatch(info.get("Digest") or ""):
        raise Problem(tr("the server gave a strange answer"))
    return {"digest": info["Digest"], "date": day(info.get("Created") or ""),
            "layers": {x["Digest"]: int(x.get("Size") or 0) for x in info.get("LayersData") or [] if x.get("Digest")}}


def same(name, r, digest):
    """An image for several processors has one digest for all of them and one for each: either may be the one we know."""
    if r["digest"] == digest:
        return True
    raw = json.loads(run(["skopeo", "inspect", "--raw", "docker://" + name]))
    return any(m.get("digest") == digest for m in raw.get("manifests") or [])


def own_layers(d):
    try:
        manifest = json.loads((d.get("base-commit-meta") or {}).get("ostree.manifest") or "{}")
        return {x["digest"] for x in manifest.get("layers", [])}
    except (ValueError, KeyError, TypeError):
        return set()


def own_state():
    """The state file of the running self-built system: a puzzle has its own, the first one uses the old place."""
    try:
        with open(p("/usr/lib/os-release"), encoding="utf-8") as f:
            m = re.search(r'(?m)^PRETTY_NAME="PuzzleOS ([a-z][a-z0-9-]{0,23})"', f.read())
    except OSError:
        m = None
    if m and os.path.exists(p("/var/lib/puzzle/puzzles/%s/state.json" % m.group(1))):
        return load(p("/var/lib/puzzle/puzzles/%s/state.json" % m.group(1)))
    return load(p("/var/lib/puzzle/state.json"))


def own_update():
    """(needed, known): does a self-built system have a newer base or newer PuzzleOS tools?"""
    state = own_state()
    if state.get("unstaged"):
        return True, True         # built, but it could not be put into the boot menu
    lock = (state.get("built") or {}).get("lock") or {}
    parts = [x for x in (lock.get("base"), lock.get("tools")) if isinstance(x, dict)]
    if not parts:                 # built by hand: the images its Containerfile starts from
        images = ((state.get("hand") or {}).get("lock") or {}).get("images") or {}
        parts = [{"ref": r, "digest": d} for r, d in images.items()]
    parts = [x for x in parts if IMAGE.fullmatch(x.get("ref") or "") and DIGEST.fullmatch(x.get("digest") or "")]
    if parts:
        return any(not same(x["ref"], remote(x["ref"]), x["digest"]) for x in parts), True
    return bool((state.get("update_check") or {}).get("needed")), False


def system():
    """kind: registry, own or other; state: current, new, ready (starts at the next restart), unknown (error: why)."""
    deps = deployments()
    booted = next((d for d in deps if d.get("booted")), None)
    if not booted:
        raise Problem(tr("this system has no image to update"))
    staged = next((d for d in deps if d.get("staged")), None)
    kind, name = split_ref(booted.get("container-image-reference") or "")
    out = {"kind": kind, "name": name, "state": "unknown", "size": 0, "date": "", "digest": "", "error": "",
           "running": day(booted.get("timestamp") or 0)}
    if staged:
        return dict(out, state="ready", date=day(staged.get("timestamp") or 0), digest=digest_of(staged))
    try:
        return newer(out, booted)
    except (Problem, ValueError, KeyError, TypeError) as e:
        return dict(out, error=str(e))


def newer(out, booted):
    kind, name = out["kind"], out["name"]
    if kind == "registry":
        r = remote(name)
        if same(name, r, digest_of(booted)):
            return dict(out, state="current")
        have = own_layers(booted)
        return dict(out, state="new", date=r["date"], digest=r["digest"],
                    size=sum(n for x, n in r["layers"].items() if x not in have) if have else 0)
    if kind == "own":
        needed, known = own_update()
        return dict(out, state="new" if needed else "current" if known else "unknown", digest="own")
    return out


# ---- apps (Flatpak)
def table(text, columns):
    for line in text.splitlines():
        cells = line.split("\t")
        if len(cells) == columns:
            yield [c.strip() for c in cells]


def icon(app):
    for base in ("/var/lib/flatpak", os.path.expanduser("~/.local/share/flatpak")):
        for size, end in (("128x128", "png"), ("scalable", "svg"), ("256x256", "png"), ("512x512", "png"), ("64x64", "png"), ("48x48", "png")):
            f = p("%s/exports/share/icons/hicolor/%s/apps/%s.%s" % (base, size, app, end))
            if os.path.exists(f):
                return f
    return ""


def apps():
    """Apps with a newer version, and how many parts they need (runtimes) are newer too."""
    if not shutil.which("flatpak"):
        return {"apps": [], "parts": [], "error": ""}
    found, parts, error = [], [], ""
    for where in ("--system", "--user"):
        try:
            new = list(table(run(["flatpak", "remote-ls", "--updates", where, "--columns=ref,name,version,download-size"]), 4))
            old = {r: v for r, v in table(run(["flatpak", "list", where, "--columns=ref,version"]), 2)} if new else {}
        except Problem as e:
            error = error or str(e)
            continue
        for ref, name, version, size in new:
            full = ref if ref.startswith(("app/", "runtime/")) else "app/" + ref
            short = full.split("/", 1)[1] if REF.fullmatch(full) else ""
            if not short:
                continue
            app = short.split("/")[0]
            is_app = ref.startswith("app/") or bool(icon(app))
            row = {"ref": short, "where": where, "id": app, "name": name or app, "size": size.replace("\xa0", " "),
                   "new": version, "old": old.get(short, old.get(ref, "")), "icon": icon(app)}
            (found if is_app else parts).append(row)
    return {"apps": sorted(found, key=lambda x: x["name"].lower()), "parts": parts, "error": error}


# ---- installing (only ever after a click or 'puzzle updates install')
def follow(argv, line, holder=None, ask=False):
    """Runs a program, gives every output line to line(); raises Problem with its last words. ask: it may use the terminal."""
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=None if ask else subprocess.DEVNULL, text=True,
                                errors="replace", env=env())
    except OSError as e:
        raise Problem(str(e)) from None
    if holder is not None:
        holder.append(proc)
    last = ""
    for raw in proc.stdout:
        text = raw.strip()
        if text:
            last = text[:300]
            line(text)
    if proc.wait():
        raise Problem(plain(last) or tr("%s failed") % argv[0])


NO_PASSWORD = re.compile(r"access denied|authentication|not authorized|permission denied", re.I)


def no_password():
    return Problem(tr("The password was not given, so nothing was changed."))


def install_system(kind, progress, holder=None, ask=False):
    """progress(done 0..1 or -1, text). The running system is not touched: the new one starts at the next restart."""
    if kind == "own":
        progress(-1, tr("Building your system again"))
        since = str(int(time.time()))
        log = subprocess.Popen(["journalctl", "-f", "-n0", "-o", "cat", "-u", OWN_SERVICE, "--since", "@" + since],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        def read():
            for text in log.stdout:
                m = re.search(r"STEP (\d+)/(\d+)", text)
                if m and int(m.group(2)):
                    progress(int(m.group(1)) / int(m.group(2)), tr("Building your system again"))
        threading.Thread(target=read, daemon=True).start()
        try:
            follow(["systemctl", "start", OWN_SERVICE], lambda s: None, holder, ask)
        except Problem as e:
            if NO_PASSWORD.search(str(e)):
                raise no_password() from None
            raise Problem(tr("The rebuild failed. Your running system was not changed. "
                             "'journalctl -u puzzle-up' shows why.")) from None
        finally:
            log.terminate()
        return
    meter = Meter()
    stop = threading.Event()

    def tick():
        while not stop.wait(1):
            if meter.all:
                progress(*meter.now(received()))
    progress(-1, tr("Downloading the new system"))
    threading.Thread(target=tick, daemon=True).start()
    try:
        follow(["rpm-ostree", "upgrade"], lambda text: meter.line(text, received()), holder)
    finally:
        stop.set()


def stop_system(kind, proc):
    """True if it stopped. A rebuild runs in a service of the system, so ending our own program would not end it."""
    if kind == "own":
        try:
            run(["systemctl", "stop", OWN_SERVICE], 300)
        except Problem:
            return False
    elif proc.poll() is None:
        proc.send_signal(signal.SIGINT)       # rpm-ostree cancels its work after this one, not after SIGTERM
    return True


def received():
    """Bytes this computer got from the network so far."""
    try:
        with open("/proc/net/dev") as f:
            return sum(int(x.split(":")[1].split()[0]) for x in f if ":" in x and not x.strip().startswith("lo:"))
    except (OSError, ValueError, IndexError):
        return 0


class Meter:
    """How far the download is: rpm-ostree says how much it needs ('layers needed: 26 (407.1 MB)'), the network counter says
    how much has come in since then."""
    UNITS = {"bytes": 1, "B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9}

    def __init__(self):
        self.all = self.start = 0
        self.ready = False

    def line(self, text, net):
        m = re.search(r"layers needed: *\d+ *\(([0-9.]+)\s*(bytes|B|kB|MB|GB)\)", text)
        if m:
            self.start = self.start or net
            self.all += float(m.group(1)) * self.UNITS[m.group(2)]
        elif text.startswith("Staging"):
            self.ready = True

    def now(self, net):
        got = max(0, net - self.start)
        if self.ready or got >= self.all:
            return .97, tr("Getting it ready")
        return .95 * got / self.all, tr("Downloading the new system") + ", %d / %d MB" % (got / 1e6, self.all / 1e6)


def install_apps(rows, progress, holder=None, stopped=lambda: False):
    for i, row in enumerate(rows):
        if stopped():
            return
        if not REF.fullmatch("app/" + row["ref"]) or row["where"] not in ("--system", "--user"):
            raise Problem(tr("the server gave a strange answer"))
        progress(i / len(rows), row["name"])
        follow(["flatpak", "update", "-y", "--noninteractive", row["where"], row["ref"]], lambda s: None, holder)
    # the timers that did this are off since 0.8; old runtimes are up to 1 GB each
    for where in sorted({row["where"] for row in rows}):
        if stopped():
            return
        try:
            follow(["flatpak", "uninstall", "--unused", "-y", "--noninteractive", where], lambda s: None, holder)
        except Problem:
            pass


# ---- the two switches
def enabled(unit, *scope):
    try:
        return subprocess.run(["systemctl", *scope, "is-enabled", "--quiet", unit], stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def switches(kind):
    timer = OWN_TIMER if kind == "own" else SYSTEM_TIMERS[0]
    return {"notice": not load(config("config", "updates.json")).get("quiet", False), "auto": enabled(timer)}


def set_notice(on):
    f = config("config", "updates.json")
    save(f, dict(load(f), quiet=not on))


def set_auto(kind, on):
    """Updates by themselves, as before 0.8. The system part asks for the password. False: the question was closed."""
    if not kind:
        raise Problem(tr("this system has no image to update"))
    units = ([OWN_TIMER] if kind == "own" else [SYSTEM_TIMERS[0]]) + [SYSTEM_TIMERS[1]]
    word = "enable" if on else "disable"
    # one question for all of it: systemctl alone asks again for every step
    if os.geteuid():
        try:
            rc = subprocess.run(["pkexec", "/usr/bin/systemctl", word, "--now", *units], capture_output=True, text=True, env=env())
        except OSError as e:
            raise Problem(str(e)) from None
        if rc.returncode == 126:
            return False
        if rc.returncode == 127:
            raise no_password()
        if rc.returncode:
            raise Problem((rc.stderr.strip().splitlines() or ["systemctl"])[-1][:300])
    else:
        run(["systemctl", word, "--now", *units], 300)
    try:
        run(["systemctl", "--user", word, "--now", USER_TIMER])
    except Problem:
        pass                      # a base without it
    return True


# ---- the daily look
def metered():
    try:
        out = run(["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
                   "org.freedesktop.NetworkManager", "Metered"], 10)
        return out.split()[-1] in ("1", "3")
    except (Problem, IndexError):
        return False


def notice_text(sysinfo, found, memory, now):
    """One notice for a new system, and at most one a week for apps alone. Returns (text or None, new memory)."""
    n = len(found["apps"])
    new_system = sysinfo.get("state") == "new" and sysinfo.get("digest") and (
        sysinfo["digest"] != memory.get("digest") or now - memory.get("time", 0) > 7 * 86400)
    if not new_system and not (n and now - memory.get("time", 0) > 7 * 86400):
        return None, memory
    if sysinfo.get("state") == "new":
        text = tr("There is a new version of the system.")
        if n:
            text += " " + (tr("One app has an update too.") if n == 1 else tr("%d apps have updates too.") % n)
    else:
        text = tr("One app has an update.") if n == 1 else tr("%d apps have updates.") % n
    return text + " " + tr("Nothing is installed until you say so."), {"digest": sysinfo.get("digest", ""), "time": now}


# ---- creator news: plain text and pictures from our own website, never code
def text_of(item, key, limit):
    lang = (os.environ.get("LANGUAGE") or os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or
            os.environ.get("LANG") or "")[:2]
    local = item.get(lang)
    v = local.get(key) if isinstance(local, dict) and local.get(key) else item.get(key)
    return " ".join(v.split())[:limit] if isinstance(v, str) else ""


def clean_news(data, base=None):
    """Takes only what the window needs, and only if it looks right."""
    base = base or NEWS
    out = []
    items = data.get("items") if isinstance(data, dict) else None
    for x in items[:MAX_ITEMS] if isinstance(items, list) else []:
        if not isinstance(x, dict) or not isinstance(x.get("id"), str) or not re.fullmatch(r"[a-z0-9.-]{1,60}", x["id"]):
            continue
        if not isinstance(x.get("date"), str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", x["date"]) or not text_of(x, "title", 90):
            continue
        link, banner = str(x.get("link") or ""), str(x.get("banner") or "")
        url = urllib.parse.urlsplit(link)
        good = url.scheme == "https" and re.fullmatch(r"[A-Za-z0-9.-]+", url.netloc or "") and link.isprintable()
        out.append({"id": x["id"], "date": x["date"], "about": text_of(x, "about", 30), "title": text_of(x, "title", 90),
                    "text": text_of(x, "text", 600), "link": link if good else "", "host": url.netloc if good else "",
                    "banner": urllib.parse.urljoin(base, banner) if re.fullmatch(r"[a-z0-9-]{1,60}\.(png|jpg)", banner) else ""})
    return sorted(out, key=lambda i: i["date"], reverse=True)     # same day: as in the file


def fetch(url, limit):
    scheme = "https" if not os.environ.get("PUZZLE_NEWS") else urllib.parse.urlsplit(NEWS).scheme
    if urllib.parse.urlsplit(url).scheme != scheme:
        raise Problem(tr("the server gave a strange answer"))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "puzzle-updates"}), timeout=15) as r:
            data = r.read(limit + 1)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise Problem(plain(str(getattr(e, "reason", e)))) from None
    if len(data) > limit:
        raise Problem(tr("the server gave a strange answer"))
    return data


def news():
    """Fresh news if there is internet, else what was seen last. Pictures are kept, so each one is loaded once."""
    folder = config("cache", "news")
    os.makedirs(folder, exist_ok=True)
    f, problem = os.path.join(folder, "news.json"), ""
    try:
        raw = fetch(NEWS, MAX_NEWS)
        data = json.loads(raw)
    except (Problem, ValueError) as e:
        data, problem = load(f), str(e)
    else:
        try:
            save(f, data)
        except OSError:
            pass                  # a full disk is no reason to show nothing
    items = clean_news(data)
    keep = {"news.json"}
    for x in items:
        if not x["banner"]:
            continue
        name = x["id"] + "-" + os.path.basename(x["banner"])
        keep.add(name)
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            try:
                pic = fetch(x["banner"], MAX_BANNER)
                if not pic.startswith((b"\x89PNG", b"\xff\xd8")):
                    raise Problem("no picture")
                with open(path + ".new", "wb") as o:
                    o.write(pic)
                os.replace(path + ".new", path)
            except (Problem, OSError):
                path = ""
        x["banner"] = path
    if not problem:
        for old in set(os.listdir(folder)) - keep:
            os.unlink(os.path.join(folder, old))
    seen = load(config("state", "news-seen.json")).get("ids", [])
    for x in items:
        x["unread"] = x["id"] not in seen
    return {"items": items, "error": problem}


def read_all(items):
    save(config("state", "news-seen.json"), {"ids": [x["id"] for x in items]})
