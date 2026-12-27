"""Long lines on a terminal break between words. Pipes, logs and files get the text as it is."""
import os
import re

# quoted commands, sudo and puzzle commands stay on one line
WHOLE = re.compile(r"`[^`\n]*`|(?<!\w)'[^'\n]*'(?!\w)|"
                   r"sudo (?:pz(?:add|rm|keep|drop) [\w-]+|[\w-]+(?: --?[\w-]+(?: [\w./]+)?)*)|"
                   r"puzzle (?:updates(?: (?:auto|notice) (?:on|off)| install| news)?|install(?: base| manual)?|wifi)")


def width(stream):
    try:
        if not stream.isatty():
            return 0
    except (AttributeError, ValueError, OSError):
        return 0
    try:
        return os.get_terminal_size(stream.fileno()).columns or 80
    except (AttributeError, ValueError, OSError):
        return 80


def _line(line, cols, command):
    line_end = line[len(line.rstrip()):]
    line = line.rstrip()
    # "  | " and "   | " show a file as it is
    if len(line) <= cols or line.lstrip().startswith("| "):
        return line + line_end
    lead = len(line) - len(line.lstrip())
    column = re.match(r"(\s*\S.*?\S {2,})(?=\S)", line)
    if line.startswith("   = note: "):
        hang = 11
    elif column and len(column.group(1)) <= cols // 2 and not command:
        hang = len(column.group(1))
    else:
        hang = lead + 2 if lead else 0
    room = cols - 2 if command else cols
    kept = [m.span() for m in WHOLE.finditer(line)]
    words, start = [], lead
    for gap in re.finditer(r" +", line[lead:]):
        a, b = gap.start() + lead, gap.end() + lead
        if not any(x < a < y for x, y in kept):
            words.append((line[start:a], line[a:b]))
            start = b
    words.append((line[start:], ""))
    out, cur, space = [], line[:lead], ""
    for word, after in words:
        if cur.strip() and len(cur + space + word) > room:
            out.append(cur + (" \\" if command else ""))
            cur, space = " " * hang, ""
        cur += space + word
        space = after
    out.append(cur)
    return "\n".join(out) + line_end


def fit(text, stream, command=False):
    """command: a shell command to copy or type, broken with a backslash at the end of the line."""
    cols = width(stream)
    if not cols or text.startswith("{"):
        return text
    return "\n".join(_line(line, cols, command) for line in text.split("\n"))
