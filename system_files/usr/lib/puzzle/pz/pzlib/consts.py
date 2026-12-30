"""Everything fixed in one place: paths, limits, patterns. Nothing here is read from the environment."""
import re

RECIPE_PATH = "/etc/puzzle/recipe"
SYSTEM_PIECES = "/usr/share/puzzle/pieces"
USER_PIECES = "/etc/puzzle/pieces"
STATE_DIR = "/var/lib/puzzle"
BUILD_DIR = STATE_DIR + "/build"
STATE_FILE = STATE_DIR + "/state.json"
LOCK_FILE = BUILD_DIR + "/lock.json"
LOG_FILE = STATE_DIR + "/last-build.log"
PUZZLES_DIR = STATE_DIR + "/puzzles"
MENU_FILE = STATE_DIR + "/menu.json"
ACCOUNTS_FILE = STATE_DIR + "/accounts/accounts.json"
SEEN_FILE = "/etc/puzzle/synced.json"
SYSROOT = "/sysroot"
STORAGE = "/var/lib/containers"
TIMER = "puzzle-up.timer"

PODMAN = "/usr/bin/podman"
BOOTC = "/usr/bin/bootc"
SYSTEMCTL = "/usr/bin/systemctl"
OSTREE = "/usr/bin/ostree"
DNF5 = "/usr/bin/dnf5"
FLATPAK = "/usr/bin/flatpak"
MOUNT = "/usr/bin/mount"
FINDMNT = "/usr/bin/findmnt"
RESTORECON = "/usr/sbin/restorecon"
RPM = "/usr/bin/rpm"
NOTIFY = "/usr/bin/notify-send"
SAFE_PATH = "/usr/sbin:/usr/bin"

OFFICIAL = "ghcr.io/wasselnl77-hash/puzzleos:latest"
UBLUE_BASE = "ghcr.io/ublue-os/base-main:latest"
UBLUE_BASES = (UBLUE_BASE, "ghcr.io/ublue-os/silverblue-main:latest")   # the only images a piece may ask for
IMAGE = "localhost/puzzleos-custom"          # tags: next (being built), current, previous
TAG_NEXT, TAG_CURRENT, TAG_PREVIOUS = "next", "current", "previous"
RECIPE_VERSION = 1

# What a non-Plasma system takes from the signed PuzzleOS image (COPY --from). Directories and files, nothing else.
TOOLS = [
    "/usr/bin/flpkg", "/usr/bin/put", "/usr/bin/pry", "/usr/bin/puzzle",
    "/usr/bin/pzinit", "/usr/bin/pzls", "/usr/bin/pzcat", "/usr/bin/pzadd", "/usr/bin/pzrm", "/usr/bin/pzdump",
    "/usr/bin/pzmk", "/usr/bin/pzsw", "/usr/bin/pzup", "/usr/bin/pzback",
    "/usr/bin/pzkeep", "/usr/bin/pzmenu", "/usr/bin/pzdrop", "/usr/bin/pzsync", "/usr/bin/pznew", "/usr/bin/pzui",
    "/usr/lib/pry", "/usr/lib/put", "/usr/lib/puzzle", "/usr/lib/flshbos", "/usr/libexec/put", "/usr/libexec/puzzleos-flatpak-preinstall",
    "/usr/lib/sysctl.d", "/usr/lib/bootc",
    "/usr/lib/systemd/system/put-auto.service", "/usr/lib/systemd/system/put-auto.timer",
    "/usr/lib/systemd/system/put-update.path", "/usr/lib/systemd/system/put-update.service",
    "/usr/lib/systemd/system/puzzle-up.service", "/usr/lib/systemd/system/puzzle-up.timer",
    "/usr/lib/systemd/system/puzzleos-flatpak-preinstall.service",
    "/usr/lib/systemd/system/puzzle-sync.service", "/usr/lib/systemd/system/puzzle-sync.path",
    "/usr/lib/systemd/system/puzzle-sync-save.service",
    "/usr/lib/systemd/system/puzzle-menu.target", "/usr/lib/systemd/system/puzzle-menu.service",
    "/usr/share/applications/puzzles.desktop",
    # Welcome, puzzle-look and the Help Center; the piece look puts them in the menu
    "/usr/bin/puzzle-welcome", "/usr/bin/puzzle-look", "/usr/share/puzzle-welcome", "/usr/bin/puzzle-help",
    "/usr/share/puzzle-help", "/usr/share/icons/hicolor/scalable/apps/puzzle-welcome.svg",
    "/usr/share/icons/hicolor/scalable/apps/puzzle-help.svg",
    "/usr/bin/puzzle-nvidia", "/usr/bin/puzzle-rice", "/etc/xdg/plasma-workspace/env/puzzle-rice.sh", "/etc/xdg/plasma-workspace/env/puzzle-splash.sh", "/usr/bin/puzzle-updates", "/usr/share/puzzle-updates", "/usr/share/icons/hicolor/scalable/apps/puzzle-updates.svg",
    "/usr/lib/systemd/user/puzzle-updates.service", "/usr/lib/systemd/user/puzzle-updates.timer",
    "/usr/lib/systemd/user/timers.target.wants/puzzle-updates.timer",
    "/usr/lib/systemd/user/flpkg-idle.service", "/usr/lib/systemd/user/flpkg-idle.timer",
    "/usr/lib/systemd/user/timers.target.wants/flpkg-idle.timer",
    "/usr/bin/unstick", "/usr/lib/unstick", "/usr/libexec/unstick", "/usr/share/man/man1/unstick.1",
    "/usr/share/applications/org.puzzleos.unstick.desktop", "/etc/xdg/autostart/unstick-notice.desktop",
    "/usr/lib/systemd/system/unstick-boot.service", "/usr/lib/systemd/system/unstick-ok.service",
    "/usr/lib/systemd/system/unstick-ok.timer", "/usr/lib/systemd/system/unstick-held.service",
    "/usr/lib/systemd/system/unstick-held.path", "/usr/lib/systemd/system/unstick.target",
    "/usr/lib/systemd/system/unstick-screen.service",
    "/usr/lib/systemd/system/multi-user.target.wants/unstick-boot.service",
    "/usr/lib/systemd/system/multi-user.target.wants/unstick-held.path",
    "/usr/lib/systemd/system/timers.target.wants/unstick-ok.timer", "/usr/lib/systemd/user/unstick-session.service",
    "/usr/lib/systemd/user/graphical-session.target.wants/unstick-session.service",
    "/usr/lib/systemd/user/grub-boot-success.timer.d",
    "/usr/lib/systemd/system/multi-user.target.wants/puzzle-sync.service",
    "/usr/lib/systemd/system/multi-user.target.wants/puzzle-sync.path",
    "/usr/share/puzzleos", "/usr/share/put", "/usr/share/puzzle", "/usr/share/doc/pry", "/usr/share/man/man7",
    "/usr/share/man/man8", "/usr/share/polkit-1/actions", "/usr/share/wallpapers/PuzzleOS-Facets",
    "/usr/share/icons/hicolor/scalable/apps/puzzleos-menu.svg",
    "/usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg", "/usr/share/icons/hicolor/scalable/apps/puzzleos.svg",
    "/usr/share/flatpak/preinstall.d/puzzleos.preinstall",
    "/usr/bin/puzzle-winopen", "/usr/share/applications/org.puzzleos.winopen.desktop", "/etc/xdg/mimeapps.list", "/etc/binfmt.d/wine.conf",
    "/etc/pki/containers/puzzleos.pub", "/etc/containers/policy.json", "/etc/containers/registries.d/puzzleos.yaml",
    "/etc/profile.d", "/etc/systemd/zram-generator.conf", "/etc/xdg/kitty", "/etc/xdg/fastfetch",
]

