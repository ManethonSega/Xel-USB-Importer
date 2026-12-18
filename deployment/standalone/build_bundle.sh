#!/bin/sh
# Developer-side build/export only; no server or physical device access.
# Fail closed: no archive export unless disposable tool qualification passes.
set -eu
cd "$(dirname "$0")/../.."
image="${XEL_BUILD_IMAGE:-xel-usb-importer:0.3.0-dev}"
output="${1:-dist/xel-usb-importer-0.3.0-dev.tar}"
if [ -e "$output" ] || [ -e "$output.sha256" ] || [ -e "$output.inventory.txt" ]; then
    echo "Choose a fresh output path; no prior bundle will be overwritten." >&2
    exit 1
fi
docker build --file deployment/standalone/Dockerfile --tag "$image" .
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128m \
    --cap-drop ALL --security-opt no-new-privileges --entrypoint python "$image" /opt/xel-importer/qualify.py
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    --entrypoint python "$image" -m pip check
mkdir -p "$(dirname "$output")"
# noclobber prevents accidental replacement, even if a path appears during build.
(
    set -C
    docker run --rm --network none --entrypoint sh "$image" -c \
        'dpkg-query -W gddrescue sleuthkit testdisk; python -m pip freeze' > "$output.inventory.txt"
    docker image save "$image" > "$output"
    sha256sum "$output" > "$output.sha256"
)
printf '%s\n' "Development bundle created: $output (not hardware-qualified)"
