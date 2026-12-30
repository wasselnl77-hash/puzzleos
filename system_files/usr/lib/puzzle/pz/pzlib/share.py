"""`puzzle share` and `puzzle get` (docs/SHARE-SPEC.md). A shared puzzle comes from a stranger: names only, no code, no
comments, every line on an allow-list. Nothing here uploads, builds or installs anything.

    puzzleos-share 1
    name tiny-games
    description A small system for games.      (optional)
    puzzleos 45.20261220.0                     (optional: made with)
    recipe 1
    ...
"""
import ctypes
import http.client
import os
import pwd
import re
import resource
import select
import signal
import socket
import ssl
import stat
import textwrap
import time
import urllib.parse

from . import cmds
from . import consts as C
from . import jobs
from . import pieces as P
from . import puzzles as Z
from . import recipe as R
from . import resolve
from . import store
from .errors import PzError, RecipeError
from .l10n import N_

MAGIC = "puzzleos-share 1"
FIELDS = ("name", "description", "puzzleos")
RE_DESCRIPTION = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,!?'()+-]{0,119}")
RE_VERSION = re.compile(r"[0-9]{1,8}(\.[0-9]{1,8}){0,3}")
RE_HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,250}[A-Za-z0-9.])?")
RE_REPO_PACKAGE = re.compile(r"(^fedora-repos.*)|(.*-repositor(y|ies)$)|(.*-release(-.*)?$)|(.*-repos$)")
GENERIC = {"localhost", "localhost-live", "fedora", "puzzleos", "puzzle", "linux", "user", "root"}
TRUST = N_("A package from Fedora or an app from Flathub can still do damage, and nobody has checked this puzzle. "
         "Only build puzzles from people you trust.")
RISKY = (
    (r"openssh|.*-server|.*vnc.*|xrdp|samba|telnet.*|nfs-utils|cockpit.*", "can let other computers connect to this one"),
    (r"nmap.*|netcat|socat|wireshark.*|tcpdump|hydra|john|aircrack-ng|hashcat", "a tool for looking into or attacking networks or passwords"),
    (r"(kernel|akmod|kmod|dkms|shim|grub2|systemd|selinux|sudo|polkit|pam|firewalld|audit|crypto-policies|ca-certificates|"
     r"openssl|bootc|ostree|rpm-ostree|containers-common)([-_].*)?", "changes a basic or security part of the system"),
)
CHILD_LIMITS = ((resource.RLIMIT_CPU, 10), (resource.RLIMIT_AS, 1 << 30), (resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_CORE, 0),
                (resource.RLIMIT_NOFILE, 64), (resource.RLIMIT_NPROC, 0))
PR_SET_NO_NEW_PRIVS = 38
TLS_CONTEXT = None          # only the tests set this (a local server with its own certificate)


class Shared:
    def __init__(self, name, description, version, rec, text):
        self.name, self.description, self.version, self.recipe, self.text = name, description, version, rec, text


# ---------------------------------------------------------------- reading a file
def _refuse(msg, line=None):
    raise PzError(("shared puzzle line %d: %s" % (line, msg)) if line else ("shared puzzle: " + msg))


def description_ok(d):
    if not RE_DESCRIPTION.fullmatch(d) or d != d.strip():
        return False
    if any(len(w) > 30 or (len(w) >= 16 and re.search("[0-9]", w) and re.search("[A-Za-z]", w)) for w in d.split(" ")):
        return False
    return not re.search(r"[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+|[0-9A-Fa-f]{4,}(-[0-9A-Fa-f]{4,}){2,}|[0-9A-Fa-f]{2}(-[0-9A-Fa-f]{2}){5}", d)


def refused_name(kind, n):
    """Why a package or app name may not travel in a shared puzzle, or None."""
    if kind == "package":
        if n.lower().endswith(".rpm"):
            return "it looks like a file, not a package name"
        if RE_REPO_PACKAGE.match(n.lower()):
            return "it can add another software source"
    elif n.lower().endswith((".flatpak", ".flatpakref", ".flatpakrepo")):
        return "it looks like a file, not an app name"
    return None


