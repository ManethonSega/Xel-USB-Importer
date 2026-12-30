#!/bin/bash
set -eu
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends debootstrap debian-archive-keyring grub-efi-amd64-bin grub-common mtools dosfstools qemu-system-x86 qemu-utils ovmf fdisk acl
# Include trixie signing keys on older Ubuntu build hosts.
docker run --rm debian:trixie-slim cat /usr/share/keyrings/debian-archive-keyring.gpg > "$RUNNER_TEMP/debian.gpg"
sudo install -m 0644 "$RUNNER_TEMP/debian.gpg" /usr/share/keyrings/debian-archive-keyring.gpg
if test -e /dev/kvm; then sudo setfacl -m "u:$USER:rw" /dev/kvm; fi
