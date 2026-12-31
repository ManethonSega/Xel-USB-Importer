#!/bin/bash
# GitHub hosted, empty scratch images only. No block device access.
set -euo pipefail
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "$EUID" = 0
test ! -e /etc/truenas
work=$(mktemp -d)
root=$work/root
src=$PWD/deployment/truenas
bundle=$PWD/dist/xel-dev-linux-amd64.tar
image=$(python3 deployment/standalone/bundle_metadata.py verify "$bundle")
mkdir -p out
dst=$PWD/out
export DEBIAN_FRONTEND=noninteractive
# Use Debian's signed archive. An Ubuntu runner may lack a trixie alias.
debootstrap --arch=amd64 --variant=minbase --keyring=/usr/share/keyrings/debian-archive-keyring.gpg trixie "$root" https://deb.debian.org/debian /usr/share/debootstrap/scripts/bookworm
printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"
chmod +x "$root/usr/sbin/policy-rc.d"
echo 'deb https://deb.debian.org/debian trixie main' > "$root/etc/apt/sources.list"
echo 'deb https://security.debian.org/debian-security trixie-security main' >> "$root/etc/apt/sources.list"
# Bootstrap CA bundle for https before ca-certificates is configured.
mkdir -p "$root/etc/ssl/certs"
cp /etc/ssl/certs/ca-certificates.crt "$root/etc/ssl/certs/"
mount -t proc proc "$root/proc"
trap 'umount "$root/proc" || true' EXIT
chroot "$root" apt-get -o Acquire::Retries=3 update
chroot "$root" apt-get -y --no-install-recommends install linux-image-amd64 initramfs-tools systemd-sysv systemd-resolved dbus kmod python3 python3-pyudev openssl ca-certificates iproute2 cifs-utils docker.io docker-cli docker-compose libseccomp2 util-linux gddrescue rsync iptables 
chroot "$root" docker compose version
chroot "$root" apt-get clean
rm -f "$root/usr/sbin/policy-rc.d"
rm -rf "$root/var/lib/apt/lists/"*
umount "$root/proc"
trap - EXIT
mkdir -p "$root/etc/udev/rules.d"
cp "$src/60-xel.rules" "$root/etc/udev/rules.d/"
echo xel-importer > "$root/etc/hostname"
: > "$root/etc/machine-id"
rm -f "$root/var/lib/dbus/machine-id" "$root/var/lib/systemd/random-seed"
ln -sf /etc/machine-id "$root/var/lib/dbus/machine-id"
echo '/dev/vda2 / ext4 defaults 0 1' > "$root/etc/fstab"
echo '/dev/vdb /srv/xel ext4 nodev,nosuid 0 2' >> "$root/etc/fstab"
mkdir -p "$root"/{srv/xel,mnt/xel-archive,opt/xel-importer,etc/xel-importer,etc/systemd/network}
cat > "$root/etc/systemd/network/20-xel.network" <<EOF
[Match]
Driver=virtio_net
[Network]
Address=10.231.79.2/30
LinkLocalAddressing=no
IPv6AcceptRA=no
EOF
for unit in autofs.service udisks2.service proc-sys-fs-binfmt_misc.automount smartd.service smartmontools.service; do
  ln -sfn /dev/null "$root/etc/systemd/system/$unit"
done
cp "$src/guest.py" deployment/standalone/{guest_install,bundle_metadata}.py "$root/opt/xel-importer/"
cp -a xel_importer "$root/opt/xel-importer/"
cp deployment/c/xel-c-authority.service.example "$root/etc/systemd/system/xel-c-authority.service"
mkdir -p "$root/etc/systemd/system/xel-c-authority.service.d"
sed 's@/opt/xel-c-authority@/opt/xel-importer@g' -i "$root/etc/systemd/system/xel-c-authority.service"
printf '%s\n' '[Service]' 'Environment=XEL_MANAGED_CONTROLLER=1' > "$root/etc/systemd/system/xel-c-authority.service.d/managed.conf"
cp "$src/xel-guest.service" "$root/etc/systemd/system/"
for svc in systemd-networkd docker xel-guest; do systemctl --root="$root" enable "$svc.service"; done
cp "$bundle"* "$root/opt/xel-importer/"
echo "$image" > "$root/opt/xel-importer/image-id"
chroot "$root" sh -ec 'for t in blkid rsync ddrescue ddrescuelog; do sha256sum "$(command -v "$t")"; done' > "$root/opt/xel-importer/tool-sha256.txt"
chroot "$root" dpkg-query -W > "$dst/guest-packages.txt"
cp -L "$root/vmlinuz" "$work/kernel" 2>/dev/null || cp "$(ls -1 "$root"/boot/vmlinuz-*|tail -1)" "$work/kernel"
cp "$(ls -1 "$root"/boot/initrd.img-*|tail -1)" "$work/initrd"
cd "$work"
# UEFI removable path works without NVRAM edits.
cat > grub.cfg <<'EOF'
serial --unit=0 --speed=115200
terminal_output serial console
search --no-floppy --label --set=root XELBOOT
linux /vmlinuz root=/dev/vda2 rootwait rw console=tty0 console=ttyS0,115200n8 quiet
initrd /initrd
boot
EOF
grub-mkstandalone -O x86_64-efi --modules="part_gpt fat normal linux search search_label serial" --locales="" --fonts="" -o BOOTX64.EFI "boot/grub/grub.cfg=grub.cfg"
truncate -s 256M boot
mkfs.vfat -F 32 -n XELBOOT boot
mmd -i boot ::EFI ::EFI/BOOT
mcopy -i boot BOOTX64.EFI ::EFI/BOOT/
mcopy -i boot kernel ::vmlinuz
mcopy -i boot initrd ::initrd
truncate -s 10G "$dst/system.raw"
printf 'label: gpt\nstart=2048,size=524288,type=U\nstart=526336,type=L\n' | sfdisk "$dst/system.raw"
dd if=boot of="$dst/system.raw" bs=1M seek=1 conv=notrunc,sparse status=none
mkfs.ext4 -q -F -d "$root" -E offset=269484032,nodiscard -b 4096 "$dst/system.raw" $(( (10240-258)*256 ))
mkdir state
touch state/factory
touch state/xel-state-v1
truncate -s 30G "$dst/state.raw"
mkfs.ext4 -q -F -d state -L XELSTATE "$dst/state.raw"
