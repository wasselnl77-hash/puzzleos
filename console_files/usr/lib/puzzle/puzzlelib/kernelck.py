"""pzck for a kernel of your own (docs/manual/kernel-by-hand.md). Called by hell.py. The rules are in pzlib/kernel.py,
which pzup uses too."""
import os
import sys

from . import inst
from .icodes import Diag


def shared():
    if inst.PZ_LIB not in sys.path:
        sys.path.insert(0, inst.PZ_LIB)
    from pzlib import kernel
    return kernel


def checks(env, t, dep):
    K, d = shared(), dep["dir"]
    facts = (t.fstype, bool(t.luks), os.path.basename((t.luks or {}).get("dev") or t.dev or ""))
    findings, _ = K.check(d, env.p(K.EFIVARS), facts, d + K.CONTEXT)
    return [Diag(code, loc=d + where, notes=notes) for code, where, notes in findings]
