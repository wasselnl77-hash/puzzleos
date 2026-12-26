"""The helper of an AI install: the only way from the agent (user pzai, no rights) to the installation. It takes the
steps below and nothing else. It runs as root on screen 2, shows what it writes, and asks the person there."""
import json
import os
import pwd
import re
import signal
import socket
import struct
import sys
import threading
import urllib.parse

from . import disks, engine
from .aibox import AGENT_USER, KEEP, RUN, SOCKET, Box, printable

MODE_FILE = "/run/puzzle/mode"
RECIPE = "/etc/puzzle/recipe"
PZ_LIB = "/usr/lib/puzzle/pz"
TARGET, STORAGE = "/mnt", "/var/lib/containers"
BROWSER_URL = RUN + "-web/url"
COLS = disks.LSBLK_COLS + ",MAJ:MIN"
MIN_DISK = 40 * 1000 ** 3           # install-by-hand.md: pzmk refuses a smaller one, but only after the erasing
MAX_REQUEST, MAX_RECIPE = 65536, 16384
PAGE = 15                           # lines on an 80x24 console that cannot be scrolled back
# The one page each sign-in may open, and only while `pzai` runs that sign-in (before the AI starts). Sources: the
# authorize addresses and client id in Claude Code 2.1.358; OpenCode 2.6.7 core/src/plugin/provider/opencode.ts.
CLAUDE_CLIENT = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
SIGN_INS = {"claude": ("claude.com", "/cai/oauth/authorize", "Claude Code signs in to your claude.ai account"),
            "claude-console": ("platform.claude.com", "/oauth/authorize",
                               "Claude Code signs in to your Anthropic Console account, which is billed per use"),
            "opencode": ("opencode.ai", "/console/device", "OpenCode signs in to your OpenCode account")}
SCOPES = {"user:profile": "read your name, e-mail and plan", "user:inference": "use Claude models at your cost",
          "org:create_api_key": "make API keys for your account", "user:sessions:claude_code": "handle your Claude Code sessions",
          "user:mcp_servers": "use the connectors of your account", "user:file_upload": "upload files to your account",
          "user:plugins": "use your plugins", "user:projects:read": "read your projects",
          "user:projects:write": "change your projects", "user:privacy_consents:write": "change your privacy choices"}
CLAUDE_PARAMS = ("client_id", "response_type", "redirect_uri", "scope", "code_challenge", "code_challenge_method", "state")
WORD_RE = r"[A-Za-z0-9][A-Za-z0-9 -]{1,28}[A-Za-z0-9]"

USER_RE = r"[a-z_][a-z0-9_-]{0,31}"
UNIT_RE = r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,80}\.(service|socket|timer)"
NAME_RE = r"[a-z][a-z0-9-]{0,40}"
# step -> (what each argument must look like, needs the chosen disk, help)
STEPS = {
    "disks": ((), False, "list the disks"),
    "disk": ((), False, "ask the person to choose the disk to erase (they type its name on screen 2)"),
    "recipe": (None, False, "recipe show | recipe set < FILE | recipe add NAME | recipe rm NAME"),
    "partition": ((), True, "ERASE the chosen disk: EFI 600M, /boot 2G, root"),
    "encrypt": ((), True, "LUKS on the third partition; the person types the passphrase"),
    "format": ((), True, "make the file systems"),
    "mount": ((), True, "make the subvolumes and mount at /mnt and /var/lib/containers"),
    "umount": ((), True, "release the chosen disk"),
    "build": ((), True, "pzmk; the person sees the recipe and says yes"),
    "write": ((), True, "pzdd /mnt"),
    "user": (None, True, "user NAME [admin]; the person types the password"),
    "enable": ((UNIT_RE,), True, "enable UNIT in the new system; the person says yes"),
    "firstboot": ((r"[a-z]{2,3}_[A-Z]{2}\.UTF-8", r"[a-z0-9][a-z0-9_-]{0,30}", r"[A-Za-z0-9_+-]{1,30}(/[A-Za-z0-9_+-]{1,30}){0,2}"),
                  True, "firstboot LOCALE KEYMAP TIMEZONE"),
    "key": ((r"[0-9a-f]{40}",), True, "pzkey -f FINGERPRINT"),
    "kargs": ((), True, "pzarg with the arguments of the chosen disk (nothing can be added)"),
    "bootentry": ((), True, "efibootmgr --create, only if the firmware lost the entry"),
    "check": ((), True, "pzck /mnt"),
    "seal": ((), True, "pzseal: seals and releases the disk"),
    "url": ((r"[!-~]{1,2000}",), False, "for PuzzleOS's own sign-in before the AI starts; refused to the AI"),
}


