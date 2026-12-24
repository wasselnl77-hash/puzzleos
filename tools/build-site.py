#!/usr/bin/env python3
"""Build the website from site/ (home and download page) and docs/manual/ (the handbook): plain HTML, no JavaScript.
  tools/build-site.py OUTDIR        SPDX-License-Identifier: Apache-2.0
Understands only the Markdown subset of docs/manual/STYLE.md and stops on links that lead nowhere."""
import html
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAN, PRY, SITE = (os.path.join(ROOT, *p) for p in (("docs", "manual"), ("system_files", "usr", "share", "doc", "pry"), ("site",)))
REPO = "https://github.com/wasselnl77-hash/puzzleos"
errors = []


def anchor(text):
    text = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", text)
    return re.sub(r"[^a-z0-9 -]", "", text.lower()).strip().replace(" ", "-")


def inline(text, page):
    codes = []

    def keep(m):
        codes.append("<code>%s</code>" % html.escape(m.group(1), quote=False))
        return "\0%d\0" % (len(codes) - 1)

    def link(m):
        label, url = m.group(1), m.group(2)
        if not re.match(r"https?://|mailto:", url):
            target, _, frag = url.partition("#")
            page.links.append((target or page.name, frag))
            target = re.sub(r"^(\.\./)+system_files/usr/share/doc/pry/", "", target)
            url = (re.sub(r"\.md$", ".html", target) if target else "") + ("#" + frag if frag else "")
        return '<a href="%s">%s</a>' % (html.escape(url), label)

    text = re.sub(r"``? ?(.+?) ?``?", keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    text = re.sub(r"&lt;(https?://[^\s<>]+?)&gt;", r'<a href="\1">\1</a>', text)
    text = re.sub(r"(?<![\w\">=/])(https?://[^\s<>)]+[^\s<>).,;:])", r'<a href="\1">\1</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"\0(\d+)\0", lambda m: codes[int(m.group(1))], text)


class Page:
    def __init__(self, name, text):
        self.name, self.links, self.anchors, self.heads, self.title = name, [], set(), [], name
        self.body = self.render(text)

    def item(self, lines):
        """One list item: its text, then whatever is indented below it."""
        first = []
        while lines and lines[0].strip() and not re.match(r"(-|\d+\.) |```|\|", lines[0]):
            first.append(lines.pop(0))
        rest = "\n".join(lines).strip("\n")
        return inline(" ".join(first), self) + ("\n" + self.render(rest) if rest else "")

    def render(self, text):
        out, L, i = [], text.split("\n"), 0
        while i < len(L):
            line = L[i]
            if not line.strip():
                i += 1
            elif line.startswith("```"):
                j = i + 1
                while j < len(L) and not L[j].startswith("```"):
                    j += 1
                out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(L[i + 1:j]), quote=False))
                i = j + 1
            elif re.match(r"#{1,4} ", line):
                n, t = len(line) - len(line.lstrip("#")), line.lstrip("# ").strip()
                a = anchor(t)
                self.anchors.add(a)
                if n == 1:
                    self.title = re.sub(r"[`*]", "", t)
                elif n == 2:
                    self.heads.append((a, inline(t, self)))
                out.append('<h%d id="%s">%s</h%d>' % (n, a, inline(t, self), n))
                i += 1
            elif line.startswith("|"):
                rows = []
                while i < len(L) and L[i].startswith("|"):
                    cells = re.split(r"(?<!\\)\|", L[i].strip().strip("|") if not L[i].rstrip().endswith("\\|") else L[i].strip()[1:])
                    rows.append([c.strip().replace("\\|", "|") for c in cells])
                    i += 1
                head = len(rows) > 1 and all(re.fullmatch(r":?-+:?", c) for c in rows[1])
                h = ""
                if head and any(rows[0]):
                    h = "<thead><tr>%s</tr></thead>" % "".join("<th>%s</th>" % inline(c, self) for c in rows[0])
                body = "".join("<tr>%s</tr>\n" % "".join("<td>%s</td>" % inline(c, self) for c in r) for r in (rows[2:] if head else rows))
                out.append('<div class="table"><table>%s<tbody>\n%s</tbody></table></div>' % (h, body))
            elif line.startswith(">"):
                q = []
                while i < len(L) and L[i].startswith(">"):
                    q.append(L[i][1:].removeprefix(" "))
                    i += 1
                out.append('<div class="warn">%s</div>' % self.render("\n".join(q)))
            elif re.match(r"(-|\d+\.) ", line):
                tag = "ul" if line[0] == "-" else "ol"
                pat = r"- " if tag == "ul" else r"\d+\. "
                start = re.match(r"\d+", line)
                items = []
                while i < len(L) and re.match(pat, L[i]):
                    w = len(re.match(pat, L[i]).group())
                    it = [L[i][w:]]
                    i += 1
                    while i < len(L) and (L[i].startswith(" ") or (not L[i].strip() and i + 1 < len(L) and L[i + 1].startswith("  "))):
                        k = min(w, len(L[i]) - len(L[i].lstrip(" ")))
                        it.append(L[i][k:])
                        i += 1
                    items.append("<li>%s</li>" % self.item(it))
                    if i + 1 < len(L) and not L[i].strip() and re.match(pat, L[i + 1]):
                        i += 1
                s = ' start="%s"' % start.group() if start and start.group() != "1" else ""
                out.append("<%s%s>\n%s\n</%s>" % (tag, s, "\n".join(items), tag))
            elif re.match(r"!\[([^\]]*)\]\(([^)]+)\)$", line):
                alt, src = re.match(r"!\[([^\]]*)\]\(([^)]+)\)$", line).groups()
                if not os.path.exists(os.path.join(SITE, "img", os.path.basename(src))):
                    errors.append("%s: no image %s" % (self.name, src))
                out.append('<figure><img src="../img/%s" alt="%s" loading="lazy"><figcaption>%s</figcaption></figure>'
                           % (os.path.basename(src), html.escape(alt), html.escape(alt)))
                i += 1
            else:
                para = []
                while i < len(L) and L[i].strip() and not re.match(r"```|#{1,4} |\||>|(-|\d+\.) ", L[i]):
                    para.append(L[i].strip())
                    i += 1
                out.append("<p>%s</p>" % inline(" ".join(para), self))
        return "\n".join(out)


