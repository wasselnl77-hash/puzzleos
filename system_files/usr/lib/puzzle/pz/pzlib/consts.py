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
SYSROOT = "/sysroot"
STORAGE = "/var/lib/containers"
TIMER = "puzzle-up.timer"

PODMAN = "/usr/bin/podman"
BOOTC = "/usr/bin/bootc"
SYSTEMCTL = "/usr/bin/systemctl"
SAFE_PATH = "/usr/sbin:/usr/bin"

OFFICIAL = "ghcr.io/wasselnl77-hash/puzzleos:latest"
UBLUE_BASE = "ghcr.io/ublue-os/base-main:latest"
IMAGE = "localhost/puzzleos-custom"          # tags: next (being built), current, previous
TAG_NEXT, TAG_CURRENT, TAG_PREVIOUS = "next", "current", "previous"
RECIPE_VERSION = 1

# What a non-Plasma system takes from the signed PuzzleOS image (COPY --from). Directories and files, nothing else.
TOOLS = [
    "/usr/bin/flpkg", "/usr/bin/put", "/usr/bin/pry",
    "/usr/bin/pzinit", "/usr/bin/pzls", "/usr/bin/pzcat", "/usr/bin/pzadd", "/usr/bin/pzrm", "/usr/bin/pzdump",
    "/usr/bin/pzmk", "/usr/bin/pzsw", "/usr/bin/pzup", "/usr/bin/pzback",
    "/usr/lib/pry", "/usr/lib/put", "/usr/lib/puzzle", "/usr/libexec/put", "/usr/libexec/puzzleos-flatpak-preinstall",
    "/usr/lib/sysctl.d", "/usr/lib/bootc",
    "/usr/lib/systemd/system/put-auto.service", "/usr/lib/systemd/system/put-auto.timer",
    "/usr/lib/systemd/system/put-update.path", "/usr/lib/systemd/system/put-update.service",
    "/usr/lib/systemd/system/puzzle-up.service", "/usr/lib/systemd/system/puzzle-up.timer",
    "/usr/lib/systemd/system/puzzleos-flatpak-preinstall.service",
    "/usr/share/puzzleos", "/usr/share/put", "/usr/share/puzzle", "/usr/share/doc/pry", "/usr/share/man/man7",
    "/usr/share/man/man8", "/usr/share/polkit-1/actions", "/usr/share/wallpapers/PuzzleOS-Facets",
    "/usr/share/icons/hicolor/scalable/apps/puzzleos-logo.svg", "/usr/share/icons/hicolor/scalable/apps/puzzleos.svg",
    "/usr/share/flatpak/preinstall.d/puzzleos.preinstall",
    "/etc/pki/containers/puzzleos.pub", "/etc/containers/policy.json", "/etc/containers/registries.d/puzzleos.yaml",
    "/etc/profile.d", "/etc/systemd/zram-generator.conf", "/etc/xdg/kitty", "/etc/xdg/fastfetch",
]

# ---- limits (a recipe or a piece is read by root: nothing is unbounded)
MAX_RECIPE_BYTES = 16 * 1024
MAX_RECIPE_LINES = 200
MAX_TOML_BYTES = 32 * 1024
MAX_LIST = 400
MAX_FILES = 4000
MAX_FILE_TREE_BYTES = 256 << 20
MAX_BUILD_SH_BYTES = 256 * 1024
MAX_PATH_PART = 100
MAX_PATH_DEPTH = 12

# ---- patterns (fullmatch only)
RE_NAME = re.compile(r"[a-z]([a-z0-9-]{0,22}[a-z0-9])?")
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
