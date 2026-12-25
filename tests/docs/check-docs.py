#!/usr/bin/env python3
"""Checks the handbook (docs/manual/) against its own rules and against the code. Python standard library only.

  python3 tests/docs/check-docs.py                    check every page of docs/manual/pages.txt
  python3 tests/docs/check-docs.py --pages a.md,b.md  check only these pages (links may still point to any page)
  python3 tests/docs/check-docs.py --self-test        prove that the checks catch broken copies

What it checks, for every page:
  * the page exists, has exactly one "#" title (first line), and its code fences are closed;
  * no line is longer than 120 characters; no em dash;
  * no personal data: home paths of other people than "anna", e-mail addresses;
  * every relative link leads to a page of pages.txt (or to a pry code page) and every #anchor exists there
    (anchors are made exactly as tools/build-site.py makes them);
  * every pipe table has the same number of cells in every row, and a wrapped list item is indented
    (tools/build-site.py ends a list at an unindented line);
and for the reference pages: that every command and option of put, flpkg, keep-awake and puzzle, every command and
every diagnostic code of pry, appears in its page. The lists are read from the code, not typed here.
Exit status 0 if everything passes, 1 otherwise. SPDX-License-Identifier: Apache-2.0"""
import argparse
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_LINE = 120
EM_DASH = "\u2014"
HOME_PATH = re.compile(r"(?<![\w.])/(?:var/)?home/([a-z][a-z0-9_-]*)")
ALLOWED_HOMES = {"anna"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# published signing identities that `gpg --locate-keys` needs (kernel-by-hand.md)
SIGNERS = {"torvalds@kernel.org", "gregkh@kernel.org", "sashal@kernel.org"}
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)")

# code files the checks read (relative to the repository root)
SRC = {
    "put": "system_files/usr/bin/put",
    "flpkg": "system_files/usr/bin/flpkg",
    "keep-awake": "system_files/usr/bin/keep-awake",
    "puzzle": "console_files/usr/lib/puzzle/puzzlelib/cli.py",
    "pry": "system_files/usr/lib/pry/prylib.py",
    "unstick": "system_files/usr/lib/unstick/cli.py",
}
# which page documents which program
PAGE = {"put": "ref-put.md", "flpkg": "ref-flpkg.md", "keep-awake": "ref-keep-awake.md",
        "puzzle": "ref-puzzle.md", "pry": "pry.md", "unstick": "unstick.md"}
PRY_DOCS = "system_files/usr/share/doc/pry"


# ---- reading the repository -------------------------------------------------------------------------------------
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def pages_list(root):
    """[(file, title)] from docs/manual/pages.txt, in order."""
    out = []
    for line in read(os.path.join(root, "docs", "manual", "pages.txt")).splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "|" in line:
            f, t = line.split("|", 1)
            out.append((f.strip(), t.strip()))
    return out


def anchor(text):
    """The same as tools/build-site.py: heading text to anchor."""
    text = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", text)
    return re.sub(r"[^a-z0-9 -]", "", text.lower()).strip().replace(" ", "-")


def strip_code(lines):
    """Lines with fenced blocks blanked out. Returns (lines, fences_closed)."""
    out, inside = [], False
    for ln in lines:
        if ln.lstrip().startswith("```"):
            inside = not inside
            out.append("")
        else:
            out.append("" if inside else ln)
    return out, not inside


def anchors_of(text):
    lines, _ = strip_code(text.split("\n"))
    return {anchor(m.group(2)) for m in (re.match(r"(#{1,4}) (.*)", ln) for ln in lines) if m}


