# Install with an AI agent: commands and rules

Reference for [Install with an AI agent](install-with-ai.md). New in PuzzleOS 0.6 and
experimental: it was run once, in a virtual machine, with OpenCode. These commands exist on the console stick only.

## Commands

| Command | Who | What it does |
|---|---|---|
| `pzget --list` | you | What can be fetched and whether it is here. Uses no network. |
| `pzget browser` | you (root) | Firefox and cage, from Fedora's repositories. |
| `pzget claude` | you (root) | Claude Code from `downloads.claude.ai`. |
| `pzget opencode` | you (root) | OpenCode from `registry.npmjs.org`. |
| `pzai claude`, `pzai opencode` | you (root), screen 1 | Start the helper on screen 2, sign in, then start the program on screen 1. |
| `pzai claude console` | you (root), screen 1 | The same with an Anthropic Console account. |
| `pzai browser` | you (root) | Open an empty browser on screen 3. |
| `pzai stop` | you (root) | Stop the program, browser, helper and running containers; give root back. |
| `pzai forget` | you (root) | Stop, then forget the chosen disk and the sign-in. |
| `pzai --help`, `pzget --help` | you | The commands, in short. |
| `pzdo STEP` | the AI | Ask the helper for a step. |

`pzai guard` is the helper itself, started by `pzai-guard.service`.

## What pzget checks

| What | From | Check | What the check does not catch |
|---|---|---|---|
| browser | Fedora packages `cage`, `firefox`, `dejavu-sans-fonts` | Fedora's package signatures (`dnf5`) | - |
| claude | version from `.../claude-code-releases/stable`, then `manifest.json` and `linux-x64/claude` | GPG signature of the manifest by Anthropic's key `31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE` (the public key is on the stick), then SHA-256 and size | a break-in that gets their signing key |
| opencode | version from `opencode.ai/update/api/latest/cli/npm`, package `@opencode/cli-linux-x64-baseline` | SHA-512 of the package, signed with the npm registry's key | a break-in at the maker's npm account: the maker signs nothing we can check |

The version number of `claude` and `opencode` comes from an address that nothing signs, so whoever controls it could
offer an older, properly signed version. `/usr/share/puzzle/ai/minimum.json` names the oldest versions the stick takes:
when the stick is built, what the makers publish that day, or what the repository says if that is higher or cannot be
fetched. A stick older than 90 days warns; older than 180 days it fetches no AI program, and so it does when the clock
is before the day it was built. A version that is old but not older than the stick's is still taken.

The downloads of `claude` and `opencode` run as the user `pzfetch`, over https only, and no install script is run.
`browser` is installed by `dnf5` as root, with the packages' own scripts; its policy file is written first, so a broken
install does not leave a browser without it. A download that moves less than 1000 bytes a second for 120 seconds is
given up.

The memory check adds up both programs, because the sign-in runs them together: the files of the one fetched now, the
files of the other one if it is still missing (OpenCode is assumed when you fetch the browser first), and the working
memory of both. It refuses when that does not fit into free memory, when Claude Code meets a computer below 4 GB, or
when the live system has no room for the files (it then first lets `/run` use up to 75% of memory). The working-memory
figures (browser 700 MB, Claude Code 600 MB, OpenCode 500 MB) are guesses. The browser needs about 270 MB of download
and 920 MB of files (Fedora 45, December 2026). Claude Code was 320 MB. A disk already mounted at
`/var/lib/containers` takes the downloads; installed files stay in memory.

## When pzai refuses to start

Outside the console stick; in `puzzle install manual`; if the program was not fetched; on another screen than 1; if
the stick was not started in UEFI mode; if Claude Code has no browser to sign in with; if `ghcr.io` cannot be reached;
if less memory is free than the programs need; if the block on the local network cannot be shown to work; if the
sign-in did not finish. None of these writes to a disk.

## The steps of pzdo

`pzdo ls`, `pzdo cat NAME` and `pzdo dump` only look and run as the AI's own user. Everything else goes to the helper.

| Step | Needs the chosen disk | Asks you on screen 2 | Runs |
|---|---|---|---|
| `disks` | no | no | the list of `lsdk` |
| `disk` | no | the name of the disk | refused if the stick was not started in UEFI mode |
| `recipe show`, `set`, `add NAME`, `rm NAME` | no | no | `set` takes recipe text; comments are dropped |
| `partition` | yes | only after `write` | `wipefs` (whole disk), `sgdisk` (EFI 600 MiB, /boot 2 GiB, root), `wipefs` (partitions) |
| `encrypt` | yes | after `write` yes or no; the passphrase | `cryptsetup luksFormat`, `open` |
| `format` | yes | if not encrypted, or after `write` | `mkfs.fat`, `mkfs.ext4`, `mkfs.btrfs` |
| `mount`, `umount` | yes | no | subvolumes `root` and `scratch`, `/mnt`, `/var/lib/containers` |
| `build` | yes | yes or no, with the recipe; added programs 20 at a time | `pzmk` |
| `write` | yes | no | `pzdd /mnt` |
| `user NAME [admin]` | yes | yes or no, then the password | `useradd`, `usermod -aG wheel`, `passwd` |
| `enable UNIT` | yes | yes or no | `systemctl enable`; `debug-shell` is refused |
| `firstboot LOCALE KEYMAP TIMEZONE` | yes | no | `systemd-firstboot` |
| `key FINGERPRINT` | yes | no | `pzkey -f` |
| `kargs` | yes | no | `pzarg`, with a line the helper makes from the disk |
| `bootentry` | yes | yes or no | `efibootmgr --create`, the installer's own entry; `write` has already made it |
| `check` | yes | no | `pzck /mnt` |
| `seal` | yes | no | `pzseal` |
| `url URL` | no | yes or no | the browser, only for the sign-in `pzai` is running; refused to the AI |
| `wait`, `status` | no | no | one step runs at a time; a long one goes on |

