#!/bin/sh
# Intended for a clean development/CI runner, not a production TrueNAS host.
set -eu
cd "$(dirname "$0")/../.."
archive="${1:?Supply a trusted development bundle archive}"
expected="$(python3 deployment/standalone/bundle_metadata.py verify "$archive")"
# Refuse to skip a clean-load test if this image is already present.
if docker image inspect "$expected" >/dev/null 2>&1; then
    echo "Expected image already exists locally; use a clean runner for the round-trip check." >&2
    exit 1
fi
docker image load -i "$archive"
actual="$(docker image inspect --format '{{.Id}}' "$expected")"
[ "$actual" = "$expected" ] || { echo "Loaded image identity mismatch" >&2; exit 1; }
sh deployment/standalone/test_image.sh "$actual"
printf '%s\n' "PASS: independently loaded bundle and repeated offline qualification"
