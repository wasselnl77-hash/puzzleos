#!/bin/bash
# REAL btrfs test for Put. Run it as root INSIDE A VM (it makes a loop device and mounts file systems). NOT run yet.
#   sudo PUT_VM_TEST=yes bash tests/put/vm-btrfs.sh
# It does not touch /var/home: it copies Put's code, points the copy's compiled-in SUBVOL at a throw-away btrfs on a
# loop file, and drives the root helper directly (pkexec/polkit are a separate manual check, printed at the end).
# SPDX-License-Identifier: Apache-2.0
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
[ "$(id -u)" = 0 ] || { echo "run as root, in a VM"; exit 2; }
[ "${PUT_VM_TEST:-}" = yes ] || { echo "set PUT_VM_TEST=yes (this creates loop devices and mounts)"; exit 2; }
if [ "${PUT_FORCE:-}" != yes ] && command -v systemd-detect-virt >/dev/null && ! systemd-detect-virt -q; then
  echo "this does not look like a VM; set PUT_FORCE=yes if you really mean it"; exit 2
fi
for t in mkfs.btrfs btrfs losetup mkfs.ext4 runuser python3; do command -v $t >/dev/null || { echo "missing: $t"; exit 2; }; done

W=$(mktemp -d /var/tmp/put-vm.XXXXXX)
MNT=$W/mnt; MNT2=$W/ext4; CODE=$W/code
LOOP=""; LOOP2=""
cleanup() {
  cd /; umount "$MNT" 2>/dev/null; umount "$MNT2" 2>/dev/null
  [ -n "$LOOP" ] && losetup -d "$LOOP" 2>/dev/null; [ -n "$LOOP2" ] && losetup -d "$LOOP2" 2>/dev/null
  rm -rf "$W"
}
trap cleanup EXIT
pass=0; fail=0
check() { if [ "$2" = 0 ]; then pass=$((pass+1)); echo "PASS  $1"; else fail=$((fail+1)); echo "FAIL  $1  ${3:-}"; fi; }
ok() { "$@" >/dev/null 2>&1; }

mkdir -p "$MNT" "$MNT2" "$CODE"
truncate -s 400M "$W/btrfs.img"; LOOP=$(losetup --find --show "$W/btrfs.img")
mkfs.btrfs -q -f "$LOOP" && mount "$LOOP" "$MNT" || { echo "could not make btrfs"; exit 2; }
btrfs subvolume create "$MNT/home" >/dev/null
id put-tester >/dev/null 2>&1 || useradd -M -d "$MNT/home/put-tester" put-tester
mkdir -p "$MNT/home/put-tester"; chown put-tester: "$MNT/home/put-tester"

# Copy of the code with the compiled-in paths redirected to the test fs.
cp -r "$here/system_files/usr/lib/put" "$CODE/lib"; cp -r "$here/system_files/usr/libexec/put" "$CODE/libexec"
sed -i "s|^SUBVOL = .*|SUBVOL = \"$MNT/home\"|" "$CODE/lib/putlib.py"
sed -i "s|^_lib = \"/usr/lib/put\"|_lib = \"$CODE/lib\"|" "$CODE/libexec/put-helper"
chmod 755 "$CODE/libexec/put-helper"; chmod -R a+rX "$CODE"
helper() { python3 -I "$CODE/libexec/put-helper" "$@"; }
asuser() { runuser -u put-tester -- env HOME="$MNT/home/put-tester" PUT_LIB="$CODE/lib" XDG_STATE_HOME="$W/state" "$@"; }
put() { asuser python3 -I "$here/system_files/usr/bin/put" "$@"; }
H=$MNT/home/put-tester

echo "# supported?"
out=$(put status --json); echo "$out" | grep -q '"supported": true'; check "status: supported on a btrfs subvolume" $? "$out"

echo "# snapshot"
echo "v1" > "$H/a.txt"; chown put-tester: "$H/a.txt"; sleep 1
helper snap "first" >"$W/o1" 2>&1; check "snap: helper exits 0" $? "$(cat "$W/o1")"
[ -d "$MNT/home/.put/1" ]; check "snap: .put/1 exists" $?
btrfs subvolume show "$MNT/home/.put/1" >/dev/null 2>&1; check "snap: .put/1 is a btrfs subvolume" $?
btrfs property get -ts "$MNT/home/.put/1" ro 2>/dev/null | grep -q 'ro=true'; check "snap: it is READ-ONLY" $?
! touch "$MNT/home/.put/1/put-tester/new" 2>/dev/null; check "snap: writing into a snapshot fails" $?
[ -f "$MNT/home/.put/1.json" ] && [ "$(stat -c %u "$MNT/home/.put")" = 0 ]; check "snap: metadata written, .put owned by root" $?
[ ! -e "$MNT/home/.put/1/.put/1" ]; check "snap: no recursion (.put/1 does not contain itself)" $?
[ "$(stat -c %a "$MNT/home/.put")" = 755 ]; check ".put mode 755" $?
! asuser touch "$MNT/home/.put/evil" 2>/dev/null; check "user cannot write into .put" $?

echo "# put back"
echo "v2 longer" > "$H/a.txt"; chown put-tester: "$H/a.txt"
helper snap "second" >/dev/null 2>&1
put back "$H/a.txt" --json >"$W/o2" 2>&1; check "back: exits 0" $? "$(cat "$W/o2")"
f=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["restored"])' "$W/o2" 2>/dev/null)
[ "$(cat "$f" 2>/dev/null)" = v1 ] && [ "$(cat "$H/a.txt")" = "v2 longer" ]; check "back: old version next to the current, current untouched" $?
[ "$(stat -c %U "$f" 2>/dev/null)" = put-tester ]; check "back: the copy belongs to the user (not root)" $?
put changed 1 --json | grep -q '"changed": \["a.txt"\]'; check "changed: sees a.txt" $?
rm "$H/a.txt"
put deleted --json | grep -q 'a.txt'; check "deleted: ghost file listed" $?

