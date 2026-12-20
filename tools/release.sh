#!/bin/bash
# Release PuzzleOS: sign the current :testing image with the key on THIS machine and make it :latest.
#   tools/release.sh keygen          once: make the key pair (you choose the password)
#   tools/release.sh [TAG]           sign TAG (default: testing) and promote it
#   tools/release.sh check [TAG]     is TAG (default: latest) signed with our key?
# The key makes the signature here; GitHub only attaches it. The private key never leaves ~/.config/puzzleos-signing and is never given to GitHub: someone with access to the
# GitHub account can push images, but installed systems refuse a :latest that this key did not sign.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
IMAGE=${PUZZLEOS_IMAGE:-ghcr.io/wasselnl77-hash/puzzleos}
KEYDIR=${PUZZLEOS_KEYDIR:-$HOME/.config/puzzleos-signing}
REPO=$(cd "$(dirname "$0")/.." && pwd)
PUB=${PUZZLEOS_PUB:-$REPO/system_files/etc/pki/containers/puzzleos.pub}
HTTP=(); TLS=()
case $IMAGE in localhost:*) HTTP=(--allow-http-registry); TLS=(--tls-verify=false) ;; esac   # tests only
die() { echo "release: $*" >&2; exit 1; }
digest() { skopeo inspect --no-tags "${TLS[@]}" --format '{{.Digest}}' "docker://$IMAGE:$1"; }
verify() { cosign verify --key "$PUB" --insecure-ignore-tlog=true "${HTTP[@]}" "$IMAGE@$1" > /dev/null 2>&1; }

case ${1:-} in
keygen)
	[ ! -e "$KEYDIR/cosign.key" ] || die "there is already a key in $KEYDIR (systems trust it; keep it)"
	mkdir -p "$KEYDIR" "$(dirname "$PUB")"; chmod 700 "$KEYDIR"
	echo "Choose a password for the signing key. Nobody can recover it."
	(cd "$KEYDIR" && cosign generate-key-pair)
	chmod 600 "$KEYDIR/cosign.key"; cp "$KEYDIR/cosign.pub" "$PUB"
	echo "Done. Back up $KEYDIR/cosign.key somewhere safe (not on GitHub), and commit $PUB."
	;;
check)
	d=$(digest "${2:-latest}"); echo "$IMAGE:${2:-latest} = $d"
	if verify "$d"; then echo "signed with our key"; else die "NOT signed with our key"; fi
	;;
*)
	tag=${1:-testing}
	[ -f "$KEYDIR/cosign.key" ] || die "no key yet: run tools/release.sh keygen"
	cmp -s "$KEYDIR/cosign.pub" "$PUB" || die "the key in $KEYDIR does not match $PUB"
	d=$(digest "$tag"); old=$(digest latest 2> /dev/null || echo none)
	echo "Release $IMAGE:$tag"; echo "  new latest: $d"; echo "  now latest: $old"
	skopeo inspect --no-tags "${TLS[@]}" --format '  version:    {{index .Labels "org.opencontainers.image.version"}}  built {{.Created}}' "docker://$IMAGE@$d"
	[ "$d" != "$old" ] || { verify "$d" && die "this image is already latest and signed"; }
	if [ -z "${PUZZLEOS_YES:-}" ]; then
		run=$(rpm-ostree status -b --json 2> /dev/null | jq -r '.deployments[0]["container-image-reference-digest"] // empty' 2> /dev/null || true)
		[ "$run" = "$d" ] || die "this computer runs ${run:-something else}, not $d. Switch to $IMAGE:$tag, restart, test it, then release it. (Untested on purpose: PUZZLEOS_YES=1)"
	fi
	if [ -z "${PUZZLEOS_YES:-}" ]; then read -r -p "Did you test this image? Type yes to sign it: " a; [ "$a" = yes ] || die "stopped, nothing changed"; fi
	W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
	cosign sign --yes --key "$KEYDIR/cosign.key" --tlog-upload=false --new-bundle-format=false --use-signing-config=false \
		--upload=false --output-signature "$W/sig" --output-payload "$W/payload" "${HTTP[@]}" "$IMAGE@$d" > /dev/null
	[ -s "$W/sig" ] && [ -s "$W/payload" ] || die "signing failed, nothing changed"
	if [ ${#HTTP[@]} -gt 0 ]; then "$REPO/tools/promote.sh" "$IMAGE" "$d" "$W/sig" "$W/payload" "$PUB"; exit; fi
	# GitHub attaches the signature, checks it and moves latest (promote.yml): no registry login needed here.
	python3 -I - "$d" "$W/sig" "$W/payload" <<'PY'
import base64, json, os, sys, urllib.request
d, sig, payload = sys.argv[1:]
token = os.environ.get("GITHUB_TOKEN") or open(os.path.expanduser("~/Dokumente/tokens/GITHUB token")).read().strip()
b64 = lambda f: base64.b64encode(open(f, "rb").read()).decode()
body = {"ref": "main", "inputs": {"digest": d, "signature": b64(sig), "payload": b64(payload)}}
urllib.request.urlopen(urllib.request.Request(
    "https://api.github.com/repos/wasselnl77-hash/puzzleos/actions/workflows/promote.yml/dispatches",
    json.dumps(body).encode(), {"Authorization": "Bearer " + token, "User-Agent": "puzzleos-release",
                                "Accept": "application/vnd.github+json"}, method="POST"))
PY
	echo "Signed. GitHub is checking the signature and moving latest (Actions > Promote to latest)."
	echo "In a minute: tools/release.sh check"
	;;
esac
