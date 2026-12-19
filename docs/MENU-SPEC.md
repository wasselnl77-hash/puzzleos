# The puzzle menu (user idea, 2026-12-19, approved, not built)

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
