#!/usr/bin/python3
"""Mock-backend tests for Put (no root, no btrfs, no network). Every check can fail: see negative-control.sh.
Run: python3 tests/put/test-put.py      (TEST_LIB / TEST_LIBEXEC / TEST_BIN override the code under test)
SPDX-License-Identifier: Apache-2.0"""
import calendar
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SF = os.path.join(ROOT, "system_files", "usr")
LIB = os.environ.get("TEST_LIB", os.path.join(SF, "lib", "put"))
LIBEXEC = os.environ.get("TEST_LIBEXEC", os.path.join(SF, "libexec", "put"))
BIN = os.environ.get("TEST_BIN", os.path.join(SF, "bin", "put"))
os.environ["TZ"] = "UTC"
time.tzset()
sys.dont_write_bytecode = True
sys.path.insert(0, LIB)
import putlib as P  # noqa: E402

T0 = calendar.timegm((2026, 12, 18, 12, 0, 0))  # Fri 2026-12-18 12:00 UTC
H = 3600
D = 86400
fails, passes = [], 0
tmp = tempfile.mkdtemp(prefix="put-test-")


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print("PASS  " + name)
    else:
        fails.append(name)
        print("FAIL  %s  %s" % (name, detail))


class Env:
    """A fresh fake system: DIR/home is the 'subvolume', DIR/home/alice the user's home."""
    def __init__(self, name):
        self.d = os.path.join(tmp, name)
        self.home = os.path.join(self.d, "home", "alice")
        os.makedirs(self.home)
        os.makedirs(os.path.join(self.d, "bin"))
        os.makedirs(os.path.join(self.d, "trash"))
        gio = os.path.join(self.d, "bin", "gio")  # fake trash: moves, never deletes
        with open(gio, "w") as f:
            f.write('#!/bin/sh\n[ "$1" = trash ] || exit 1\nshift\n[ "$1" = -- ] && shift\nmv "$1" "%s/"\n' % os.path.join(self.d, "trash"))
        os.chmod(gio, 0o755)
        self.now = T0
        self.extra = {}

    def env(self, **kw):
        e = {"PATH": os.path.join(self.d, "bin") + ":" + os.environ["PATH"], "HOME": self.home, "TZ": "UTC",
             "PUT_MOCK": self.d, "PUT_LIB": LIB, "PUT_LIBEXEC": LIBEXEC, "PUT_NOW": str(self.now),
             "XDG_STATE_HOME": os.path.join(self.d, "state")}
        e.update(self.extra)
        e.update(kw)
        return e

    def put(self, *args, **kw):
        p = subprocess.run([sys.executable, "-I", BIN] + list(args), env=self.env(**kw), capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    def j(self, *args, **kw):
        rc, out, err = self.put(*args, "--json", **kw)
        try:
            return rc, json.loads(out)
        except ValueError:
            return rc, {"_unparsable": out, "_err": err}

    def helper(self, *args, **kw):
        p = subprocess.run([sys.executable, "-I", os.path.join(LIBEXEC, "put-helper")] + list(args), env=self.env(**kw),
                           capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    def write(self, rel, text, mtime=None):
        p = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def snap(self, note="t"):
        rc, s = self.j("snap", note)
        assert rc == 0, s
        return s

    def numbers(self):
        rc, l = self.j("list")
        return [s["number"] for s in l]


# ---------------------------------------------------------------------------------------------------------------
def t_numbering():
    e = Env("numbering")
    e.write("a.txt", "one")
    s1, s2, s3 = e.snap(), e.snap(), e.snap()
    check("numbering: 1,2,3", [s1["number"], s2["number"], s3["number"]] == [1, 2, 3])
    check("numbering: snapshot holds the file", open(os.path.join(e.d, "home", ".put", "1", "alice", "a.txt")).read() == "one")
    check("numbering: .put is not copied into snapshots", not os.path.exists(os.path.join(e.d, "home", ".put", "3", ".put")))
    rc, out, err = e.put("delete", "3")
    check("numbering: delete works", rc == 0 and e.numbers() == [1, 2], err)
    check("numbering: 3 is gone from disk", not os.path.exists(os.path.join(e.d, "home", ".put", "3")))
    check("numbering: number 3 is never reused", e.snap()["number"] == 4)
    os.unlink(os.path.join(e.d, "home", ".put", ".last"))
    check("numbering: lost .last file still never reuses", e.snap()["number"] == 5)
    rc, l = e.j("list")
    s = l[0]
    check("numbering: metadata has all fields", all(k in s for k in ("number", "epoch", "date", "reason", "kind", "pinned", "name")), s)
    check("numbering: note is the reason, kind manual", s["reason"] == "t" and s["kind"] == "manual" and s["epoch"] == T0)


def meta(n, epoch, kind="hourly", pinned=False, keep_until=None):
    return {"number": n, "epoch": epoch, "kind": kind, "pinned": pinned, "name": "", "reason": "", "keep_until": keep_until}


def series(count, start_n=1, end=T0, step=H, kind="hourly"):
    """count snapshots `step` seconds apart, the newest at `end`."""
    return [meta(start_n + i, end - (count - 1 - i) * step, kind) for i in range(count)]


def t_prune_rules():
    now = T0
    # 30 hourly snapshots, 1 h apart, newest = T0 (Fri 12:00). #1..#6 are Thu 07:00..12:00.
    snaps = series(30)
    dele, relabel = P.plan_prune(snaps, now)
    check("prune: newest 24 hourly all kept", all(n not in dele for n in range(7, 31)), dele)
    check("prune: first snapshot of yesterday becomes 'daily', the rest of that morning goes",
          dele == [2, 3, 4, 5, 6] and relabel == {1: "daily"}, (dele, relabel))
    # 80 snapshots: 06:00 and 12:00 on each of 40 days (day d = d days before Fri 12:00)
    snaps, n = [], 0
    for d in range(39, -1, -1):
        for off in (6 * H, 0):
            n += 1
            snaps.append(meta(n, T0 - d * D - off))
    dele, relabel = P.plan_prune(snaps, now)
    kept = {s["number"]: s for s in snaps if s["number"] not in dele}
    newest24 = {s["number"] for s in snaps[-24:]}
    extra = sorted(set(kept) - newest24)
    stamps = [time.strftime("%a %d %b %H:%M", time.gmtime(kept[k]["epoch"])) for k in extra]
    check("prune: 80 snapshots -> 24 newest + one first-of-week for each of the older weeks", len(kept) == 26 and
          stamps == ["Mon 23 Nov 06:00", "Mon 30 Nov 06:00"], stamps)
    check("prune: those two are relabelled weekly", all(relabel.get(k) == "weekly" for k in extra), relabel)
    check("prune: nothing older than 4 weeks survives", all(now - kept[k]["epoch"] < 26 * D for k in kept))
    check("prune: 40 days old is deleted", 1 in dele and 2 in dele)
    # pinned, update, manual, newest. 24 recent hourly fill the hourly quota first.
    recent = series(24, start_n=10)
    snaps = [meta(1, T0 - 100 * D, pinned=True), meta(2, T0 - 100 * D), meta(3, T0 - 20 * D, "update", keep_until=now + 5 * D),
             meta(4, T0 - 20 * D, "update", keep_until=now - 5 * D), meta(5, T0 - 100 * D, "manual"),
             meta(6, T0 - 20 * D, "update", keep_until=None)] + recent
    dele, relabel = P.plan_prune(snaps, now)
    check("prune: pinned never pruned", 1 not in dele)
    check("prune: old unpinned hourly pruned", 2 in dele, dele)
    check("prune: update snapshot kept inside its 14 days", 3 not in dele)
    check("prune: update snapshot pruned after its 14 days", 4 in dele)
    check("prune: manual snapshots are not pruned by the rules", 5 not in dele)
    check("prune: nothing else deleted", sorted(dele) == [2, 4, 6] or sorted(dele) == [2, 4], dele)
    snaps = [meta(1, T0 - 100 * D, "update", keep_until=T0 - 50 * D)]
    check("prune: never the newest snapshot (even an expired update one)", P.plan_prune(snaps, now)[0] == [])
    snaps = series(1)
    check("prune: single snapshot stays", P.plan_prune(snaps, now)[0] == [])
    check("prune: nothing to do on empty", P.plan_prune([], now) == ([], {}))
    # pinned does not stop others being judged, and a pinned hourly keeps a hole-free quota
    snaps = series(26)
    snaps[0]["pinned"] = True
    dele, relabel = P.plan_prune(snaps, now)
    check("prune: pinned one is skipped, others still thinned", 1 not in dele and 2 in dele and 3 not in dele, dele)


def t_prune_integration():
    e = Env("prune-int")
    e.write("f.txt", "x")
    e.extra["PUT_MOCK_VERSION"] = ""
    start = T0 - 60 * H
    for i in range(61):  # one hourly snapshot per hour for 60 hours; ends at T0
        e.now = start + i * H
        rc, out, err = e.helper("auto")
        assert rc == 0, err
    nums = e.numbers()
    check("prune-int: 61 hourly runs, numbers 1..61 were handed out", max(nums) == 61, nums)
    kept_epochs = [s["epoch"] for s in e.j("list")[1]]
    recent = [t for t in kept_epochs if t > T0 - 24 * H]
    check("prune-int: the last 24 hours are all kept", len(recent) == 24, len(recent))
    check("prune-int: overall far fewer than 61", len(nums) < 40, len(nums))
    check("prune-int: deleted snapshots are gone from disk",
          sorted(int(x) for x in os.listdir(os.path.join(e.d, "home", ".put")) if x.isdigit()) == nums)
    # pinned survives
    first = nums[0]
    e.now = T0
    rc, out, err = e.put("pin", str(first), "keep me")
    check("prune-int: pin works", rc == 0 and e.j("list")[1][0]["pinned"] is True and e.j("list")[1][0]["name"] == "keep me", err)
    e.now = T0 + 90 * D
    e.helper("auto")
    check("prune-int: pinned snapshot survives 90 days later", first in e.numbers())
    unpinned = [x for x in e.j("list")[1] if not x["pinned"]]
    check("prune-int: after 90 days off, the newest 24 are kept, all older ones are gone",
          len(unpinned) == 24 and first in e.numbers() and len(e.numbers()) == 25, e.numbers())
    # low space: free = 100 - 10*count  -> must end with 9 snapshots (free 10%)
    e2 = Env("lowspace")
    e2.write("f.txt", "x")
    with open(os.path.join(e2.d, "mockfree-per-snap"), "w") as f:
        f.write("10")
    for i in range(8):
        e2.now = T0 + i * 60  # one minute apart: nothing is thinned by the rules
        e2.snap()
    e2.put("pin", "1")
    e2.put("delete", "2")  # 7 left, free 30%
    for i in range(8, 12):
        e2.now = T0 + i * 60
        e2.snap()  # 11 snapshots: free would be -10 -> 0
    e2.now = T0 + 20 * 60
    rc, out, err = e2.helper("auto")  # adds one hourly -> 12, then the low-space rule runs
    nums = e2.numbers()
    check("low-space: stops once free space is 10% again (9 snapshots)", len(nums) == 9, nums)
    check("low-space: pinned #1 survived", 1 in nums, nums)
    check("low-space: newest survived", max(nums) == 13, nums)
    check("low-space: the oldest unpinned went first", 3 not in nums and 4 not in nums, nums)
    e3 = Env("lowspace2")
    e3.write("f.txt", "x")
    with open(os.path.join(e3.d, "mockfree-per-snap"), "w") as f:
        f.write("50")  # always <10% with 2 snapshots: only pinned and newest may stay
    e3.snap()
    e3.put("pin", "1")
    e3.now += 60
    e3.snap()
    e3.now += 60
    e3.snap()
    e3.now += 60
    e3.helper("auto")
    check("low-space: never goes below pinned + newest", e3.numbers() == [1, 4], e3.numbers())


def t_back_undo():
    e = Env("back")
    f = e.write("Documents/report.txt", "v1", mtime=T0 - 5 * D)
    e.snap("first")
    e.now = T0 + 2 * H
    e.write("Documents/report.txt", "v2", mtime=T0 + 3600)
    rc, r = e.j("back", f)
    check("back: works", rc == 0 and r.get("restored", "").endswith("report (Fri 12:00).txt"), r)
    check("back: old version is a new file next to the current one", open(os.path.join(os.path.dirname(f), "report (Fri 12:00).txt")).read() == "v1")
    check("back: the current file is untouched", open(f).read() == "v2")
    rc, r2 = e.j("back", f)  # newest differing snapshot is still #1: name exists -> " 2"
    check("back: second restore gets ' 2' and does not overwrite",
          r2.get("restored", "").endswith("report (Fri 12:00) 2.txt") and open(r["restored"]).read() == "v1", r2)
    # a user-edited earlier copy must survive
    with open(r["restored"], "w") as fh:
        fh.write("edited by me")
    rc, r3 = e.j("back", f)
    check("back: third gets ' 3', edited copy untouched", r3.get("restored", "").endswith("(Fri 12:00) 3.txt") and
          open(r["restored"]).read() == "edited by me", r3)
    check("back: restored file keeps the old modification time", int(os.path.getmtime(os.path.join(os.path.dirname(f), "report (Fri 12:00) 2.txt"))) == T0 - 5 * D)
    log = open(os.path.join(e.d, "state", "put", "restores.jsonl")).read().splitlines()
    check("back: every restore is logged", len(log) == 3 and json.loads(log[0])["snapshot"] == 1, log)
    rc, u = e.j("undo")
    check("undo: moves the last copy to the trash", rc == 0 and os.path.exists(os.path.join(e.d, "trash", "report (Fri 12:00) 3.txt")) and
          not os.path.exists(os.path.join(e.d, "home", "alice", "Documents", "report (Fri 12:00) 3.txt")), u)
    rc, u = e.j("undo")
    check("undo: then the one before", rc == 0 and os.path.exists(os.path.join(e.d, "trash", "report (Fri 12:00) 2.txt")), u)
    check("undo: never touched the current file or the first copy", open(f).read() == "v2" and os.path.exists(r["restored"]))
    e.j("undo")
    rc, u = e.j("undo")
    check("undo: nothing left -> error, exit 1", rc == 1 and "error" in u, u)
    # without gio/kioclient it must refuse, not delete
    e.write("Documents/x.txt", "a", mtime=T0 - 9 * D)
    e.snap()
    e.write("Documents/x.txt", "b", mtime=T0 - D)
    rc, r = e.j("back", os.path.join(e.home, "Documents", "x.txt"))
    nogio = {"PATH": "/nonexistent"}
    rc, u = e.j("undo", **nogio)
    check("undo: without a trash tool it refuses and keeps the file", rc == 1 and os.path.exists(r["restored"]), u)
    # deleted file comes back; --from; errors
    os.unlink(f)
    rc, r = e.j("back", f, "--from", "1")
    check("back: a deleted file can be put back (--from 1)", rc == 0 and open(r["restored"]).read() == "v1", r)
    rc, r = e.j("back", os.path.join(e.home, "nothing.txt"))
    check("back: unknown file -> error", rc == 1 and "error" in r)
    rc, r = e.j("back", "/etc/hostname")
    check("back: refuses files outside home", rc == 1 and "not inside" in r.get("error", ""), r)
    rc, r = e.j("back", os.path.join(e.home, "Documents"))
    check("back: refuses folders", rc == 1, r)
    # dot files and double extensions
    check("naming: dotfile", P.restore_name(".bashrc", T0, 1) == ".bashrc (Fri 12:00)")
    check("naming: tar.gz", P.restore_name("a.tar.gz", T0, 2) == "a (Fri 12:00) 2.tar.gz")
    # symlink inside a snapshot that points out of it is refused
    e.write("real.txt", "r")
    os.symlink("/etc/hostname", os.path.join(e.home, "link.txt"))
    e.snap()
    rc, r = e.j("back", os.path.join(e.home, "link.txt"), "--from", e.numbers()[-1].__str__())
    check("back: a symlink is not followed", rc == 1, r)


def t_changed_deleted():
    e = Env("changed")
    e.write("a/keep.txt", "same", mtime=T0 - 10 * D)
    e.write("a/mod.txt", "old", mtime=T0 - 10 * D)
    e.write("a/gone.txt", "bye", mtime=T0 - 10 * D)
    e.write("b/other.txt", "o", mtime=T0 - 10 * D)
    e.write(".cache/junk", "j", mtime=T0 - 10 * D)
    e.snap("one")
    e.now = T0 + H
    os.unlink(os.path.join(e.home, "a/gone.txt"))
    e.write("a/mod.txt", "newer!", mtime=T0)
    e.write("a/new.txt", "n", mtime=T0)
    e.write(".cache/junk2", "j", mtime=T0)
    rc, r = e.j("changed", "1")
    check("changed: new", r.get("new") == ["a/new.txt"], r)
    check("changed: changed", r.get("changed") == ["a/mod.txt"], r)
    check("changed: deleted", r.get("deleted") == ["a/gone.txt"], r)
    check("changed: noise (.cache) ignored", ".cache/junk2" not in json.dumps(r))
    rc, r = e.j("changed", "1", "now", "--in", os.path.join(e.home, "b"))
    check("changed: --in limits to a folder", r.get("new") == [] and r.get("deleted") == [] and r.get("changed") == [], r)
    s2 = e.snap("two")
    rc, r = e.j("changed", "1", str(s2["number"]))
    check("changed: between two snapshots", r.get("new") == ["a/new.txt"] and r.get("deleted") == ["a/gone.txt"], r)
    rc, r = e.j("deleted")
    check("deleted: ghost list", [x["path"] for x in r.get("files", [])] == ["a/gone.txt"] and r["files"][0]["snapshot"] == 1, r)
    rc, r = e.j("deleted", os.path.join(e.home, "b"))
    check("deleted: folder with nothing deleted is empty", r.get("files") == [], r)
    # browse (used by the GUI)
    old_env = dict(os.environ)
    os.environ.update(e.env())
    try:
        now_rows = P.browse(0, "a", False)
        ghost_rows = P.browse(0, "a", True)
        snap_rows = P.browse(1, "a", False)
    finally:
        os.environ.clear()
        os.environ.update(old_env)
    check("browse: now view hides ghosts", [r["name"] for r in now_rows] == ["keep.txt", "mod.txt", "new.txt"], now_rows)
    check("browse: ghosts shown faded on demand", [(r["name"], r["ghost"]) for r in ghost_rows if r["ghost"]] == [("gone.txt", True)], ghost_rows)
    check("browse: snapshot view shows the old folder", [r["name"] for r in snap_rows] == ["gone.txt", "keep.txt", "mod.txt"], snap_rows)


def t_time():
    snaps = [{"number": 1, "epoch": T0 - 3 * D - 5 * H, "kind": "hourly", "name": "", "reason": ""},
             {"number": 2, "epoch": T0 - D - 2 * H, "kind": "update", "name": "", "reason": "before update to 43"},
             {"number": 3, "epoch": T0 - D + 6 * H, "kind": "hourly", "name": "", "reason": ""},  # Thu 18:00
             {"number": 4, "epoch": T0 - 3 * H, "kind": "manual", "name": "", "reason": ""},      # Fri 09:00
             {"number": 5, "epoch": T0 - 600, "kind": "hourly", "name": "", "reason": ""}]
    r = lambda s: (lambda x: x["number"] if x else None)(P.resolve_time(s, snaps, T0))
    check("time: number", r("4") == 4)
    check("time: now", r("now") is None and r("") is None)
    check("time: 2h ago picks the newest older one", r("2h ago") == 4)
    check("time: 30m ago", r("30m ago") == 4)
    check("time: 1h ago", r("1h ago") == 4)
    check("time: 4h ago", r("4h ago") == 3)
    check("time: 3d ago", r("3d ago") == 1, r("3d ago"))
    check("time: yesterday = the end of yesterday (Thu 18:00), not 24 h ago (Thu 12:00 -> #2)", r("yesterday") == 3, r("yesterday"))
    check("time: before update", r("before update") == 2)
    check("time: ISO date = end of that day", r("2026-12-17") == 3, r("2026-12-17"))
    check("time: ISO date with time", r("2026-12-18T09:30") == 4 and r("2026-12-18T08:00") == 3)
    for bad in ("banana", "2h", "ago 2h", "99999999999 ago", "2026-13-45"):
        try:
            P.resolve_time(bad, snaps, T0)
            check("time: rejects %r" % bad, False)
        except P.PutError:
            check("time: rejects %r" % bad, True)
    try:
        P.resolve_time("10d ago", snaps, T0)
        check("time: too old -> clear error", False)
    except P.PutError as ex:
        check("time: too old -> clear error", "no snapshot that old" in str(ex))
    try:
        P.resolve_time("7", snaps, T0)
        check("time: unknown number -> error", False)
    except P.PutError:
        check("time: unknown number -> error", True)
    try:
        P.resolve_time("before update", [s for s in snaps if s["kind"] != "update"], T0)
        check("time: no update snapshot -> error", False)
    except P.PutError:
        check("time: no update snapshot -> error", True)


def t_update():
    e = Env("update")
    e.write("f", "x")
    e.extra["PUT_MOCK_VERSION"] = "43.20261218.0"
    rc, out, err = e.helper("update")
    s = json.loads(out)["snapshot"] if rc == 0 else {}
    check("update: snapshot kind update with the version", s.get("kind") == "update" and s.get("reason") == "before update to 43.20261218.0", (out, err))
    check("update: kept for 14 days", s.get("keep_until") == T0 + 14 * D, s)
    rc, out, err = e.helper("update")
    check("update: the same update twice makes one snapshot", e.numbers() == [1] and "already" in out, out)
    e.extra["PUT_MOCK_VERSION"] = ""
    e.now = T0 + H
    e.helper("update")
    check("update: unknown version -> 'a new version'", e.j("list")[1][-1]["reason"] == "before update to a new version")
    e.extra["PUT_MOCK_VERSION"] = "x; rm -rf /"
    e.now = T0 + 2 * H
    e.helper("update")
    check("update: version text is sanitised", e.j("list")[1][-1]["reason"] == "before update to xrm-rf", e.j("list")[1][-1])
    rc, r = e.j("changed", "before update")
    check("update: 'before update' time word resolves to it", rc == 0 and r.get("from") == 3, r)
    e.now = T0 + 13 * D
    for i in range(3):
        e.now += H
        e.snap()
    e.helper("auto")
    check("update: still there on day 13", 1 in e.numbers(), e.numbers())
    e.now = T0 + 15 * D
    e.helper("auto")
    check("update: pruned after 14 days", 1 not in e.numbers(), e.numbers())


def t_validation():
    e = Env("valid")
    e.write("f", "x")
    e.snap("good")
    before = sorted(os.listdir(os.path.join(e.d, "home", ".put")))
    bad = [["pin", "abc"], ["pin", "-1"], ["pin", "1;rm"], ["pin", "../1"], ["pin", "1 "], ["pin", "1\n"], ["pin", ""],
           ["pin", "9999999999"], ["pin", "٣"], ["pin", "1", "a\nb"], ["pin", "1", "x" * 81], ["pin", "1", "esc\x1b[0m"],
           ["rename", "1", "tab\there"], ["rename", "1"], ["unpin"], ["unpin", "1", "2"], ["delete", "1/../1"],
           ["delete", "x"], ["snap"], ["snap", "a", "b"], ["snap", "line1\nline2"], ["snap", "y" * 81], ["bogus"], [],
           ["auto", "x"], ["--help"], ["pin", "1", "\udcff"]]
    for args in bad:
        try:
            rc, out, err = e.helper(*args)
        except (ValueError, UnicodeEncodeError):
            rc, out, err = 2, "", "unencodable"
        check("validation: rejects %r" % (args,), rc != 0 and out == "", (rc, out, err))
    check("validation: nothing changed after all the bad calls",
          sorted(os.listdir(os.path.join(e.d, "home", ".put"))) == before)
    rc, l = e.j("list")
    check("validation: snapshot untouched", l[0]["pinned"] is False and l[0]["reason"] == "good")
    rc, out, err = e.helper("pin", "1", "Wedding photos")
    check("validation: a good call works", rc == 0 and json.loads(out)["name"] == "Wedding photos", err)
    rc, out, err = e.helper("snap", "ünïcode ok")
    check("validation: unicode text allowed", rc == 0, err)
    rc, out, err = e.helper("pin", "99")
    check("validation: unknown snapshot number -> error", rc != 0 and "no snapshot" in err.lower())
    # under pkexec the mock is ignored (checked in-process: the helper script itself would not find the test lib)
    code = ("import sys; sys.path.insert(0, %r); import putlib as P, os\n"
            "print(P.mock_dir())\n"
            "try: P.helper_main(['auto'])\n"
            "except P.PutError as e: print('refused:', e)\n"
            "try: P.helper_main(['snap', 'sneaky'])\n"
            "except (P.PutError, OSError) as e: print('refused:', e)\n" % LIB)
    before = sorted(os.listdir(os.path.join(e.d, "home", ".put")))
    p = subprocess.run([sys.executable, "-I", "-c", code], env=e.env(PKEXEC_UID="1000"), capture_output=True, text=True)
    lines = p.stdout.splitlines()
    check("pkexec: PUT_MOCK is ignored", lines[:1] == ["None"], p.stdout + p.stderr)
    check("pkexec: auto/update refused", any("only run by the system timer" in l for l in lines), p.stdout + p.stderr)
    check("pkexec: a snap goes to the real path and fails here, the mock stays untouched",
          sorted(os.listdir(os.path.join(e.d, "home", ".put"))) == before and sum(l.startswith("refused") for l in lines) == 2, p.stdout + p.stderr)


def t_json_and_status():
    e = Env("json")
    e.write("f.txt", "1", mtime=T0 - D)
    e.snap("a")
    e.write("f.txt", "22", mtime=T0)
    for args in (["list"], ["status"], ["changed", "1"], ["deleted"], ["snap", "b"], ["pin", "1", "n"], ["unpin", "1"],
                 ["rename", "1", "z"], ["back", os.path.join(e.home, "f.txt")], ["undo"], ["delete", "2"]):
        rc, o = e.j(*args)
        check("json: %s parses" % args[0], "_unparsable" not in o and rc == 0, o)
    rc, s = e.j("status")
    check("status: supported yes", s.get("supported") is True and s.get("snapshots") == 1 and s.get("newest", {}).get("number") == 1, s)
    rc, out, err = e.put("status")
    check("status: human text", rc == 0 and "Put is working" in out)
    rc, out, err = e.put("list")
    check("list: human text", "manual" in out and "a" in out)
    # unsupported: no home subvolume
    e2 = Env("unsup")
    shutil.rmtree(os.path.join(e2.d, "home"))
    rc, s = e2.j("status")
    check("status: unsupported says so and why, exit 0", rc == 0 and s.get("supported") is False and s.get("reason"), s)
    rc, out, err = e2.put("list")
    check("unsupported: other commands fail calmly (no traceback)", rc == 1 and "Traceback" not in err and err.startswith("put:"), err)
    rc, out, err = e2.put("snap")
    check("unsupported: snap fails calmly", rc == 1 and "Traceback" not in err, err)
    # the real check on THIS machine must not crash either (no mock)
    p = subprocess.run([sys.executable, "-I", BIN, "status", "--json"], env={"PATH": os.environ["PATH"], "HOME": e.home, "PUT_LIB": LIB},
                       capture_output=True, text=True)
    check("status: real detection runs and answers (this host: %s)" % ("supported" if '"supported": true' in p.stdout else "unsupported"),
          p.returncode == 0 and "supported" in json.loads(p.stdout))
    # help
    rc, out, err = e.put("help")
    check("help: lists the commands", rc == 0 and "back" in out and "changed" in out)


def t_static():
    check("mountinfo parser: finds a type for /", P.fstype_of("/") != "")
    check("mountinfo: unescape", P._unescape("a\\040b") == "a b")


for t in (t_numbering, t_prune_rules, t_prune_integration, t_back_undo, t_changed_deleted, t_time, t_update, t_validation,
          t_json_and_status, t_static):
    print("--", t.__name__)
    try:
        t()
    except Exception as ex:  # a crashing test is a failing test
        import traceback
        traceback.print_exc()
        check(t.__name__ + " ran to the end", False, repr(ex))
shutil.rmtree(tmp, ignore_errors=True)
print("\n%d passed, %d failed" % (passes, len(fails)))
for f in fails:
    print("  FAILED: " + f)
sys.exit(1 if fails else 0)
