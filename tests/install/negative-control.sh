#!/bin/bash
# Negative control: break ONE rule at a time in a COPY of the installer and demand that test_install.py then FAILS.
# The real files under console_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../console_files/usr/lib/puzzle" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
bad=0
# name | file | python expression on s (the file text) giving the broken text
mutations=(
"disk erased before the image is checked|puzzlelib/engine.py|s.replace('add(Step(\"Checking that PuzzleOS can be downloaded\"','(lambda x: None)(Step(\"Checking that PuzzleOS can be downloaded\"')"
"startup ignores the keyboard layout|puzzlelib/engine.py|s.replace('install += [\"--karg\", \"vconsole.keymap=\" + cfg.keymap, \"--karg\", \"vconsole.xkb_layout=\" + cfg.x11_layout]','pass')"
"stalled download waits forever|puzzlelib/engine.py|s.replace('        if step.stall:\\n','        if False:\\n')"
"failed download not repeated|puzzlelib/engine.py|s.replace('if rc == 0 or n == step.tries:','if True:')"
"cities missing from the time zones|puzzlelib/data.py|s.replace('\"zone.tab\"','\"zone1970.tab\"')"
"password in argv of openssl|puzzlelib/engine.py|s.replace('[\"openssl\", \"passwd\", \"-6\", \"-stdin\"], stdin=cfg.password','[\"openssl\", \"passwd\", \"-6\", cfg.password], stdin=cfg.password')"
"luks passphrase in argv|puzzlelib/engine.py|s.replace('\"--key-file\", \"-\", root], stdin=cfg.luks_passphrase','\"--key-file\", \"-\", root, cfg.luks_passphrase], stdin=cfg.luks_passphrase')"
"plain password instead of hash|puzzlelib/engine.py|s.replace('stdin=\"%s:@PWHASH@\\\\n\" % cfg.user','stdin=\"%s:%s\\\\n\" % (cfg.user, cfg.password)')"
"stdin logged|puzzlelib/engine.py|s.replace('(\"   (secret input)\" if step.stdin is not None and step.secret else \"\")','(\"  stdin=\" + step.stdin if step.stdin is not None else \"\")')"
"secret output logged|puzzlelib/engine.py|s.replace('            if not step.secret:\\n                self._w(line)','            self._w(line)')"
"environment inherited|puzzlelib/engine.py|s.replace('env = {\"PATH\": \"/usr/sbin:/usr/bin:/sbin:/bin\", \"LANG\": \"C\", \"LC_ALL\": \"C\", \"HOME\": \"/root\"}','env = dict(os.environ)')"
"signature not enforced|puzzlelib/engine.py|s.replace('install.append(\"--enforce-container-sigpolicy\")','pass')"
"official image not forced as update source|puzzlelib/engine.py|s.replace('cfg.image if cfg.custom_image else OFFICIAL_IMAGE','cfg.image')"
"layers unpacked in RAM while bootc installs|puzzlelib/engine.py|s.replace('add(Step(\"Installing PuzzleOS\", [\"mount\", \"--bind\", PULLTMP, \"/var/tmp\"]))','pass')"
"failed install keeps the disk busy through /var/tmp|puzzlelib/engine.py|s.replace('for argv in ([\"umount\", \"/var/tmp\"], ','for argv in (')"
"old header on a new partition survives|puzzlelib/engine.py|s.replace('add(Step(\"Preparing the disk\", [\"wipefs\", \"--all\", \"--force\", esp, boot, root]))','pass')"
"disk compared again after it was partitioned|puzzlelib/engine.py|s.replace('            unchanged = None\n','')"
"pull temp files in RAM|puzzlelib/engine.py|s.replace('env={\"TMPDIR\": PULLTMP}, ','')"
"image stored in RAM (no bind mount of the scratch volume)|puzzlelib/engine.py|s.replace('add(Step(\"Mounting the new system\", [\"mount\", \"--bind\", CSTORE, LIBCONT]))','pass')"
"home not a subvolume|puzzlelib/engine.py|s.replace('for sv in (\"root\", \"home\", \"_installtmp\")','for sv in (\"root\", \"_installtmp\")')"
"no fstab entry for /var/home|post-install.sh|s.replace('/var/home btrfs subvol=home','/home btrfs subvol=home')"
"failed step does not stop|puzzlelib/engine.py|s.replace('if rc != 0 and step.fatal:','if False:')"
"partitions accepted as target|puzzlelib/validate.py|s.replace('(vd[a-z]+|sd[a-z]+|xvd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+)','(vd[a-z]+[0-9]*|sd[a-z]+[0-9]*|xvd[a-z]+|nvme[0-9]+n[0-9]+(p[0-9]+)?|mmcblk[0-9]+)')"
"boot stick may be offered|puzzlelib/disks.py|s.replace('if n.get(\"fstype\") in (\"iso9660\", \"squashfs\") or n.get(\"label\") == ISO_LABEL:','if False:')"
"stick found by mount point is not checked|puzzlelib/disks.py|s.replace('if any(m in LIVE_MOUNTS or m.startswith(\"/run/initramfs/\") for m in _mounts(n)):','if False:')"
"mounted disks offered|puzzlelib/disks.py|s.replace('        if _mounts(n):\\n            return \"in use','        if False:\\n            return \"in use')"
"tiny disks offered|puzzlelib/disks.py|s.replace('if int(disk.get(\"size\") or 0) < min_bytes:','if False:')"
"loop devices offered|puzzlelib/disks.py|s.replace('if disk.get(\"type\") != \"disk\":','if False:').replace('if not DISK_NAME.fullmatch(name):','if False:')"
"upper case user names|puzzlelib/validate.py|s.replace('[a-z_][a-z0-9_-]*','[A-Za-z_][A-Za-z0-9_-]*')"
"root as user name|puzzlelib/validate.py|s.replace('\"root\", \"daemon\"','\"daemon\"')"
"host name with dots/underscores|puzzlelib/validate.py|s.replace('[a-z0-9]([a-z0-9-]*[a-z0-9])?','[a-z0-9._-]+')"
"tiny passwords|puzzlelib/validate.py|s.replace('MIN_PASSWORD = 4','MIN_PASSWORD = 0')"
"time zone path traversal|puzzlelib/validate.py|s.replace(' or \"..\" in tz','').replace('[A-Za-z0-9_+-]+(/','[A-Za-z0-9_.+-]+(/')"
"image ref may start with a dash|puzzlelib/validate.py|s.replace('[a-z0-9][a-zA-Z0-9._/-]*','[a-zA-Z0-9._/-]*')"
"restart starts a program from the pulled stick|puzzlelib/cli.py|s.replace('libc.reboot(0x01234567)', 'subprocess.run([\"systemctl\", \"reboot\"])')"
"installer pages left on the pulled stick|puzzlelib/cli.py|s.replace('libc.mlockall(1)', 'None')"
"stick pulled before reboot is typed|puzzlelib/tui.py|s.replace('Type: reboot', 'Remove the USB stick and type: reboot')"
"unsigned official image accepted|puzzlelib/cli.py|s.replace('return bool(rules) and all(','return True or all(')"
"bootc finalize not skipped|puzzlelib/engine.py|s.replace('[\"--skip-finalize\", \"--root-mount-spec\"','[\"--root-mount-spec\"')"
"root subvolume missing on kernel command line|puzzlelib/engine.py|s.replace(', \"--karg\", \"rootflags=subvol=root,compress=zstd:1\"]',']')"
"first-run wizard not skipped|post-install.sh|s.replace('touch \"\$D/etc/plasma-setup-done\"','true')"
"luks not passed to bootloader|puzzlelib/engine.py|s.replace('install += [\"--karg\", \"rd.luks.uuid=@LUKS_UUID@\"]','pass')"
)
mutations+=(
"bootc removes the Fedora entries of other disks|puzzlelib/engine.py|s.replace('install += [\"--bootloader\", \"none\", \"/target\"]','install += [\"/target\"]')"
"bootupd updates the firmware|puzzlelib/engine.py|s.replace('\"--write-uuid\", \"/target\"]','\"--write-uuid\", \"--update-firmware\", \"/target\"]')"
"boot loader not installed|puzzlelib/engine.py|s.replace('add(Step(\"Installing the boot loader\", inside','(lambda x: None)(Step(\"Installing the boot loader\", inside')"
"missing boot files not noticed|puzzlelib/engine.py|s.replace('add(Step(\"Installing the boot loader\", [\"test\"','(lambda x: None)(Step(\"Installing the boot loader\", [\"test\"')"
"no start entry|puzzlelib/engine.py|s.replace('add(Step(\"Adding the start entry\"','(lambda x: None)(Step(\"Adding the start entry\"')"
"computer without UEFI erased|puzzlelib/engine.py|s.replace('    add(Step(\"Checking the computer\", list(CHECK_UEFI)))\n','')"
"no UEFI told as a broken install|puzzlelib/tui.py|s.replace('or step and step.argv == engine.CHECK_UEFI','')"
"disk not compared again|puzzlelib/engine.py|s.replace('if not unchanged():','if False:')"
"wizard does not compare the disk|puzzlelib/tui.py|s.replace('unchanged=lambda: self.a[\"disk\"] in disks.installable_disks(self.lsblk()))','unchanged=None)')"
"equal disks not told apart|puzzlelib/disks.py|s.replace('for k in (\"serial\", \"wwn\", \"ptuuid\")','for k in ()')"
"serial not asked for|puzzlelib/disks.py|s.replace(',SERIAL,WWN,PTUUID','')"
"whole disk file system shown as empty|puzzlelib/disks.py|s.replace('if not lines and d.get(\"fstype\"):','if False:')"
"refused start entry told as a broken install|puzzlelib/tui.py|s.replace('if step and step.argv[0] == \"efibootmgr\":','if False:')"
)
mutations+=(
"dead start entries stay|puzzlelib/engine.py|s.replace('add(Step(\"Removing dead start entries\", list(firmware.DELETE)','(lambda x: None)(Step(\"Removing dead start entries\", list(firmware.DELETE)')"
"entries of a copied disk removed|puzzlelib/firmware.py|s.replace(' and seen.count(ident) == 1','')"
"copy plugged in during the install ignored|puzzlelib/firmware.py|s.replace(' and m.group(2).lower() not in still_there','')"
"entries of every disk removed|puzzlelib/firmware.py|s.replace('if on == disk and kind','if kind').replace('re.escape(disk) + r\"p?([0-9]+)\", path','r\".*?([0-9]+)\", path')"
"entries of data partitions removed|puzzlelib/firmware.py|s.replace(' and kind == ESP_TYPE','')"
"the firmware's own long entries removed|puzzlelib/firmware.py|s.replace('FILE_ON_PARTITION.match(','FILE_ON_PARTITION.search(')"
"partition number not compared|puzzlelib/firmware.py|s.replace('== int(m.group(1))','is not None')"
"the entry we started from removed|puzzlelib/firmware.py|s.replace('number == current.group(1) or ','')"
"a reused number removed|puzzlelib/firmware.py|s.replace('before.get(number) != text or ','')"
"a number listed twice believed|puzzlelib/firmware.py|s.replace('if k not in twice','')"
"unreadable disks after erasing believed|puzzlelib/firmware.py|s.replace(' or not any(on == disk for _, _, on in now.values())','')"
"output of a failed command believed|puzzlelib/engine.py|s.replace('out.strip() if rc == 0 else \"\"','out.strip()')"
)
for m in "${mutations[@]}"; do
  IFS='|' read -r name file code <<<"$m"
  rm -rf "$work/lib"; cp -r "$src" "$work/lib"
  python3 - "$work/lib/$file" "$code" <<'PY'
import sys
p, code = sys.argv[1], sys.argv[2]
s = open(p).read()
new = eval(code)
if new == s:
    sys.exit("MUTATION DID NOT CHANGE THE FILE")
open(p, "w").write(new)
PY
  [ $? -eq 0 ] || { echo "BROKEN MUTATION: $name"; bad=1; continue; }
  if TEST_LIB="$work/lib" python3 -B -W ignore "$here/test_install.py" >/dev/null 2>&1; then
    echo "NOT CAUGHT (tests still pass): $name"; bad=1
  else
    echo "caught: $name"
  fi
done
# the unmutated copy must still pass, or "caught" above would mean nothing
rm -rf "$work/lib"; cp -r "$src" "$work/lib"
TEST_LIB="$work/lib" python3 -B -W ignore "$here/test_install.py" >/dev/null 2>&1 || { echo "UNMUTATED COPY FAILS"; bad=1; }
[ $bad -eq 0 ] && echo "negative control OK: all ${#mutations[@]} mutations caught" || echo "negative control FAILED"
exit $bad
