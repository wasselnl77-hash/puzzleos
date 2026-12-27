"""Translations of PuzzleOS programs: gettext, one catalog per language (usr/share/puzzleos/po/LANG.po), English
whenever something is missing or broken. SPDX-License-Identifier: Apache-2.0

  python3 pzl10n.py build [ROOT]   compile the catalogs below ROOT and add their lines to menu entries and the like"""
import ast
import gettext
import json
import os
import re
import struct
import sys

DOMAIN = "puzzleos"
CATALOGS = "usr/share/puzzleos/locale"
KDE_DOMAINS = ("plasma_applet_org.puzzleos.quicksettings", "plasma_applet_org.puzzleos.dav",
               "plasma_wallpaper_org.puzzleos.facets.animated")
DESKTOP_FILES = ("usr/share/applications/put.desktop", "usr/share/applications/puzzle-help.desktop",
                 "usr/share/applications/keep-awake.desktop", "usr/share/applications/org.puzzleos.unstick.desktop",
                 "usr/share/kio/servicemenus/put.desktop", "usr/share/kio/servicemenus/put-folder.desktop",
                 "usr/share/puzzle-welcome/entries/org.puzzleos.welcome.desktop",
                 "usr/share/puzzle-welcome/entries/org.puzzleos.welcome-autostart.desktop",
                 "usr/share/applications/org.puzzleos.winopen.desktop",
                 "usr/share/puzzle-updates/org.puzzleos.updates.desktop")
POLICY_FILES = ("usr/share/polkit-1/actions/org.puzzleos.put.policy",
                "usr/share/polkit-1/actions/org.puzzleos.unstick.policy")
JSON_FILES = ("usr/share/plasma/plasmoids/org.puzzleos.quicksettings/metadata.json",
              "usr/share/plasma/wallpapers/org.puzzleos.facets.animated/metadata.json")
PLACEHOLDER = re.compile(r"%(?:\([a-z]+\))?[-+0-9.*]*[a-zA-Z%]|%[0-9]")


def N_(text):
    """Marks a text for the catalog; translated later with tr()."""
    return text


def locale_dir():
    d = os.environ.get("PUZZLEOS_LOCALE_DIR")
    if d and os.geteuid() != 0 and "PKEXEC_UID" not in os.environ:
        return d  # tests only; never honoured for root
    here = os.path.dirname(os.path.realpath(__file__))
    return os.path.normpath(os.path.join(here, "../../share/puzzleos/locale"))


def wanted(env=None):
    """The person's languages, best first. Empty means English (also for LANG=C)."""
    env = os.environ if env is None else env
    loc = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or "C"
    if loc.split(".")[0] in ("C", "POSIX"):
        return []
    out = []
    for name in [x for x in env.get("LANGUAGE", "").split(":") if x] + [loc]:
        if re.split("[_.@]", name)[0] in ("en", "C", "POSIX"):
            break
        out.append(name)
    return out


_catalog, _code = gettext.NullTranslations(), "en"


def use(language=None):
    """Switch to a language (for example "de_DE.UTF-8"); None: the one of the environment."""
    global _catalog, _code
    names = wanted() if language is None else wanted({"LANG": language})
    _catalog, _code = gettext.NullTranslations(), "en"
    for name in names:
        try:
            found = gettext.translation(DOMAIN, locale_dir(), [name])
        except Exception:  # no catalog, or a broken one
            continue
        _catalog, _code = found, re.split("[_.@]", name)[0]
        return


def lang():
    """The language in use: "de", or "en" when nothing else is."""
    return _code


def _fitting(source, found):
    """A translation with other placeholders than the English text would break the program."""
    return found if sorted(PLACEHOLDER.findall(found)) == sorted(PLACEHOLDER.findall(source)) else source


def tr(text):
    try:
        return _fitting(text, _catalog.gettext(text))
    except Exception:
        return text


def trd(text):
    """A date or time format: its translation has other % letters on purpose, so no placeholder check."""
    try:
        return _catalog.gettext(text) or text
    except Exception:
        return text


def num(x):
    """A number with one digit after the comma, or the point."""
    text = "%.1f" % x
    return text.replace(".", ",") if _code == "de" else text


def trn(one, many, n):
    english = one if n == 1 else many
    try:
        return _fitting(english, _catalog.ngettext(one, many, n))
    except Exception:
        return english


use()