class Refused(Exception):
    pass


def one_line(s, most=79):
    """Text of a disk or a stick must not begin a line of its own, or pad itself into one."""
    return printable(str(s)).replace("\n", " ").replace("\t", " ")[:most]


def listening(box, uid):
    """The TCP ports on which a program of this user waits."""
    ports = set()
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        for line in box.read(table).splitlines()[1:]:
            f = line.split()
            if len(f) > 7 and f[3] == "0A" and f[7] == str(uid):
                ports.add(int(f[1].rsplit(":", 1)[1], 16))
    return ports


def sign_in_page(program, url, ports):
    """What the person approves on this page, in plain words; refused unless every part of it is expected."""
    host, path, who = SIGN_INS[program]
    head = "https://%s%s?" % (host, path)
    query = url[len(head):]
    if not url.startswith(head) or not re.fullmatch(r"[A-Za-z0-9._~%+&=:/-]+", query):
        raise Refused("this is not the sign-in page (%s%s)" % (host, path))
    try:
        pairs = urllib.parse.parse_qsl(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise Refused("the address of the sign-in page is malformed")
    q = dict(pairs)
    if len(q) != len(pairs):
        raise Refused("the address names something twice")
    need, may = (("user_code",), ("client_id",)) if program == "opencode" else (CLAUDE_PARAMS, ("code",))
    extra = sorted(set(q) - set(need) - set(may))
    if extra or set(need) - set(q):
        raise Refused("the address is not the expected one (unexpected: %s; missing: %s)"
                      % (", ".join(extra)[:200] or "nothing", ", ".join(sorted(set(need) - set(q))) or "nothing"))
    if program == "opencode":
        if q.get("client_id", "opencode-cli") != "opencode-cli" or not re.fullmatch(r"[A-Za-z0-9-]{4,20}", q["user_code"]):
            raise Refused("the sign-in is for another program, or its code is malformed")
        return [who + ".", "You approve: OpenCode on THIS computer may use your account,", "its credit included.",
                "The code on the page must be the one screen 1 shows: %s" % q["user_code"], "Any other code: close the page."]
    back = re.fullmatch(r"http://localhost:([1-9][0-9]{3,4})/callback", q["redirect_uri"])
    if not back or int(back.group(1)) not in ports:
        raise Refused("the sign-in would not come back to the program on this computer")
    scopes = q["scope"].split(" ")
    if q["client_id"] != CLAUDE_CLIENT or q["response_type"] != "code" or q["code_challenge_method"] != "S256" or \
            q.get("code", "true") != "true" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", q["code_challenge"]) or \
            not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", q["state"]) or not scopes or set(scopes) - set(SCOPES):
        raise Refused("the sign-in is for another application, or asks for something unknown")
    return [who + ".", "You approve that Claude Code on THIS computer may:"] + ["  - " + SCOPES[x] for x in scopes] + \
           ["The answer goes back to the program on this computer (port %s)," % back.group(1), "nowhere else.",
            "The page never shows a code for you to type. If it does, close it."]