def parse(data):
    """data: bytes. Returns a Shared or raises PzError. Nothing is ignored: what is not known is refused."""
    if len(data) > C.MAX_SHARE_BYTES:
        _refuse("the file is larger than %d bytes" % C.MAX_SHARE_BYTES)
    # the two things that gists and Windows editors do; nothing else is forgiven (a lone CR stays)
    data = data.replace(b"\r\n", b"\n")
    if data and not data.endswith(b"\n"):
        data += b"\n"
    if data.lstrip()[:1] == b"<":
        _refuse("this is a web page, not the file itself (on GitHub, open the file and copy the address of the Raw button)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        _refuse("the file is not plain text")
    try:
        lines = R._check_text(text)
    except RecipeError as e:
        raise PzError(str(e).replace("recipe", "shared puzzle", 1))
    if not lines or lines[0] != MAGIC:
        if lines and lines[0].startswith("puzzleos-share "):
            _refuse("format version '%s' is not known here, only '%s'" % (lines[0][15:35], MAGIC.split()[1]), 1)
        _refuse("this is not a shared puzzle (the first line must be '%s')" % MAGIC, 1)
    for n, line in enumerate(lines, 1):
        if not line or line.startswith("#"):
            _refuse("empty lines and comments are not allowed", n)
    head, i = {}, 1
    while i < len(lines) and lines[i].split(" ")[0] != "recipe":
        key, _, value = lines[i].partition(" ")
        if key not in FIELDS:
            _refuse("unknown field '%s'; known before 'recipe': %s" % (key[:40], ", ".join(FIELDS)), i + 1)
        if key in head:
            _refuse("field '%s' appears twice" % key, i + 1)
        ok = {"name": C.RE_NAME.fullmatch, "description": description_ok, "puzzleos": RE_VERSION.fullmatch}[key](value)
        if not ok:
            _refuse("'%s' has a value that is not allowed" % key, i + 1)
        head[key] = value
        i += 1
    if "name" not in head:
        _refuse("the field 'name' is missing")
    if i == len(lines):
        _refuse("there is no recipe in the file")
    try:
        rec = R.parse("\n" * i + "\n".join(lines[i:]) + "\n")
    except RecipeError as e:
        raise PzError(str(e).replace("recipe", "shared puzzle", 1))
    for kind, names in (("package", rec.packages), ("flatpak", rec.flatpaks)):
        for x in names:
            why = refused_name(kind, x)
            if why:
                _refuse("%s '%s' is not accepted: %s" % (kind, x[:60], why))
    return Shared(head["name"], head.get("description", ""), head.get("puzzleos", ""), rec, text)


# ---------------------------------------------------------------- fetching
def check_url(url):
    if len(url) > 2000 or not re.fullmatch(r"[!-~]+", url):
        raise PzError("that link is too long or has spaces or unusual characters")
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        raise PzError("that is not a valid link")
    if u.scheme != "https":
        raise PzError("only https:// links are fetched, not %s" % cmds.printable(url)[:80])
    if "@" in u.netloc or not u.hostname or not RE_HOST.fullmatch(u.hostname):
        raise PzError("that link has no plain host name (user names in links are not accepted)")
    return u, port or 443


def _request(url, seconds):
    """Runs in the child only. Returns the bytes of the file (maybe one more than allowed: the parent refuses that)."""
    for _ in range(C.SHARE_REDIRECTS + 1):
        u, port = check_url(url)
        conn = http.client.HTTPSConnection(u.hostname, port, timeout=seconds, context=TLS_CONTEXT or ssl.create_default_context())
        try:
            conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""),
                         headers={"User-Agent": "puzzle-get", "Accept-Encoding": "identity", "Connection": "close"})
            r = conn.getresponse()
            if r.status in (301, 302, 303, 307, 308):
                to = r.getheader("Location")
                if not to:
                    raise PzError("the server redirects without saying where to")
                url = urllib.parse.urljoin(url, to)
                continue
            if r.status != 200:
                raise PzError("the server answered %d, not the file" % r.status)
            if r.getheader("Content-Encoding", "identity") != "identity":
                raise PzError("the server sent the file packed; only the plain file is accepted")
            if r.length is None and not r.chunked:
                raise PzError("the server does not say how long the file is, so a cut download could not be noticed")
            data = b""
            while len(data) <= C.MAX_SHARE_BYTES:
                chunk = r.read1(4096)
                if not chunk:
                    break
                data += chunk
            if len(data) <= C.MAX_SHARE_BYTES and r.length:
                raise PzError("the download stopped before the end of the file")
            return data[:C.MAX_SHARE_BYTES + 1]
        finally:
            conn.close()
    raise PzError("too many redirects")


