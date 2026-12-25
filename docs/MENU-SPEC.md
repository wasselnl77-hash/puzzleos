# The puzzle menu (user idea, 2026-12-19, approved, built in 0.3 and 0.4)

Keep several systems ("puzzles") built with the pieces and choose one when the computer starts.

- `pzkeep NAME` keeps the built or running puzzle under a name; `pzmenu` lists, sets the default, and chooses between "always
  ask" and "start the default"; `pzdrop NAME` removes one.
- Base: ostree keeps several deployments and pinned ones are never cleaned up. The entry's title comes from the image.
- All puzzles share /var and the home folder. /etc belongs to each puzzle: accounts and passwords must not drift apart.
- Security updates for puzzles that are not running: rebuild and replace them in the background, keep the old one until the
  new one has started once. Show the age of each puzzle in the menu or in `pzmenu`.
- Refuse a new puzzle when /boot or the disk is too full, before building.
- Find out first: how bootc treats extra pinned deployments, how many kernels fit in 2 GB of /boot, how far GRUB can be themed
  with Secure Boot on, what KDE and tiny do to each other's settings in one home folder.

## The puzzle screens (user, 2026-12-20)

The boot menu lists the puzzles plus "New puzzle" and "Manage puzzles". Those two start an installed system in text mode with
our own screens (same look as the installer, so it does not depend on GRUB theming or Secure Boot). The same screens open from
the desktop.

- **New puzzle:** like installing, without disk, account or erasing: name, desktop, shell, extras, summary, build, keep.
- **Manage puzzles:** remove (asks, never the running or the last one), move up or down, rename, change pieces, update, choose
  the default and the waiting time, export and import a recipe (to take a puzzle to another computer).
- Making or changing a puzzle needs the account's password; choosing one to start does not.