# ---- the build step (no msgfmt needed) --------------------------------------------------------------------------
def read_po(path):
    """{msgid: msgstr}; plural entries: {"one\\0many": "form0\\0form1"}. Fuzzy and empty entries are left out."""
    entries, cur, key, fuzzy = {}, {}, None, False

    def done():
        nonlocal cur, key, fuzzy
        if "msgid" not in cur:
            return
        forms = [cur[k] for k in sorted(cur) if k.startswith("msgstr")]
        if not forms:
            raise ValueError("%s: msgid without msgstr: %r" % (path, cur["msgid"]))
        source = cur["msgid"] + ("\0" + cur["msgid_plural"] if "msgid_plural" in cur else "")
        if source in entries:
            raise ValueError("%s: twice: %r" % (path, source))
        if all(forms) and not (fuzzy and source):
            entries[source] = "\0".join(forms)
        cur, key, fuzzy = {}, None, False

    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            translated = any(k.startswith("msgstr") for k in cur)
            if not line or line.startswith("#"):
                if translated:
                    done()
                fuzzy = fuzzy or (line.startswith("#,") and "fuzzy" in line)
                continue
            m = re.match(r'(msgid_plural|msgid|msgstr(?:\[[0-9]\])?)?\s*(".*")$', line)
            if not m:
                raise ValueError("%s:%d: not a .po line" % (path, n))
            word, text = m.group(1), ast.literal_eval(m.group(2))
            if word == "msgid" and translated:
                done()
            if word:
                key, cur[word] = word, text
            elif key:
                cur[key] += text
            else:
                raise ValueError("%s:%d: text without msgid" % (path, n))
    done()
    return entries


def mo_bytes(entries):
    keys = sorted(entries)
    ids = [k.encode() for k in keys]
    strs = [entries[k].encode() for k in keys]
    n = len(keys)
    offset = 28 + 16 * n
    tables, blob = [], b""
    for part in (ids, strs):
        for s in part:
            tables.append(struct.pack("<II", len(s), offset + len(blob)))
            blob += s + b"\0"
    return struct.pack("<7I", 0x950412DE, 0, n, 28, 28 + 8 * n, 0, offset) + b"".join(tables) + blob


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _catalogs(root):
    folder = os.path.join(root, "usr/share/puzzleos/po")
    return {n[:-3]: read_po(os.path.join(folder, n)) for n in sorted(os.listdir(folder)) if n.endswith(".po")}


def _edit(root, name, change):
    path = os.path.join(root, name)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
        new = change(old)
        if new != old:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)


def _desktop(text, catalogs):
    lines = [x for x in text.split("\n") if not re.match(r"(Name|GenericName|Comment|Keywords)\[", x)]
    out = []
    for line in lines:
        out.append(line)
        key, eq, value = line.partition("=")
        if eq and key in ("Name", "GenericName", "Comment", "Keywords"):
            out += ["%s[%s]=%s" % (key, code, c[value]) for code, c in catalogs.items() if value in c]
    return "\n".join(out)


def _policy(text, catalogs):
    text = re.sub(r'\n[ \t]*<(description|message) xml:lang="[^"]*">[^<]*</\1>', "", text)

    def add(m):
        indent, tag, value = m.groups()
        more = "".join('\n%s<%s xml:lang="%s">%s</%s>' % (
            indent, tag, code, c[value].replace("&", "&amp;").replace("<", "&lt;"), tag)
            for code, c in catalogs.items() if value in c)
        return m.group(0) + more
    return re.sub(r"(?m)^([ \t]*)<(description|message)>([^<]*)</\2>", add, text)


def _metadata(text, catalogs):
    data = json.loads(text)
    plugin = data["KPlugin"]
    for key in ("Name", "Description"):
        for code, c in catalogs.items():
            if plugin.get(key) in c:
                plugin["%s[%s]" % (key, code)] = c[plugin[key]]
    return json.dumps(data, indent=4, ensure_ascii=False) + "\n"


def build(root="/", kde=True):
    catalogs = _catalogs(root)
    for code, entries in catalogs.items():
        data = mo_bytes(entries)
        _write(os.path.join(root, CATALOGS, code, "LC_MESSAGES", DOMAIN + ".mo"), data)
        for domain in KDE_DOMAINS if kde else ():
            _write(os.path.join(root, "usr/share/locale", code, "LC_MESSAGES", domain + ".mo"), data)
    for names, change in ((DESKTOP_FILES, _desktop), (POLICY_FILES, _policy), (JSON_FILES, _metadata)):
        for name in names:
            _edit(root, name, lambda text: change(text, catalogs))
    return sorted(catalogs)


if __name__ == "__main__":
    if sys.argv[1:2] != ["build"] or len(sys.argv) > 3:
        sys.exit("usage: python3 pzl10n.py build [ROOT]")
    print("pzl10n: " + " ".join(build(*sys.argv[2:])))