def _drop_rights():
    """Root becomes nobody, without groups and without a way back. Then limits. Any failure means no download."""
    if os.geteuid() == 0:
        try:
            nobody = pwd.getpwnam("nobody")
            uid, gid = nobody.pw_uid, nobody.pw_gid
        except KeyError:
            uid = gid = 65534
        os.setgroups([])
        os.setresgid(gid, gid, gid)
        os.setresuid(uid, uid, uid)
        if os.getgroups():
            raise PzError("could not give up root rights, so nothing was downloaded")
    if 0 in os.getresuid() or ctypes.CDLL(None).prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise PzError("could not give up root rights, so nothing was downloaded")
    for what, limit in CHILD_LIMITS:
        hard = resource.getrlimit(what)[1]
        n = limit if hard == resource.RLIM_INFINITY else min(limit, hard)
        resource.setrlimit(what, (n, n))


def _child(pipe, url, seconds):
    """Never returns. Answer on the pipe: '+', four bytes of length, the file; or '-' and why not."""
    try:
        os.closerange(3, pipe)          # nothing root had open goes with it
        os.closerange(pipe + 1, 1 << 20)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):            # it cannot write to the terminal
            os.dup2(null, fd)
        try:
            _drop_rights()
            data = _request(url, seconds)
            answer = b"+" + len(data).to_bytes(4, "big") + data
        except PzError as e:
            answer = b"-" + str(e).encode("utf-8", "replace")[:300]
        except BaseException as e:  # noqa
            answer = b"-" + ("could not fetch the file: %s" % e).encode("utf-8", "replace")[:300]
        while answer:
            answer = answer[os.write(pipe, answer):]
    finally:
        os._exit(0)


def fetch(url, seconds=None):
    """The bytes behind an https link. The download runs in a child without root rights; this process only counts the
    bytes and the time (looking the name up and connecting included) and kills the child when either runs out."""
    check_url(url)
    seconds = seconds or C.SHARE_SECONDS
    deadline = time.monotonic() + seconds
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        _child(w, url, seconds)
    os.close(w)
    got = b""
    try:
        while len(got) <= C.MAX_SHARE_BYTES + 6:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([r], [], [], left)[0]:
                raise PzError("the download took too long; nothing was saved")
            chunk = os.read(r, 65536)
            if not chunk:
                break
            got += chunk
    finally:
        os.close(r)
        os.kill(pid, signal.SIGKILL)
        os.waitpid(pid, 0)
    if got[:1] == b"-":
        raise PzError(" ".join(cmds.printable(got[1:301].decode("utf-8", "replace")).split())[:200])
    size, body = int.from_bytes(got[1:5], "big"), got[5:]
    if got[:1] == b"+" and size > C.MAX_SHARE_BYTES:
        raise PzError("the file is larger than %d bytes" % C.MAX_SHARE_BYTES)
    if got[:1] != b"+" or len(got) < 5 or len(body) != size:
        raise PzError("could not fetch the file")
    return body


def load(source):
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]+:", source):
        return fetch(source)
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except (OSError, ValueError):
        raise PzError("could not read %s (is the name right? links are not followed)" % cmds.printable(source)[:80])
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise PzError("%s is not a plain file" % cmds.printable(source)[:80])
    with os.fdopen(fd, "rb") as f:
        return f.read(C.MAX_SHARE_BYTES + 1)


# ---------------------------------------------------------------- showing
def _wrap(text, indent="  "):
    return textwrap.wrap(text, 68, initial_indent=indent, subsequent_indent=indent + "  " if indent else "", break_on_hyphens=False) or [indent]


