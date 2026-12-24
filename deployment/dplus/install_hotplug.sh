#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "Run this installer as root." >&2
  exit 2
fi

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for command_name in docker zpool udevadm systemctl python3; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "Missing required host command: $command_name" >&2
    exit 2
  }
done

install -d -o root -g root -m 0755 /etc/xel-dplus-host
install -d -o root -g 10001 -m 0750 /var/lib/xel-dplus/config
install -d -o root -g 10001 -m 0750 /var/lib/xel-dplus/config/review
install -d -o root -g 10001 -m 2750 /var/lib/xel-dplus/state
install -d -o root -g root -m 0755 /var/lib/xel-dplus/runtime
install -d -o root -g 10001 -m 2750 /var/lib/xel-dplus/runtime/manager
install -d -o 10002 -g 10001 -m 2750 /var/lib/xel-dplus/runtime/authority
install -d -o root -g root -m 0700 /run/xel-dplus-host
# Fresh installation is disabled. Preserve the administrator's chosen
# setting on upgrade or reinstall.
if [ ! -e /var/lib/xel-dplus/state/enabled.json ]; then
  printf '%s\n' '{"enabled": false, "version": 1}' > /var/lib/xel-dplus/state/enabled.json
fi
chown root:10001 /var/lib/xel-dplus/state/enabled.json
chmod 0640 /var/lib/xel-dplus/state/enabled.json

if [ ! -e /etc/xel-dplus-host/policy.json ]; then
  install -o root -g root -m 0600 "$script_dir/host-policy.default.json" /etc/xel-dplus-host/policy.json
fi
install -o root -g root -m 0755 "$script_dir/xel_dplus_host.py" /usr/libexec/xel-dplus-hotplug
install -o root -g root -m 0644 "$script_dir/99-xel-dplus-hotplug.rules" /etc/udev/rules.d/99-xel-dplus-hotplug.rules
install -o root -g root -m 0644 "$script_dir/xel-dplus-hotplug@.service" /etc/systemd/system/xel-dplus-hotplug@.service

python3 -m json.tool /etc/xel-dplus-host/policy.json >/dev/null
systemctl daemon-reload
udevadm control --reload-rules

echo "Xel D+ host integration installed (fresh installs disabled, existing preference preserved)."
echo "Start the Xel D+ Compose application, then use its web button to enable D+."
