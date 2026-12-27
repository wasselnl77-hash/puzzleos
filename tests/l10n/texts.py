#!/usr/bin/env python3
"""Every text PuzzleOS programs show, read from their code (no xgettext needed). SPDX-License-Identifier: Apache-2.0
python3 tests/l10n/texts.py [LANG.po]   print what the catalog lacks, as empty entries"""
import ast
import json
import os
import re
import sys
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SF = "system_files/"
CON = "console_files/usr/lib/puzzle/puzzlelib/"
PY = [SF + p for p in ("usr/bin/put", "usr/bin/keep-awake", "usr/lib/put/putlib.py", "usr/share/put/put-gui.py",
                       "usr/share/puzzle-help/puzzle-help.py", "usr/lib/puzzle/menu-login", "usr/lib/unstick/cli.py",
                       "usr/lib/unstick/core.py", "usr/lib/unstick/kinds.py", "usr/lib/unstick/boot.py", "usr/lib/put/skiplib.py",
                       "usr/bin/puzzle-winopen", "usr/lib/puzzle/look/look.py", "usr/share/puzzle-welcome/missing.py",
                       "usr/share/puzzle-welcome/welcome.py", "usr/share/puzzle-updates/core.py",
                       "usr/share/puzzle-updates/updates.py")]
PZ = SF + "usr/lib/puzzle/pz/pzlib/"
PY += [PZ + p for p in ("ui.py", "tui.py", "jobs.py", "cmds.py", "share.py")]
PY += [CON + p for p in ("tui.py", "cli.py", "engine.py", "validate.py", "wifi.py", "disks.py", "data.py", "beside.py")]
QS = SF + "usr/share/plasma/plasmoids/org.puzzleos.quicksettings/contents/"
QML = [SF + "usr/share/put/main.qml", SF + "usr/share/puzzle-welcome/main.qml",
       SF + "usr/share/puzzle-updates/main.qml",
       SF + "usr/share/plasma/wallpapers/org.puzzleos.facets.animated/contents/ui/config.qml",
       SF + "usr/share/plasma/plasmoids/org.puzzleos.dav/contents/ui/main.qml"]
# shown on the text console, whose font has only the letters of code page 437
CONSOLE = [p for p in PY if p.startswith((CON, PZ)) or "unstick" in p or p.endswith("menu-login")]


def read(name, root=ROOT):
    with open(os.path.join(root, name), encoding="utf-8") as f:
        return f.read()


def python_texts(source):
    """[(msgid, plural or None)]"""
    tree = ast.parse(source)
    names = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
             if isinstance(t, ast.Name) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
    out = []

    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return names.get(node.id) if isinstance(node, ast.Name) else None
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            fn = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            # the installer's step names (engine.py) are shown through tr() by tui.py
            if fn in ("tr", "trd", "N_", "trn", "Step", "on_progress") and n.args and text(n.args[0]) is not None:
                out.append((text(n.args[0]), text(n.args[1]) if fn == "trn" else None))
    return out


def qml_texts(source):
    pat = r'(?:\btx|\bStyle\.t|\bi18n|\bi18nd\(\s*"[^"]*",|\bt(?=\(\"))\s*\(?\s*("(?:[^"\\]|\\.)*")'
    return [(json.loads(m.group(1)), None) for m in re.finditer(pat, source)]


def shell_texts(source):
    out = [(source.split("t \"$(cat <<'U'\n", 1)[1].split("\nU\n", 1)[0], None)]
    for m in re.finditer(r"(?<![\w$.=/-])t ('[^']*'|\"(?!\$\()(?:[^\"\\]|\\.)*\")", source):
        out.append((m.group(1)[1:-1], None))
    return out


def hint_texts(source):
    return [(source.split("<<'U'\n", 1)[1].split("\nU\n", 1)[0], None)]


def file_texts(name, root=ROOT):
    """The words of menu entries, permission questions and package descriptions."""
    source = read(name, root)
    if name.endswith(".desktop"):
        return [(m.group(1), None) for m in re.finditer(r"(?m)^(?:Name|GenericName|Comment|Keywords)=(.+)$", source)]
    if name.endswith(".policy"):
        return [(m.group(2), None) for m in re.finditer(r"<(description|message)>([^<]*)</\1>", source)]
    plugin = json.loads(source)["KPlugin"]
    return [(plugin[k], None) for k in ("Name", "Description")]


def all_texts(root=ROOT):
    """{msgid ("one\\0many" for plurals): [files]}"""
    sys.path.insert(0, os.path.join(root, SF, "usr/lib/puzzle"))
    import pzl10n
    found = {}

    def add(name, pairs):
        for one, many in pairs:
            found.setdefault(one + ("\0" + many if many else ""), []).append(name)
    for name in PY:
        add(name, python_texts(read(name, root)))
    qml = list(QML)
    for folder, _, files in os.walk(os.path.join(root, QS)):
        qml += [os.path.relpath(os.path.join(folder, f), root) for f in files if f.endswith(".qml")]
    for name in qml:
        add(name, qml_texts(read(name, root)))
    add(SF + "usr/bin/flpkg", shell_texts(read(SF + "usr/bin/flpkg", root)))
    add(SF + "etc/profile.d/puzzleos-pkg-hint.sh", hint_texts(read(SF + "etc/profile.d/puzzleos-pkg-hint.sh", root)))
    pieces = SF + "usr/share/puzzle/pieces/"
    for piece in sorted(os.listdir(os.path.join(root, pieces))):
        with open(os.path.join(root, pieces, piece, "piece.toml"), "rb") as f:
            add(pieces + piece, [(tomllib.load(f)["summary"], None)])
    for name in pzl10n.DESKTOP_FILES + pzl10n.POLICY_FILES + pzl10n.JSON_FILES:
        add(SF + name, file_texts(SF + name, root))
    return found


def main():
    found = all_texts()
    have = sys.modules["pzl10n"].read_po(sys.argv[1]) if len(sys.argv) > 1 else {}
    for key, files in found.items():
        if key not in have:
            one, _, many = key.partition("\0")
            print("#: %s" % files[0].split("usr/", 1)[-1])
            print("msgid %s" % json.dumps(one, ensure_ascii=False))
            if many:
                print('msgid_plural %s\nmsgstr[0] ""\nmsgstr[1] ""\n' % json.dumps(many, ensure_ascii=False))
            else:
                print('msgstr ""\n')


if __name__ == "__main__":
    main()
