# Share a puzzle

This page shows how to give somebody your puzzle as one small text file, and how to use a file somebody gave you. The
exact rules of the file are in [Share: the file format and the commands](ref-share.md).

> **Careful:** This is new and not in a released PuzzleOS yet. It was tried in a virtual machine: a puzzle fetched over
> https from a test server, then built and started. It has not been tried with GitHub or on a real computer.

## What travels, and what does not

A *puzzle* is one of your systems, built from a [recipe](pieces.md#2-write-the-recipe): a short list of names.

The shared file holds that list and nothing else: the desktop, the shell, the extras, names of Fedora packages and names
of Flathub apps. Plus a name, one line of description and the PuzzleOS version.

It does **not** hold your files, your settings, your passwords or your Wi-Fi. `share` refuses your user or computer name
in the name and the description; it does not check the package and app names, so read them. The file does not hold
scripts. It is not a copy of your system: whoever gets it builds a fresh one from the same list.

## Share your puzzle

1. Open a terminal and go to a folder where you want the file, for example your home folder:

```
cd ~
```

2. Run `puzzle share`. Without a name it takes the system you are running. With a name (see `pzmenu`) it takes that
   puzzle.

```
puzzle share --as tiny-games
```

`--as` sets the name written into the file. It asks for one line of description, then shows the whole file:

```
This is the whole file:

  | puzzleos-share 1
  | name tiny-games
  | description A small system for games.
  | puzzleos 45.20261220.0
  | recipe 1
  | desktop tiny
  | shell zsh
  | piece gaming
  | package htop
  | flatpak org.gimp.GIMP
...
Write this to tiny-games.puzzle? [y/N]
```

3. **Read it.** When you publish it, everybody can read it. Type `y` and press Enter. The file is written; nothing is
   uploaded. An existing file is never overwritten.

In the graphical screens: open **Puzzles**, choose your puzzle, then **Share it**.

### If you made your own pieces

A [piece of your own](pieces.md#your-own-piece) does not travel. `puzzle share` shows what is in it and asks whether its
package and app names should be written as plain lines. Its files, its `build.sh`, its services and its removals are
always left out, and the command tells you so. Tell the other person if the puzzle needs them.

If your desktop or shell is your own piece, the puzzle cannot be shared.

## Publish the file

Put the file wherever you like. A USB stick works: copy the file onto it, and the other person gives the path, for
example `puzzle get /run/media/anna/STICK/tiny-games.puzzle`.

To give people a link, GitHub is one free way. The steps below describe GitHub's website; they were not tried with a
PuzzleOS file, and GitHub may move its buttons.

> **Careful:** what you publish is public. It carries your GitHub user name, and others may keep a copy even if you
> delete it later.

### A repository (best if you want to change it later)

1. Make an account on https://github.com if you have none, and sign in.
2. Press the **+** at the top right, then **New repository**.
3. Give it a name, for example `my-puzzles`. Choose **Public**. Tick **Add a README file**. Press
   **Create repository**.
4. Press **Add file**, then **Upload files**. Drag `tiny-games.puzzle` into the page.
5. Press **Commit changes**.
6. Click the file in the list, then press the **Raw** button.
7. Copy the address in the address bar. It starts with `https://raw.githubusercontent.com/`. That is the link to give
   away.

If you edit the file, add no comments and no empty lines, or `puzzle get` refuses it. Windows line endings and a
missing line break after the last line are fine.

### A gist (one file, fewer steps)

1. Go to https://gist.github.com and sign in.
2. Type `tiny-games.puzzle` as the file name and paste the content of the file.
3. Press **Create public gist**.
4. Press **Raw** and copy the address.

## Use somebody else's puzzle

> **Careful:** a package from Fedora or an app from Flathub can still do damage. Every package may run code as root
> while the system is built. Only build puzzles from people you trust.
>
> A puzzle you build and start is not shut off from the rest: like every puzzle it has your accounts and your home
> folder, so its programs can read your files. Flathub apps are installed for all puzzles and stay after `pzdrop`.

1. Look first. This needs no password and saves nothing:

```
puzzle get https://raw.githubusercontent.com/USER/my-puzzles/main/tiny-games.puzzle --dry-run
```

2. Read the whole output: the file, the list of everything that would be installed or removed, and **Look carefully
   at**. Search the web for names you do not know. A wrong name can look almost like a right one.
3. Save it:

```
sudo puzzle get https://raw.githubusercontent.com/USER/my-puzzles/main/tiny-games.puzzle
```

It shows everything again and asks. Only `y` or `yes` saves:

```
Save it as the new puzzle 'tiny-games'? Nothing is built yet. [y/N]
```

If the name is taken, it offers `tiny-games-2`. `--as NAME` chooses another.

4. Nothing is built yet. It is listed as `not built yet` in `sudo pzmenu`. Build it, then put it in the boot menu:

```
sudo pzmk --puzzle tiny-games
sudo pzsw --puzzle tiny-games --keep-default
```

`pzmk` shows the plan and asks once more. See [Building your own system from pieces](pieces.md) for disk space and time.
If you change your mind, `sudo pzdrop tiny-games` throws the puzzle away.

In the graphical screens: **Puzzles**, then **Get a shared puzzle**. You must scroll to the end before you can answer.
The saved puzzle then shows in the list as **not built yet**: press Enter on it and choose **Build it now**, or
**Remove it**. A failed build keeps the recipe.

## When it refuses

It names the line and the reason, and saves nothing.

| Message | What it means |
|---|---|
| `this is a web page, not the file itself` | You copied the page address. Use the **Raw** button |
| `only https:// links are fetched` | The link does not start with `https://`, or leads away from it |
| `unknown field` or `unknown key` | The file holds something this version does not allow |
| `is a piece of your own` or `there is no piece` | The file names a piece that your signed image does not have |
| `a carriage return` | The file has old Mac line endings or a stray character. Save it with normal line endings |
| `does not say how long the file is` | The server is unusual. Download the file with your browser and give the path |
| `there is already ...` or `not enough disk space` | As in `pznew`: remove a puzzle or free space |

Behind a proxy that is needed to reach the web, download the file with your browser and give `puzzle get` the path.
