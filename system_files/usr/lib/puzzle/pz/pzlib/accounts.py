"""Accounts and settings shared by all puzzles. /etc belongs to one puzzle, so human users, their password hashes, the
hostname, locale, keymap and network connections are kept in a store under /var and merged into each puzzle's /etc.
A password hash is replaced only by a newer one. SEEN_FILE, in each puzzle's own /etc, says what this puzzle had after the last
sync: something missing since then was removed here by a person, so it is not brought back."""
import fcntl
import json
import os
import re
import stat
import sys

from . import consts as C
from . import store
from .wrap import fit

RE_USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
RE_HASH = re.compile(r"[A-Za-z0-9./$!*=,+-]{0,300}")
RE_NUM = re.compile(r"[0-9]*")
RE_SAFE = re.compile(r"[^:\x00-\x1f\x7f]*")


SHELLS = ("/bin/bash", "/usr/bin/bash", "/bin/zsh", "/usr/bin/zsh", "/bin/fish", "/usr/bin/fish")


def default_shell(host):
    """The shell chosen for this puzzle: accounts made in another puzzle get it once."""
    for ln in _lines(host, "/etc/default/useradd"):
        if ln.startswith("SHELL="):
            s = ln[6:].strip()
            return s if s in SHELLS and os.path.exists(host.path(s)) else None
    return None


def _lines(host, path):
    try:
        with open(host.path(path), encoding="utf-8", errors="replace") as f:
            return f.read(1 << 22).splitlines()
    except OSError:
        return []


def _human_id(s):
    return RE_NUM.fullmatch(s) and s != "" and C.UID_MIN <= int(s) <= C.UID_MAX


def parse_passwd(lines):
    out = {}
    for ln in lines:
        f = ln.split(":")
        if len(f) == 7 and RE_USER.fullmatch(f[0]) and _human_id(f[2]) and _human_id(f[3]) and RE_SAFE.fullmatch(f[4]) \
                and f[5].startswith("/") and RE_SAFE.fullmatch(f[5]) and f[6].startswith("/") and RE_SAFE.fullmatch(f[6]):
            out[f[0]] = ln
    return out


def parse_shadow(lines, users):
    out = {}
    for ln in lines:
        f = ln.split(":")
        if len(f) == 9 and f[0] in users and RE_HASH.fullmatch(f[1]) and all(RE_NUM.fullmatch(x) for x in f[2:8]) and f[8] == "":
            out[f[0]] = ln
    return out


def lastchg(ln):
    try:
        return int(ln.split(":")[2] or 0)
    except (IndexError, ValueError):
        return 0


def parse_groups(lines, gshadow=False):
    out = {}
    for ln in lines:
        f = ln.split(":")
        if len(f) == 4 and RE_USER.fullmatch(f[0]) and RE_SAFE.fullmatch(ln.replace(":", "")) and (gshadow or _human_id(f[2])):
            out[f[0]] = ln
    return out


def memberships(lines, users):
    """{user: [system groups]}: wheel and the like, for the human users only."""
    out = {}
    for ln in lines:
        f = ln.split(":")
        if len(f) == 4 and RE_USER.fullmatch(f[0]) and f[2].isdigit() and int(f[2]) < C.UID_MIN and f[0] != "root":
            for m in f[3].split(","):
                if m in users:
                    out.setdefault(m, []).append(f[0])
    return out


def parse_sub(lines, users):
    out = {}
    for ln in lines:
        f = ln.split(":")
        if len(f) == 3 and f[0] in users and RE_NUM.fullmatch(f[1]) and RE_NUM.fullmatch(f[2]) and f[1] and f[2]:
            out[f[0]] = ln
    return out


def _write_like(host, path, text):
    """Replaces a file keeping owner, mode and the SELinux label (a wrong label on /etc/shadow would stop every login)."""
    real = host.path(path)
    st = os.stat(real)
    d = os.path.dirname(real)
    tmp = os.path.join(d, ".pz-new-" + os.path.basename(real))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.setxattr(tmp, "security.selinux", os.getxattr(real, "security.selinux"))
        except OSError:
            pass
        if host.is_root:
            os.chown(tmp, st.st_uid, st.st_gid)
        os.chmod(tmp, stat.S_IMODE(st.st_mode))
        os.replace(tmp, real)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _merge_lines(host, path, wanted, key=lambda ln: ln.split(":")[0]):
    """wanted: {name: line}. Existing lines of other names stay as they are; a line is replaced or appended."""
    if not os.path.exists(host.path(path)):
        return False
    cur = _lines(host, path)
    seen, out, changed = set(), [], False
    for ln in cur:
        k = key(ln)
        if k in wanted:
            seen.add(k)
            if wanted[k] != ln:
                ln, changed = wanted[k], True
        out.append(ln)
    for k, ln in wanted.items():
        if k not in seen:
            out.append(ln)
            changed = True
    if changed:
        _write_like(host, path, "\n".join(out) + "\n")
    return changed