def boxed(text):
    """Every line of the file behind a bar, long ones in pieces, so the file cannot imitate what this program says."""
    return ["  | " + line[i:i + 64] for line in text.splitlines() for i in range(0, max(1, len(line)), 64)]


def image_pieces(host):
    pieces, errors = P.load_all(host)
    return pieces, {n: p for n, p in pieces.items() if not p.yours}, errors


def check(host, shared):
    """The plan on THIS computer. The base image and the pieces are this computer's, never the file's."""
    every, ours, errors = image_pieces(host)
    r = shared.recipe
    for n in [r.desktop, r.shell] + r.pieces:
        if n and n not in ours and n not in errors:
            if n in every:
                _refuse("'%s' is a piece of your own on this computer; a shared puzzle may only name pieces of the signed image" % n)
            _refuse("there is no piece '%s' here%s" % (n, " (the file was made with PuzzleOS %s)" % shared.version if shared.version else ""))
    return resolve.resolve(r, ours, errors)


def warnings(shared, plan):
    out = []
    for x in plan.packages:
        for rx, why in RISKY:
            if x in shared.recipe.packages and re.fullmatch(rx, x, re.I):
                out.append("%s: %s" % (x, why))
                break
    if len(shared.recipe.packages) > 30:
        out.append("%d packages of the maker's own choice: read each name" % len(shared.recipe.packages))
    return out


def report(shared, plan, source):
    r = shared.recipe
    L = _wrap("The whole file, from %s" % cmds.printable(source)[:200], "") + [""] + boxed(shared.text)
    L += ["", "It would build the puzzle '%s':" % shared.name]
    if shared.description:
        L += _wrap('The maker says: "%s"' % shared.description)
    for label, value in (("Desktop", r.desktop), ("Shell", r.shell), ("Extras", " ".join(r.pieces)),
                         ("Options", ", ".join("%s %s %s" % (p, k, v) for (p, k), v in sorted(r.options.items()))),
                         ("Packages the maker added", " ".join(r.packages)),
                         ("Apps the maker added (Flathub)", " ".join(r.flatpaks)),
                         ("Packages asked for (what they need comes too)", " ".join(plan.packages)), ("Packages to remove", " ".join(plan.remove)),
                         ("All apps to install", " ".join(plan.flatpaks)), ("Services turned on", " ".join(plan.services))):
        L += _wrap("%s: %s" % (label, value or "none"))
    L += _wrap("Starts from: %s (signed; chosen by this computer, not by the file)" % plan.base_ref)
    L += _wrap("Packages come from the repositories the system it starts from has enabled.")
    L += _wrap("Own files and scripts: none. A shared puzzle cannot carry any.")
    L += ["", "Look carefully at:"]
    found = warnings(shared, plan)
    for w in found or ["no name is on the short list of risky ones. That does not mean it is safe."]:
        L += _wrap("- " + w)
    if r.flatpaks:
        L += _wrap("- apps from Flathub bring their own permissions, which are not checked here")
    return L + [""] + _wrap(TRUST, "")


# ---------------------------------------------------------------- saving what was got
def free_name(host, want):
    taken = set(Z.load_all(host)) | set(jobs.all_jobs(host))
    for i in range(1, 100):
        end = "" if i == 1 else "-%d" % i
        n = want[:24 - len(end)].rstrip("-") + end
        if n not in taken and not os.path.lexists(host.path(Z.pdir(n))):
            return n
    raise PzError("no free puzzle name like '%s'; choose one with --as NAME" % want)


def save(host, shared, name):
    if free_name(host, name) != name:
        raise PzError("there is already a puzzle called '%s'; nothing was saved" % name)
    cmds.make_puzzle(host, name, shared.recipe)


def next_steps(name):
    return ("Saved as the recipe of the new puzzle '%s'. Nothing was built or installed.\n"
            "Next: sudo pzmk --puzzle %s\n"
            "then: sudo pzsw --puzzle %s --keep-default\n"
            "To throw it away: sudo pzdrop %s" % (name, name, name, name))


