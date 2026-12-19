# Rules for the handbook

- **True first.** Every command, path, default, number and menu name is checked against the code in this repository or
  a running system before it is written. What nobody has tested says so ("not tested yet"). What does not exist is not
  described as if it did. No promises, no dates.
- **Plain words.** Short sentences, active voice, "you". Explain a technical word the first time or link the glossary.
  No hype ("powerful", "seamless", "blazing"), no filler, no jokes in instructions, no emoji, no em dashes.
- **One page, one job.** "Start here" and "Everyday use" say what to do, step by step, and what you should see.
  "Understanding it" explains why. "Reference" is complete and dry: every option, every exit code, every file.
- **Show the result.** After a command, show its real output (shortened with "...") when that helps. Never invent
  output.
- **Say the risk before the step**, not after it: what can be lost, whether it can be undone, and how.
- **Code blocks** hold only what the reader types, or only output, never both. `sudo` is written where it is needed.
- **No personal data**: the example user is `anna`, the example computer `puzzlebox`. No names, addresses or serial
  numbers.
- **Markdown subset** (tools/build-site.py understands exactly this): `#` title once, `##`/`###` headings, paragraphs,
  `-` and `1.` lists (nested by 2 or 3 spaces), pipe tables, fenced code blocks, `code`, **bold**, *italic*,
  [links](page.md#anchor), images `![alt](img/name.png)`, and `> **Careful:** ...` for warnings. No HTML. Anchors are
  the heading in lower case, spaces to dashes, everything but letters, digits and dashes removed.
- Lines at most 120 characters, except table rows and links. Link to other pages by file name. Start each page with one or two sentences saying
  what it is for.