# ---- what the code says -----------------------------------------------------------------------------------------
def code_facts(root):
    """{program: [(kind, word)]}: every command, option or code the reference page must mention."""
    facts = {}
    p = read(os.path.join(root, SRC["put"]))
    cmds = re.findall(r'add\("([a-z]+)"', p) + ["help"]
    opts = set(re.findall(r'add_argument\("(--[a-z-]+)"', p)) | {"--json", "--help"}
    facts["put"] = [("command", c) for c in cmds] + [("option", o) for o in sorted(opts)]

    f = read(os.path.join(root, SRC["flpkg"]))
    usage = f.split("usage() {", 1)[1].split("\nU\n", 1)[0]
    cmds = re.findall(r"^\s+flpkg ([a-z]+)", usage, re.M)
    block = f.split("# ---- arguments", 1)[1].split("case $FROM in", 1)[0]
    opts = set()
    for alt in re.findall(r"^\s*((?:-{1,2}[\w=*-]+)(?: \| -{1,2}[\w=*-]+)*)\)", block, re.M):
        for o in alt.split(" | "):
            o = o.replace("=*", "")
            if o != "-*":
                opts.add(o)
    env = sorted(set(re.findall(r"\bFLPKG_[A-Z_]+\b", f)))
    facts["flpkg"] = ([("command", c) for c in cmds] + [("option", o) for o in sorted(opts)]
                      + [("variable", v) for v in env] + [("source", s) for s in ("flatpak", "apt", "pacman", "dnf")])

    k = read(os.path.join(root, SRC["keep-awake"]))
    body = k.split("def main():", 1)[1]
    words = []
    for w in re.findall(r'"(-{0,2}[a-z]+)"', body):
        if w not in words:
            words.append(w)
    facts["keep-awake"] = [("option" if w.startswith("-") else "command", w) for w in words]

    c = read(os.path.join(root, SRC["puzzle"]))
    parts = c.split("def cmd_install", 1)[1]
    words = []
    for w in re.findall(r'"(-{0,2}[a-z][a-z-]*)"', parts):
        if w not in words and w not in ("root",):
            words.append(w)
    facts["puzzle"] = [("option" if w.startswith("-") else "command", w) for w in words
                       if w in ("install", "wifi", "help", "base", "manual", "-h", "--help", "--image", "--dry-run")]

    u = read(os.path.join(root, SRC["unstick"])).split('HELP = """', 1)[1].split('"""', 1)[0]
    cmds = sorted(set(re.findall(r"^\s*(?:usage: )?unstick ([a-z]+)", u, re.M)))
    facts["unstick"] = ([("command", c) for c in cmds]
                        + [("option", o) for o in sorted(set(re.findall(r"(?<![\w-])(--[a-z]+)", u)))])

    y = read(os.path.join(root, SRC["pry"]))
    m = re.search(r"^COMMANDS = \(([^)]*)\)", y, re.M)
    cmds = re.findall(r'"([a-z]+)"', m.group(1)) if m else []
    codes = re.findall(r'^\s+Code\("(P\d{4})"', y, re.M)
    facts["pry"] = ([("command", c) for c in cmds] + [("option", o) for o in ("--read", "--json", "--attest", "--machine")]
                    + [("code", c) for c in codes])
    return facts


