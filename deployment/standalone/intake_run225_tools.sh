#!/bin/sh
# Build-time disposable source intake. No runtime network requirement, install
# on the user host, device access or privilege change.
set -eu
test "$(dpkg --print-architecture)" = amd64
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
apt-get update
candidate() {
    apt-cache policy "$1" | awk '/Candidate:/ {print $2}'
}
if [ -n "${RUN225_LOCK_FILE:-}" ]; then
    util=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["packages"]["util-linux"])' "$RUN225_LOCK_FILE")
    sync=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["packages"]["rsync"])' "$RUN225_LOCK_FILE")
else
    util=$(candidate util-linux)
    sync=$(candidate rsync)
fi
test -n "$util" && test "$util" != '(none)'
test -n "$sync" && test "$sync" != '(none)'
apt-cache policy util-linux rsync
apt-get install -y --no-install-recommends "util-linux=$util" "rsync=$sync"
mkdir /evidence/source /evidence/licenses
for package in util-linux rsync; do
    dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' "$package" | tee -a /evidence/packages.tsv
    test -s "/usr/share/doc/$package/copyright"
    cp "/usr/share/doc/$package/copyright" "/evidence/licenses/$package.copyright"
done
test "$(dpkg-query -W -f='${Version}' util-linux)" = "$util"
test "$(dpkg-query -W -f='${Version}' rsync)" = "$sync"
for tool in blkid rsync; do
    path=$(command -v "$tool")
    test -x "$path"
    "$path" --version | tee "/evidence/$tool-version.txt"
    sha256sum "$path" | tee -a /evidence/tool-sha256.txt
    ldd "$path" > "/evidence/$tool-libraries.txt"
    ! grep -q 'not found' "/evidence/$tool-libraries.txt"
done
# Ensure the build can obtain corresponding source at the installed package's
# exact source version from the same signed Debian APT repository.
test -f /etc/apt/sources.list.d/debian.sources
sed 's/^Types: deb$/Types: deb-src/' /etc/apt/sources.list.d/debian.sources > /etc/apt/sources.list.d/run225-source.sources
grep -q '^Types: deb-src$' /etc/apt/sources.list.d/run225-source.sources
apt-get update
cd /evidence/source
for package in util-linux rsync; do
    source=$(dpkg-query -W -f='${source:Package}' "$package")
    version=$(dpkg-query -W -f='${source:Version}' "$package")
    test "$source" = "$package"
    apt-get source --download-only "$source=$version"
done
test "$(find . -maxdepth 1 -name '*.dsc' | wc -l)" -eq 2
sha256sum ./*.dsc ./*.tar.* > /evidence/source-sha256.txt
cat /evidence/source-sha256.txt
printf 'PASS: signed APT binary versions, exact executable hashes, license notices, corresponding source acquisition and source hashes\n'