Not possible this way: `piece put`, Wi-Fi, a layout of your own, more than one disk.

The exit code is 0 when the step worked, 1 when it failed or was refused, 3 when it is still running.

## The sign-in

`pzai` runs the program's own sign-in (`claude auth login --claudeai` or `--console`, `opencode auth login opencode
--method device`) before the AI starts, with all processes of `pzai` stopped and its home emptied. While it runs, the
helper takes one address, asks once, and then takes none. Everything in the address has to match:

| Program | Address | Must hold |
|---|---|---|
| Claude Code, claude.ai | `https://claude.com/cai/oauth/authorize` | client id `9d1c250a-e61b-44d9-88ed-5944d1962f5e`, `response_type=code`, PKCE `S256`, a state, known scopes only, back to `http://localhost:PORT/callback` where the program, as `pzai`, waits |
| Claude Code, Console | `https://platform.claude.com/oauth/authorize` | the same |
| OpenCode | `https://opencode.ai/console/device` | a `user_code`, and no client but `opencode-cli` |

Any other parameter is refused. Left out on purpose: pages that show a code to type into Claude Code, API keys, and in
OpenCode the sign-ins of other companies (ChatGPT, GitHub Copilot and others). The addresses were taken from Claude
Code 2.1.358 and OpenCode 2.6.7; no sign-in has been run.

The sign-in is kept until a restart or `pzai forget`, for that program. The browser's home is deleted after it.

## The chosen disk

The disk is recognised by name, serial number (or WWN), size, device numbers and the kernel's disk sequence number. All
are compared before every write. A disk that is unplugged and plugged in again is refused, and so is one that changed
while the list was on the screen. A disk without a serial
number cannot be chosen (give a virtual disk one). Tools get `/dev/disk/by-diskseq/...` when it exists.

Not offered: the stick itself, a disk that is in use or read-only, and one smaller than 40 GB (`pzmk` would only
refuse it after it was erased). Disk, disk again after every question, and mounts are checked before anything is
destroyed. Names and labels read from disks are cut short and kept on one line, on screen 2 and in what the AI gets.

## The boundary

The AI program runs as `pzai` in a transient systemd service, `pzai-agent`: no new privileges, no capabilities, no
device nodes of disks, a read-only system except `/var/lib/pzai`, an empty `/run` (no system bus, no systemd, no
polkit), no `/boot`, `/mnt`, `/var/lib/containers` or `/root`, no other users' processes. It has its own pseudo
terminal, so it has no console to switch or remap; escape sequences that switch screens or change colours of the Linux
console are removed from its output, and so is what would take the console out of UTF-8, where the bytes of ordinary
letters can do both. While it runs, the root account is locked and `sshd` is
stopped. The helper listens on `/run/puzzle/ai/helper.sock` and accepts `pzai` and root, told apart by the kernel
(`SO_PEERCRED`), which is also what decides between `gg. (the AI did it)` and `gg.`.

## The limits of the unit

| Setting | Effect | If it is wrong |
|---|---|---|
| `IPAddressDeny=`, `IPAddressAllow=localhost` | no private, link-local, shared or multicast address, none of the networks this computer is directly in; DNS goes through `systemd-resolved` on localhost | too wide: the program cannot reach its server (also behind a proxy in the local network); not in force: the start is refused after a test packet |
| `SystemCallFilter=@system-service`, `~@privileged` | other system calls fail with "not permitted" | the program or a tool it runs fails or crashes |
| `MemoryMax=60%` | about 2.2 GB of 4; files written to the live system count too | the program is killed in the middle of the work |
| `TasksMax=512` | processes and threads together | commands fail with "cannot fork" |
| `OOMScoreAdjust=500`, `OOMPolicy=continue` | short of memory, the AI is killed before the helper | - |
| `PrivateIPC`, `RemoveIPC`, `DevicePolicy=closed`, `KeyringMode=private`, `UMask=0077`, `LimitCORE=0` | nothing shared or left behind | unlikely to matter |

Not set: `MemoryDenyWriteExecute` (both programs compile code while they run), `PrivateNetwork`, `ProcSubset` (the AI
reads `/proc/meminfo`), `~@resources`, `PrivateUsers`. `systemd-analyze security` rates the unit 1.4.

## Files

| Path | What |
|---|---|
| `/var/lib/pzai` | the AI's home: its sign-in, its instructions (`.claude/CLAUDE.md`, `.config/opencode/AGENTS.md`) |
| `/var/lib/pzweb` | the browser's home, deleted after the sign-in |
| `/var/lib/puzzle-ai/bin` | the fetched programs |
| `/usr/share/puzzle/ai/AGENTS.md` | the instructions as they are on the stick |
| `/run/puzzle/aiguard` | the chosen disk, which program is signed in |
| `/var/log/puzzle/ai.log` | every command of the helper |
