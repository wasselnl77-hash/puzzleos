#!/bin/sh
# The built initramfs tree, run in a user namespace: real process 1, password check, flsh, spare-root and ostree on a
# throwaway system. Not a boot: no kernel, drivers, LUKS, btrfs or SELinux.
# Usage: namespace.sh STAGE   (STAGE: the tree kept by build_files/flshbos/mkspare.py --stage STAGE)
# Needs unshare with subordinate user ids. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
stage=$(cd "${1:?usage: namespace.sh STAGE}" && pwd) || exit 1
top=$(mktemp -d) || exit 1
timeout 580 unshare --map-root-user --map-auto -m -p -f sh -c '
    stage=$1 top=$2 here=$3
    mount -t tmpfs -o size=600m none "$top" && cp -a "$stage/." "$top/" && chown -R 0:0 "$top" &&
        chmod 4755 "$top/usr/bin/spare-root" || exit 1
    mount --rbind /dev "$top/dev" && mount -t proc proc "$top/proc" && mount -t tmpfs none "$top/tmp" &&
        mount -t tmpfs none "$top/run" && chmod 1777 "$top/tmp" || exit 1
    cp "$here/namespace_prepare.py" "$here/namespace_drive.py" "$top/root/"
    chroot "$top" /usr/bin/python3 -I -B /root/namespace_prepare.py || exit 1
    exec chroot "$top" /usr/bin/python3 -I -B -u /root/namespace_drive.py
' sh "$stage" "$top" "$here" 2>&1 | grep -aE '^(ok|FAIL|----)|Traceback|Error' > "$top.log"
rmdir "$top"
cat "$top.log"
ok=$(grep -c '^ok' "$top.log")
bad=$(grep -cvE '^ok' "$top.log")
rm -f "$top.log"
echo "$ok ok, $bad not"
[ "$ok" -ge 25 ] && [ "$bad" -eq 0 ]