def _add_to_groups(host, groups_of):
    cur = _lines(host, "/etc/group")
    out, changed = [], False
    for ln in cur:
        f = ln.split(":")
        if len(f) == 4:
            mem = [m for m in f[3].split(",") if m]
            add = [u for u, gs in groups_of.items() if f[0] in gs and u not in mem]
            if add:
                f[3] = ",".join(mem + add)
                ln, changed = ":".join(f), True
        out.append(ln)
    if changed:
        _write_like(host, "/etc/group", "\n".join(out) + "\n")
    return changed


def _remove_from_groups(host, groups_of):
    out, changed = [], False
    for ln in _lines(host, "/etc/group"):
        f = ln.split(":")
        if len(f) == 4:
            mem = [m for m in f[3].split(",") if m]
            keep = [m for m in mem if f[0] not in groups_of.get(m, ())]
            if keep != mem:
                f[3] = ",".join(keep)
                ln, changed = ":".join(f), True
        out.append(ln)
    if changed:
        _write_like(host, "/etc/group", "\n".join(out) + "\n")


def _strings(v):
    return {x for x in v if isinstance(x, str)} if isinstance(v, list) else set()


def _by_user(v):
    return {u: _strings(g) for u, g in v.items()} if isinstance(v, dict) else {}


def _carried(host):
    """{path: (bytes, mtime, is_default)} of the single files and the NetworkManager connections that exist here."""
    out = {}
    paths = list(C.CARRY_FILES)
    try:
        nm = sorted(os.listdir(host.path(C.NM_DIR)))[:C.MAX_NM_FILES]
    except OSError:
        nm = []
    paths += [C.NM_DIR + "/" + n for n in nm if C.RE_FILENAME.fullmatch(n) and not n.startswith(".")]
    for p in paths:
        real = host.path(p)
        try:
            st = os.lstat(real)
            if not stat.S_ISREG(st.st_mode) or st.st_size > C.MAX_CARRY_BYTES:
                continue
            data = open(real, "rb").read(C.MAX_CARRY_BYTES + 1).decode("utf-8")
            try:
                default = open(host.path("/usr" + p), "rb").read(C.MAX_CARRY_BYTES + 1).decode("utf-8") == data
            except (OSError, ValueError):
                default = False
            out[p] = (data, st.st_mtime, default)
        except (OSError, ValueError):
            continue
    return out


def _put_file(host, path, data, mtime):
    real = host.path(path)
    os.makedirs(os.path.dirname(real), mode=0o755, exist_ok=True)
    store.write_atomic(real, data, 0o600 if path.startswith(C.NM_DIR) else 0o644)
    os.utime(real, (mtime, mtime))


def _relabel(host):
    """A new file takes its folder's label, not the one the policy wants: hostnamectl cannot change an etc_t hostname."""
    paths = [C.SEEN_FILE] + sorted(_carried(host))
    paths = sorted({os.path.dirname(p) for p in paths} - {"/etc"}) + paths
    there = [host.path(p) for p in paths if os.path.lexists(host.path(p))]
    if there:
        r = host.run([C.RESTORECON] + there)
        if r.rc != 0:
            sys.stderr.write(fit("note: SELinux labels were not restored: %s\n" % r.err.strip()[:200], sys.stderr))


