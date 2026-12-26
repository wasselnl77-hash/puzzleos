# Contributing

This page says how to report a problem, how to send a change, which rules the code follows, how AI-written code is
treated here, and under which licence your work is used. Everything is in one public repository:
https://github.com/wasselnl77-hash/puzzleos

PuzzleOS is a small project, made by one person and an AI. There is no mailing list, no chat and no formal code of
conduct yet: issues and pull requests on GitHub are the whole of it. Be kind and be exact.

## Reporting a problem

Open an issue: https://github.com/wasselnl77-hash/puzzleos/issues

First look at [Known problems](known-problems.md) and [Troubleshooting](troubleshooting.md): your problem may be there.

A good report has:

1. **What you did**, step by step, so that someone else can do it again.
2. **What you expected**, and **what happened instead**. A photo of the screen is fine; a copy of the message is better.
3. **Which version:** the output of

   ```
   rpm-ostree status
   ```

   (the Version line and the Digest) and which channel you follow. See [Versions and channels](ref-versions.md).
4. **Your computer:** make and model, the graphics (AMD, Intel, NVIDIA), and whether it is a laptop. Many problems
   depend on hardware, and PuzzleOS has been tried on one laptop only.
5. **Logs, if you have them:** for a service, `journalctl -u NAME` or `journalctl --user -u NAME`; for the installer,
   `/var/log/puzzle-install.log` (copy it before you restart; the console ISO forgets it).

Before you post anything, **remove personal data**: your user name, the computer's name, addresses, serial numbers,
passwords, tokens and keys. Look through logs and screenshots. The examples in this handbook use the user `anna` and
the computer `puzzlebox` for that reason.

One problem per issue. If you are not sure it is a bug, report it anyway and say so.

### A security problem

