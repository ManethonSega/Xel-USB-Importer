#!/bin/bash
# Disposable CI only. No installation on a real NAS or access to USB disks.
set -euo pipefail
test "$RUNNER_ENVIRONMENT" = github-hosted
test "$GITHUB_ACTIONS" = true
image="$(python3 deployment/standalone/bundle_metadata.py verify dist/xel-dev-linux-amd64.tar)"
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends e2fsprogs rsync util-linux libtsk-dev libseccomp-dev
sudo systemctl stop smbd.service nmbd.service || true
for unit in udisks2.service autofs.service; do
  state=$(systemctl show --property=LoadState --value "$unit" || true)
  if [ "$state" != not-found ]; then
    sudo systemctl mask --runtime --now "$unit"
    sudo systemctl reset-failed "$unit" || true
  fi
done
gcc -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,relro,-z,now \
  -o "$RUNNER_TEMP/xel-fs-reader" xel_importer/native/reader.c -ltsk -lseccomp
sudo install -o root -g root -m 0555 "$RUNNER_TEMP/xel-fs-reader" /usr/local/bin/xel-fs-reader
mkdir -p evidence/mounted-oci
sudo env CI=true GITHUB_ACTIONS=true RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" GITHUB_SHA="$GITHUB_SHA" \
  PLAYWRIGHT_BROWSERS_PATH="$RUNNER_TEMP/xel-browser" PYTHONPATH="$PWD/tests:$PWD" \
  PATH="/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" "$(command -v python)" -B tests/lab_run225_c_browser.py \
  --packaged "$PWD/evidence/mounted-oci" "$image" 2>&1 | tee evidence/mounted-oci.txt