def sync(host, prefer_store=False):
    """Merges both ways. prefer_store: at boot the store wins a tie; after a change here this puzzle wins it.
    Returns a short report: {"added": [...], "updated": [...], "files": [...], "skipped": [...]}."""
    rep = {"added": [], "updated": [], "files": [], "skipped": []}
    os.makedirs(host.path(os.path.dirname(C.ACCOUNTS_FILE)), mode=0o700, exist_ok=True)
    lockp = host.path(os.path.dirname(C.ACCOUNTS_FILE) + "/lock")
    with open(lockp, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        db = store.load_json(host, C.ACCOUNTS_FILE) or {}
        sp = parse_passwd(db.get("passwd") or [])
        users_l = parse_passwd(_lines(host, "/etc/passwd"))
        sh_s = parse_shadow(db.get("shadow") or [], sp)
        sh_l = parse_shadow(_lines(host, "/etc/shadow"), users_l)
        grp_s, grp_l = parse_groups(db.get("group") or []), parse_groups(_lines(host, "/etc/group"))
        gsh_s, gsh_l = parse_groups(db.get("gshadow") or [], True), parse_groups(_lines(host, "/etc/gshadow"), True)
        ms = {u: [g for g in gs if RE_USER.fullmatch(g)] for u, gs in (db.get("memberships") or {}).items() if isinstance(gs, list)}
        ml = memberships(_lines(host, "/etc/group"), users_l)
        seen = store.load_json(host, C.SEEN_FILE) or {}
        seen_u, seen_m, seen_f = _strings(seen.get("users")), _by_user(seen.get("members")), _strings(seen.get("files"))
        gone_u = set(db.get("deleted_users") or []) - (set(users_l) - seen_u)
        if users_l:  # an empty list means a damaged passwd, not that everybody was removed
            gone_u |= seen_u - set(users_l)
        revoked = _by_user(db.get("revoked"))
        for u in users_l:
            here, before = set(ml.get(u, [])), seen_m.get(u, set())
            revoked[u] = (revoked.get(u, set()) - (here - before)) | (before - here)
        sp = {n: l for n, l in sp.items() if n not in gone_u}
        sh_s = {n: l for n, l in sh_s.items() if n in sp}
        ms = {u: [g for g in gs if g not in revoked.get(u, ())] for u, gs in ms.items() if u not in gone_u}
        drop = {u: revoked[u] & set(ml.get(u, [])) for u in users_l if revoked.get(u)}
        if any(drop.values()):
            _remove_from_groups(host, drop)
            ml = {u: [g for g in gs if g not in drop.get(u, ())] for u, gs in ml.items()}
        uid_local = {ln.split(":")[2]: n for n, ln in users_l.items()}
        gsh_s = {n: l for n, l in gsh_s.items() if n in grp_s}
        gsh_l = {n: l for n, l in gsh_l.items() if n in grp_l}
        gid_local = {ln.split(":")[2]: n for n, ln in grp_l.items()}

        new_pw, new_sh, new_gr, new_gs = {}, {}, {}, {}
        merged_pw, merged_sh = dict(users_l), dict(sh_l)
        for n, ln in sp.items():
            if n not in users_l:
                uid = ln.split(":")[2]
                if uid in uid_local:
                    rep["skipped"].append(n)
                    continue
                f = ln.split(":")
                if not os.path.exists(host.path(f[6])):  # a shell this puzzle does not have would refuse every login
                    f[6] = "/bin/bash"
                new_pw[n] = merged_pw[n] = ln = ":".join(f)
                rep["added"].append(n)
                g = ln.split(":")[3]
                if g not in gid_local:
                    for gn, gl in grp_s.items():
                        if gl.split(":")[2] == g and gn not in grp_l:
                            new_gr[gn] = gl
                            if gn in gsh_s:
                                new_gs[gn] = gsh_s[gn]
        for n in merged_pw:
            a, b = sh_l.get(n), sh_s.get(n)
            if a is None and b is None:
                continue
            if a is None or (b is not None and (lastchg(b) > lastchg(a) or (lastchg(b) == lastchg(a) and prefer_store))):
                if a != b and b is not None and not (n in rep["skipped"]):
                    new_sh[n] = b
                    merged_sh[n] = b
                    if n not in rep["added"]:
                        rep["updated"].append(n)
        for n, gl in grp_s.items():
            if n not in grp_l and gl.split(":")[2] not in gid_local and n not in new_gr and \
                    any(l.split(":")[3] == gl.split(":")[2] for l in merged_pw.values()):
                new_gr[n] = gl
        shell = default_shell(host)
        for n, ln in merged_pw.items():
            f = ln.split(":")
            if not os.path.exists(host.path(f[6])):
                f[6] = "/bin/bash"
            if shell and not shell.endswith("/bash") and seen.get("shell") != shell and f[6] in SHELLS:
                f[6] = shell
            if ":".join(f) != ln:
                new_pw[n] = merged_pw[n] = ":".join(f)
        if new_pw:
            _merge_lines(host, "/etc/passwd", new_pw)
        if new_sh:
            _merge_lines(host, "/etc/shadow", new_sh)
        if new_gr:
            _merge_lines(host, "/etc/group", new_gr)
        if new_gs or new_gr:
            _merge_lines(host, "/etc/gshadow", {**new_gs, **{g: "%s:!::" % g for g in new_gr if g not in new_gs}})
        gof = {u: sorted(set(ms.get(u, [])) | set(ml.get(u, []))) for u in merged_pw}
        _add_to_groups(host, {u: g for u, g in gof.items() if g})

        sub = {}
        for fn in ("subuid", "subgid"):
            s_s, s_l = parse_sub(db.get(fn) or [], merged_pw), parse_sub(_lines(host, "/etc/" + fn), merged_pw)
            add = {n: ln for n, ln in s_s.items() if n not in s_l and not _overlap(ln, s_l.values())}
            if add:
                _merge_lines(host, "/etc/" + fn, add)
            sub[fn] = [s_l.get(n) or add[n] for n in sorted(set(s_l) | set(add))]

        # the store keeps what is known from every puzzle; this puzzle's own users and hashes win where newer
        out_pw = {n: l for n, l in {**sp, **merged_pw}.items() if n not in gone_u}
        out_sh = {**sh_s}
        for n, ln in merged_sh.items():
            if n in gone_u:
                continue
            if n not in out_sh or lastchg(ln) > lastchg(out_sh[n]) or (lastchg(ln) == lastchg(out_sh[n]) and not prefer_store):
                out_sh[n] = ln
        out_gr = {**grp_s, **grp_l}
        out_gs = {**gsh_s, **gsh_l}
        out_ms = {u: sorted(set(ms.get(u, [])) | set(ml.get(u, []))) for u in (set(ms) | set(ml)) - gone_u}
        files = json.loads(json.dumps(db.get("files"))) if isinstance(db.get("files"), dict) else {}
        have = _carried(host)
        gone_f = {p for p in _strings(db.get("deleted_files")) if p not in have or p in seen_f}
        gone_f |= {p for p in seen_f if p.startswith(C.NM_DIR + "/") and not os.path.lexists(host.path(p))}
        for p in gone_f:
            files.pop(p, None)
            if p in have:
                os.unlink(host.path(p))
                del have[p]
        for p, (data, mt, default) in have.items():
            ent = files.get(p)
            sdata = ent["data"] if ent and isinstance(ent.get("data"), str) else None
            smt = ent.get("mtime", 0) if ent else 0
            if sdata is None:
                if not default:
                    files[p] = {"data": data, "mtime": mt}
                    rep["files"].append(p)
            elif sdata != data:
                if default or smt > mt or (smt == mt and prefer_store):
                    _put_file(host, p, sdata, smt)
                    rep["files"].append(p)
                else:
                    files[p] = {"data": data, "mtime": mt}
                    rep["files"].append(p)
        for p, ent in list(files.items()):
            if not isinstance(ent, dict) or not isinstance(ent.get("data"), str) or p not in C.CARRY_FILES and \
                    not (p.startswith(C.NM_DIR + "/") and C.RE_FILENAME.fullmatch(p[len(C.NM_DIR) + 1:])):
                del files[p]
                continue
            if not os.path.lexists(host.path(p)):
                _put_file(host, p, ent["data"], ent.get("mtime", 0))
                rep["files"].append(p)
        new = {"version": 1, "passwd": sorted(out_pw.values()), "shadow": sorted(out_sh.values()),
               "group": sorted(out_gr.values()), "gshadow": sorted(out_gs.values()), "memberships": out_ms,
               "subuid": sub.get("subuid", []), "subgid": sub.get("subgid", []), "files": files,
               "deleted_users": sorted(gone_u), "deleted_files": sorted(gone_f),
               "revoked": {u: sorted(g) for u, g in revoked.items() if g}}
        if new != {k: db.get(k) for k in new} or not os.path.exists(host.path(C.ACCOUNTS_FILE)):
            store.write_atomic(host.path(C.ACCOUNTS_FILE), json.dumps(new, indent=1, sort_keys=True) + "\n", 0o600)
        if shell:
            mark_shell = {"shell": shell}
        else:
            mark_shell = {}
        now_u = parse_passwd(_lines(host, "/etc/passwd"))
        mark = {"users": sorted(now_u), "members": {u: sorted(g) for u, g in memberships(_lines(host, "/etc/group"), now_u).items()},
                "files": sorted(p for p in _carried(host) if p.startswith(C.NM_DIR + "/")), **mark_shell}
        if now_u and mark != seen:
            store.write_atomic(host.path(C.SEEN_FILE), json.dumps(mark, indent=1, sort_keys=True) + "\n", 0o600)
        _relabel(host)
    return rep


def _overlap(line, others):
    a, b = int(line.split(":")[1]), int(line.split(":")[1]) + int(line.split(":")[2])
    for o in others:
        f = o.split(":")
        s = int(f[1])
        if a < s + int(f[2]) and s < b:
            return True
    return False