BOOT = "/boot"
BLS_DIR = "/boot/loader/entries"
CUSTOM_CFG = "/boot/grub2/custom.cfg"
OSTREE_BOOT = "/ostree"
MAX_PUZZLES = 6
BOOT_NEED = 350 << 20
DOWNLOAD_PER_PACKAGE = 40 << 20
STALE_DAYS = 14
ASK_MAX = 3600
CARRY_FILES = ["/etc/hostname", "/etc/locale.conf", "/etc/vconsole.conf", "/etc/X11/xorg.conf.d/00-keyboard.conf"]
NM_DIR = "/etc/NetworkManager/system-connections"
MAX_CARRY_BYTES = 64 * 1024
MAX_NM_FILES = 100
UID_MIN, UID_MAX = 1000, 59999

# ---- limits (a recipe or a piece is read by root: nothing is unbounded)
MAX_RECIPE_BYTES = 16 * 1024
MAX_RECIPE_LINES = 200
MAX_TOML_BYTES = 32 * 1024
MAX_SHARE_BYTES = MAX_RECIPE_BYTES
SHARE_SECONDS = 30
SHARE_REDIRECTS = 5
MAX_LIST = 400
MAX_FILES = 4000
MAX_FILE_TREE_BYTES = 256 << 20
MAX_BUILD_SH_BYTES = 256 * 1024
MAX_PATH_PART = 100
MAX_PATH_DEPTH = 12

# ---- patterns (fullmatch only)
RE_NAME = re.compile(r"[a-z]([a-z0-9-]{0,22}[a-z0-9])?")
RE_TITLE = re.compile(r"[A-Za-z0-9]([ A-Za-z0-9._()+-]{0,22}[A-Za-z0-9.)])?")
RE_OPT_KEY = re.compile(r"[a-z]([a-z0-9-]{0,22}[a-z0-9])?")
RE_OPT_VALUE = re.compile(r"[a-z0-9]([a-z0-9-]{0,22}[a-z0-9])?")
RE_PACKAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,99}")
RE_SERVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.@-]{0,80}\.(service|socket|timer|path|target)")
RE_FLATPAK = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_-]+){2,}")
RE_SUMMARY = re.compile(r"[ -~]{1,120}")          # printable ASCII only
RE_DATE = re.compile(r"20[0-9]{2}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])")
RE_FILENAME = re.compile(r"[A-Za-z0-9_@+,=:.-]{1,100}")
RE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
KINDS = ("desktop", "shell", "extra")
BASE_PUZZLEOS, BASE_UBLUE = "puzzleos", "ublue"
