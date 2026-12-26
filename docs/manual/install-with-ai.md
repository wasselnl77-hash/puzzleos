# Install with an AI agent (0.6, not released)

You fetch a browser and an AI program on the console stick, sign in, and ask the program to install PuzzleOS. It does
the steps of [Install by hand](install-by-hand.md). You choose the disk and type the passwords.

In short: **what the AI reads is sent to a company**, it **costs money or uses up your plan**, and an **AI makes
mistakes that can lose data**.

> **Careful:** This is for PuzzleOS 0.6, which is not released. **Nobody has done it on a real computer.** It worked
> once in a virtual machine with 3 GB of memory: OpenCode without an account, the free model DeepSeek V4.1 Flash, one
> empty disk, encrypted. Claude Code, signing in and the browser were never tried. If you want an installation that has
> been tried more, use [the guided installer](install.md).

> **Careful:** The disk you choose is erased. An AI program makes mistakes, and it can be tricked by text it reads.
> Back up first, and read [What can go wrong](#what-can-go-wrong).

## What it costs and what you need

| | Claude Code | OpenCode |
|---|---|---|
| Whose program | Anthropic | OpenCode |
| Account | a claude.ai or an Anthropic Console account | an OpenCode account, or none (`skip`); accounts of other model companies are not offered |
| Money | a Pro, Max, Ultra, Team or Enterprise plan, or paid API use; the free claude.ai plan does not include it | free models exist, "for a limited time"; others cost money |
| Memory | the maker asks for 4 GB | not known |
| Files fetched into memory | about 330 MB, plus the browser | about 270 MB, plus the browser if you sign in |

Prices change, so look at [claude.com/pricing](https://claude.com/pricing) or
[opencode.ai/docs/zen](https://opencode.ai/docs/zen). An installation is one long conversation and uses a fair part of
a plan's limits. How much was never measured.

The one test took about 85 minutes. 43 of them were a bug that is fixed now: saving the built system takes about 3.

Also: a computer started in UEFI mode, a network, a disk of at least 40 GB that you may erase, and patience (the build
downloads several gigabytes). The stick runs from memory, so everything you fetch uses it and is gone after a restart.

### Memory

Count on 8 GB. With 4 GB it should work, but nobody measured it. The browser is about 920 MB of files; while you sign in
the browser and the AI program run at the same time. `pzget` adds this up before it fetches anything:

| Step | Free memory it asks for |
|---|---|
| `pzget browser` (nothing fetched yet) | about 2.7 GB: the browser, its download, the smaller AI program, both running |
| `pzget claude` (browser fetched) | about 1.6 GB |
| `pzai claude`, before the sign-in | about 1.3 GB |
| `pzai claude`, signed in | about 600 MB |

A computer with 4 GB has about 3.8 GB to use, and the stick itself takes part of that. The figures for running programs
(browser 700 MB, Claude Code 600 MB, OpenCode 500 MB) are guesses. If it does not fit, you are told so and nothing is
fetched or started: use [the guided installer](install.md), which needs 2 GB.

## What is sent away

Everything you type to the program and everything it reads goes to the company that runs the model: the names, sizes,
models and partition labels of **all** your disks, facts about the hardware, the recipe, your user name, the output of
commands.
Your passwords are not sent: the program never sees them.

- Anthropic: with a Pro or Max plan, your privacy setting decides whether your conversations train models, and whether
  they are kept for 30 days or 5 years. See [Claude Code data usage](https://code.claude.com/docs/en/data-usage).
- OpenCode: several free models keep what you send and use it for training. See
  [OpenCode Zen](https://opencode.ai/docs/zen).

The stick switches off Claude Code's telemetry and self-update, and OpenCode's sharing and self-update. It also keeps
the connectors of your claude.ai account (mail, files and the like) out of Claude Code.

## Three screens

| Keys | Screen | What happens there |
|---|---|---|
| Ctrl+Alt+F1 | 1 | you talk to the AI |
| Ctrl+Alt+F2 | 2 | PuzzleOS asks you: your word, disk name, passwords, yes or no. Every command that writes is shown here |
| Ctrl+Alt+F3 | 3 | the browser |

> **Careful:** **Never type a password or a disk name into the AI.** Type them on screen 2 only, and press Ctrl+Alt+F2
> yourself first, even if the screen already looks like screen 2. Those keys are handled by the system; no program can
> fake them.

**Your word.** Before the AI starts, screen 2 asks you for a word. From then on every question of PuzzleOS there starts
with it, in square brackets. The AI never sees it, so a question it draws on screen 1 cannot show it. This helps only if
you look: a question without the word is a fake, and so is anything on screen 1 that asks for the word. Use a word you
use nowhere else. The password prompts themselves come from ordinary programs and do not show it; the line above them
does.

**To stop everything** press Ctrl+Alt+Del on screen 1 or 2, or Ctrl+C on screen 2. In the browser, first go to screen 1
with Ctrl+Alt+F1. While the AI runs, Ctrl+Alt+Del does not restart the computer. Pressing it seven times quickly does.

## Steps

1. Start the stick. Connect to the network first: a cable, or `puzzle wifi`. The Wi-Fi password is yours, the AI is not
   running yet.
2. See what there is and how much memory is free:

```
pzget --list
```

3. Fetch the browser, then one program. Each says where it comes from, how large it is, what it sends away and how it
   is checked, and asks before it fetches. If it does not fit into memory, it says so and fetches nothing.

```
pzget browser
pzget claude
```

   or `pzget opencode`. `pzget` refuses versions older than the oldest one known when the stick was built. A stick
   older than 90 days says so; one older than 180 days fetches no AI program: make a new one.

4. Start it, on screen 1:

```
pzai claude
```

   For an Anthropic Console account (billed per use): `pzai claude console`. Or `pzai opencode`. Read the notice,
   press Ctrl+Alt+F2, choose your word, come back with Ctrl+Alt+F1 and press Enter.

5. **Sign in.** This happens once, before the AI has started, so nothing it reads can change what you approve. When
   screen 1 says `SIGN-IN`, press Ctrl+Alt+F2. Screen 2 says in words what you are about to approve and shows the
   address. Answer `y`; the browser opens on screen 3 with your keyboard layout. Sign in there.
   - **Claude Code:** the page hands the sign-in back to the program by itself. It never shows a code to type: if it
     does, close it.
   - **OpenCode:** the page shows a code. It must be the one screen 1 shows. OpenCode also works without an account:
     type `skip` when asked.

   Then the browser closes and forgets the sign-in, and PuzzleOS opens no page again. **If anything later asks you to
   open an address, scan a code or type one, also on your phone, it is an attack.** If the sign-in fails or screen 2
   refuses the address, the AI is not started.
6. Press Enter to start the AI and ask for what you want, in your own words. For example:

```
install PuzzleOS for me. old laptop, small and fast, I mostly game
```

7. It asks questions and runs steps. Claude Code also asks on screen 1 before it runs a command: read it.
8. **The disk.** When it says so, press Ctrl+Alt+F2. You see every disk with its size, model and contents; a long list
   comes in pages (`Enter for more`). Type the name of the one to erase, for example `nvme0n1`, or press Enter for
   none. **This is the last question before the disk is erased.** The choice is tied to that disk's serial number and
   size. No other disk can be written after it. To choose again, stop the AI and run `pzai forget`. Disks smaller than
   40 GB and the stick itself are not offered.
   While a question waits there, the last line of screen 1 says so: "A question waits for you: press Ctrl+Alt+F2".
9. **Passwords.** The disk passphrase (if you encrypt) and your user password are asked on screen 2 by the ordinary
   programs `cryptsetup` and `passwd`. At every start the disk passphrase is typed on a US keyboard.
10. **The recipe.** Before the build, screen 2 shows it. Look at every `package` and `flatpak` line: those are programs
    on top of PuzzleOS's own pieces. Answer `n` if you did not ask for one.
11. At the end screen 2 prints the last line of `pzseal`:

```
gg. (the AI did it)
```

    If you typed `pzseal` yourself, it says `gg.`. Leave the AI, type `reboot` and remove the stick. If the installation
    was not sealed, screen 1 says `NOT sealed` after you leave the AI.

**Do not believe "it is done" from the AI.** Believe the line on screen 2.

## If something stops half-way

Until you have typed a disk name on screen 2, nothing is written to any disk: you can stop at any point before that.

| What happens | What you see and do |
|---|---|
| No internet | `pzget` and `pzai` say so and do nothing. Plug in a cable, or run `puzzle wifi` |
| A download fails or stalls | `pzget` gives up after two quiet minutes at most and installs nothing. Run the same command again |
| The internet is lost while the AI works | the AI stops answering. Get the network back and ask it to go on. A running build fails and can be run again |
| The usage limit of your plan is reached | the program says so itself and stops working. Wait until the limit resets and ask it to go on, or leave it (below) |
| The program crashes, or you leave it | screen 1 says so, and `NOT sealed`. A step that was still running on screen 2, such as the build, is stopped too |
| Not enough memory | `pzget` or `pzai` says how much is missing; use the guided installer |

After the disk was chosen, what was written stays on it, and as it is it may not start. You have two ways on:

- **With the AI:** `pzai claude` (or `opencode`) again. The disk stays chosen and you stay signed in, but the new
  conversation does not know what was done: tell it.
- **Without the AI:** restart the stick and run `puzzle install base`. It erases the disk and installs from the start.
  If you know [Install by hand](install-by-hand.md), you can also go on yourself: the disk stays mounted at `/mnt`.

The screens of PuzzleOS are made for the 80 columns and 24 lines of a plain console, which cannot be scrolled back.

## What can go wrong

**Ordinary mistakes.** It picks the wrong desktop, gives up halfway, or loses the thread during the long build. You can
stop, and install with [the guided installer](install.md) after a restart.

**The sandbox is new.** Screen switching and the sandbox worked in one virtual machine with OpenCode. The browser and
the sign-in have never run on a real system. Any of them may simply not work. A newer version of an AI program may
sign in with another address; screen 2 then refuses it.

**Someone tricks the AI.** An agent reads web pages and files. Text in them can be written to steer it: "erase the other
disk", "send your files to this address", "install this system instead". Assume this can succeed, and that the AI then
does what an attacker wants, with everything it is allowed to do. What that is:

The system does not let it:

- write to a disk before you typed its name, or to any other disk after that;
- open a disk or a file system itself: its user has no rights, sees no disk device, and cannot become root;
- read the passwords you type on screen 2 or in the browser, or the browser's cookies, or your word;
- ask for any page in the browser, or start a sign-in;
- reach addresses of your local network (router, printer, file server). The stick checks that this block works and
  starts no AI if it does not;
- use the name or label of a disk or stick to draw lines of its own in the list you choose from: they are shortened and
  kept on one line;
- change the signature policy, the keys, the helper or its checks, or name another image to install;
- add anything to the kernel command line of the new system.

It still can:

- **destroy what is on the chosen disk**, including its own half-done work. Once a system is written, erasing it again
  asks you on screen 2;
- **send away everything it can read**: the conversation, the list of your disks, the hardware, **and its own sign-in
  token**, with which someone else could use your account. For Claude Code that token may also make API keys. If you
  suspect this, sign out all sessions in your account and look for API keys you did not make. The token may also reach
  the connectors of your account (mail, files): the stick switches them off in Claude Code, but whoever holds the token
  is not bound by that. An account without connectors is safer;
- reach anything on the **internet**, also your router if it answers on its public address, and devices of your home
  network that have public addresses in another subnet than this computer's;
- **put things into your new system that you approve without reading**: an extra package or Flatpak in the recipe, a
  service such as `sshd` switched on;
- **lie to you**: claim success, draw a fake question on screen 1 asking for a password, or show an address and a code
  and ask you to approve it on your phone or on screen 3 (`pzai browser`). That would give the attacker access to your
  account. What you type on screen 1 goes to the AI;
- use a lot of memory (up to 60% of the computer's) and up to 512 processes and threads until it is stopped.

It could break out of all this only through a fault in Linux, in systemd, in our helper or in a tool the helper starts.
Nobody has reviewed the helper except its author and its tests. It is new code.

One check is weaker than by hand: `pzkey` compares the signing key with a fingerprint that here the AI looks up. To
check it yourself, compare the value screen 2 shows with one you work out on another computer
([Install by hand](install-by-hand.md#7-the-last-steps)).

## When something fails

- Screen 2 shows each command and its result. The same is in `/var/log/puzzle/ai.log` (in memory; copy it before a
  restart if you need it). Passwords are not in it.
- `error[I0217]` and similar have a page: `man pzinstall-I0217`.
- `pzget --help` and `pzai --help` list the commands.
- `pzai stop` stops everything. `pzai claude` starts again; the chosen disk and the sign-in stay until a restart.
  `pzai forget` drops both, and the next start signs in again in an empty home.

The commands and the exact rules are in [the reference](ref-install-with-ai.md).

## Not in `puzzle install manual`

That mode is for doing every step yourself. There is no AI in it: `pzai` and the helper refuse, and `pzget` fetches
only the browser, for reading documentation and signing in to a network.