There is no separate security address yet. If you find a way to get around the signature check, the read-only system
or the privileged parts (Put's helper, pry), open an issue that says only that you found something of that kind, with
no details, and wait to be told where to send them. Do not post a working exploit in public.

If you find that a private key or a password was published, say so at once in the same careful way.

## Sending a change

1. Fork the repository on GitHub and make a branch.
2. Change one thing. A small change that does one job is reviewed quickly.
3. Run the tests that apply (see [Testing](testing.md)) and the handbook check:

   ```
   python3 tests/docs/check-docs.py
   ```

4. Open a pull request. Say what it changes and why, how you tested it, and what you could **not** test. "Not tested on
   real hardware" is a useful sentence.

Before you start something big, open an issue and ask. The look of the desktop and the way things work for a beginner
are decided by the maintainer: please ask before a change that users will see.

GitHub builds a pull request and runs the tests (`tests.yml`). It does not publish anything from a pull request.

## Rules for the code

These are what the existing code does. New code does the same.

- **Licence header.** New scripts start with `SPDX-License-Identifier: Apache-2.0` in a comment.
- **Languages.** `flpkg` and small hooks are bash. Put, pry and the installer are Python 3 with only the standard
  library. Windows are Python with PyQt6 and QML. The Plasma parts are QML. Do not add a dependency for a small job.
- **No more privilege than needed.** A tool runs as the user. If part of it must run as root, keep that part small:
  validate every argument, compile the paths in, clear the environment, and never take a path or a command from the
  caller. Put's helper and pry are the examples.
- **No secret on a command line or in a log.** Passwords go in on standard input. The installer shows how.
- **Read-only and reversible.** A tool that changes things says before the step what can be lost and how to undo it.
  Put never overwrites a file. Anything that deletes asks, and prefers the trash.
- **Plain words.** Messages are short sentences that say what happened and what to do. The exception is `pry`, which is
  terse on purpose and documents every message.
- **Every check can fail.** A test that cannot fail proves nothing. Write the test, then break the code and see it fail.
  Where there is a negative control (`tests/put/negative-control.sh` and the others), add a mutation for the new rule.
- **Say what is not tested.** In the code comments, in the pull request and in the handbook.
- **Shell style.** `bash -n` passes, `just lint` (ShellCheck) passes, `just format` (shfmt) has been run.
- **Generated files are not edited by hand.** The manual pages of pry and of the installation by hand are generated.
  Change the generator or the code list (`tools/gen-pry-docs.py` and `prylib.py`, or `tools/gen-install-docs.py` and
  `icodes.py`), run the generator with `python3`, and commit the result. CI runs both with `--check`.
- **No secrets, no personal data in the repository.** Never commit `cosign.key`, a token, a password or your own home
  path. `.gitignore` helps, it does not replace care.
- **The handbook.** Pages follow `docs/manual/STYLE.md`: true first, plain words, no promises, real output, the risk
  before the step, 120 characters per line, no em dashes. Anything you describe must be checked against the code or a
  running system. A new command or option needs an entry on its reference page; `tests/docs/check-docs.py` fails if it
  is missing.

## Adding a language

In work: this is for 0.6. German is the first one. Here `fr` stands for your language code.

1. Make the catalog. Copy `system_files/usr/share/puzzleos/po/de.po` to `fr.po` next to it, change the `Language`
   line, set `Plural-Forms` for your language and translate every `msgstr`. Keep the `%s` and `%1` marks (the `%s` and
   `%d` ones in the same order) and the line breaks at the start and end. Never translate command names, options,
   file names or error codes.
2. Translate the Help Center. Copy `system_files/usr/share/puzzle-help/content/en/` to `content/fr/` and translate
   the pages and the titles in `pages.txt`.
3. Check it: `python3 tests/l10n/test_l10n.py`. This lists missing texts, lost marks and texts that do not fit. To
   see the missing entries as text you can paste into the catalog:

```sh
python3 tests/l10n/texts.py system_files/usr/share/puzzleos/po/fr.po
```

The image build does the rest: it compiles the catalog and adds the names to menu entries and password questions.
A language or a single text that is missing shows in English.
The installer asks for the language first, and switches to it if there is a catalog for it.

The guided installer runs on the text console, which only has the letters of code page 437 (Western European ones,
without typographic quotes and dashes). The test refuses anything else in the installer's texts, so a language with
other letters needs more work first.

A new text in a program must be translatable: `tr()` in Python, `t '...'` in `flpkg`, `win.tx()` in the Put window,
`Style.t()` or `i18n()` in the Plasma parts. Then add it to every `.po` file, or the test fails. `pry`, the
installation by hand and the pz commands stay English on purpose.

## AI-written code

Most of the code of PuzzleOS was written by AI assistants that the maintainer directs. That is normal here
and nobody needs to hide it. How it works:

- A person, the maintainer, decides what is built and how it should look and behave.
- AI assistants (mainly Anthropic's Claude) write the code, the tests and the handbook.
- One assistant coordinates the others, reviews their work and the screenshots, and commits and pushes to the main
  branch. The maintainer has allowed this for this repository.
- The maintainer tries releases on a real laptop and signs them. Only a signed build reaches installed systems, and
  the signing key and its password stay with the maintainer.
- The maintainer does not read every line. Tests, other assistants that review, and use on a real laptop stand in for
  that, and they miss things.
- The repository has a file, `CLAUDE.md`, with notes for the assistant: decisions already made, the state of the work,
  and what to do next. Read it if you work with an assistant too.

What this means for you:

- You may send code that an AI helped to write. You are responsible for it as if you had written every line: read it,
  understand it, run the tests, and say in the pull request that an assistant helped.
- It is reviewed like any other change, and not more or less strictly. "The assistant wrote it" is not an argument for
  or
  against.
- Do not paste secrets, tokens, keys or other people's personal data into an assistant.
- An assistant tends to describe things as done that are not. The rule of the handbook applies: say what was tested, and
  what was not.

## Licence

PuzzleOS's own files are under the Apache License 2.0 (`LICENSE`, `NOTICE`). If you send a change, you offer it under
the same licence (section 5 of the licence says so, unless you state otherwise). Do not send code that you may not
license that way, such as code copied from a project with an incompatible licence.

The software inside the image (Fedora, KDE and the rest) keeps its own licences.

## Where to read more

- [A tour of the repository](repo-tour.md): where things are.
- [Building the image and the ISOs](build.md): how to build.
- [Testing](testing.md): the tests.
- [Make your own version](make-your-own.md): if you want your own changes to stay yours.
