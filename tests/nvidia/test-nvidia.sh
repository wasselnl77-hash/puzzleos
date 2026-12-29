#!/bin/bash
# puzzle nvidia: says the right reason for every case. Fake card, fake mokutil, no root, no network.
# Run: bash tests/nvidia/test-nvidia.sh   SPDX-License-Identifier: Apache-2.0
R=$(cd "$(dirname "$0")/../.." && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok() { if eval "$2"; then pass=$((pass+1)); echo "PASS  $1"; else fail=$((fail+1)); echo "FAIL  $1"; echo "$out" | sed 's/^/      /'; fi; }
mkdir -p "$T/bin" "$T/etc/pki/akmods/certs"; touch "$T/etc/pki/akmods/certs/akmods-ublue.der"
fake() { printf '#!/bin/sh\n%s\n' "$2" > "$T/bin/$1"; chmod +x "$T/bin/$1"; }
fake lspci 'echo "01:00.0 VGA compatible controller: NVIDIA Corporation AD107 [GeForce RTX 4060]"'
fake sudo "echo \"\$*\" > $T/sudo"
fake mokutil "case \$1 in --sb-state) cat $T/sb ;; --test-key) cat $T/mok ;; esac"
state() { # card driver secureboot key running
    rm -rf "$T/sys" "$T/proc" "$T/sudo"; mkdir -p "$T/sys/bus/pci/devices/0000:01:00.0"
    echo 0x030000 > "$T/sys/bus/pci/devices/0000:01:00.0/class"
    [ "$1" = card ] && echo 0x10de > "$T/sys/bus/pci/devices/0000:01:00.0/vendor" || echo 0x1002 > "$T/sys/bus/pci/devices/0000:01:00.0/vendor"
    [ "$2" = driver ] && fake modinfo 'echo 620.85.02' || fake modinfo 'exit 1'
    [ "$3" = on ] && echo "SecureBoot enabled" > "$T/sb" || echo "SecureBoot disabled" > "$T/sb"
    case $4 in known) echo "k is already enrolled" ;; *) echo "k is not enrolled" ;; esac > "$T/mok"
    [ "$4" = waiting ] && mkdir -p "$T/sys/firmware/efi/efivars" && touch "$T/sys/firmware/efi/efivars/MokNew-605dab50"
    [ "$5" = runs ] && mkdir -p "$T/proc/driver/nvidia" && touch "$T/proc/driver/nvidia/version"
}
run() { out=$(PUZZLE_SYS=$T PATH="$T/bin:$PATH" bash "$R/system_files/usr/bin/puzzle-nvidia" "$@" 2>&1); rc=$?; }
has() { grep -qF -- "$1" <<< "$out"; }

state card driver on known runs; run
ok "everything runs" '[ $rc = 0 ] && has "RTX 4060" && has "620.85.02" && has "Running:      yes"'
state card driver on no no; run
ok "Secure Boot without the key: says which command" '[ $rc = 1 ] && has "NOT known. Run: puzzle nvidia key" && ! has "not the reason"'
state card driver on waiting no; run
ok "the key waits for the restart" 'has "Enroll MOK" && ! has "NOT known"'
state card driver on known no; run
ok "key known, still not running: the card may be too old" 'has "GTX 16" && has "journalctl"'
state card driver off no no; run
ok "Secure Boot off: no key needed, the card may be too old" 'has "no key needed" && has "GTX 16"'
state none driver off no no; run
ok "no NVIDIA card" '[ $rc = 1 ] && has "no NVIDIA card found" && ! has "GTX 16"'
state card none on no no; run
ok "the normal PuzzleOS has no driver" '[ $rc = 1 ] && has "not in this system" && ! has "Secure Boot"'
state card driver on no no; run key
ok "key: explains, also the 10 seconds, then asks mokutil" 'has "Enroll MOK" && has "10 seconds" && [ "$(cat "$T/sudo")" = "mokutil --import $T/etc/pki/akmods/certs/akmods-ublue.der" ]'
state card driver off no no; run key
ok "key: does nothing with Secure Boot off" '[ $rc = 0 ] && [ ! -e "$T/sudo" ]'
state card driver on known no; run key
ok "key: does nothing when it is known" '[ $rc = 0 ] && [ ! -e "$T/sudo" ]'
run nonsense
ok "wrong word" '[ $rc = 2 ]'
P=$(echo '{"default":[{"type":"reject"}],"transports":{"docker":{"x":[]}}}' | jq -c --arg s a/b --arg k /k -f "$R/build_files/signing-policy.jq" 2>&1); out=$P
ok "both release tags need our signature" '[ "$(jq -r ".transports.docker[\"a/b:latest\"][0].type + .transports.docker[\"a/b:nvidia\"][0].type + (.transports.docker|length|tostring)" <<< "$P")" = sigstoreSignedsigstoreSigned3 ]'
echo "$pass passed, $fail failed"; [ $fail = 0 ]