echo "# pin, rename, delete"
helper pin 1 "keep" >/dev/null 2>&1; helper rename 2 "two" >/dev/null 2>&1
put list --json | python3 -c 'import json,sys;l=json.load(sys.stdin);sys.exit(0 if l[0]["pinned"] and l[1]["name"]=="two" else 1)'; check "pin + rename visible to the user" $?
helper delete 2 >/dev/null 2>&1; [ ! -e "$MNT/home/.put/2" ] && ! btrfs subvolume show "$MNT/home/.put/2" >/dev/null 2>&1; check "delete: subvolume gone" $?
helper snap "after delete" >"$W/o3" 2>&1; grep -q '"number": 3' "$W/o3"; check "numbers: never reused (next is 3, not 2)" $?

echo "# auto + prune"
for i in $(seq 1 30); do helper auto >/dev/null 2>&1; done
n=$(btrfs subvolume list -o "$MNT/home" 2>/dev/null | grep -c '\.put/'); [ "$n" -ge 24 ] && [ "$n" -le 30 ]; check "prune: ~24 hourly + pinned + manual remain ($n subvolumes)" $?
[ -d "$MNT/home/.put/1" ]; check "prune: pinned #1 survived" $?
newest=$(ls "$MNT/home/.put" | grep -E '^[0-9]+$' | sort -n | tail -1); [ -d "$MNT/home/.put/$newest" ]; check "prune: newest survived" $?
listed=$(ls "$MNT/home/.put" | grep -cE '^[0-9]+$'); [ "$listed" = "$n" ]; check "prune: folders on disk match btrfs subvolume list" $? "$listed vs $n"

echo "# low space: fill the disk past 90 %"
fallocate -l 330M "$MNT/home/bigfile" 2>/dev/null || dd if=/dev/zero of="$MNT/home/bigfile" bs=1M count=330 2>/dev/null
sync; df -P "$MNT" | tail -1
helper auto >"$W/o4" 2>&1; check "low-space: auto finishes without crashing" $? "$(cat "$W/o4")"
newest=$(ls "$MNT/home/.put" | grep -E '^[0-9]+$' | sort -n | tail -1)
[ -d "$MNT/home/.put/1" ] && [ -d "$MNT/home/.put/$newest" ]; check "low-space: pinned and newest are still there" $?
rm -f "$MNT/home/bigfile"

echo "# bad input"
for a in "pin abc" "pin 1;ls" "delete ../1" "bogus"; do
  ! helper $a >/dev/null 2>&1; check "helper rejects: $a" $?
done
! helper snap "$(printf 'a\nb')" >/dev/null 2>&1; check "helper rejects a newline in a note" $?

echo "# unsupported detection"
mkdir "$MNT/plain"; chown put-tester: "$MNT/plain"
cp "$CODE/lib/putlib.py" "$W/putlib-plain.py"
mkdir -p "$W/plainlib"; sed "s|^SUBVOL = .*|SUBVOL = \"$MNT/plain\"|" "$CODE/lib/putlib.py" > "$W/plainlib/putlib.py"
out=$(runuser -u put-tester -- env HOME="$MNT/plain" PUT_LIB="$W/plainlib" python3 -I "$here/system_files/usr/bin/put" status --json)
echo "$out" | grep -q '"supported": false' && echo "$out" | grep -qi 'subvolume'; check "a plain folder on btrfs: unsupported, says 'subvolume'" $? "$out"
truncate -s 64M "$W/ext4.img"; LOOP2=$(losetup --find --show "$W/ext4.img"); mkfs.ext4 -q "$LOOP2"; mount "$LOOP2" "$MNT2"; mkdir "$MNT2/home"; chmod 777 "$MNT2/home"
mkdir -p "$W/extlib"; sed "s|^SUBVOL = .*|SUBVOL = \"$MNT2/home\"|" "$CODE/lib/putlib.py" > "$W/extlib/putlib.py"; chmod -R a+rX "$W"
out=$(runuser -u put-tester -- env HOME="$MNT2/home" PUT_LIB="$W/extlib" python3 -I "$here/system_files/usr/bin/put" status --json)
echo "$out" | grep -q '"supported": false' && echo "$out" | grep -qi 'btrfs'; check "ext4: unsupported, says 'btrfs'" $? "$out"

echo
echo "$pass passed, $fail failed"
cat <<'TXT'

Still to check BY HAND on a real PuzzleOS install (needs a desktop session, polkit and ostree):
  1. findmnt -T /var/home; stat -c %i /var/home   -> btrfs and inode 256? If not, Put says "unsupported": decide how to make
     /var/home a subvolume (installer or a first-boot step).
  2. As the logged-in user, no sudo:  put snap "test"   -> no password prompt (polkit allow_active). Then  put delete 1  -> asks for
     the admin password. In put-gui, right-click the timeline > Pin works without a prompt.
  3. systemctl list-timers put-auto.timer ; systemctl start put-auto.service ; put list
  4. bootc upgrade (or switch to a newer image) -> does /run/ostree/staged-deployment appear, and does put-update.service run
     (journalctl -u put-update) and make a snapshot "before update to <version>"?  Check what bootc status --json prints for staged.image.version.
  5. Dolphin: right-click a file -> "Older versions..." and a folder -> "Show deleted files here" (service menus need the executable bit).
TXT
[ "$fail" = 0 ]