class Guard:
    def __init__(self, box):
        self.box = box
        self.chosen = self._load("chosen.json")
        self.by_ai = True
        self.agent_uid = None

    def _load(self, name):
        try:
            return json.loads(self.box.read(KEEP + "/" + name) or "null")
        except ValueError:
            return None

    def _save(self, name, data):
        os.makedirs(self.box.p(KEEP), mode=0o700, exist_ok=True)
        with open(self.box.p(KEEP + "/" + name), "w") as f:
            json.dump(data, f)

    # ------------------------------------------------------------ running things
    def run(self, argv, **kw):
        """A command that changes something: shown on screen 2 and written to the log."""
        line = " ".join(argv)
        if kw.get("interactive") and self.box.word:
            self.box.say("\n[%s] The password question below is PuzzleOS's own." % self.box.word)
        self.box.say("\n# " + line)
        self.box.log("run: " + line)
        rc, out = self.box.run(argv, **kw)
        self.box.log("     exit %d" % rc)
        if rc != 0:
            raise Refused("%s failed with exit code %d\n%s" % (argv[0], rc, out[-3000:]))
        return out

    def look(self, argv):
        rc, out = self.box.run(argv)
        return out if rc == 0 else ""

    # ------------------------------------------------------------ the disk
    def lsblk(self):
        try:
            return json.loads(self.look(["lsblk", "-J", "-b", "-o", COLS]))["blockdevices"]
        except (ValueError, KeyError):
            raise Refused("lsblk gave no list of disks")

    def identity(self, d):
        name = d["name"]
        sysfs = "/sys/block/%s/" % name
        serial = (d.get("serial") or "").strip() or (self.box.read(sysfs + "serial") or self.box.read(sysfs + "device/serial")).strip()
        seq = self.box.read(sysfs + "diskseq").strip()
        return {"name": name, "serial": one_line(serial or (d.get("wwn") or "").strip(), 64), "size": int(d.get("size") or 0),
                "majmin": d.get("maj:min"), "diskseq": seq,
                "link": os.path.lexists(self.box.p("/dev/disk/by-diskseq/" + seq))}

    def find(self, name):
        return next((d for d in self.lsblk() if d.get("name") == name and d.get("type") == "disk"), None)

    def verify(self):
        """The chosen disk, as it is now; refused if it is not the very disk the person chose."""
        c = self.chosen
        if not c:
            raise Refused("no disk is chosen; nothing is written. Ask with `pzdo disk`")
        d = self.find(c["name"])
        if not d or self.identity(d) != c:
            raise Refused("%s is not the disk that was chosen (gone, swapped or plugged in again); nothing is written. "
                          "The person can stop the AI and run `pzai forget`" % c["name"])
        if os.path.islink(self.box.p("/dev/" + c["name"])):
            raise Refused("/dev/%s is a link, not a device" % c["name"])
        return d

    def tree(self, d):
        return list(disks._walk(d))

    def paths(self, d):
        return {n.get("path") for n in self.tree(d) if n.get("path")}

    def dev(self, part=0):
        """The path handed to a tool: by disk sequence number when udev has it, so a swapped disk has another path."""
        c = self.chosen
        tail = ("p" if c["name"][-1].isdigit() else "") + str(part) if part else ""
        real = "/dev/" + c["name"] + tail
        link = "/dev/disk/by-diskseq/" + c["diskseq"] + ("-part%d" % part if part else "")
        if not c["link"]:
            return real
        if os.path.realpath(self.box.p(link)) != os.path.realpath(self.box.p(real)):
            raise Refused("%s does not lead to %s; nothing is written" % (link, real))
        return link

    def part(self, n):
        d = self.verify()
        tail = ("p" if d["name"][-1].isdigit() else "") + str(n)
        if "/dev/" + d["name"] + tail not in self.paths(d):
            raise Refused("the disk has no partition %d; run `pzdo partition` first" % n)
        return self.dev(n)

    def mapper(self, d):
        return "/dev/mapper/root" in self.paths(d)

    def rootdev(self):
        d = self.verify()
        if self.mapper(d):
            return "/dev/mapper/root"
        p3 = self.part(3)
        if any(n.get("fstype") == "crypto_LUKS" for n in self.tree(d)):
            raise Refused("the third partition is encrypted and closed; run `pzdo encrypt`")
        return p3

    def source(self, where):
        return self.look(["findmnt", "-n", "-o", "SOURCE", "-M", where]).strip().split("[")[0]

    def mounted(self, *where):
        d = self.verify()
        for w in where or (TARGET, TARGET + "/boot", TARGET + "/boot/efi", STORAGE):
            if self.source(w) not in self.paths(d):
                raise Refused("%s is not mounted from the chosen disk; run `pzdo mount`" % w)

    def unused(self, d):
        for n in self.tree(d):
            if disks._mounts(n):
                raise Refused("%s is mounted; run `pzdo umount` first" % n["name"])

    # ------------------------------------------------------------ the steps
    def refusal(self, d):
        why = disks.refusal(d)
        if not why and int(d.get("size") or 0) < MIN_DISK:
            why = "too small (needs %d GB)" % (MIN_DISK // 1000 ** 3)
        return why and one_line(why)                # it can hold a mount point, which can hold a label

    def do_disks(self):
        out = []
        for d in self.lsblk():
            if d.get("type") == "disk" and not d["name"].startswith(("loop", "zram", "ram", "sr", "fd")):
                why = self.refusal(d)
                out.append(one_line("%-12s %9s  %s" % (d["name"], disks.human(int(d.get("size") or 0)),
                                                       disks.describe(d)["model"])))
                if why:
                    out.append(one_line("    not offered: %s" % why))
                out += [one_line("    " + x) for x in disks.contents(d)]
        return "\n".join(out)

    def paged(self, lines):
        for i in range(0, len(lines), PAGE):
            if i:
                self.box.ask("Enter for more ")
            self.box.say("\n".join(lines[i:i + PAGE]))

    def do_disk(self):
        if self.chosen:
            self.verify()
            return "already chosen: %s. No other disk can be written." % self.chosen["name"]
        if not os.path.isdir(self.box.p("/sys/firmware/efi")):      # pzdd would only say so after the erasing
            raise Refused("this computer did not start the stick in UEFI mode; nothing can be installed, nothing is chosen")
        listed = {d["name"]: self.identity(d) for d in self.lsblk() if d.get("type") == "disk"}
        self.box.say("")
        self.paged(self.do_disks().split("\n"))
        self.box.say("\nThe AI asks which disk it may ERASE. Everything on that disk will be lost.\n"
                     "An AI makes mistakes: is what you need from that disk saved somewhere else?")
        name = self.box.ask("Type the name of the disk (like nvme0n1), or Enter for none: ").strip()
        if not name:
            raise Refused("the person chose no disk")
        if not disks.DISK_NAME.fullmatch(name):
            raise Refused("that is not the name of a whole disk; nothing is chosen")
        d = self.find(name)
        if not d:
            raise Refused("there is no disk %s; nothing is chosen" % name)
        why = self.refusal(d)
        if why:
            raise Refused("%s cannot be chosen: %s" % (name, why))
        i = self.identity(d)
        if i != listed.get(name):
            raise Refused("%s changed while the list was on the screen; nothing is chosen. Ask again" % name)
        if not i["serial"] or not i["diskseq"]:
            raise Refused("%s reports no serial number, so a swapped disk could not be told apart. Install by hand instead" % name)
        self.chosen = i
        self._save("chosen.json", i)
        self.box.log("chosen: %s serial %s size %d" % (name, i["serial"], i["size"]))
        self.box.say("Chosen: %s, serial %s. All other disks are refused from now on." % (name, i["serial"]))
        return "chosen: %s (%s)" % (name, disks.human(i["size"]))

    def pz(self):
        if PZ_LIB not in sys.path:
            sys.path.insert(0, PZ_LIB)
        from pzlib import recipe
        return recipe

    def do_recipe(self, args, stdin):
        verb, rest = (args[0], args[1:]) if args else ("show", [])
        if verb == "show" and not rest:
            return self.box.read(RECIPE) or "there is no recipe yet"
        if verb == "set" and not rest:
            R = self.pz()
            if len(stdin) > MAX_RECIPE:
                raise Refused("the recipe is too long")
            try:
                recipe = R.parse(stdin)
                recipe.header = []             # comments are free text, and this is shown beside our questions
                text = R.dump(recipe)
            except Exception as e:
                raise Refused("not a recipe: %s" % e)
            os.makedirs(os.path.dirname(self.box.p(RECIPE)), exist_ok=True)
            with open(self.box.p(RECIPE), "w") as f:
                f.write(text)
            self.box.say("\nThe AI wrote the recipe:\n" + text)
            self.box.log("recipe written")
            return text
        if verb in ("add", "rm") and len(rest) == 1 and re.fullmatch(NAME_RE, rest[0]):
            return self.run(["/usr/bin/pz" + verb, rest[0]])
        raise Refused("usage: " + STEPS["recipe"][2])

    def again(self):
        """Typing the name allowed one installation, not the destruction of the finished one."""
        if self._load("written.json") and not self.box.yes("\nA system was already written to this disk. ERASE it again?"):
            raise Refused("the person said no")
        self.unseal()

    def unseal(self):
        """Something is about to change: `pzai` must not end with an older `gg.`"""
        try:
            os.unlink(self.box.p(KEEP + "/sealed.json"))
        except OSError:
            pass

    def do_partition(self):
        d = self.verify()
        self.unused(d)
        if self.mapper(d):
            raise Refused("the disk is open (/dev/mapper/root); run `pzdo umount` first")
        self.again()
        d = self.verify()                          # the question above may have waited a long time
        self.unused(d)
        self.run(["wipefs", "--all", "--force", self.dev()])
        self.verify()
        self.run(["sgdisk", "--zap-all", self.dev()])
        self.verify()
        self.run(["sgdisk", "-n", "1:0:+600M", "-t", "1:ef00", "-n", "2:0:+2G", "-t", "2:8300",
                  "-n", "3:0:0", "-t", "3:8300", self.dev()])
        self.run(["udevadm", "settle"])
        for n in (1, 2, 3):                        # an old header at the same place would be taken for a new one
            self.run(["wipefs", "-a", self.part(n)])
        return "partitioned %s" % self.chosen["name"]

    def do_encrypt(self):
        d = self.verify()
        self.unused(d)
        p3 = self.part(3)
        if self.mapper(d):
            return "already open"
        if os.path.lexists(self.box.p("/dev/mapper/root")):
            raise Refused("/dev/mapper/root exists and is not on the chosen disk")
        self.box.say("\nDisk encryption. At every start the passphrase is typed on a US keyboard. If\n"
                     "yours is another layout, use only letters that are in the same place (not y\n"
                     "or z on a German one).")
        if not any(n.get("fstype") == "crypto_LUKS" for n in self.tree(d)):
            self.again()
            self.unused(self.verify())
            self.box.say("Type a new passphrase twice. The AI cannot see it.")
            self.run(["cryptsetup", "-q", "--verify-passphrase", "luksFormat", p3], interactive=True)
        self.box.say("Type the passphrase again to open the disk.")
        self.verify()
        self.run(["cryptsetup", "open", p3, "root"], interactive=True)
        return "encrypted and open as /dev/mapper/root"

    def do_format(self):
        d = self.verify()
        self.unused(d)
        p1, p2, root = self.part(1), self.part(2), self.rootdev()
        self.again()
        if not self.mapper(d) and not self.box.yes("\nThe disk will NOT be encrypted. Continue?"):
            raise Refused("the person did not want an unencrypted disk; run `pzdo encrypt`")
        self.unused(self.verify())
        for cmd in (["mkfs.fat", "-F32", p1], ["mkfs.ext4", "-q", "-F", p2], ["mkfs.btrfs", "-q", "-f", root]):
            self.verify()
            self.run(cmd)
        return "file systems made"

    def do_mount(self):
        d = self.verify()
        for w in (TARGET, STORAGE):
            if self.source(w):
                raise Refused("%s is already mounted; run `pzdo umount`" % w)
        p1, p2, root = self.part(1), self.part(2), self.rootdev()
        self.unseal()
        self.run(["mount", root, TARGET])
        try:
            for sub in ("root", "scratch"):
                if not self.look(["btrfs", "subvolume", "show", TARGET + "/" + sub]):
                    self.run(["btrfs", "subvolume", "create", TARGET + "/" + sub])
        finally:
            self.run(["umount", TARGET])
        self.run(["mount", "-o", "subvol=root,compress=zstd:1", root, TARGET])
        self.run(["mount", "--mkdir", p2, TARGET + "/boot"])
        self.run(["mount", "--mkdir", p1, TARGET + "/boot/efi"])
        self.run(["mount", "--mkdir", "-o", "subvol=scratch,compress=zstd:1", root, STORAGE])
        return "mounted at /mnt, the build goes to the disk"

    def do_umount(self):
        d = self.verify()
        if self.source("/var/tmp") in self.paths(d):         # left by a pzdd that was stopped
            self.run(["umount", "/var/tmp"])
        if self.source(STORAGE) in self.paths(d):
            self.run(["umount", "-R", STORAGE])
        if self.source(TARGET) in self.paths(d):
            self.run(["umount", "-R", TARGET])
        if self.mapper(d):
            self.run(["cryptsetup", "close", "root"])
        return "released"

    def do_build(self):
        self.mounted()
        text = self.box.read(RECIPE)
        if not text:
            raise Refused("there is no recipe; write one with `pzdo recipe set`")
        extra = [l for l in text.splitlines() if l.split(" ")[0] in ("package", "flatpak")]
        self.box.say("\nThe AI wants to build this system:\n" +
                     "\n".join(l for l in text.splitlines() if l not in extra))
        if re.search(r"^piece put$", text, re.M):
            raise Refused("`piece put` needs a home subvolume, which an AI install does not make; take it out of the recipe")
        if extra:
            self.box.say("Programs added on top of PuzzleOS's pieces. Look at each name:")
            self.paged(["  " + l for l in extra])
        if not self.box.yes("Build it?"):
            raise Refused("the person said no to the recipe; ask them what to change")
        return self.run(["/usr/bin/pzmk", "--yes"], show=True)[-4000:]

    def do_write(self):
        self.mounted()
        out = self.run(["/usr/bin/pzdd", TARGET], show=True)
        self._save("written.json", True)
        return out[-4000:]

    def inside(self, argv, **kw):
        self.mounted()
        return self.run(["/usr/bin/pzroot", TARGET] + argv, **kw)

    def do_user(self, args):
        name, admin = args[0], bool(args[1:])
        self.mounted()
        if not self.box.yes("\nMake the user %s%s in the new system?" % (name, " who may administer it" if admin else "")):
            raise Refused("the person said no")
        rc, out = self.box.run(["/usr/bin/pzroot", TARGET, "id", "-u", name])
        if rc != 0:
            self.inside(["useradd", "-m", name])
        else:
            uid = next((l for l in out.splitlines() if l.strip().isdigit()), "0")
            if not 1000 <= int(uid) < 60000:
                raise Refused("%s is an account of the system" % name)
        if admin:
            self.inside(["usermod", "-aG", "wheel", name])
        self.box.say("Password for %s. The AI cannot see it." % name)
        self.inside(["passwd", name], interactive=True)
        return "user %s made, the person typed the password" % name

    def do_enable(self, unit):
        if unit.startswith("debug-shell"):
            raise Refused("debug-shell is a root shell without a password")
        self.mounted()
        if not self.box.yes("\nStart %s at every boot of the new system?" % unit):
            raise Refused("the person said no")
        return self.inside(["systemctl", "enable", unit])

    def do_firstboot(self, locale, keymap, zone):
        return self.inside(["systemd-firstboot", "--force", "--locale=" + locale, "--keymap=" + keymap, "--timezone=" + zone])

    def do_key(self, fp):
        self.mounted(TARGET)
        return self.run(["/usr/bin/pzkey", "-f", fp], show=True)

    def do_kargs(self):
        self.mounted()
        d, root = self.verify(), self.rootdev()
        uuid = lambda dev: self.look(["blkid", "-s", "UUID", "-o", "value", dev]).strip()
        args = ["root=UUID=" + uuid(root), "rw", "rootflags=subvol=root,compress=zstd:1"]
        if self.mapper(d):
            args.append("rd.luks.uuid=" + uuid(self.part(3)))
        if any(x.endswith("=") for x in args):
            raise Refused("blkid gave no UUID")
        return self.run(["/usr/bin/pzarg", " ".join(args)], show=True)

    def do_bootentry(self):
        self.mounted()
        if not self.box.yes("\nWrite a boot entry for %s into this computer's firmware?" % self.chosen["name"]):
            raise Refused("the person said no")
        self.verify()
        return self.run(engine.start_entry("/dev/" + self.chosen["name"], 1))

    def do_check(self):
        self.mounted()
        return self.run(["/usr/bin/pzck", TARGET], show=True)

    def do_seal(self):
        self.mounted()
        out = self.run(["/usr/bin/pzseal"], show=True, env={"PUZZLE_BY_AI": "1"} if self.by_ai else None)
        self._save("sealed.json", {"line": out.strip().splitlines()[-1]})
        return out

    def do_url(self, url):
        window = self._load("signin.json")
        if not window or window.get("program") not in SIGN_INS:
            raise Refused("no sign-in is open. PuzzleOS signs in itself, before the AI starts; no page is opened for the AI. "
                          "Do not send the person to any address")
        self.box.say("\nSIGN-IN, started by PuzzleOS before the AI runs.")
        words = sign_in_page(window["program"], url, listening(self.box, self.agent_uid))
        self.box.say("Address:\n  " + url + "\n\n" + "\n".join(words))
        ok = self.box.yes("Open this page on screen 3?")
        os.unlink(self.box.p(KEEP + "/signin.json"))              # one question for one sign-in
        if not ok:
            raise Refused("the person did not open it")
        web = self.box.p(BROWSER_URL)
        os.makedirs(os.path.dirname(web), exist_ok=True)
        with open(web, "w") as f:
            f.write(url)
        os.chmod(web, 0o644)
        # waits, so that the change to screen 3 is over before a password can be asked
        self.run(["systemctl", "restart", "pzai-browser.service"])
        self._save("signin-opened.json", True)
        return "the browser is open on screen 3 (Ctrl+Alt+F3)"

    # ------------------------------------------------------------ one request
    def handle(self, argv, stdin="", by_ai=True):
        """(exit code, text) for one request. Everything in it is hostile until it matched."""
        try:
            if not isinstance(argv, list) or not 1 <= len(argv) <= 8 or not isinstance(stdin, str) or \
                    not all(isinstance(a, str) and 0 < len(a) <= 2000 and "\0" not in a for a in argv):
                raise Refused("not a request")
            name, args = argv[0], argv[1:]
            if name not in STEPS:          # a line break in it would draw a line of its own on screen 2
                raise Refused("there is no step %s" % (name if re.fullmatch(NAME_RE, name) else "of that name"))
            if os.path.exists(self.box.p(MODE_FILE)):
                raise Refused("`puzzle install manual` is on: nothing is done for you, and no AI either")
            rules, disk, usage = STEPS[name]
            if rules is not None and (len(args) != len(rules) or
                                      not all(re.fullmatch(r, a) and not a.startswith("-") for r, a in zip(rules, args))):
                raise Refused("usage: " + (usage if usage.startswith(name) else name + (": " + usage)))
            # before anything is written to the log: a password given as an argument would end up there
            if name == "user" and not (1 <= len(args) <= 2 and re.fullmatch(USER_RE, args[0]) and args[0] != "root"
                                       and args[1:] in ([], ["admin"])):
                raise Refused("usage: user NAME [admin]")
            if ".." in " ".join(args) and name != "url":
                raise Refused("usage: " + usage)
            if disk:
                self.verify()
            self.by_ai = by_ai
            self.box.log("%s asks: %s" % ("AI" if by_ai else "person", " ".join(argv)[:300]))
            f = getattr(self, "do_" + name)
            out = f(args, stdin) if name == "recipe" else f(args) if name == "user" else f(*args)
            return 0, out or "done"
        except Refused as e:
            self.box.log("refused: %s" % e)
            self.box.say("refused: %s" % e)
            return 1, "refused: %s" % e
        except Exception as e:                         # a broken step must not open anything
            self.box.log("error: %r" % e)
            return 1, "error: %s" % type(e).__name__


class Server:
    """One step at a time; a long one goes on while the agent asks `wait`."""

    def __init__(self, guard, allowed, wait=100):
        self.guard, self.allowed, self.wait = guard, allowed, wait
        self.lock = threading.Lock()
        self.job = None

    def reply(self, raw, uid):
        if uid not in self.allowed:
            return {"rc": 1, "out": "refused: not for this user"}
        try:
            req = json.loads(raw)
            argv, stdin = req["argv"], req.get("stdin", "")
            first = argv[0]
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
            return {"rc": 1, "out": "refused: not a request"}
        with self.lock:
            job = self.job
            if first not in ("wait", "status"):
                if job and job["thread"].is_alive():
                    return {"rc": 1, "out": "busy: `%s` is still running; use `pzdo wait`" % job["name"]}
                job = self.job = {"name": printable(" ".join(map(str, argv))[:80]), "result": None}

                def work(job=job):
                    job["result"] = self.guard.handle(argv, stdin, by_ai=uid != 0)
                job["thread"] = threading.Thread(target=work, daemon=True)
                job["thread"].start()
        if not job:
            return {"rc": 0, "out": "nothing has run yet"}
        job["thread"].join(0 if first == "status" else self.wait)
        if job["thread"].is_alive():
            return {"rc": 3, "out": "still running: %s. It may be waiting for the person on screen 2 (Ctrl+Alt+F2). "
                                    "Run `pzdo wait`." % job["name"]}
        rc, out = job["result"] or (1, "error")
        return {"rc": rc, "out": printable(out)}

    def one(self, conn):
        with conn:
            conn.settimeout(10)
            uid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
            raw = b""
            try:
                while not raw.endswith(b"\n"):
                    chunk = conn.recv(4096)
                    if not chunk or len(raw) > MAX_REQUEST:
                        return
                    raw += chunk
                conn.settimeout(None)
                conn.sendall(json.dumps(self.reply(raw.decode("utf-8", "replace"), uid)).encode() + b"\n")
            except OSError:
                pass

    def serve(self, sock):
        slots = threading.BoundedSemaphore(8)
        while True:
            conn, _ = sock.accept()
            if not slots.acquire(blocking=False):
                conn.close()
                continue

            def run(conn=conn):
                try:
                    self.one(conn)
                finally:
                    slots.release()
            threading.Thread(target=run, daemon=True).start()


BANNER = """PuzzleOS, screen 2. The AI works on screen 1 (Ctrl+Alt+F1).
Only here, after YOU pressed Ctrl+Alt+F2, you type a disk name or a password.
Never type one into the AI.
Stop everything: Ctrl+C here, or Ctrl+Alt+Del on screen 1 or 2.
Everything that is written appears below.
"""


def choose_word(box):
    """A word the AI never sees: it is chosen before the AI runs and stands before every question on this screen."""
    box.say("\nChoose a word for this session: 3 to 30 letters or digits, NOT a password you\n"
            "use anywhere. Every question of PuzzleOS on this screen starts with it. A\n"
            "question without it is a fake. NEVER type the word on screen 1.")
    for _ in range(20):
        word = box.ask("Your word: ").strip()
        if re.fullmatch(WORD_RE, word):
            box.word = word
            box.say("Chosen. It is not asked again while the AI runs. Now go back: Ctrl+Alt+F1.")
            return True
        box.say("3 to 30 letters or digits.")
    return False


def main():
    """`pzai guard`, started by pzai-guard.service on screen 2."""
    if os.geteuid() != 0:
        print("pzai guard: only root")
        return 1
    box = Box()
    agent = pwd.getpwnam(AGENT_USER)
    os.makedirs(RUN, mode=0o750, exist_ok=True)
    os.chown(RUN, 0, agent.pw_gid)
    os.chmod(RUN, 0o750)
    try:
        os.unlink(SOCKET)
    except OSError:
        pass
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(SOCKET)
    os.chown(SOCKET, 0, agent.pw_gid)
    os.chmod(SOCKET, 0o660)
    sock.listen(16)

    def stop(*_):
        box.say("\nStopping everything.")
        os.system("/usr/bin/systemctl start --no-block pzai-stop.service")
    signal.signal(signal.SIGINT, stop)
    print("\033[2J\033[H", end="")
    print(BANNER, flush=True)
    if not choose_word(box):
        return 1
    os.makedirs(KEEP, mode=0o700, exist_ok=True)
    with open(KEEP + "/worded", "w"):
        pass
    g = Guard(box)
    g.agent_uid = agent.pw_uid
    Server(g, (0, agent.pw_uid)).serve(sock)
    return 0
