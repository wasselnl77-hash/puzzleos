# PuzzleOS: context for Claude

Keep the "State" and "Next" sections current after every round.

## What PuzzleOS is
- Successor of FreeLFS (discontinued 2026-12-18; repo github.com/wasselnl77-hash/freelfs, local ~/Dokumente/FreeLFS).
  Same owner. Public repo github.com/wasselnl77-hash/puzzleos, image ghcr.io/wasselnl77-hash/puzzleos:latest.
- Fedora atomic (bootc) image FROM ghcr.io/ublue-os/kinoite-main:latest (Universal Blue; since late 2026 that base is
  built on Fedora Remix Atomic Desktops, os-release ID=fedora-remix, Fedora 45). KDE Plasma 6.
- Audience: people who build their OS themselves (Gentoo-like); PuzzleOS Base = ready desktop for beginners.
- Layout: Containerfile, build_files/build.sh (dnf5 installs, os-release, services), system_files/ (copied to /),
  disk_config/iso.toml, .github/workflows/build.yml (image, every push + daily) and build-disk.yml (ISO, manual
  dispatch only; runs on ubuntu-24.04 because osbuild mounts fail on 26.04). docs/PLAN.md = phases.

## How work is done
- Opus coordinates, reviews every screenshot, commits and pushes (pre-authorized for this repo). Sonnet writes code
  (user, 2026-12-18); opencode with opencode/deepseek-v4.1-flash-free may test. Agents never commit.
- No podman on the host; image builds only on GitHub. Watch runs with the API (token file, see FreeLFS memory).
  ISO: dispatch build-disk.yml after the image build of the wanted commit finished; artifact = zip with
  bootiso/install.iso (~4.7 GB).
- Host: 7 GB RAM laptop; a Plasma VM needs ~2.5 GB free. Check `free -m` first; if the user's browser uses the RAM,
  ask instead of starting (the host froze twice in 2026-12).
- Never run sudo on the host. Releases/publishing need the user's OK.

## Decisions (user)
- Look: purple-magenta low-poly wallpaper "PuzzleOS Facets" (branding/facets.py, COLS = 9.7 as in the approved
  mockup), solid panel on the LEFT without any outline, menu button at the bottom with the logo
  ("the sleepy one", a puzzle piece with one tired eye, chosen 2026-12-30; branding/sleepy.py draws all four styles:
  ink = main logo, airbrush = loading screen, pixels = boot and small icons, woodcut = one colour; must not look modern), accent #9a4fcf, NO accent picker. Calm, not "look at me",
  not "AI-ish". Ask before UX changes.
- Pinned: Help Center (own app puzzle-help), Discover, Mission Center (Flathub, preinstalled on first online
  boot), kitty.
- flpkg (name kept, "fits the lore"): one command over Flathub + Distrobox boxes (apt/pacman/dnf); Nix later.
- Put: own file-snapshot tool (btrfs, read-only snapshots of /var/home), bare-bones GUI with hidden depth.
- pry: making the read-only system writable, deliberately hard, cryptic compiler-like errors, deeply documented,
  ends with "return while you can." Spec: docs/PRY-SPEC.md (approved).

## State (2026-12-19)
- Built and pushed: look, Help Center, kitty, Mission Center preinstall, flpkg (28 mock checks), Put v1 (150 mock
  checks + 12-mutation negative control), btrfs root (usr/lib/bootc/install), os-release ID=fedora (needed by the
  ISO builder), dnf/apt/pacman hint (etc/profile.d/puzzleos-pkg-hint.sh: explains the read-only system and points
  to flpkg/Discover).
