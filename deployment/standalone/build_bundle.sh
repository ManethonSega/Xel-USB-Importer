#!/bin/sh
# Developer-side build/export only. The script never connects original media.
set -eu
cd "$(dirname "$0")/../.."
version="$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])')"
image="${XEL_BUILD_IMAGE:-xel-usb-importer:$version-dev}"
base="${XEL_BASE_IMAGE:-python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64}"
output="${1:-dist/xel-usb-importer-$version-dev.tar}"
revision="${GITHUB_SHA:-unknown}"
for file in "$output" "$output.sha256" "$output.inventory.txt" "$output.manifest.json" "$output.config.tar.gz" "$output.c-config.tar.gz" "$output.dplus-disabled.tar.gz"; do
    if [ -e "$file" ] || [ -L "$file" ]; then
        echo "Choose a fresh output path; no prior bundle will be overwritten." >&2; exit 1
    fi
done
# Resolve a mutable build tag for this run, record the exact digest used.
docker pull --platform linux/amd64 "$base"
resolved="$(docker image inspect --format '{{index .RepoDigests 0}}' "$base")"
case "$resolved" in *@sha256:*) ;; *) echo "No pinned base digest" >&2; exit 1;; esac
rust_base="rust:1.89.0-bookworm"
docker pull --platform linux/amd64 "$rust_base"
rust_resolved="$(docker image inspect --format '{{index .RepoDigests 0}}' "$rust_base")"
case "$rust_resolved" in *@sha256:*) ;; *) echo "No pinned Rust base digest" >&2; exit 1;; esac
DOCKER_BUILDKIT=1 docker build --platform linux/amd64 --file deployment/standalone/Dockerfile \
    --build-arg "BASE_IMAGE=$resolved" --build-arg "RUST_IMAGE=$rust_resolved" --build-arg "SOURCE_REVISION=$revision" --tag "$image" .
if [ "${XEL_PAIRED_TESTS:-false}" = true ]; then
    # Exercise the two affected engines in the exact offline runtime.
    docker run --rm --pull never --network none --read-only --cpus 2 --memory 2g \
        --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m \
        --tmpfs /run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid=10001,gid=10001 \
        --cap-drop ALL --security-opt no-new-privileges -e XEL_EXPERIMENTAL_UNEARTH=1 \
        -e XEL_MANAGED_USB=1 -e R5_TEST_RECOVERY_OUTPUTS=1 -i --entrypoint python "$image" - < tests/lab_r5_packaged.py
    docker run --rm --network none --read-only --cap-drop ALL --entrypoint python "$image" -c 'from xel_importer import managed_usb,app; print("Managed runtime loaded")'
else
    sh deployment/standalone/test_image.sh "$image"
fi
id="$(docker image inspect --format '{{.Id}}' "$image")"
mkdir -p "$(dirname "$output")"
# Prepare all outputs in a fresh staging directory, then publish with exclusive
# hardlinks. Never overwrite an earlier bundle even if paths appear during build.
stage="$(mktemp -d "$(dirname "$output")/.xel-bundle.XXXXXX")"
archive="$stage/$(basename "$output")"
trap 'rm -rf -- "$stage"' EXIT HUP INT TERM
docker run --rm --pull never --network none --read-only --cap-drop ALL --security-opt no-new-privileges --entrypoint sh "$image" -c \
    'set -eu; printf "%s\n" "=== OS packages (all installed) ==="; dpkg-query -W -f="\${Package}\t\${Version}\t\${Architecture}\n"; printf "%s\n" "=== Python packages ==="; python -m pip freeze --all; printf "%s\n" "=== Wheel hashes ==="; cat /opt/xel-importer/wheel-sha256.txt; printf "%s\n" "=== Executable hashes ==="; cat /opt/xel-importer/tool-sha256.txt; cat /opt/xel-run225-tools/run225-tool-lock.json; printf "%s\n" "=== Independent DFTT corpus hashes ==="; sha256sum /opt/xel-importer/tests/data/dftt/*.zip; printf "%s\n" "=== Unearth source and binary provenance ==="; cat /opt/xel-importer/unearth-provenance.json /opt/xel-importer/licenses/rust/inventory.json; printf "%s\n" "NIST CFReDS test-only corpus: https://cfreds-archive.nist.gov/dfr-test-images.html" "NIST copyright/disclaimer: https://www.nist.gov/copyrights-disclaimers"; sha256sum /opt/xel-importer/native-corpus/dfr-01-ext.dd.bz2; printf "%s\n" "=== CycloneDX SBOM ==="; cat /opt/xel-importer/licenses/sbom.cdx.json' > "$archive.inventory.txt"
