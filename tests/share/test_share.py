#!/usr/bin/python3
"""Tests of `puzzle share` and `puzzle get`. No root, no podman, no internet: a stub plays podman and bootc, and the
https server is a local one with a throwaway certificate (made with openssl). Run: python3 tests/share/test_share.py
(TEST_LIB overrides the code under test). Every rule can fail: see negative-control.sh. SPDX-License-Identifier: Apache-2.0"""
import contextlib
import http.server
import io
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "usr", "lib", "puzzle", "pz"))
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
from pzlib import cli, consts as C, host as H, puzzles as Z, recipe as R, share as S  # noqa: E402
from pzlib.errors import PzError  # noqa: E402

fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="pz-share-")
GiB = 1 << 30
os.environ.pop("SUDO_USER", None)


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, str(detail)[:600]))


def refused(fn, text=""):
    try:
        fn()
    except PzError as e:
        return text in str(e)
    except Exception as e:  # noqa
        print("      (crashed: %r)" % e)
    return False


class Stub:
    def __init__(self):
        self.calls = []

    def run(self, argv, stream=False, log=None, stdin=None, timeout=None):
        self.calls.append(list(argv))
        if argv[1:3] == ["image", "exists"]:
            return H.Result(1)
        return H.Result(0, "{}")


def put(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as f:
        f.write(text)


def machine(recipe=None, user="anna", hostname="lovelace"):
    root = tempfile.mkdtemp(dir=tmp)
    shutil.copytree(os.path.join(SF, "usr/share/puzzle/pieces"), root + C.SYSTEM_PIECES)
    put(root + "/etc/passwd", "root:x:0:0::/root:/bin/bash\n%s:x:1000:1000:Ada Smithers:/var/home/%s:/bin/bash\n" % (user, user))
    put(root + "/etc/hostname", hostname + "\n")
    put(root + "/usr/lib/os-release", "NAME=\"PuzzleOS\"\nVERSION_ID=45\nOSTREE_VERSION='45.20261220.0'\nPRETTY_NAME=\"PuzzleOS Base 45\"\n")
    if recipe:
        put(root + C.RECIPE_PATH, recipe)
    return root


def run(root, argv, answers="", interactive=True, is_root=False, rootless=True):
    """-> (exit code, everything printed, the stub)"""
    stub, out = Stub(), io.StringIO()
    host = H.Host(runner=stub, root=root, is_root=is_root, rootless=rootless, interactive=interactive,
                  free=lambda p: 100 * GiB, out=out, inp=io.StringIO(answers))
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
        try:
            code = cli.main("puzzle", argv, host)
        except SystemExit as e:
            code = e.code
        except Exception as e:  # noqa
            code = "crash"
            out.write("CRASH %r" % e)
    return code, out.getvalue() + err.getvalue(), stub


def saved(root, name):
    p = root + Z.pdir(name) + "/recipe"
    return open(p).read() if os.path.exists(p) else None


def nothing_saved(root):
    d = root + C.PUZZLES_DIR
    return not os.path.exists(d) or not os.listdir(d)


# ---------------------------------------------------------------- round trip
RECIPE = ("# the laptop of anna, password hunter2\nrecipe 1\ndesktop tiny\nshell zsh\npiece dev\npiece gaming\n"
          "option dev editor helix\npackage htop\npackage openssh-server\nflatpak org.gimp.GIMP\n")
a = machine(RECIPE)
out_file = a + "/g.puzzle"
code, text, stub = run(a, ["share", "--as", "tiny-games", "--description", "A small system for games.", "-o", out_file], "y\n")
check("share: writes the file after a yes", code == 0 and os.path.isfile(out_file), text)
data = open(out_file).read() if os.path.exists(out_file) else ""
check("share: the header", data.startswith("puzzleos-share 1\nname tiny-games\ndescription A small system for games.\npuzzleos 45.20261220.0\nrecipe 1\n"), data)
check("share: the whole file is shown before writing", all("| " + line in text for line in data.splitlines()) and text.index("| recipe 1") < text.index("Write this to"), text)
check("share: comments of the recipe never travel", "#" not in data and "hunter2" not in data and "comment lines" in text, data)
check("share: claims only what it checked", "Only the name and description were checked" in " ".join(text.split()), text)
check("share: says nothing is uploaded", "Nothing was uploaded" in text, text)
b = machine(user="bert", hostname="bertpc")
code, text, stub = run(b, ["get", out_file], "y\n")
check("get: saved after a yes", code == 0 and saved(b, "tiny-games") is not None, text)
check("round trip: the same recipe", saved(b, "tiny-games") and R.parse(saved(b, "tiny-games")) == R.parse(RECIPE), saved(b, "tiny-games"))
check("get: nothing is built, pulled or staged", not any(x[1] in ("build", "pull", "switch", "upgrade", "tag") for x in stub.calls if len(x) > 1), stub.calls)
check("get: tells the next command", "sudo pzmk --puzzle tiny-games" in text, text)
check("get: shows the whole file first", all("| " + line in text for line in data.splitlines()) and text.index("| recipe 1") < text.index("Save it as"), text)
check("get: says that dependencies come too and whose repositories", "what they need comes too" in text and "(Fedora)" not in text
      and "repositories the system it starts from has enabled" in " ".join(text.split()), text)
check("get: plain words: desktop, extras, packages, apps", all(x in text for x in ("Desktop: tiny", "Extras: dev gaming", "htop openssh-server", "org.gimp.GIMP", "helix", "labwc")), text)
check("get: says where it starts from", "ghcr.io/ublue-os/base-main:latest" in text and "not by the file" in text, text)
check("get: flags a package that lets others in", "openssh-server: can let other computers connect" in text, text)
check("get: the honest sentence", "can still do damage" in text and "people you trust" in " ".join(text.split()), text)
check("get: no code in shared puzzles is said", "Own files and scripts: none" in text, text)
code, text, _ = run(b, ["get", out_file], "y\n")
check("get: a second time takes a free name, the first stays", code == 0 and saved(b, "tiny-games-2") is not None and "tiny-games-2" in text, text)
put(b + Z.pdir("tiny-games-3") + "/recipe", "mine\n")
code, text, _ = run(b, ["get", out_file], "y\n")
check("get: never writes over an existing recipe", saved(b, "tiny-games-3") == "mine\n" and saved(b, "tiny-games-4") is not None, text)

for ans in ("", "n\n", "yes please\n", "Y es\n"):
    c = machine()
    code, text, _ = run(c, ["get", out_file], ans)
    check("get: %r is not a yes" % ans, code == 1 and nothing_saved(c), text)
c = machine()
code, text, _ = run(c, ["get", out_file], "y\n", interactive=False)
check("get: without a terminal nothing is saved", code == 2 and nothing_saved(c), text)
code, text, _ = run(c, ["get", out_file, "--yes"], "")
check("get: there is no --yes", code == 2 and nothing_saved(c), text)
code, text, _ = run(c, ["get", out_file, "--dry-run"], "y\n", interactive=False, rootless=False)
check("get --dry-run: shows, needs no root, saves nothing", code == 0 and "Dry run" in text and "Desktop: tiny" in text and nothing_saved(c), text)
code, text, _ = run(c, ["get", out_file], "y\n", rootless=False)
check("get: saving needs root", code == 3 and nothing_saved(c), text)
code, text, _ = run(c, ["get", out_file, "--as", "../x"], "y\n")
check("get --as: no path parts in a name", code == 2 and nothing_saved(c), text)

# ---------------------------------------------------------------- share: writing
code, text, _ = run(a, ["share", "-o", out_file, "--description", ""], "y\n")
check("share: never writes over a file", code == 1 and open(out_file).read() == data, text)
os.symlink(a + "/target", a + "/link.puzzle")
code, text, _ = run(a, ["share", "-o", a + "/link.puzzle", "--description", ""], "y\n")
check("share: never writes through a link", code == 1 and not os.path.exists(a + "/target"), text)
code, text, _ = run(a, ["share", "-o", a + "/n.puzzle", "--description", ""], "n\n")
check("share: no means nothing is written", code == 1 and not os.path.exists(a + "/n.puzzle"), text)
code, text, _ = run(a, ["share", "-o", a + "/n.puzzle"], "y\n", interactive=False)
check("share: without a terminal nothing is written", code == 2 and not os.path.exists(a + "/n.puzzle"), text)
code, text, _ = run(machine(), ["share"], "\ny\n")
check("share: plain Base has nothing to share", code == 1 and "no recipe" in text, text)

# ---------------------------------------------------------------- share: personal data
for label, args in (("user name in the name", ["--as", "annas-laptop"]), ("computer name in the name", ["--as", "lovelace"]),
                    ("computer name", ["--description", "runs on Lovelace"]),
                    ("user name", ["--description", "made by anna"]), ("real name", ["--description", "Smithers machine"]),
                    ("home path", ["--description", "files in /home/x"]), ("e-mail", ["--description", "mail x@y.org"]),
                    ("link", ["--description", "see https://x.org"]), ("IP address", ["--description", "server 192.168.1.20"]),
                    ("MAC", ["--description", "card aa-bb-cc-dd-ee-ff"]), ("disk id", ["--description", "disk 1a2b3c4d-1a2b-1a2b"]),
                    ("key", ["--description", "key AKIAIOSFODNN7EXAMPLE"]), ("very long word", ["--description", "x" * 31]),
                    ("escape", ["--description", "a \x1b[2J b"])):
    f = a + "/p.puzzle"
    argv = ["share", "-o", f] + args + ([] if "--description" in args else ["--description", ""])
    code, text, _ = run(a, argv, "y\n")
    check("share refuses %s" % label, code in (1, 2) and not os.path.exists(f) and "\x1b" not in text, text)

MINE = 'name = "annas-stuff"\nsummary = "secret summary"\nkind = "extra"\npackages = ["ripgrep"]\nflatpaks = ["org.videolan.VLC"]\n' \
       'services = ["sshd.service"]\nremove = ["firefox"]\nneeds = ["bluetooth"]\n'
p = machine("recipe 1\ndesktop plasma\nshell bash\npiece annas-stuff\npackage rpmfusion-free-release\n")
mine = p + C.USER_PIECES + "/annas-stuff"
put(mine + "/piece.toml", MINE)
put(mine + "/files/etc/wifi-secret.conf", "psk=SECRET-TOKEN\n")
put(mine + "/build.sh", "echo SECRET-BUILD\n")
code, text, _ = run(p, ["share", "--description", "", "-o", p + "/yes.puzzle"], "y\ny\n")
data = open(p + "/yes.puzzle").read() if os.path.exists(p + "/yes.puzzle") else ""
check("own piece: asked, and yes carries its names", code == 0 and "package ripgrep\n" in data and "flatpak org.videolan.VLC\n" in data and "piece bluetooth\n" in data, text)
check("own piece: no file, script, service, removal or piece name travels",
      data and not any(x in data for x in ("annas", "wifi", "SECRET", "build.sh", "sshd", "firefox", "secret", "/etc", "smithers", "anna", "lovelace")), data)
check("own piece: what is left out is said plainly", all(x in text for x in ("file /etc/wifi-secret.conf", "script build.sh", "service sshd.service", "removing the package firefox")), text)
check("share: a repository package is left out and said", "rpmfusion" not in data and "rpmfusion-free-release: it can add another software source" in text.replace("\n    ", " "), text)
code, text, _ = run(p, ["share", "--description", "", "-o", p + "/no.puzzle"], "n\ny\n")
data = open(p + "/no.puzzle").read() if os.path.exists(p + "/no.puzzle") else ""
check("own piece: no leaves its names out", code == 0 and "ripgrep" not in data and "VLC" not in data and "bluetooth" not in data, data + text)
put(p + C.USER_PIECES + "/mydesk/piece.toml", 'name = "mydesk"\nsummary = "x"\nkind = "desktop"\n')
put(p + C.RECIPE_PATH, "recipe 1\ndesktop mydesk\nshell bash\n")
code, text, _ = run(p, ["share", "--description", "", "-o", p + "/d.puzzle"], "y\n")
check("share: an own desktop cannot be shared", code == 1 and "your own piece" in text and not os.path.exists(p + "/d.puzzle"), text)

# a puzzle by name
put(a + Z.pdir("games") + "/recipe", "recipe 1\ndesktop sway\nshell bash\n")
Z.save_info(H.Host(runner=Stub(), root=a, is_root=False, rootless=True), {"name": "games", "ref": "localhost/x:current", "own_recipe": True})
code, text, _ = run(a, ["share", "games", "--description", "", "-o", a + "/games.puzzle"], "y\n")
check("share NAME: that puzzle's recipe and name", code == 0 and "name games\n" in open(a + "/games.puzzle").read() and "desktop sway" in open(a + "/games.puzzle").read(), text)
code, text, _ = run(a, ["share", "nothing"], "\ny\n")
check("share NAME: an unknown puzzle", code == 1 and "no puzzle" in text, text)
code, text, _ = run(a, ["share", "../games"], "\ny\n")
check("share NAME: no path parts", code == 2, text)

# ---------------------------------------------------------------- hostile files
HEAD = "puzzleos-share 1\nname x\n"
BODY = "recipe 1\ndesktop plasma\nshell bash\n"
GOOD = HEAD + BODY
hostile = {
    "escape sequence": GOOD + "package a\x1b]0;x\x07\n", "escape in a comment": HEAD + "# \x1b[2J\n" + BODY,
    "lone carriage return": GOOD.replace("desktop plasma\n", "desktop plasma\r"), "carriage return inside a line": GOOD + "package ht\rop\n",
    "double carriage return": GOOD.replace("\n", "\r\r\n"), "carriage return at the very end": GOOD + "package htop\r",
    "old Mac line ends": GOOD.replace("\n", "\r"), "NUL": GOOD + "package a\0b\n", "DEL": GOOD + "package a\x7f\n",
    "tab": GOOD + "package\thtop\n", "right-to-left override": HEAD + "description a\u202eb\n" + BODY,
    "zero width space": GOOD + "package ht\u200bop\n", "look-alike package": GOOD + "package fir\u0435fox\n",
    "look-alike name": "puzzleos-share 1\nname \u0430bc\n" + BODY, "byte order mark": "\ufeff" + GOOD,
    "line separator": GOOD + "package a\u2028b\n", "option as package": GOOD + "package --setopt=reposdir=/tmp\n",
    "short option": GOOD + "package -y\n", "second word": GOOD + "package htop --nogpgcheck\n", "shell syntax": GOOD + "package a;reboot\n",
    "command substitution": GOOD + "package $(id)\n", "path as package": GOOD + "package /tmp/evil\n",
    "relative path": GOOD + "package ../evil\n", "URL as package": GOOD + "package https://x.org/e.rpm\n",
    "rpm file": GOOD + "package evil.rpm\n", "repository package": GOOD + "package rpmfusion-free-release\n",
    "repository package by another ending": GOOD + "package adoptium-temurin-java-repository\n",
    "rawhide repository": GOOD + "package fedora-repos-rawhide\n", "group": GOOD + "package @core\n", "glob": GOOD + "package kernel*\n",
    "flatpak option": GOOD + "flatpak --from=x\n", "flatpak URL": GOOD + "flatpak https://x.org/a.flatpakref\n",
    "flatpak file": GOOD + "flatpak org.x.app.flatpakref\n", "path piece": GOOD + "piece ../../etc\n",
    "path desktop": HEAD + "recipe 1\ndesktop /etc/passwd\nshell bash\n", "path name": "puzzleos-share 1\nname ../../etc\n" + BODY,
    "slash name": "puzzleos-share 1\nname a/b\n" + BODY, "long name": "puzzleos-share 1\nname " + "a" * 25 + "\n" + BODY,
    "unknown field": HEAD + "run curl x\n" + BODY, "unknown key": GOOD + "run echo hi\n", "script key": GOOD + "script x.sh\n",
    "base image": GOOD + "base ghcr.io/evil/image:latest\n", "repo key": GOOD + "repo https://x\n", "file key": GOOD + "file /etc/x\n",
    "field after recipe": GOOD + "name y\n", "duplicate name": HEAD + "name y\n" + BODY,
    "duplicate description": HEAD + "description a\ndescription b\n" + BODY, "duplicate version": HEAD + "puzzleos 1\npuzzleos 2\n" + BODY,
    "duplicate desktop": GOOD + "desktop tiny\n", "duplicate package": GOOD + "package htop\npackage htop\n",
    "wrong format version": GOOD.replace("share 1", "share 2"), "wrong recipe version": GOOD.replace("recipe 1", "recipe 2"),
    "no magic": "name x\n" + BODY, "plain recipe": BODY, "no name": "puzzleos-share 1\n" + BODY, "no recipe": HEAD,
    "empty": "", "comment": HEAD + "# hello\n" + BODY, "empty line": HEAD + "\n" + BODY,
    "comment after the recipe": GOOD + "# hi\n", "empty line after the recipe": GOOD + "\npackage htop\n",
    "bad version text": HEAD + "puzzleos $(id)\n" + BODY, "link in description": HEAD + "description see http://x\n" + BODY,
    "web page": "<!DOCTYPE html>\n<html></html>\n", "huge": GOOD + "package a\n" * 4000, "too many lines": GOOD + "".join("package p%d\n" % i for i in range(220)),
    "unknown piece": GOOD + "piece nosuch\n", "no desktop": HEAD + "recipe 1\nshell bash\n",
    "shell as desktop": HEAD + "recipe 1\ndesktop bash\nshell bash\n", "undeclared option": GOOD + "option plasma x y\n",
    "binary": "\udcff\udcfe",
}
for label, content in hostile.items():
    c = machine()
    f = c + "/h.puzzle"
    with open(f, "wb") as fh:
        fh.write(content.encode("utf-8", "surrogateescape"))
    code, text, _ = run(c, ["get", f], "y\n")
    bad = [ch for ch in text if (ord(ch) < 32 and ch != "\n") or ord(ch) > 126]
    check("hostile: " + label, code in (1, 2) and nothing_saved(c) and not bad and "CRASH" not in text, (code, text))
c = machine()
put(c + C.USER_PIECES + "/mine/piece.toml", 'name = "mine"\nsummary = "x"\nkind = "extra"\n')
put(c + C.USER_PIECES + "/mine/build.sh", "true\n")
put(c + "/h.puzzle", GOOD + "piece mine\n")
code, text, _ = run(c, ["get", c + "/h.puzzle"], "y\n")
check("hostile: a file cannot pull in this computer's own pieces", code == 1 and "of your own" in text and nothing_saved(c), text)
check("good base file passes", S.parse(GOOD.encode()).name == "x")
for label, content in (("Windows line ends", GOOD.replace("\n", "\r\n")), ("no final newline", GOOD.rstrip("\n")),
                       ("Windows line ends, no final newline", GOOD.replace("\n", "\r\n").rstrip("\r\n"))):
    c = machine()
    put(c + "/w.puzzle", content.encode(), "wb")
    code, text, _ = run(c, ["get", c + "/w.puzzle"], "y\n")
    check("accepted: " + label, code == 0 and saved(c, "x") == BODY and "\r" not in text and S.parse(content.encode()).text == GOOD, text)
os.symlink(out_file, c + "/l.puzzle")
for label, src in (("a link", c + "/l.puzzle"), ("a directory", c), ("a device", "/dev/zero"), ("standard input", "/dev/stdin"), ("a missing file", c + "/no")):
    check("local source refused: " + label, refused(lambda: S.load(src)), src)

# ---------------------------------------------------------------- links
for url in ("http://example.org/a", "file:///etc/passwd", "ftp://example.org/a", "data:text/plain,x", "HTTPS://", "https:///x",
            "https://user:pw@example.org/a", "https://example.org/a b", "https://exa\nmple.org/", "https://example.org:99999/",
            "https://" + "a" * 2100):
    fork, forked = os.fork, []
    os.fork = lambda: forked.append(1) or (_ for _ in ()).throw(OSError("no"))
    ok = refused(lambda: S.load(url))
    os.fork = fork
    check("link refused before connecting: %r" % url[:40], ok and not forked, forked)

# ---------------------------------------------------------------- the download has no root rights
ROOT_CHECKED = "download child: as root it becomes nobody without groups"


def no_child_left():
    try:
        os.waitpid(-1, os.WNOHANG)
        return False
    except ChildProcessError:
        return True


def who(url, seconds):
    import resource
    nnp = [l for l in open("/proc/self/status") if l.startswith("NoNewPrivs:")][0].split()[1]
    return repr({"uids": os.getresuid(), "gids": os.getresgid(), "groups": os.getgroups(), "nnp": nnp, "pid": os.getpid(),
                 "limits": [resource.getrlimit(w)[0] != resource.RLIM_INFINITY and resource.getrlimit(w)[0] <= n for w, n in S.CHILD_LIMITS],
                 "tty": [os.readlink("/proc/self/fd/%d" % i) for i in (0, 1, 2)], "leak": os.path.exists("/proc/self/fd/57")}).encode()


with open(tmp + "/opened-by-the-parent", "w") as fh:
    os.dup2(fh.fileno(), 57)
real_request, S._request = S._request, who
sys.stdout.flush()
kept = [os.dup(i) for i in (0, 1, 2)]
with open(tmp + "/the-terminal", "w+") as fh:    # whatever this test itself was started with, the child must not get it
    for i in (0, 1, 2):
        os.dup2(fh.fileno(), i)
    try:
        seen = eval(S.fetch("https://example.org/x").decode())
    except PzError as e:
        seen = {"error": str(e)}
    finally:
        for i, fd in enumerate(kept):
            os.dup2(fd, i)
            os.close(fd)
check("download child: a separate process", seen.get("pid") not in (None, os.getpid()), seen)
check("download child: no_new_privs", seen.get("nnp") == "1", seen)
check("download child: resource limits", seen.get("limits") == [True] * 6, seen)
check("download child: cannot write to the terminal", seen.get("tty") == ["/dev/null"] * 3, seen)
check("download child: files the parent had open are closed", seen.get("leak") is False, seen)
check("download child: it is gone afterwards", no_child_left())
if os.geteuid() == 0:
    check(ROOT_CHECKED, seen.get("uids") and 0 not in seen["uids"] and 0 not in seen["gids"] and seen["groups"] == [], seen)
os.close(57)
S._request = lambda url, seconds: b"a" * (C.MAX_SHARE_BYTES + 1)
check("download child: the parent itself refuses too many bytes", refused(lambda: S.fetch("https://example.org/x"), "larger than"))
S._request = lambda url, seconds: os._exit(0)
check("download child: a child that dies gives no file", refused(lambda: S.fetch("https://example.org/x"), "could not fetch"))
S._request = lambda url, seconds: (_ for _ in ()).throw(ValueError("bad \x1b[2J\nPASS"))
check("download child: its error text cannot drive the terminal", refused(lambda: S.fetch("https://example.org/x"), "\\x1b"))
S._request = real_request
if os.geteuid() != 0 and not os.environ.get("PZ_AS_ROOT_CHILD"):
    # root in a user namespace of its own (no real rights): the only way to see the drop without sudo
    ns = ["unshare", "--user", "--map-root-user", "--map-auto"]
    if shutil.which("unshare") and subprocess.run(ns + ["true"], capture_output=True).returncode == 0:
        p = subprocess.run(ns + [sys.executable, "-B", "-W", "ignore", os.path.abspath(__file__)], capture_output=True, text=True,
                           env=dict(os.environ, PZ_AS_ROOT_CHILD="1"), timeout=200)
        line = [l for l in p.stdout.splitlines() if ROOT_CHECKED in l]
        check(ROOT_CHECKED, bool(line) and line[0].startswith("PASS"), line or p.stdout[-600:] + p.stderr[-300:])
    else:
        print("NOT RUN  " + ROOT_CHECKED + " (no user namespaces with a uid range here)")
if os.environ.get("PZ_AS_ROOT_CHILD"):
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if fails else 0)