- First ISO (commit 623bbd5, without Put) built 2026-12-18; on the user's Ventoy stick as
  puzzleos-base-20261218.iso with TODO-test-puzzleos.txt. Never booted in our VM (no RAM). The user tested it
  (with DeepSeek's help, "a lot of troubleshooting"): "everything seems to work"; `install via the terminal` was
  refused as read-only (= dnf on an atomic system; the hint above answers it). No written report yet.
- Unknown: whether /var/home is its own btrfs subvolume on an installed system (Put needs it); Put's real btrfs
  test (tests/put/vm-btrfs.sh) has not run; polkit prompts, Dolphin menus, the update path unit untested.

- Live ISO (2026-12-19, not run): .github/workflows/build-live.yml + live_files/ (Containerfile, build.sh, iso.yaml,
  Anaconda profile). Method = Aurora's ISO repo (get-aurora-dev/iso) + ublue-os/titanoboa @cb43b4bd (pinned): live layer
  FROM puzzleos:TAG with dracut-live, livesys-scripts, anaconda-live/-webui (slitherer), payload pulled into the live
  container storage, kickstart `bootc --source-imgref=containers-storage:`. Installed systems untouched.

- 2026-12-19 (later): Dolphin added; flpkg warns in the live session; live ISO: installer icon only on the desktop,
  overlayfs RAM overlay; Help Center own icon (lifebuoy), clock time only, no Mission Center pin in live; kitty look
  (/etc/xdg/kitty/kitty.conf); animated wallpaper org.puzzleos.facets.animated (off by default, GPU shader);
  Quick Settings plasmoid org.puzzleos.quicksettings (user picked "B", "insanely smooth"). First VM run of the live
  ISO found: button invisible (needs a fullRepresentation stub in Plasma 6.8), see-through popup (SolidBackground),
  dark text (ThemeBridge must inherit), width 372 — all fixed and verified in the VM (9303d03). Wi-Fi/BT/volume/
  battery tiles only testable on real hardware.
- Tools for builds/VM: ~/puzzleos-work/tools (gh.py, waitrun.py SHA, dispatch.py build-live.yml, fetch.py ID OUT,
  vm.py start ISO / shot / click / type / key / stop). VM edits in the live session: writable RAM overlay, sudo -n.
- The user is moving from openSUSE to PuzzleOS (daily driver). Backup on the Ventoy stick, folder puzzleos-move/
  (home.tar.zst, home-extra.tar.zst, tiktok-videos.tar, SHA256SUMS, FS-MAP.md = restore plan + app list). Secrets
  (tokens, .ssh, .gnupg, keyrings) the user copies; tokens/ is in that folder (user's own copy).

- 2026-12-19, the user's HP now RUNS PuzzleOS (daily driver; 3238ffa). Confirmed there: /var/home IS its own btrfs
  subvolume, Put works (hourly, manual and list). Home restored from the stick; German folder names; old KDE settings
  and the old Claude data in ~/openSUSE-settings. The user replaced our default pins with their old openSUSE ones
  (12 apps) on their own machine only. Claude Desktop runs in an Ubuntu Distrobox ("claude"): use
  `distrobox-host-exec CMD` for anything on the host (git, skopeo, podman, just are there; QEMU is not installed).
- CHANNELS: build.yml pushes to :testing (DEFAULT_TAG in image-template.env). promote.yml ("Promote to latest", started by
  tools/release.sh) copies a tested image by digest to :latest + latest-DATE. The daily system follows :latest, so nothing reaches the
  user until promoted. Promoting needs the user's OK. :latest also gets Fedora's security fixes only when promoted,
  so promote regularly. The live ISO installs whatever tag it was built from, but always updates from :latest.
- TEST AND RELEASE THE SAME TAG: have the user switch to testing-<sha> and release that tag (tools/release.sh
  testing-<sha>), because :testing moves with every push. Release candidate: see "Next".
- In the image since e97695d: fastfetch with the ASCII logo (no block characters),
  keep-awake (/usr/bin/keep-awake + user service + Quick Settings tile; tests/keep-awake), zram zstd + swappiness 180.
  The user's own Ctrl+: shortcut still starts their ~/.local/bin/sleep-mode; point it to `keep-awake toggle` once their
  system has it.
- pry stage 1 (loose, hotfix, reset, diff, log, explain, gates, 20 code pages; docs from tools/gen-pry-docs.py): 161 mock
  checks + mutation control. Ran for real in a VM on 2026-12-19: all gates in order, loose, diff, hotfix
  after loose, restart, reset, restart: all correct. Not yet on a laptop. `fork` built 2026-12-30 (forklib.py, tests/pry/test-fork.py, proven in a VM, 0.9); not built: graft; fastfetch shows the tainted marker, Help Center and put do not yet.
- `puzzle install base` + console ISO: console_files/ (FROM fedora-bootc), .github/workflows/build-console.yml (dispatch
  with ~/puzzleos-work/tools/dispatch.py build-console.yml). Engine (puzzlelib/engine.py) tested in a VM: installed
  testing-6606754 to a virtual disk, booted with Secure Boot, /var/home own subvolume. check-image.sh runs before
  anything is erased and refuses an unsigned :latest. Test with `--image REF` (hidden). The ISO boots with Secure Boot to our first screen (classic getty; kmscon broke the
  autologin) and a full LUKS install through its screens works, also with y/z in the passphrase (needs the
  vconsole.* kargs). Not tested: Wi-Fi, real disks, a signed :latest. VM tooling: QEMU in a podman container (localhost/puzzle-qemu:1), ~/puzzleos-work/vm-install.
- SIGNING (2026-12-19): tools/release.sh (keygen | TAG | check) runs ON THE HOST, by the user, who types the key password;
  never ask for it, never run keygen or a release for them. Key in ~/.config/puzzleos-signing, public half in
  system_files/etc/pki/containers/puzzleos.pub; build.sh enforces it for :latest only. promote.yml is started by
  release.sh, not by hand. After the first signed release, installed systems must run once:
  `sudo bootc switch --enforce-container-sigpolicy ghcr.io/wasselnl77-hash/puzzleos:latest`. tests/signing: 17 checks.
- RAM: SETTLED 2026-12-19. Idle on the HP, nothing open (free -m "used"): 1620 MB before the lean set, 1313-1389 MB with it
  (testing-6386a15). openSUSE Tumbleweed KDE live (20261216) on the same laptop: 1.38 GB (user's reading), so our base
  is not bloated; the remembered "800 MB" was not reproduced. Measure with ~/puzzleos-work/ram/measure.sh, never with
  Mission Center or Claude open. plasmashell 235 MB, Quick Settings only ~6. Lean set in build.sh: power-profiles-daemon
  instead of tuned, no xwaylandvideobridge, Discover notifier not autostarted, baloo names only, no on-screen keyboard.
  KDE Connect (15 MB) still starts through D-Bus activation although its autostart is hidden.
- Secure Boot works on the HP (Fedora-signed shim/GRUB/kernel). Not tested: live ISO + Secure Boot, NVIDIA (needs MOK).


- RICE (2026-12-30, 0.9, user: "yes thats good build that"): `puzzle rice` (usr/lib/puzzle/rice/rice.py, tests/rice, handbook rice.md), KDE only,
  proven in a VM. Still to do: niri with a starter piece (bar, launcher, notifications, wallpaper), and a real laptop.

## Next
- PUZZLE MENU AND SCREENS: done and proven in a VM end to end (boot menu > New puzzle > 19 min > started "weasel" = tiny + zsh, same
  account; Secure Boot on: same look). Limits: only the running puzzle updates; GRUB orders only the default first; ~6 puzzles
  in /boot. Not proven: the desktop entry with its sudo prompt in kitty, a real laptop. Released in 0.3.
- PIECES milestone 1 WORKS IN A VM (docs/PIECES-SPEC.md, /usr/lib/puzzle/pz, /usr/share/puzzle/pieces, tests/pieces): pzmk, pzsw,
  second build (needs `bootc upgrade`, fixed), pzback. tiny 503 MB vs Plasma 909 MB idle in the same VM. Untested: real hardware,
  gaming/dev/office/zsh/fish builds, the timer. Since 2026-12-20 also gnome, cinnamon, cosmic, xfce, sway, none (proven in the VM), niri (compositor starts, picture never seen: no GPU in the VM), bluetooth, printing (built only), and `package`/`flatpak` recipe lines. MANUAL INSTALL BUILT 2026-12-20 (`puzzle install`: wlctl, lsdk, pzdd, pzroot, pzkey, pzarg, pzck, pzseal, I-codes with man pages; code console_files/usr/lib/puzzle/puzzlelib/inst.py + icodes.py, docs tools/gen-install-docs.py, handbook install-by-hand.md, tests tests/install/test_manual.py + negative-control-manual.sh): proven in a VM (Secure Boot, LUKS, tiny: pzck I-codes, I0490 after 5 min, `gg.`, boot, login, bootc status, upgrade --check) with the new programs copied into the OLD console ISO; the ISO itself was NOT rebuilt (needs commit+push + build-console.yml). Not tested: Wi-Fi/wlctl, real disk, other desktops, unencrypted. Boot entry decision: ostree owns /boot/loader (pzarg edits the options line, bootc writes the firmware entry; see INSTALL-SPEC).
  Passwords: cinnamon and xfce use oo7 (unlocked by lightdm, proven in the VM), sway, tiny, niri, cosmic and none have no secret service ON PURPOSE (user, 2026-12-20: adding it by hand is the point); the handbook says how. First second puzzle on a real laptop: cinnamon, 2026-12-20, worked.
- USER RULE: usage is tight. Few or no code comments, short output, read parts of files (also in agent briefs).
- HANDBOOK + WEBSITE: docs/manual (pages.txt = order, STYLE.md = rules) is the only source; tools/build-site.py OUT builds the
  site (no JavaScript, user wish) with site/ (home, download, template, css, img). Publish: ~/puzzleos-work/tools/site-push.sh
  (pushes OUT to branch gh-pages). CHANGE THE DOCS WITH THE CODE; tests/docs/check-docs.py fails on undocumented options.
- RELEASED: 0.5 image on 2026-12-25 (testing-cf49133 = latest, signed by the user, runs on the HP; ISO and page follow after the VM check): `puzzle install manual` (hell mode), Unstick (usr/lib/unstick),
  shared puzzles (`puzzle share`/`get`, SHARE-SPEC), the spare piece (flshbos, FLSHBOS-SPEC), a kernel of your own (never compiled
  yet), Help Center scroll, flpkg asks before another name, installer: start entries of other systems stay, 2 GB RAM is enough,
  reinstall over an encrypted system, restart with the stick pulled. pry ends with "SHOW 'EM" on HP computers (user's joke).
  The console ISO masks sshd and avahi. The image must be published before or with the ISO: `pzmk` on the ISO needs /usr/lib/flshbos in it.
- 0.6 PLAN: dual boot next to Windows, German, `puzzle changes`, the `windows` piece, AI install, a Welcome app with a "PuzzleOS look"
  for Cinnamon, Xfce and GNOME (user judges pictures first; NO accent picker).
- RELEASED: 0.4 on 2026-12-24 (testing-f8d0d5c = latest, signed by the user on the digest that ran on the laptop; release page and website from f8d0d5c, without the by-hand install; 27c6340 before it had a broken cinnamon). Before: 0.3 on 2026-12-20 (signed by the user; a daily rebuild of 2b2418d, not the digest that was tested, see release.sh). Before: 0.2 on 2026-12-20 (testing-2ca3b87 = latest, signed by the user), GitHub pre-releases v0.1 and v0.2, website. Next
  release: edit ~/puzzleos-work/release-X/notes.md and tools/release-page.py, user signs, then release page and site-push.sh.
- The user's Brave is a Flatpak: unpacked extensions need `flatpak override --user --filesystem=DIR:ro` (done for 4 OpenFront dirs).
- RELEASE CANDIDATE: the image of the commit "Keyboard layout at startup" (testing-<its sha>). The user switches to it,
  measures RAM (autostart entry is armed), tries Wi-Fi/sound/sleep, then runs tools/release.sh testing-<sha>.
0. NEW DIRECTION (user, 2026-12-19): ONE PuzzleOS, one console ISO (Arch style, downloads during install):
   `puzzle install base` (friendly TUI) or `puzzle install` (manual, old-Unix commands, nasty last steps, ends with
   "gg.") + dev mode `pzdev`. Spec: docs/INSTALL-SPEC.md. The graphical live ISO (build-live.yml) is now only a test tool.
   AI INSTALL (user idea, clarified 2026-12-19): on the ISO `pzget browser`, `pzget opencode|claude`, then the agent does the whole
   install incl. the last steps ("gg. (the AI did it)"). Only the disk name and passwords stay with the person.
   BUILT 2026-12-25 for 0.6, NEVER RUN on a system (2026-12-26: put on 0.5, branch 06-ai): `pzget`, `pzai`, `pzdo`, helper puzzlelib/guard.py;
   tests/install/test_ai.py + negative-control-ai.sh; handbook install-with-ai.md; decisions in INSTALL-SPEC. Needs a
   console ISO build and a VM run (sandbox, Ctrl+Alt+F1-F3, cage, sign-in callback, memory with 4 and 8 GB).
   REVIEWED 2026-12-25: fixes and tests in (INSTALL-SPEC, AI section). Open: real sign-ins; the VM checks are the
   numbered list in INSTALL-SPEC.
1. KDE Connect: find what D-Bus-activates it at login (RAM itself is settled, see State).
2. Put: still open are Dolphin menus, polkit prompts, the snapshot before an update, tests/put/vm-btrfs.sh.
3. pry (docs/PRY-SPEC.md).
4. NVIDIA variant, pieces + `puzzle` tool, Nix in flpkg.