docker image save "$image" > "$archive"
# This companion includes only source-controlled, non-secret installation templates.
tar -czf "$archive.config.tar.gz" deployment/c/compose.example.yaml deployment/c/xel-importer.service.example deployment/c/host_preflight.py deployment/c/source-policy.example.json \
    deployment/dplus/compose.example.yaml deployment/dplus/README.md deployment/dplus/static-policy.example.json deployment/dplus/ticket.example.json deployment/dplus/xel_dplus_host.py deployment/dplus/install_hotplug.sh deployment/dplus/99-xel-dplus-hotplug.rules deployment/dplus/xel-dplus-hotplug@.service deployment/dplus/host-policy.default.json xel_importer/dplus_hotplug.py docs/RUN_13.md xel_importer/dplus_authority.py xel_importer/dplus_adapter.py deployment/demo/compose.example.yaml deployment/standalone/guest_install.py deployment/standalone/bundle_metadata.py docs/INSTALL_0_10.md docs/RUN_11_TEST_KIT.md deployment/standalone/README.md deployment/README.md docs/RUN_6.md docs/RUN_6_ARCHITECTURE.md docs/RUN_9_ARCHITECTURE.md deployment/c/xel-c-authority.service.example deployment/c/authority-policy.example.json deployment/c/authority-ticket.example.json deployment/c/authority-compose.override.example.yaml deployment/c/lab_read.py docs/RUN_12.md docs/RUN_14.md xel_importer/import_grants.py xel_importer/__init__.py xel_importer/c_authority.py xel_importer/c_profile.py xel_importer/c_client.py xel_importer/c_source.py xel_importer/protected_worker.py xel_importer/devices.py xel_importer/fixtures.py xel_importer/raw_fixture.py xel_importer/filesystems.py xel_importer/storage.py
tar -czf "$archive.c-config.tar.gz" deployment/c/compose.example.yaml deployment/c/xel-importer.service.example deployment/c/inventory.py deployment/c/udev_inventory.py deployment/c/host_preflight.py deployment/c/source-policy.example.json deployment/standalone/guest_install.py deployment/standalone/bundle_metadata.py docs/INSTALL_0_10.md docs/RUN_11_TEST_KIT.md deployment/standalone/README.md docs/RUN_6.md docs/RUN_6_ARCHITECTURE.md docs/RUN_9_ARCHITECTURE.md deployment/c/xel-c-authority.service.example deployment/c/authority-policy.example.json deployment/c/authority-ticket.example.json deployment/c/authority-compose.override.example.yaml deployment/c/lab_read.py docs/RUN_12.md docs/RUN_14.md deployment/c/xel-c-mounted.conf.example deployment/c/compose.mounted.example.yaml --verbatim-files-from -T deployment/standalone/import_service_modules.txt
tar -czf "$archive.dplus-disabled.tar.gz" deployment/dplus/compose.example.yaml deployment/dplus/compose.mounted.example.yaml deployment/dplus/mounted.example.json deployment/dplus/fd_probe.py deployment/dplus/ddrescue_probe.py deployment/dplus/README.md deployment/dplus/static-policy.example.json deployment/dplus/ticket.example.json deployment/dplus/xel_dplus_host.py deployment/dplus/install_hotplug.sh deployment/dplus/99-xel-dplus-hotplug.rules deployment/dplus/xel-dplus-hotplug@.service deployment/dplus/host-policy.default.json docs/RUN_13.md docs/RUN_14.md deployment/standalone/README.md docs/RUN_6.md docs/RUN_6_ARCHITECTURE.md docs/RUN_9_ARCHITECTURE.md --verbatim-files-from -T deployment/standalone/import_service_modules.txt
(cd "$stage" && sha256sum "$(basename "$archive")" > "$(basename "$archive").sha256")
python3 deployment/standalone/bundle_metadata.py create "$archive" "$id" "$resolved" "$revision" > "$archive.manifest.json"
python3 deployment/standalone/bundle_metadata.py verify "$archive"
for suffix in .inventory.txt .config.tar.gz .c-config.tar.gz .dplus-disabled.tar.gz .sha256 .manifest.json ""; do
    ln "$archive$suffix" "$output$suffix"
done
printf '%s\n' "Development bundle created: $output (not hardware-qualified)"
