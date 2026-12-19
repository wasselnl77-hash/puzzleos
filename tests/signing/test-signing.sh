#!/bin/bash
# End-to-end test of tools/release.sh and the signature policy against a throwaway local registry and key.
# Needs podman, cosign, skopeo, jq (all in PuzzleOS); run it on the host, not in a box. No real key, no ghcr.io.
set -u
R=$(cd "$(dirname "$0")/../.." && pwd); T=$(mktemp -d); P=${PORT:-5077}; N=puzzleos-sigtest; fails=0
trap 'podman rm -f $N > /dev/null 2>&1; rm -rf "$T"' EXIT
ok() { if "${@:2}" > "$T/out" 2>&1; then echo "ok   $1"; else echo "FAIL $1"; tail -5 "$T/out"; fails=$((fails + 1)); fi; }
no() { if "${@:2}" > "$T/out" 2>&1; then echo "FAIL $1 (was accepted)"; fails=$((fails + 1)); else echo "ok   $1"; fi; }
podman run -d --rm --name $N -p 127.0.0.1:$P:5000 docker.io/library/registry:2 > /dev/null || exit 1; sleep 2
export PUZZLEOS_IMAGE=localhost:$P/puzzleos PUZZLEOS_KEYDIR=$T/key PUZZLEOS_PUB=$T/puzzleos.pub PUZZLEOS_YES=1 COSIGN_PASSWORD=test
img() { printf 'FROM scratch\nLABEL org.opencontainers.image.version=%s\nCOPY f /f\n' "$1" > "$T/Containerfile"; echo "$1" > "$T/f"; podman build -q -t "$PUZZLEOS_IMAGE:$1" "$T" > /dev/null && podman push -q --tls-verify=false "$PUZZLEOS_IMAGE:$1" "$PUZZLEOS_IMAGE:$2" && podman rmi "$PUZZLEOS_IMAGE:$1" > /dev/null; }
mkdir "$T/reg.d"; jq --arg s "localhost:$P/puzzleos" --arg k "$T/puzzleos.pub" -f "$R/build_files/signing-policy.jq" /etc/containers/policy.json > "$T/policy.json" || exit 1
sed "s|ghcr.io/wasselnl77-hash|localhost:$P|" "$R/build_files/puzzleos-registry.yaml" > "$T/reg.d/puzzleos.yaml"
pull() { rm -rf "$T/pull"; skopeo --policy "$T/policy.json" --registries.d "$T/reg.d" copy --src-tls-verify=false "docker://$PUZZLEOS_IMAGE:$1" "dir:$T/pull"; }
rel=$R/tools/release.sh
img v1 testing
no "release without a key is refused" "$rel"
ok "keygen" "$rel" keygen
no "keygen never replaces a key" "$rel" keygen
ok "testing needs no signature" pull testing
ok "release signs and promotes" "$rel"
ok "a signed latest is accepted" pull latest
ok "check says signed" "$rel" check
img evil latest
no "an unsigned latest is refused" pull latest
no "check says not signed" "$rel" check
img v2 testing
mv "$T/key" "$T/key.ours"; mv "$T/puzzleos.pub" "$T/ours.pub"
ok "someone else makes a key" "$rel" keygen
ok "and signs latest with it" "$rel"
cp "$T/ours.pub" "$T/puzzleos.pub"
no "a latest signed with a foreign key is refused" pull latest
mv "$T/key" "$T/key.theirs"; mv "$T/key.ours" "$T/key"
ok "releasing again with our key works" "$rel"
ok "and is accepted again" pull latest
# promote.sh itself must refuse: a signature for another image, and a foreign signature
img v3 testing; dg() { skopeo inspect --no-tags --tls-verify=false --format '{{.Digest}}' "docker://$PUZZLEOS_IMAGE:$1"; }
sign() { cosign sign --yes --key "$1" --tlog-upload=false --new-bundle-format=false --use-signing-config=false --upload=false --output-signature "$T/s" --output-payload "$T/p" --allow-http-registry "$PUZZLEOS_IMAGE@$2" > /dev/null 2>&1; }
before=$(dg latest)
sign "$T/key/cosign.key" "$before"; no "promote refuses our signature of a different image" "$R/tools/promote.sh" "$PUZZLEOS_IMAGE" "$(dg testing)" "$T/s" "$T/p" "$T/puzzleos.pub"
sign "$T/key.theirs/cosign.key" "$(dg testing)"; no "promote refuses a foreign signature" "$R/tools/promote.sh" "$PUZZLEOS_IMAGE" "$(dg testing)" "$T/s" "$T/p" "$T/puzzleos.pub"
ok "latest did not move" test "$(dg latest)" = "$before"
echo; [ $fails = 0 ] && echo "signing tests: PASS" || { echo "signing tests: $fails FAILED"; exit 1; }
