"""Text screens in the purple look of the installer (curses). Arrow keys + Enter, Esc = back. Made for 80x25, ASCII only.
This is a copy of the generic part of console_files/usr/lib/puzzle/puzzlelib/tui.py (that one lives only on the installer ISO)."""
import curses
import time

from .l10n import N_, tr


class Back(Exception):
    pass


class UI:
    def __init__(self, scr, head=N_("PuzzleOS puzzles")):
        self.scr = scr
        self.head = head
        curses.curs_set(0)
        self.color = False
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
                bg = -1
            except curses.error:
                bg = curses.COLOR_BLACK
            curses.init_pair(1, curses.COLOR_MAGENTA, bg)
            curses.init_pair(2, curses.COLOR_WHITE, curses.COLOR_MAGENTA)
            curses.init_pair(3, curses.COLOR_RED, bg)
            self.color = True
        self.scr.keypad(True)
        self.step_text = ""

    def attr(self, kind):
        if kind == "title":
            return curses.color_pair(1) | curses.A_BOLD if self.color else curses.A_BOLD
        if kind == "sel":
            return curses.color_pair(2) if self.color else curses.A_REVERSE
        if kind == "warn":
            return curses.color_pair(3) | curses.A_BOLD if self.color else curses.A_BOLD
        return curses.A_NORMAL

    def frame(self, title, footer):
        self.scr.erase()
        rows, cols = self.scr.getmaxyx()
        w = min(cols - 2, 76)
        h = min(rows - 2, 22)
        y0, x0 = max((rows - h) // 2 - 1, 0), (cols - w) // 2
        win = self.scr.derwin(h, w, y0, x0)
        win.border()
        head = " %s%s " % (tr(self.head), ("   " + self.step_text) if self.step_text else "")
        self.scr.addstr(y0, x0 + 2, head[:w - 4], self.attr("title"))
        win.addstr(2, 3, title[:w - 6], self.attr("title"))
        self.scr.addstr(min(y0 + h, rows - 1), max(x0, 0), tr(footer)[:cols - x0 - 1])
        return win, h, w

    def key(self):
        while True:
            k = self.scr.getch()
            if k == curses.KEY_RESIZE or k != -1:
                return k

    @staticmethod
    def wrap(text, width):
        out = []
        for para in text.split("\n"):
            line = ""
            for word in (w[i:i + width] for w in para.split(" ") for i in range(0, max(1, len(w)), width)):
                if len(line) + len(word) + (1 if line else 0) > width:
                    out.append(line)
                    line = word
                else:
                    line = (line + " " + word) if line else word
            out.append(line)
        return out

    def menu(self, title, items, text="", selected=0, footer=N_("Up/Down: choose   Enter: select   Esc: back"), back=True, hotkeys=""):
        top = 0
        while True:
            win, h, w = self.frame(title, footer)
            body = self.wrap(text, w - 8) if text else []
            for i, line in enumerate(body[:10]):
                win.addstr(4 + i, 3, line)
            y = 4 + min(len(body), 10) + (1 if body else 0)
            room = h - y - 2
            selected = max(0, min(selected, len(items) - 1))
            if selected < top:
                top = selected
            if selected >= top + room:
                top = selected - room + 1
            for i in range(top, min(len(items), top + room)):
                win.addstr(y + i - top, 3, ("> " if i == selected else "  ") + items[i][:w - 8].ljust(w - 8),
                           self.attr("sel") if i == selected else curses.A_NORMAL)
            if len(items) > room:
                win.addstr(h - 2, w - 12, "(%d/%d)" % (selected + 1, len(items)))
            self.scr.refresh()
            k = self.key()
            if k in (curses.KEY_UP, ord("k")) and selected > 0:
                selected -= 1
            elif k in (curses.KEY_DOWN, ord("j")) and selected < len(items) - 1:
                selected += 1
            elif k == curses.KEY_PPAGE:
                selected = max(0, selected - room)
            elif k == curses.KEY_NPAGE:
                selected = min(len(items) - 1, selected + room)
            elif k == curses.KEY_HOME:
                selected = 0
            elif k == curses.KEY_END:
                selected = len(items) - 1
            elif k in (10, 13, curses.KEY_ENTER):
                return selected
            elif k == 27:
                if back:
                    raise Back()
            elif 32 < k < 127 and chr(k) in hotkeys:
                return -ord(chr(k))

    def checks(self, title, items, chosen, text="", footer=N_("Up/Down: move   Space: tick   Enter: continue   Esc: back")):
        """items: list of labels; chosen: set of indexes. Returns the set."""
        chosen, cur, top = set(chosen), 0, 0
        while True:
            win, h, w = self.frame(title, footer)
            body = self.wrap(text, w - 8) if text else []
            for i, line in enumerate(body[:6]):
                win.addstr(4 + i, 3, line)
            y = 4 + min(len(body), 6) + (1 if body else 0)
            room = h - y - 2
            if cur < top:
                top = cur
            if cur >= top + room:
                top = cur - room + 1
            for i in range(top, min(len(items), top + room)):
                label = ("[x] " if i in chosen else "[ ] ") + items[i]
                win.addstr(y + i - top, 3, ("> " if i == cur else "  ") + label[:w - 8].ljust(w - 8),
                           self.attr("sel") if i == cur else curses.A_NORMAL)
            if len(items) > room:
                win.addstr(h - 2, w - 12, "(%d/%d)" % (cur + 1, len(items)))
            self.scr.refresh()
            k = self.key()
            if k in (curses.KEY_UP, ord("k")) and cur > 0:
                cur -= 1
            elif k in (curses.KEY_DOWN, ord("j")) and cur < len(items) - 1:
                cur += 1
            elif k == ord(" ") and items:
                chosen ^= {cur}
            elif k in (10, 13, curses.KEY_ENTER):
                return chosen
            elif k == 27:
                raise Back()

    def text(self, title, prompt, default="", error="", footer=N_("Enter: continue   Esc: back")):
        buf = default
        while True:
            win, h, w = self.frame(title, footer)
            for i, line in enumerate(self.wrap(prompt, w - 8)[:h - 11]):
                win.addstr(4 + i, 3, line)
            yy = h - 6
            win.addstr(yy, 3, "> " + buf[-(w - 10):] + "_")
            if error:
                win.addstr(yy + 2, 3, error[:w - 6], self.attr("warn"))
            self.scr.refresh()
            k = self.key()
            if k in (10, 13, curses.KEY_ENTER):
                return buf
            if k == 27:
                raise Back()
            if k in (curses.KEY_BACKSPACE, 127, 8):
                buf = buf[:-1]
            elif k == 21:
                buf = ""
            elif 32 <= k < 127:
                buf += chr(k)
                error = ""

    def validated(self, title, prompt, check, default=""):
        err, val = "", default
        while True:
            val = self.text(title, prompt, val, err)
            try:
                return check(val)
            except ValueError as e:
                err = str(e)

    def message(self, title, text, footer=N_("Enter: continue"), back=False, warn=False):
        win, h, w = self.frame(title, tr(footer) + ("   " + tr("Esc: back") if back else ""))
        for i, line in enumerate(self.wrap(text, w - 8)[:h - 7]):
            win.addstr(4 + i, 3, line, self.attr("warn") if warn else curses.A_NORMAL)
        self.scr.refresh()
        while True:
            k = self.key()
            if k in (10, 13, curses.KEY_ENTER):
                return
            if k == 27 and back:
                raise Back()

    def pager(self, title, lines, footer=N_("Up/Down, PgUp/PgDn: read   Enter: more, at the end continue   Esc: back")):
        """lines: already wrapped to 70 columns. Returns None only after the last line was on the screen."""
        top = 0
        while True:
            win, h, w = self.frame(title, footer)
            shown = [l[i:i + w - 6] for l in lines for i in range(0, max(1, len(l)), w - 6)]
            room = h - 6
            end = max(0, len(shown) - room)
            top = max(0, min(top, end))
            for i, line in enumerate(shown[top:top + room]):
                win.addstr(4 + i, 3, line)
            if end:
                win.addstr(h - 2, w - 22, tr("(%d-%d of %d)") % (top + 1, min(top + room, len(shown)), len(shown)))
            self.scr.refresh()
            k = self.key()
            if k in (curses.KEY_UP, ord("k")):
                top -= 1
            elif k in (curses.KEY_DOWN, ord("j")):
                top += 1
            elif k == curses.KEY_PPAGE:
                top -= room
            elif k in (curses.KEY_NPAGE, ord(" ")):
                top += room
            elif k in (10, 13, curses.KEY_ENTER):
                if top >= end:
                    return
                top += room
            elif k == 27:
                raise Back()

    def progress(self, title, poll, footer=N_("Esc: stop watching (it goes on by itself)")):
        """poll() -> (stage, fraction, line, finished). Returns True when finished, False if the person left."""
        self.scr.timeout(200)
        spin, n = "|/-\\", 0
        try:
            while True:
                stage, frac, line, done = poll()
                win, h, w = self.frame(title, footer)
                win.addstr(4, 3, stage[:w - 6])
                bar = w - 14
                filled = int(bar * frac)
                win.addstr(6, 3, "[" + "#" * filled + "." * (bar - filled) + "] %3d%%" % int(frac * 100))
                win.addstr(8, 3, (spin[n % 4] + " " + line)[:w - 6])
                self.scr.refresh()
                if done:
                    return True
                n += 1
                if self.scr.getch() == 27:
                    return False
        finally:
            self.scr.timeout(-1)