def frame(title, body, depth=0, here="", desc=""):
    up = "../" * depth
    nav = "".join('<a href="%s"%s>%s</a>\n' % (up + u, ' aria-current="page"' if u == here else "", t) for u, t in
                  (("index.html", "Home"), ("docs/features.html", "Features"), ("download.html", "Download"), ("docs/index.html", "Handbook")))
    t = open(os.path.join(SITE, "template.html")).read()
    for k, v in (("TITLE", html.escape(title)), ("DESC", html.escape(desc or title)), ("NAV", nav), ("UP", up), ("BODY", body)):
        t = t.replace("{{%s}}" % k, v)
    return t


def main(out):
    sections, order = [], []
    for l in open(os.path.join(MAN, "pages.txt")):
        l = l.strip()
        if l.startswith("## "):
            sections.append((l[3:], []))
        elif l and not l.startswith("#"):
            f, t = l.split("|", 1)
            sections[-1][1].append((f, t))
            order.append((f, t))
    pages = {f: Page(f, open(os.path.join(MAN, f)).read()) for f, _ in order}
    codes = sorted(f for f in os.listdir(PRY) if f.startswith("pry") and f not in pages)
    for f in codes:
        pages[f] = Page(f, open(os.path.join(PRY, f)).read())
    for p in pages.values():
        for target, frag in p.links:
            q = pages.get(os.path.basename(target))
            if q is None:
                errors.append("%s: link to unknown page %s" % (p.name, target))
            elif frag and frag not in q.anchors:
                errors.append("%s: no anchor #%s in %s" % (p.name, frag, target))
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "docs"))
    w = lambda path, text: open(os.path.join(out, path), "w").write(text)
    for f, p in pages.items():
        toc = ""
        if len(p.heads) > 3:
            toc = '<details class="toc"><summary>On this page</summary><ul>%s</ul></details>' % "".join(
                '<li><a href="#%s">%s</a></li>' % (a, re.sub(r"</?a[^>]*>", "", t)) for a, t in p.heads)
        body = p.body.replace("</h1>", "</h1>" + toc, 1)
        names = [x for x, _ in order]
        foot = ""
        if f in names:
            n = names.index(f)
            foot = "".join('<a class="%s" href="%s">%s%s</a>' % (c, order[k][0].replace(".md", ".html"), lab, html.escape(order[k][1]))
                           for c, k, lab in (("prev", n - 1, "&larr; "), ("next", n + 1, "")) if 0 <= k < len(order))
            src = "docs/manual/" + f
        else:
            foot, src = '<a class="prev" href="pry.html">&larr; pry</a>', "tools/gen-pry-docs.py"
        body += '\n<nav class="pager" aria-label="Pages">%s</nav>\n<p class="src"><a href="%s/blob/main/%s">Source of this page</a></p>' % (foot, REPO, src)
        w("docs/" + f.replace(".md", ".html"), frame(p.title + " - PuzzleOS", body, 1, "docs/" + f.replace(".md", ".html")))
    idx = "<h1>The PuzzleOS handbook</h1>\n<p>Everything about PuzzleOS 0.4, from the first download to building your own version. " \
          "New here? Read the first section from top to bottom.</p>\n"
    for name, items in sections:
        idx += '<h2 id="%s">%s</h2>\n<ul>%s</ul>\n' % (anchor(name), html.escape(name), "".join(
            '<li><a href="%s">%s</a></li>\n' % (f.replace(".md", ".html"), html.escape(t)) for f, t in items))
    idx += "<h2>pry, code by code</h2>\n<p>Every message pry can print has its own page, the same as its man page.</p>\n<ul class=\"codes\">%s</ul>\n" % "".join(
        '<li><a href="%s">%s</a></li>\n' % (f.replace(".md", ".html"), html.escape(f[:-3].replace("pry-", ""))) for f in codes)
    w("docs/index.html", frame("The PuzzleOS handbook", idx, 1, "docs/index.html"))
    for f in sorted(os.listdir(SITE)):
        if f.endswith(".html") and f != "template.html":
            t = open(os.path.join(SITE, f)).read()
            title, body = re.match(r"<!-- (.*?) -->\n(.*)", t, re.S).groups()
            for u in re.findall(r'(?:href|src)="(?!https?:|#)([^"#]+)', body):
                tgt = u.replace(".html", ".md").replace("docs/", "") if u.startswith("docs/") else u
                if not (tgt in pages or u == "docs/index.html" or os.path.exists(os.path.join(SITE, u))):
                    errors.append("%s: broken %s" % (f, u))
            w(f, frame(title, body, 0, f))
        elif f not in ("template.html",) and not f.endswith(".html"):
            s = os.path.join(SITE, f)
            (shutil.copytree if os.path.isdir(s) else shutil.copy)(s, os.path.join(out, f))
    w(".nojekyll", "")
    for r, _, fs in os.walk(out):
        for f in fs:
            if f.endswith(".html") and re.search(r"<script|javascript:|\son\w+=\"", open(os.path.join(r, f)).read()):
                errors.append(f + ": contains JavaScript")
    print("%d pages, %d words in the handbook" % (len(pages) + 3, sum(len(re.sub(r"<[^>]+>", " ", p.body).split()) for n, p in pages.items())))
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else print(__doc__) or 64)
