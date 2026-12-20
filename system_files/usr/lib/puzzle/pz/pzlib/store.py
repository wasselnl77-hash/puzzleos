"""Reading and writing the recipe and the state files."""
import json
import os
import stat
import tempfile

from . import consts as C
from . import recipe as R
from .errors import PzError


def write_atomic(path, data, mode=0o644):
    d = os.path.dirname(path)
    os.makedirs(d, mode=0o755, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".pz-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_recipe_bytes(host):
    p = host.path(host.recipe_path or C.RECIPE_PATH)
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(st.st_mode):
        raise PzError("%s is not a plain file (symbolic links are not followed)" % (host.recipe_path or C.RECIPE_PATH))
    if st.st_size > C.MAX_RECIPE_BYTES:
        raise PzError("recipe: the file is larger than %d bytes" % C.MAX_RECIPE_BYTES)
    if host.is_root and (st.st_uid != 0 or st.st_mode & 0o022):
        raise PzError("%s must belong to root and not be writable by others" % C.RECIPE_PATH)
    with open(p, "rb") as f:
        return f.read(C.MAX_RECIPE_BYTES + 1)


def load_recipe(host, required=True):
    raw = read_recipe_bytes(host)
    if raw is None:
        if required:
            raise PzError("there is no recipe (%s); this system is plain Base. Start one with: sudo pzinit" % C.RECIPE_PATH)
        return None
    return R.parse(raw)


def save_recipe(host, recipe):
    write_atomic(host.path(host.recipe_path or C.RECIPE_PATH), R.dump(recipe))


def load_json(host, path):
    try:
        with open(host.path(path), encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def save_json(host, path, d):
    write_atomic(host.path(path), json.dumps(d, indent=2, sort_keys=True) + "\n")
