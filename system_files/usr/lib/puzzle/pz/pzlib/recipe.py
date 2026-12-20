"""The recipe: plain text, one choice per line, data only. A recipe is never code and never reaches a shell.

    recipe 1
    desktop tiny
    shell zsh
    piece gaming
    option dev editor helix        (only options a piece declares)
    package htop                   (a Fedora package name)
    flatpak org.gimp.GIMP          (a Flathub application id)

Strict on purpose: printable ASCII and LF only (no tabs, no CR, no NUL, no look-alike letters), one space between
words, known keys, every name checked against a pattern, no duplicates. Comments: '#' at the start of a line.
"""
import hashlib

from . import consts as C
from .errors import RecipeError

KEYS = ("recipe", "desktop", "shell", "piece", "option", "package", "flatpak")


class Recipe:
    def __init__(self, desktop=None, shell=None, pieces=(), options=None, header=(), packages=(), flatpaks=()):
        self.desktop = desktop
        self.shell = shell
        self.pieces = sorted(set(pieces))
        self.options = dict(options or {})     # (piece, key) -> value
        self.packages = sorted(set(packages))
        self.flatpaks = sorted(set(flatpaks))
        self.header = list(header)             # comment lines before 'recipe 1' survive a rewrite
        self.line_of = {}                      # name -> line number, for error messages (not part of equality)

    def key(self):
        return (self.desktop, self.shell, tuple(self.pieces), tuple(sorted(self.options.items())), tuple(self.packages),
                tuple(self.flatpaks))

    def __eq__(self, o):
        return isinstance(o, Recipe) and self.key() == o.key()

    def to_data(self):
        return {"desktop": self.desktop, "shell": self.shell, "pieces": list(self.pieces),
                "options": ["%s %s %s" % (p, k, v) for (p, k), v in sorted(self.options.items())],
                "packages": list(self.packages), "flatpaks": list(self.flatpaks)}


def _check_text(text):
    if len(text.encode("utf-8", "surrogateescape")) > C.MAX_RECIPE_BYTES:
        raise RecipeError("the file is larger than %d bytes" % C.MAX_RECIPE_BYTES)
    if text and not text.endswith("\n"):
        raise RecipeError("the last line has no line break")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) > C.MAX_RECIPE_LINES:
        raise RecipeError("more than %d lines" % C.MAX_RECIPE_LINES)
    for n, line in enumerate(lines, 1):
        for ch in line:
            o = ord(ch)
            if ch == "\r":
                raise RecipeError("a carriage return (Windows line ending); use plain line breaks", n)
            if ch == "\t":
                raise RecipeError("a tab; use single spaces", n)
            if o < 0x20 or o == 0x7F:
                raise RecipeError("a control character (code %d)" % o, n)
            if o > 0x7E:
                raise RecipeError("a character that is not plain ASCII (U+%04X); recipes use only a-z, 0-9, - and spaces" % o, n)
    return lines


def parse(data):
    """data: bytes or str. Returns a Recipe or raises RecipeError with the line number."""
    if isinstance(data, bytes):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise RecipeError("the file is not valid text (UTF-8)")
    else:
        text = data
    if "\x00" in text:
        raise RecipeError("the file contains a NUL byte")
    lines = _check_text(text)
    r = Recipe()
    seen_version = False
    pieces, options, packages, flatpaks = [], {}, [], []
    for n, line in enumerate(lines, 1):
        if line.strip() == "":
            continue
        if line.startswith("#"):
            if not seen_version:
                r.header.append(line)
            continue
        if line != line.strip() or "  " in line:
            raise RecipeError("extra spaces; write one space between words and none at the ends", n)
        w = line.split(" ")
        key = w[0]
        if key not in KEYS:
            raise RecipeError("unknown key '%s'; known keys: %s" % (key[:40], ", ".join(KEYS)), n)
        if key == "recipe":
            if seen_version:
                raise RecipeError("'recipe' appears twice", n)
            if len(w) != 2 or w[1] != str(C.RECIPE_VERSION):
                raise RecipeError("only 'recipe %d' is known" % C.RECIPE_VERSION, n)
            seen_version = True
            continue
        if not seen_version:
            raise RecipeError("the first line must be 'recipe %d'" % C.RECIPE_VERSION, n)
        if key in ("package", "flatpak"):
            if len(w) != 2:
                raise RecipeError("'%s' takes exactly one name" % key, n)
            rx, what, lst = (C.RE_PACKAGE, "Fedora package name", packages) if key == "package" else (C.RE_FLATPAK, "Flathub application id", flatpaks)
            if not rx.fullmatch(w[1]):
                raise RecipeError("'%s' is not a valid %s (names only: letters, digits and . _ + - ; no options, paths, URLs or *)"
                                  % (w[1][:40], what), n)
            if w[1] in lst:
                raise RecipeError("%s '%s' is listed twice" % (key, w[1]), n)
            lst.append(w[1])
            continue
        if key in ("desktop", "shell", "piece"):
            if len(w) != 2:
                raise RecipeError("'%s' takes exactly one name" % key, n)
            name = w[1]
            if not C.RE_NAME.fullmatch(name):
                raise RecipeError("'%s' is not a valid piece name (a-z, 0-9 and -, starting with a letter)" % name[:40], n)
            if key == "piece":
                if name in pieces:
                    raise RecipeError("piece '%s' is listed twice" % name, n)
                pieces.append(name)
            else:
                if getattr(r, key) is not None:
                    raise RecipeError("'%s' is set twice; a system has exactly one" % key, n)
                setattr(r, key, name)
            r.line_of.setdefault(name, n)
        else:  # option
            if len(w) != 4:
                raise RecipeError("'option' takes a piece, a key and a value", n)
            _, p, k, v = w
            if not (C.RE_NAME.fullmatch(p) and C.RE_OPT_KEY.fullmatch(k) and C.RE_OPT_VALUE.fullmatch(v)):
                raise RecipeError("bad name, key or value in 'option'", n)
            if (p, k) in options:
                raise RecipeError("option %s %s is set twice" % (p, k), n)
            options[(p, k)] = v
            r.line_of.setdefault("option:%s:%s" % (p, k), n)
    if not seen_version:
        raise RecipeError("the first line must be 'recipe %d'" % C.RECIPE_VERSION)
    r.pieces = sorted(pieces)
    r.options = options
    r.packages, r.flatpaks = sorted(packages), sorted(flatpaks)
    return r


def dump(r):
    """Canonical text: same recipe, same bytes, whatever the order of the input was."""
    out = list(r.header)
    out.append("recipe %d" % C.RECIPE_VERSION)
    if r.desktop:
        out.append("desktop " + r.desktop)
    if r.shell:
        out.append("shell " + r.shell)
    out += ["piece " + p for p in sorted(r.pieces)]
    out += ["option %s %s %s" % (p, k, v) for (p, k), v in sorted(r.options.items())]
    out += ["package " + x for x in sorted(r.packages)]
    out += ["flatpak " + x for x in sorted(r.flatpaks)]
    return "\n".join(out) + "\n"


def digest(r):
    return hashlib.sha256(dump(Recipe(r.desktop, r.shell, r.pieces, r.options, (), r.packages, r.flatpaks)).encode()).hexdigest()
