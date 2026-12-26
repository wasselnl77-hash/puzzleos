#!/bin/bash
# Negative control: break ONE rule of installing next to another system in a COPY of the installer and demand that the
# named tests of test_beside.py then FAIL. The files under console_files/ are never touched. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
src=$(cd "$here/../../console_files/usr/lib/puzzle" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
bad=0
# name | file | test class or method | python expression on s (the file text) giving the broken text
mutations=(
"copies that differ are not noticed|gpt.py|Analyze.test_broken_tables|s.replace('            if x == y:\\n','            if True:\\n')"
"hybrid MBR accepted|gpt.py|Analyze.test_mbr_hybrid_and_empty|s.replace('if any(t not in (0, 0xEE) for t in types):','if False:')"
"overlap accepted|gpt.py|Analyze.test_overlap_and_full_table|s.replace('if before and e.first <= before.last:','if False:')"
"foreign entries may differ between the copies|gpt.py|Analyze.test_broken_tables|s.replace('if not found or not all(is_ours(e) for e in found) or len({e.guid for e in found}) != 1:','if False:')"
"free space not aligned|gpt.py|Analyze.test_layouts_that_take_a_second_system|s.replace('align = MIB // self.sector','align = 1')"
"primary written first|gpt.py|PowerCut.test_while_adding|s.replace('for copy in order:','for copy in (table.primary,):')"
"unsound copy mixed in|gpt.py|PowerCut.test_while_finishing|s.replace('if p.ok and b.ok:  #','if True:  #')"
"dynamic disks accepted|beside.py|Analyze.test_refusals|s.replace('if e.type in MANAGED:','if False:')"
"disk in use accepted|beside.py|Analyze.test_refusals|s.replace('if c.get(\"children\") or [m for m in c.get(\"mountpoints\") or [] if m]:','if False:')"
"table may change after the confirmation|beside.py|Add.test_table_changed_after_the_confirmation|s.replace('if digest(t) != job[\"digest\"]:','if False:')"
"plan not checked before writing|beside.py|Add.test_wrong_plans_are_refused_before_writing|s.replace('or p[\"slot\"] in out or role_of','or False and role_of').replace('if p[\"first\"] != at or p[\"first\"] % align or p[\"last\"] > last or p[\"slot\"] not in t.free_slots()','if False')"
"written without a saved copy|beside.py|Add.test_no_backup_no_write|s.replace('if rc != 0 or \"start=\" not in out and t.entries:','if False:')"
"other entries not compared after writing|beside.py|Add.test_mismatch_after_writing_stops|s.replace('good = not new.damaged and new.array == array and _others_same(t, new, set(changes))','good = True')"
"format without proving the partition|beside.py|Verify.test_anything_odd_means_no_format|s.replace('    if not ok:\n        raise Refuse(\"the partition %s','    if False:\n        raise Refuse(\"the partition %s')"
"any mounted EFI partition will do|beside.py|Verify.test_loader_only_to_our_efi_partition|s.replace('raise Refuse(\"the EFI partition mounted','print(\"the EFI partition mounted')"
"lost boot entry ignored|beside.py|Verify.test_no_boot_entry_is_lost|s.replace('    if lost:\n','    if False:\n')"
"finished installation offered for removal|beside.py|Verify.test_finished_is_never_offered_for_removal|s.replace('a.unfinished = [e for e in t.entries if role_of(e, t.sector, UNFINISHED)]','a.unfinished = [e for e in t.entries if e.guid.endswith(TAG)]')"
"foreign partition can be removed|beside.py|Verify.test_remove_refuses_foreign_partitions|s.replace('if not e or not role_of(e, t.sector, UNFINISHED):','if not e:')"
"bootc installs the boot loader itself|engine.py|WholePlan.test_the_plan|s.replace('install += [\"--bootloader\", \"none\"]','pass')"
"bootupd gets the whole disk|engine.py|WholePlan.test_the_plan|s.replace('\"install\", \"--write-uuid\", \"/target\"','\"install\", \"--write-uuid\", \"--device\", d, \"/target\"')"
"free-space plan wipes the disk|engine.py|WholePlan.test_the_plan|s.replace('    if job:\n        ours(\"Checking the disk\", \"preflight\")','    if job:\n        add(Step(\"x\", [\"wipefs\", \"--all\", d]))\n        ours(\"Checking the disk\", \"preflight\")')"
"EFI partition of the installed system not mounted|beside.py|WholePlan.test_runs_through|s.replace('PARTUUID=%s /boot/efi vfat','PARTUUID=%s /nowhere vfat')"
"Windows counted as a failed start|beside.py|Menu.test_windows_entry|s.replace('\"    save_env unstick_try\"','\"    true\"')"
"count read after Unstick changed it|beside.py|Menu.test_our_block_is_the_first|s.replace('f.write(grub_block(ids) + rest)','f.write(rest + grub_block(ids))')"
"puzzle menu hides Windows|../../../../../system_files|Menu.test_puzzle_menu_keeps_the_menu_visible|"
"erase is the default|tui.py|Screens.test_free_space_is_the_default_and_has_its_own_confirmation|s.replace('[tr(\"Use only the free space: everything else stays\"), tr(\"Erase the whole disk\")],','[tr(\"Erase the whole disk\"), tr(\"Use only the free space: everything else stays\")],').replace('if i == 0:\n                self.free_space','if i == 1:\n                self.free_space')"
"yes is the default on the confirmation|tui.py|Screens.test_free_space_is_the_default_and_has_its_own_confirmation|s.replace('[tr(\"No, go back\"), tr(\"Yes: add PuzzleOS, keep everything else\")],','[tr(\"Yes: add PuzzleOS, keep everything else\"), tr(\"No, go back\")], selected=1,')"
"unsound copy not written first|gpt.py|PowerCut.test_repair_after_a_torn_first_copy_never_leaves_no_copy|s.replace('if table.primary.ok else (table.primary, table.backup)','if True else ()')"
"warnings saved into the sfdisk file|beside.py|Add.test_the_saved_copy_of_a_damaged_table_is_usable|s.replace('out = out[max(out.find(\"label:\"), 0):]','pass')"
"names another system looks for|beside.py|Verify.test_new_file_systems_take_no_name_another_system_may_look_for|s.replace('\"pzboot\"','\"boot\"')"
"another Linux swap and home used|engine.py|WholePlan.test_the_plan|s.replace('install += [\"--karg\", \"systemd.gpt_auto=0\"]','pass')"
"erasing removes the Fedora entries of other disks|engine.py|WholePlan.test_erase_plan_has_no_trace_of_it|s.replace('install += [\"--bootloader\", \"none\"]','if job: install += [\"--bootloader\", \"none\"]')"
"can be started while still marked unfinished|engine.py|WholePlan.test_the_plan|s.replace('    ours(\"Adding the start entry\", \"entry\")\\n','').replace('        ours(\"Finishing\", \"finish\")','        ours(\"Adding the start entry\", \"entry\")\\n        ours(\"Finishing\", \"finish\")')"
"entry after erasing not handled|beside.py|Verify.test_entry_after_erasing_the_whole_disk|s.replace('if \"parts\" not in job:','if False:')"
"whole disk file system shown as empty|disks.py|Analyze.test_a_whole_disk_file_system_is_not_called_empty|s.replace('if not lines and d.get(\"fstype\"):','if False:')"
"erasing a disk that changed|tui.py|Screens.test_erase_only_the_disk_that_was_confirmed|s.replace('unchanged=lambda: self.a[\"disk\"] in disks.installable_disks(self.lsblk())','unchanged=lambda: True')"
"missing start entry told as a broken install|tui.py|Screens.test_a_refused_start_entry_is_told_as_what_it_is|s.replace('step.argv == [beside.HELPER, \"entry\"]','False')"
"missing boot file accepted|beside.py|Loader|s.replace('if not os.path.isfile(s.p(TARGET + f)):','if False:')"
)
n=0
for m in "${mutations[@]}"; do
  IFS='|' read -r name file tests expr <<< "$m"
  [ -n "$expr" ] || continue
  n=$((n + 1)); d=$work/$n
  cp -r "$src" "$d"
  python3 - "$d/puzzlelib/$file" "$expr" <<'PY' || { echo "BROKEN MUTATION (text not found): $name"; bad=1; continue; }
import sys
p, e = sys.argv[1], sys.argv[2]
s = open(p).read()
t = eval(e, {"s": s})
sys.exit(t == s) if t == s else open(p, "w").write(t)
PY
  if TEST_LIB=$d PYTHONPATH=$here python3 -B -W ignore -m unittest "test_beside.$tests" > "$work/$n.log" 2>&1; then
    echo "NOT CAUGHT: $name"; bad=1
  elif grep -q "^Ran 0 tests" "$work/$n.log"; then
    echo "NO TEST RAN: $name"; bad=1
  else
    echo "caught: $name"
  fi
  rm -rf "$d"
done
[ $bad -eq 0 ] && echo "negative control OK: all $n mutations caught" || echo "NEGATIVE CONTROL FAILED"
exit $bad