def mentions(text, word):
    return re.search(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", text) is not None


def check_coverage(root, selected, errors):
    try:
        facts = code_facts(root)
    except (OSError, IndexError, AttributeError) as e:
        errors.append("code: cannot read the code the reference pages are checked against: %s" % e)
        return
    for prog, items in facts.items():
        page = PAGE[prog]
        if selected is not None and page not in selected:
            continue
        path = os.path.join(root, "docs", "manual", page)
        if not os.path.exists(path):
            continue  # reported as a missing page already
        text = read(path)
        if not items:
            errors.append("%s: found no commands in the code of %s (the checker needs an update)" % (page, prog))
        for kind, word in items:
            if not mentions(text, word):
                errors.append("%s: the %s %s of %s is not mentioned" % (page, kind, word, prog))


# ---- checks of one page -----------------------------------------------------------------------------------------
def check_page(root, name, valid, anchors, errors):
    path = os.path.join(root, "docs", "manual", name)
    if not os.path.exists(path):
        errors.append("%s: the page does not exist" % name)
        return
    text = read(path)
    lines = text.split("\n")
    body, closed = strip_code(lines)
    if not text.strip():
        errors.append("%s: the page is empty" % name)
    if not closed:
        errors.append("%s: a code fence is not closed" % name)
    first = next((ln for ln in lines if ln.strip()), "")
    if not first.startswith("# "):
        errors.append("%s: the first line is not the '# ' title" % name)
    if sum(1 for ln in body if re.match(r"# ", ln)) != 1:
        errors.append("%s: there must be exactly one '# ' title" % name)
    for n, ln in enumerate(lines, 1):
        if len(ln) > MAX_LINE and not ln.startswith("|"):
            errors.append("%s:%d: line is %d characters (at most %d)" % (name, n, len(ln), MAX_LINE))
        if EM_DASH in ln:
            errors.append("%s:%d: em dash" % (name, n))
        for m in HOME_PATH.finditer(ln):
            if m.group(1) not in ALLOWED_HOMES:
                errors.append("%s:%d: personal path /home/%s" % (name, n, m.group(1)))
        for m in (x for x in EMAIL.finditer(ln) if x.group(0) not in SIGNERS):
            errors.append("%s:%d: e-mail address %s" % (name, n, m.group(0)))
    # links (not inside code fences; inline code is not removed: a link in `code` is rare and would be a mistake)
    for n, ln in enumerate(body, 1):
        for m in LINK.finditer(re.sub(r"`[^`]*`", "", ln)):
            url = m.group(2)
            if re.match(r"(https?:|mailto:)", url):
                continue
            target, _, frag = url.partition("#")
            base = os.path.basename(target) if target else name
            if base not in valid:
                errors.append("%s:%d: link to %s: not a page of the handbook" % (name, n, target))
                continue
            if "/" in target:  # a path (to a pry code page): the file must exist
                real = os.path.normpath(os.path.join(root, "docs", "manual", target))
                if not os.path.exists(real):
                    errors.append("%s:%d: link to %s: no such file" % (name, n, target))
            if frag and frag not in anchors.get(base, set()):
                errors.append("%s:%d: link to %s#%s: no such heading" % (name, n, target or name, frag))
    # tables: same number of cells in every row of one table
    i = 0
    while i < len(body):
        if body[i].startswith("|"):
            counts = []
            start = i
            while i < len(body) and body[i].startswith("|"):
                row = body[i].strip()
                cells = re.split(r"(?<!\\)\|", row[1:-1] if row.endswith("|") else row[1:])
                counts.append(len(cells))
                i += 1
            if len(set(counts)) != 1:
                errors.append("%s:%d: table rows have different numbers of cells %s (a '|' inside a cell must be "
                              "written \\|)" % (name, start + 1, counts))
        else:
            i += 1
    # a wrapped list item must be indented
    for n in range(1, len(body)):
        prev, cur = body[n - 1], body[n]
        if re.match(r"\s*(-|\d+\.) ", prev) and cur.strip() and not re.match(r"\s*(-|\d+\.) ", cur) \
                and not cur.startswith(" ") and not cur.startswith("|") and not cur.startswith("#") \
                and not cur.startswith(">"):
            errors.append("%s:%d: text after a list item is not indented (the list ends there)" % (name, n + 1))


def run_checks(root, selected=None):
    """Returns the list of errors."""
    errors = []
    try:
        listed = pages_list(root)
    except OSError as e:
        return ["docs/manual/pages.txt: %s" % e]
    names = [f for f, _ in listed]
    pry_dir = os.path.join(root, PRY_DOCS)
    # like tools/build-site.py: a pry page whose name a handbook page already has (pry.md) is left out
    codes = sorted(f for f in os.listdir(pry_dir) if f.startswith("pry") and f.endswith(".md") and f not in names) \
        if os.path.isdir(pry_dir) else []
    valid = set(names) | set(codes)
    anchors = {}
    for f in names:
        p = os.path.join(root, "docs", "manual", f)
        if os.path.exists(p):
            anchors[f] = anchors_of(read(p))
    for f in codes:
        anchors[f] = anchors_of(read(os.path.join(pry_dir, f)))
    todo = names if selected is None else [n for n in names if n in selected]
    for n in sorted(selected or []):
        if n not in names:
            errors.append("%s: not listed in pages.txt" % n)
    for f in todo:
        check_page(root, f, valid, anchors, errors)
    check_coverage(root, selected, errors)
    return errors


# ---- the self-test ----------------------------------------------------------------------------------------------
def build_tree(real_root, tmp):
    """A small handbook in tmp that is correct: the real code, pages written from what the code says."""
    for rel in list(SRC.values()):
        dst = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(os.path.join(real_root, rel), dst)
    src_pry = os.path.join(real_root, PRY_DOCS)
    shutil.copytree(src_pry, os.path.join(tmp, PRY_DOCS))
    man = os.path.join(tmp, "docs", "manual")
    os.makedirs(man)
    facts = code_facts(tmp)
    pages = [("intro.md", "Intro")] + [(PAGE[p], p) for p in PAGE]
    with open(os.path.join(man, "pages.txt"), "w", encoding="utf-8") as f:
        f.write("## Test\n" + "".join("%s|%s\n" % x for x in pages))
    with open(os.path.join(man, "intro.md"), "w", encoding="utf-8") as f:
        f.write("# Intro\n\nSee [put](ref-put.md#commands) and [P0207](../../%s/pry-P0207.md).\n\n"
                "## Things\n\n- one item that is\n  wrapped correctly\n\n| a | b |\n|---|---|\n| 1 | 2 |\n" % PRY_DOCS)
    for prog, items in facts.items():
        with open(os.path.join(man, PAGE[prog]), "w", encoding="utf-8") as f:
            f.write("# %s\n\nThe page of %s. Back to [the intro](intro.md#things).\n\n## Commands\n\n" % (prog, prog))
            for kind, word in items:
                f.write("- `%s` (%s)\n" % (word, kind))


def self_test(real_root):
    failures = []

    def expect(label, tmp, want):
        errs = run_checks(tmp)
        hit = [e for e in errs if want in e]
        if hit:
            print("ok   %s -> %s" % (label, hit[0]))
        else:
            failures.append(label)
            print("FAIL %s: expected an error containing %r, got %r" % (label, want, errs[:3]))

    def mutate(label, want, fn):
        with tempfile.TemporaryDirectory(prefix="check-docs-") as tmp:
            build_tree(real_root, tmp)
            fn(os.path.join(tmp, "docs", "manual"), tmp)
            expect(label, tmp, want)

    def edit(page, old, new):
        def fn(man, tmp):
            p = os.path.join(man, page)
            s = read(p)
            if old and old not in s:
                raise SystemExit("self-test is broken: %r not in %s" % (old, page))
            with open(p, "w", encoding="utf-8") as f:
                f.write(s.replace(old, new, 1) if old else s + new)
        return fn

    with tempfile.TemporaryDirectory(prefix="check-docs-") as tmp:
        build_tree(real_root, tmp)
        errs = run_checks(tmp)
        if errs:
            failures.append("baseline")
            print("FAIL the correct copy was rejected: %r" % errs[:3])
        else:
            print("ok   the correct copy passes")
    facts = code_facts(real_root)
    put_cmd = next(w for k, w in facts["put"] if k == "command" and w == "rename")
    mutate("a put command is missing from its page", "the command %s of put" % put_cmd,
           edit("ref-put.md", "- `%s` (command)\n" % put_cmd, ""))
    mutate("a flpkg option is missing", "the option --yes of flpkg",
           edit("ref-flpkg.md", "- `--yes` (option)\n", ""))
    mutate("a flpkg variable is missing", "FLPKG_STATE", edit("ref-flpkg.md", "- `FLPKG_STATE` (variable)\n", ""))
    mutate("a keep-awake command is missing", "the command reset of keep-awake",
           edit("ref-keep-awake.md", "- `reset` (command)\n", ""))
    mutate("a puzzle option is missing", "the option --dry-run of puzzle",
           edit("ref-puzzle.md", "- `--dry-run` (option)\n", ""))
    mutate("a pry code is missing", "the code P0207 of pry", edit("pry.md", "- `P0207` (code)\n", ""))
    mutate("a page of pages.txt does not exist", "ref-put.md: the page does not exist",
           lambda man, tmp: os.unlink(os.path.join(man, "ref-put.md")))
    mutate("a line over 120 characters", "characters (at most 120)", edit("intro.md", "", "x" * 121 + "\n"))
    mutate("an em dash", "em dash", edit("intro.md", "", "A dash " + EM_DASH + " here.\n"))
    mutate("another person's home path", "personal path /home/bob", edit("intro.md", "", "See /home/bob/x.\n"))
    mutate("a personal var/home path", "personal path /home/carol", edit("intro.md", "", "See /var/home/carol.\n"))
    mutate("an e-mail address", "e-mail address", edit("intro.md", "", "Write to someone@example.org.\n"))
    mutate("a link to a missing page", "not a page of the handbook", edit("intro.md", "", "See [x](nowhere.md).\n"))
    mutate("a link to a missing heading", "no such heading", edit("intro.md", "", "See [x](ref-put.md#no-such).\n"))
    mutate("a link to a pry page that does not exist", "not a page of the handbook",
           lambda man, tmp: os.unlink(os.path.join(tmp, PRY_DOCS, "pry-P0207.md")))
    mutate("a second title", "exactly one", edit("intro.md", "", "\n# Second\n"))
    mutate("an open code fence", "not closed", edit("intro.md", "", "\n```\ncode\n"))
    mutate("a table with a wrong cell count", "different numbers of cells", edit("intro.md", "| 1 | 2 |", "| 1 | 2 | 3 |"))
    mutate("an unindented wrapped list item", "not indented", edit("intro.md", "  wrapped correctly", "wrapped correctly"))
    with tempfile.TemporaryDirectory(prefix="check-docs-") as tmp:
        build_tree(real_root, tmp)
        expect_in = [e for e in run_checks(tmp, {"zzz.md"}) if "not listed in pages.txt" in e]
        print("ok   a page that is not in pages.txt is reported" if expect_in else "FAIL unlisted page not reported")
        if not expect_in:
            failures.append("unlisted page")
    if failures:
        print("\nSELF-TEST FAILED: %s" % ", ".join(failures))
        return 1
    print("\nSELF-TEST PASSED: every broken copy was caught")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description="Check the handbook in docs/manual/ (see the top of this file).")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(HERE)), help="repository root (default: this one)")
    ap.add_argument("--pages", help="comma separated page files to check (default: all of pages.txt)")
    ap.add_argument("--self-test", action="store_true", help="prove that the checks catch broken copies")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test(a.root)
    selected = set(x for x in a.pages.split(",") if x) if a.pages else None
    errors = run_checks(a.root, selected)
    for e in errors:
        print("FAIL " + e)
    n = len(selected) if selected else len(pages_list(a.root))
    if errors:
        print("\n%d problem(s) in %d page(s) checked" % (len(errors), n))
        return 1
    print("docs check: PASS (%d pages)" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
