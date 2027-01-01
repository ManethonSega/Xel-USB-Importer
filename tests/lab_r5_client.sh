#!/bin/bash
# Build the disposable client on a hosted virtual server. No NAS credentials,
# shared folders or persistent client disk. This script is never packaged.
set -euo pipefail
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test -n "$RUNNER_TEMP"
lab=$(mktemp -d "$RUNNER_TEMP/xel-client.XXXXXX")
export XEL_CLIENT_VM=$lab
trap 'tail -c 2300 "$lab/serial" 2>/dev/null || true; rm -rf "$lab"' EXIT
sudo apt-get update -qq
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends linux-image-virtual qemu-system-x86 busybox-static socat cpio zstd
if test -e /dev/kvm; then sudo setfacl -m "u:$USER:rw" /dev/kvm; fi
echo "Server VM $(systemd-detect-virt) boot $(cat /proc/sys/kernel/random/boot_id)"
python -m playwright install --with-deps chromium
browser=$(find "${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"/chromium_headless_shell-* -type f \( -name chrome-headless-shell -o -name headless_shell \) -print -quit)
test -x "$browser"
kernel=$(ls /boot/vmlinuz-*-generic|sort -V|tail -1)
sudo cat "$kernel" > "$lab/kernel"
version=${kernel#/boot/vmlinuz-}
root="$lab/tree"
mkdir -p "$root"/{dev,proc,sys,tmp,run,root,etc,bin,lib,usr/share,mods}
cp /bin/busybox "$root/bin"
ln -s busybox "$root/bin/sh"
cp -r "$(dirname "$browser")" "$root/chrome"
cp -a /etc/fonts "$root/etc/"
cp -a /usr/share/fonts /usr/share/fontconfig "$root/usr/share/"
echo 'root:x:0:0:root:/root:/bin/sh' > "$root/etc/passwd"
echo '127.0.0.1 localhost' > "$root/etc/hosts"
echo 'hosts: files dns' > "$root/etc/nsswitch.conf"
cp /usr/bin/socat "$root/bin/"
# Chromium also loads NSS and cryptographic modules on demand for TLS.
cp -L /usr/lib/x86_64-linux-gnu/{libnss*,libsoftokn*,libfreebl*,libsqlite3*,libsmime*}.so* "$root/chrome/"
ldd "$browser"
for file in "$browser" /usr/bin/socat "$root"/chrome/*.so; do
  test -f "$file" || continue
  ldd "$file" | awk '/=> \// {print $3} $1 ~ /^\// {print $1}'
done | sort -u | xargs -r cp -L --parents -t "$root"
i=0
for mod in virtio_pci virtio_net; do
  modprobe --set-version "$version" --show-depends "$mod"
done | awk '$1=="insmod" && !seen[$2]++ {print $2}' > "$lab/modules"
while read -r f; do
  i=$((i+1))
  dest=$(printf '%s/mods/%03d.ko' "$root" "$i")
  case "$f" in
    *.zst) zstd -qd -c "$f" > "$dest";;
    *.xz) xzcat "$f" > "$dest";;
    *) cp "$f" "$dest";;
  esac
done < "$lab/modules"
cat > "$root/init" <<'GUEST'
#!/bin/sh
set -e
export PATH=/bin HOME=/root
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sys /sys
mkdir -p /dev/shm /dev/pts
mount -t tmpfs tmpfs /dev/shm
chmod 1777 /tmp /dev/shm
mount -t devpts devpts /dev/pts
for m in /mods/*.ko; do test ! -f "$m" || insmod "$m"; done
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
echo "CLIENT_BOOT $(cat /proc/sys/kernel/random/boot_id)"
socat TCP-LISTEN:9223,reuseaddr,fork TCP:127.0.0.1:9222 &
export LD_LIBRARY_PATH=/chrome
GUEST
echo "exec /chrome/$(basename "$browser") --no-sandbox --ignore-certificate-errors --enable-logging=stderr --disable-gpu --disable-dev-shm-usage --no-first-run --disable-background-networking --user-data-dir=/tmp/profile --remote-debugging-port=9222 about:blank" >> "$root/init"
chmod +x "$root/init"
(cd "$root";find . -print0 | cpio --null -o -H newc --quiet |gzip -1 > "$lab/initrd")
PYTHONPATH=.:tests python -u tests/lab_r5_offline.py