if not shutil.which("openssl"):
    check("local https server (openssl is needed)", False, "openssl not found")
else:
    cert, key = tmp + "/cert.pem", tmp + "/key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-keyout", key, "-out", cert,
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)

    class Web(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body=b"", headers=(), length=True):
            self.send_response(code)
            for k, v in headers:
                self.send_header(k, v)
            if length:
                self.send_header("Content-Length", str(len(body) if length is True else length))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            p = self.path
            to = {"/to-good": "/good", "/to-http": "http://localhost/good", "/to-file": "file://" + out_file,
                  "/to-ftp": "ftp://localhost/x", "/loop": "/loop"}
            try:
                if p == "/good":
                    self.send(200, GOOD.encode())
                elif p in to:
                    self.send(302, headers=[("Location", to[p])])
                elif p == "/huge":
                    self.send(200, b"a" * 200000)
                elif p in ("/chunked", "/chunked-huge"):
                    self.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
                    for part in [GOOD.encode()] if p == "/chunked" else [b"a" * 1000] * 200:
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
                    self.wfile.write(b"0\r\n\r\n")
                elif p == "/endless":
                    self.send(200, b"", length=False)
                    for _ in range(200):
                        self.wfile.write(b"a" * 1000)
                elif p == "/short":
                    self.send(200, GOOD.encode(), length=len(GOOD) + 500)
                elif p == "/gzip":
                    self.send(200, GOOD.encode(), headers=[("Content-Encoding", "gzip")])
                elif p == "/drip":
                    self.send(200, b"", length=1000)
                    for _ in range(100):
                        self.wfile.write(b"a")
                        self.wfile.flush()
                        time.sleep(0.1)
                elif p == "/slow-head":
                    self.wfile.write(b"HTTP/1.1 200 OK\r\n")
                    for i in range(100):
                        self.wfile.write(b"X-%d: a\r\n" % i)
                        self.wfile.flush()
                        time.sleep(0.1)
                else:
                    self.send(404, b"no")
            except OSError:
                pass

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            pass

    srv = Server(("127.0.0.1", 0), Web)
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sctx.load_cert_chain(cert, key)
    srv.socket = sctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "https://localhost:%d" % srv.server_address[1]
    check("an unknown certificate is refused", refused(lambda: S.load(base + "/good"), "could not fetch"))
    S.TLS_CONTEXT = ssl.create_default_context(cafile=cert)
    check("https: the file arrives", S.load(base + "/good") == GOOD.encode())
    check("https: a redirect to https is followed", S.load(base + "/to-good") == GOOD.encode())
    c = machine()
    code, text, _ = run(c, ["get", base + "/good"], "y\n")
    check("get LINK: shown, asked, saved", code == 0 and saved(c, "x") is not None and base in text, text)
    for path, word in (("/to-http", "only https"), ("/to-file", "only https"), ("/to-ftp", "only https"), ("/loop", "too many redirects"),
                       ("/huge", "larger than"), ("/chunked-huge", "larger than"),
                       ("/endless", "does not say how long"), ("/short", "stopped before the end"),
                       ("/gzip", "packed"), ("/missing", "404")):
        check("https refused: " + path, refused(lambda: S.load(base + path), word), path)
    check("https: a chunked answer works", S.load(base + "/chunked") == GOOD.encode())
    for path in ("/drip", "/slow-head"):
        t0 = time.monotonic()
        ok = refused(lambda: S.fetch(base + path, seconds=1.5), "took too long")
        check("https: the time limit holds: " + path, ok and time.monotonic() - t0 < 4, time.monotonic() - t0)
    for what in ("getaddrinfo", "create_connection"):
        real = getattr(S.socket, what)
        setattr(S.socket, what, lambda *a, **k: time.sleep(20))
        t0 = time.monotonic()
        ok = refused(lambda: S.fetch(base + "/good", seconds=1.5), "took too long")
        setattr(S.socket, what, real)
        check("https: the time limit covers a hanging %s" % ("name lookup" if what == "getaddrinfo" else "connect"),
              ok and time.monotonic() - t0 < 4, time.monotonic() - t0)
    srv.shutdown()
    srv.server_close()

shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
if fails:
    print("FAILED: " + "; ".join(fails))
sys.exit(1 if fails else 0)
