# Unstick: put back one change

You changed something and now it is wrong: the screen stays black, the panel is gone, the keyboard types other letters.
`unstick` shows what changed since things last worked and puts back the one you pick.

> **Careful:** Unstick is new. It was tried in a virtual machine with PuzzleOS: putting changes back from the desktop
> and from the boot menu, and going back after two failed starts. It has not been tried on a real computer.

## The four rules

1. If you can answer, it asks. Nothing changes behind your back.
2. It acts on its own only when you are stuck: a new system version failed to start twice in a row.
3. It takes back one change. There is no "reset all settings".
4. It says what it did, and `unstick undo` brings the change back.

It does not guess what is broken. It only shows what is different.

## Use it

Open a terminal and type:

```
unstick
```

or press **Meta+Ctrl+Backspace** (Plasma; the Meta key is the one with the logo), or open **Unstick** from the
application menu. You see a numbered list: settings first, newest first, then files Unstick has no name for (mostly
what programs note down for themselves). This is real output of the program, from its automatic tests
(a made-up computer, not a real one):

```
changed since it last worked (yesterday 23:09):
   1  theme     colours BreezeLight -> BreezeDark  today 00:08
   2  display   60 Hz -> 100 Hz                    today 00:08
   3  keyboard  de -> us                           today 00:08
   4  panel     moved to the left                  yesterday 23:59
put back which?
```

- Type a number and press Enter to put that one back. It answers with what it did, for example
  `display is at 60 Hz. your 100 Hz is kept: unstick undo`.
- Press Enter alone to change nothing.
- If `(o: look further back)` is shown, type `o` to compare with the working session before that one.

To only look, without being asked:

```
unstick list
```

`unstick list --back 1` compares with one working session further back, `--back 2` with two, and so on. `unstick --help`
and `man unstick` list everything.

Some changes are visible only after you log out and in. Unstick says so.

## When you cannot see anything

The screen is black, or the desktop does not start.

1. Switch the computer off (hold the power button if you have to) and on again.
2. In the boot menu choose [**The spare piece**](spare-piece.md). If the menu is hidden, press Esc a few times right
   after switching on.
3. If your disk is encrypted, type the disk passphrase.
4. Log in with **your name and password**.
5. Type `unstick`. It is the same list as above.

The spare piece is a system of its own, so it works when PuzzleOS does not. On a new computer it is there after the
first start that worked. Until then, and while `/boot` has no room for it, the menu has an entry **Unstick** instead,
which starts PuzzleOS without its desktop and shows the same list.

If the desktop is still running and only the picture is wrong, **Ctrl+Alt+F3** gives a text console where you can log
in and type `unstick`. That is ordinary Linux. A running desktop may refuse a display change from there; Unstick then
says so and changes nothing, and you use the spare piece.

## Undo

```
unstick undo
```

brings back the last thing you put back, with the same bytes, owner and permissions. Run it again for the one before.
If the file was changed again in the meantime, Unstick keeps your later changes where it can tell them apart. Where it
cannot, it asks first.

## What "last worked" means

A session **worked** if you were logged in to the desktop for at least 5 minutes and it ended with a logout or a normal
shutdown. A session that ended with the power button held down does not count. Unstick compares the files as they are
now with your files as they were when that session **began**: the newest [Put](put.md) snapshot from before it.

So:

- Changes you made during the last working session are still listed, even if they seemed fine.
- The snapshot can be up to an hour older than the session. A file not touched since the session began is left out; one
  written again since may still show a change you made shortly before it.
- After your very first login there is no older desktop to compare with, so the list can also show what the desktop set
  up itself. It gets shorter after the next working session.
- If no session is recorded yet (new system, or a desktop that does not report its sessions), Unstick compares with the
  last snapshot before this start and says so.
- If Put has no snapshot that old, home settings cannot be compared. It says so. It does not guess.

Plasma reports its sessions. The **tiny** desktop does not, so there Unstick compares with the last snapshot before
this start. Other desktops were not tested.

## What it can put back

| Shown as | What it is | Old version from |
|---|---|---|
| display | resolution, refresh rate, scale, rotation, arrangement, on/off (Plasma) | Put |
| panel, desktop | panel position and size, widgets, wallpaper, desktop layout (Plasma) | Put |
| keyboard, mouse, shortcuts | layouts, pointer settings, global shortcuts (Plasma) | Put |
| theme, fonts | colours, icons, cursor, style, fonts | Put |
| sound | default output device, volume and port (PipeWire) | Put |
| autostart, service, shell, x11 | your autostart entries, user services, shell and X11 startup files | Put |
| a file name | any other settings file it watches | Put |
| network and other `/etc` entries | system settings, network connections | previous system, or `/usr/etc` |
| system | the system version | the versions on the disk |

A file in `/etc` that is exactly what the running system ships is not listed: an update brought it. The same goes for a
file that is gone because the new system does not ship it, unless you had changed it.
For `/etc`, "old" means the copy the previous system version still has. If that copy is the same as now, it is the one
in `/usr/etc`, which is how the system ships the file. Parts of the system (`/etc` and the system version) need an
administrator account. In a terminal you are asked for the password. Some `/etc` files, network connections among
them, can only be compared by an administrator: without it they are not listed, and `sudo unstick` shows them by name.

## What it does not see

- Your documents. Use [Put](put.md) for them.
- Settings that GNOME and Cinnamon keep in their settings database (dconf).
- Settings of most applications: browsers, chat programs, games. Unstick reads only a fixed list of folders.
- Anything kept in wallets, keyrings, or files named like tokens, passwords or keys. These are never listed.
- `/etc/passwd`, `/etc/shadow` and the other account files, and SSH host keys.
- A change made and taken back between two Put snapshots.

Unstick never prints what is inside a file. It shows values only for the settings in the table, and names otherwise.

## When a new version does not start

This is the one thing Unstick does without asking, because nobody can be asked.

- It applies only to a version that is **newer** than the one you ran before and has **never** started properly. A
  version without Unstick in it (another image you switched to) is never counted.
- "Started properly" means a login session lasting 2 minutes, or 10 minutes of running with the login screen up.
- If the new version fails to do that twice, the third start takes the previous version and makes it the default.
- At the next login a notification says so. `unstick` in a terminal says it too.
- The previous version is counted the same way. If it does not start properly twice either, the third start takes
  [the spare piece](spare-piece.md).
- `unstick undo` makes the new version the default again. It then gets two new tries.
- The failed version is not installed again by the daily update. A newer one is.

> **Careful:** Switching the computer off early twice, right after an update, looks like two failed starts. You are
> told, and `unstick undo` gives you the update back. Twice more on the previous version starts the spare piece.

It does not touch your files, removes no system version (pinned ones included) and does not swing back and forth.

To switch it off (administrator password):

```
unstick auto off
```

`unstick auto on` switches it on again, `unstick auto` shows which it is.

It cannot help when the boot menu itself does not work, or for the very update that first brings Unstick to your
computer, because the old system did not count yet.

## Where it keeps things

| Where | What |
|---|---|
| `~/.local/state/unstick/` | working sessions, and the replaced files of your home folder (the last 20) |
| `/var/lib/unstick/` | the same for the system (readable by root only where it matters), and the start counter |
| marked blocks in `/boot/grub2/custom.cfg` | the boot entry of the spare piece (or **Unstick**), and the counter while a version is on trial |
| `/boot/flshbos/` | the spare piece itself |

## Related

- [The spare piece](spare-piece.md)
- [Updates and going back](updates.md)
- [Getting files back with Put](put.md)
- [Troubleshooting](troubleshooting.md)