# ---------------------------------------------------------------- making a file
def private_words(host):
    words = {os.environ.get("SUDO_USER", "")}
    try:
        with open(host.path("/etc/passwd"), encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.rstrip("\n").split(":")
                if len(p) == 7 and p[2].isdigit() and C.UID_MIN <= int(p[2]) <= C.UID_MAX:
                    words.add(p[0])
                    words.update(p[4].split(",")[0].split())
    except OSError:
        pass
    try:
        with open(host.path("/etc/hostname"), encoding="utf-8", errors="replace") as f:
            words.add(f.read(256).strip())
    except OSError:
        pass
    if not host.root:
        words.add(socket.gethostname())
    words |= {w.split(".")[0] for w in words}
    return {w.lower() for w in words if len(w) >= 2} - GENERIC


def no_private(host, what, text):
    low = text.lower()
    parts = set(re.split(r"[^a-z0-9]+", low))
    for w in sorted(private_words(host)):
        if w in parts or (len(w) >= 4 and w in low):
            raise PzError("the %s contains '%s', which is a user, real or computer name of this computer. Choose other words%s."
                          % (what, cmds.printable(w), " with --as NAME" if what == "name" else ""))


def version(host):
    try:
        with open(host.path("/usr/lib/os-release"), encoding="utf-8", errors="replace") as f:
            text = f.read(8192)
    except OSError:
        return ""
    for key in ("IMAGE_VERSION", "OSTREE_VERSION", "VERSION_ID"):
        m = re.search(r"^%s=['\"]?([^'\"\n]*)['\"]?$" % key, text, re.M)
        if m and RE_VERSION.fullmatch(m.group(1)):
            return m.group(1)
    return ""


def draft(host, rec, name, description, ask):
    """rec: the recipe to share. ask(lines) -> True/False, asked once for each own piece that names programs.
    Returns (text of the file, what was left out as lines)."""
    if not C.RE_NAME.fullmatch(name):
        raise PzError("the name has 1 to 24 characters: small letters, digits and '-', and starts with a letter", 2)
    no_private(host, "name", name)
    if description:
        if not description_ok(description):
            raise PzError("the description is one line of at most 120 characters: letters, digits, spaces and . , ! ? ' ( ) + - "
                          "(no links, addresses, paths, e-mail or keys)", 2)
        no_private(host, "description", description)
    every, ours, errors = image_pieces(host)
    plan = resolve.resolve(rec, every, errors)
    left = []
    extras = {n for n in rec.pieces if n in ours}
    packages, flatpaks = set(rec.packages), set(rec.flatpaks)
    for p in plan.order:
        if not p.yours:
            continue
        if p.kind != "extra":
            raise PzError("the %s '%s' is your own piece. A shared puzzle carries no code and no files, and a system needs a %s, "
                          "so this puzzle cannot be shared." % (p.kind, p.name, p.kind))
        pk = set(p.packages) | set((p.desktops or {}).get(rec.desktop, []))
        for key, o in p.options.items():
            pk.update(o["packages"][plan.options[(p.name, key)]])
        files = P.scan_tree(os.path.join(p.path, "files"), 0 if host.is_root else None) if p.has_files else []
        never = ["file /%s" % f for f, isdir in files if not isdir]
        never += ["script build.sh"] if p.has_build else []
        never += ["service %s" % x for x in p.services] + ["removing the package %s" % x for x in p.remove]
        show = ["Your own piece '%s' is not in the signed image, so it cannot travel." % p.name]
        show += ["Never carried: " + x for x in never]
        show += ["Its packages: %s" % (" ".join(sorted(pk)) or "none"), "Its apps: %s" % (" ".join(p.flatpaks) or "none")]
        left += ["your piece '%s'" % p.name] + ["%s (from '%s')" % (x, p.name) for x in never]
        if pk or p.flatpaks:
            if ask([x for line in show for x in _wrap(line)]):
                packages |= pk
                flatpaks |= set(p.flatpaks)
                extras |= {n for n in p.needs if n in ours and ours[n].kind == "extra"}
            else:
                left.append("the package and app names of '%s'" % p.name)
    for kind, names in (("package", packages), ("flatpak", flatpaks)):
        for x in sorted(names):
            why = refused_name(kind, x)
            if why:
                names.discard(x)
                left.append("%s %s: %s" % (kind, x, why))
    if rec.header:
        left.append("the comment lines of the recipe")
    options = {k: v for k, v in rec.options.items() if k[0] in ours}
    new = R.Recipe(rec.desktop, rec.shell, extras, options, (), packages, flatpaks)
    resolve.resolve(new, ours, errors)
    head = [MAGIC, "name " + name]
    head += ["description " + description] if description else []
    head += ["puzzleos " + version(host)] if version(host) else []
    text = "\n".join(head) + "\n" + R.dump(new)
    parse(text.encode())
    return text, left


def preview(text, left):
    L = ["This is the whole file:", ""] + boxed(text) + [""]
    L += _wrap("In it: names only (desktop, shell, pieces, packages, apps) and the name, description and PuzzleOS version above.", "")
    L += _wrap("Not in it: your files, settings, passwords, Wi-Fi or disks. Only the name and description were checked for "
               "your user and computer name: read the other names.", "")
    if left:
        L += ["", "Left out, so whoever gets the file does not get these:"]
        for x in left:
            L += _wrap("- " + x)
    return L


def write_new(path, text, user=""):
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except FileExistsError:
        raise PzError("%s already exists; nothing was overwritten. Choose another with -o FILE" % cmds.printable(path))
    except (OSError, ValueError) as e:
        raise PzError("could not write %s (%s)" % (cmds.printable(path), getattr(e, "strerror", None) or "bad name"))
    with os.fdopen(fd, "w") as f:
        f.write(text)
        if user and os.geteuid() == 0:
            try:
                pw = pwd.getpwnam(user)
                os.fchown(f.fileno(), pw.pw_uid, pw.pw_gid)
            except (KeyError, OSError):
                pass


# ---------------------------------------------------------------- the commands
def _running_name(host):
    """The name a puzzle made with pznew carries in its os-release (no root needed)."""
    try:
        with open(host.path("/usr/lib/os-release"), encoding="utf-8", errors="replace") as f:
            m = re.search(r'^PRETTY_NAME="PuzzleOS ([a-z][a-z0-9-]{0,23})"$', f.read(8192), re.M)
    except OSError:
        return None
    return m.group(1) if m and Z.own_recipe(host, m.group(1)) else None


def _recipe_of(host, puzzle):
    """(name, recipe) of a puzzle, or of the running system when puzzle is None."""
    if puzzle:
        Z.check_name(puzzle)
        own = Z.own_recipe(host, puzzle)
        if not own and Z.running(host) != puzzle:
            path = Z.pdir(puzzle) + "/recipe"
            info = Z.load_info(host, puzzle)
            if not info:
                raise PzError("there is no puzzle '%s' (see pzmenu)" % puzzle)
            if not os.path.isfile(host.path(path)):
                raise PzError("'%s' has no saved recipe. Start it and run 'puzzle share' there without a name." % puzzle)
            own = path
        host.recipe_path = own
    else:
        puzzle = _running_name(host)
        host.recipe_path = Z.own_recipe(host, puzzle) if puzzle else None
    try:
        rec = store.load_recipe(host, required=False)
    finally:
        host.recipe_path = None
    if rec is None:
        raise PzError("there is no recipe: this is plain PuzzleOS Base, so there is nothing to share")
    return puzzle, rec


def _yes(host, question):
    return host.ask(question + " [y/N] ").strip().lower() in ("y", "yes")


def share_cmd(host, argv):
    a = cmds.Args("puzzle share", description="Write one file that describes a puzzle. Nothing is uploaded.")
    a.add_argument("puzzle", nargs="?", metavar="NAME", help="the puzzle (default: the running system)")
    a.add_argument("--as", dest="public", metavar="NAME", help="the name written into the file")
    a.add_argument("--description", metavar="TEXT", help="one line about it")
    a.add_argument("-o", "--output", metavar="FILE", help="default: NAME.puzzle here")
    o = a.parse_args(argv)
    if not host.interactive():
        raise PzError("puzzle share shows the file and asks before it writes; run it in a terminal", 2)
    puzzle, rec = _recipe_of(host, o.puzzle)
    name = o.public or puzzle or "my-puzzle"
    description = o.description
    if description is None:
        description = host.ask("One line about it, for whoever gets it (Enter for none): ").strip()

    def ask(lines):
        for line in lines:
            host.say(line)
        return _yes(host, "Carry its package and app names as plain lines?")

    text, left = draft(host, rec, name, description, ask)
    path = o.output or name + ".puzzle"
    for line in preview(text, left):
        host.say(line)
    if not _yes(host, "\nWrite this to %s?" % cmds.printable(path)):
        raise PzError("not written (you answered no)", 1)
    write_new(path, text, os.environ.get("SUDO_USER", ""))
    host.say("written: %s. Nothing was uploaded; put the file where you like (see man puzzle)." % cmds.printable(path))
    return 0


def get_cmd(host, argv):
    a = cmds.Args("puzzle get", description="Read a shared puzzle, show it, and if you say yes save it as a new recipe.")
    a.add_argument("source", metavar="LINK-or-FILE", help="an https:// link or a file")
    a.add_argument("--dry-run", action="store_true", help="only show")
    a.add_argument("--as", dest="name", metavar="NAME", help="the name of the new puzzle")
    o = a.parse_args(argv)
    if not o.dry_run:
        host.need_root("puzzle get")
        if not host.interactive():
            raise PzError("puzzle get asks before it saves and there is no terminal; --dry-run only shows", 2)
    if o.name:
        Z.check_name(o.name)
    shared = parse(load(o.source))
    plan = check(host, shared)
    for line in report(shared, plan, o.source):
        host.say(line)
    if o.dry_run:
        host.say("\nDry run: nothing was saved.")
        return 0
    name = free_name(host, o.name or shared.name)
    if not _yes(host, "\nSave it as the new puzzle '%s'? Nothing is built yet." % name):
        raise PzError("not saved (you answered no)", 1)
    save(host, shared, name)
    host.say(next_steps(name))
    return 0


USAGE = """puzzle share [NAME] [--as NAME] [--description TEXT] [-o FILE]
puzzle get LINK-or-FILE [--dry-run] [--as NAME]
puzzle changes [--next | FROM [TO]] [--all] [--json]
puzzle changes list
puzzle changes notice [on|off]
puzzle updates [install | news]
puzzle nvidia [key]
puzzle rice [save | try | keep | undo | show | rm | share | get] ...

share writes a puzzle to one file (names only, nothing is uploaded). get reads such a file, shows what it would
build and asks before it saves the recipe. Nothing is built by either. changes shows what is different
since the last update; it changes nothing and needs no root. updates shows what is new and installs it only
when you say install. nvidia says whether the NVIDIA driver runs.
rice saves, tries and shares whole KDE looks: puzzle rice help. See: man puzzle"""


def main(host, argv):
    if argv and argv[0] == "updates":
        os.execv("/usr/bin/puzzle-updates", ["puzzle-updates", "--terminal", *argv[1:]])
    if argv and argv[0] == "nvidia":
        os.execv("/usr/bin/puzzle-nvidia", ["puzzle-nvidia", *argv[1:]])
    if argv and argv[0] == "rice":
        os.execv("/usr/bin/puzzle-rice", ["puzzle-rice", *argv[1:]])
    if argv and argv[0] == "changes":
        from . import changes
        return changes.main(host, argv[1:])
    if argv and argv[0] == "share":
        return share_cmd(host, argv[1:])
    if argv and argv[0] == "get":
        return get_cmd(host, argv[1:])
    if argv and argv[0] in ("help", "-h", "--help"):
        host.say(USAGE)
        return 0
    if argv and argv[0] == "install":
        raise PzError("'puzzle install' is on the PuzzleOS console ISO, not on an installed system", 2)
    raise PzError("use 'puzzle share', 'puzzle get', 'puzzle changes' or 'puzzle updates' (see puzzle help)", 2)
