#!/bin/bash
# Disposable CI only. No installation on a real NAS or access to USB disks.
set -euo pipefail
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_ACTIONS" = true
image="$(python3 deployment/standalone/bundle_metadata.py verify dist/xel-dev-linux-amd64.tar)"
# Fixture tools belong to the runner. Application code and the native reader
# must already be in the archive. Do not fetch packages or rebuild a reader.
for tool in debugfs mkfs.ext4 losetup blkid setpriv; do command -v "$tool" >/dev/null; done
sudo systemctl stop smbd.service nmbd.service || true
for unit in udisks2.service autofs.service; do
  state=$(systemctl show --property=LoadState --value "$unit" || true)
  if [ "$state" != not-found ]; then
    sudo systemctl mask --runtime --now "$unit"
    sudo systemctl reset-failed "$unit" || true
  fi
done
mkdir -p evidence/mounted-oci
sudo env CI=true GITHUB_ACTIONS=true RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" GITHUB_SHA="$GITHUB_SHA" \
  PLAYWRIGHT_BROWSERS_PATH="$RUNNER_TEMP/xel-browser" PYTHONPATH="$PWD/tests:$PWD" \
  PATH="/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" "$(command -v python)" -B tests/lab_run225_offline_host.py \
  "$PWD/evidence/mounted-oci" "$image" 2>&1 | tee evidence/mounted-oci.txt
