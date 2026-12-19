#!/bin/bash
# promote.sh IMAGE DIGEST SIGFILE PAYLOADFILE PUBKEY: attach a signature made by tools/release.sh, and only if it verifies
# with our public key, make that image :latest. Run by .github/workflows/promote.yml (and by tests/signing).
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
image=$1 d=$2 sig=$3 payload=$4 pub=$5
die() { echo "promote: $*" >&2; exit 1; }
[[ $d =~ ^sha256:[0-9a-f]{64}$ ]] || die "not a digest: $d"
http=() src=() dst=() one=()
case $image in localhost:*) http=(--allow-http-registry) src=(--src-tls-verify=false) dst=(--dest-tls-verify=false) one=(--tls-verify=false) ;; esac
# Check the signature itself before touching the registry
openssl dgst -sha256 -verify "$pub" -signature <(base64 -d "$sig") "$payload" || die "the signature is not from our key"
[ "$(jq -r '.critical.image."docker-manifest-digest"' "$payload")" = "$d" ] || die "the signature is for another image"
cosign attach signature "${http[@]}" --payload "$payload" --signature "$sig" "$image@$d"
cosign verify --key "$pub" --insecure-ignore-tlog=true "${http[@]}" "$image@$d" > /dev/null || die "does not verify, latest not changed"
# by digest: what was signed is what becomes latest, even if a new build finishes right now
for t in "latest-$(date -u +%Y%m%d)" latest; do
	skopeo copy -q --preserve-digests "${src[@]}" "${dst[@]}" "docker://$image@$d" "docker://$image:$t"
done
now=$(skopeo inspect --no-tags "${one[@]}" --format '{{.Digest}}' "docker://$image:latest")
[ "$now" = "$d" ] || die "latest is $now, expected $d"
echo "latest is now $d, signed"
