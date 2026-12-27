#!/bin/sh
# Administrator-only opt-in development setup. Never use original media.
set -eu
[ "$(id -u)" = 0 ] || { echo 'Run from an administrator shell after verifying the package.' >&2; exit 2; }
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
install=/opt/xel-device-authority
etc=/etc/xel-device-authority
service=/etc/systemd/system/xel-device-authority.service
rule=/etc/udev/rules.d/99-xel-device-authority.rules
case "${1:-}" in
  install)
    [ "$#" = 2 ] || { echo 'Specify reviewed approvals JSON'; exit 2; }
    [ ! -e "$install" ] && [ ! -e "$etc" ] && [ ! -e "$service" ] && [ ! -e "$rule" ] || { echo 'Existing configuration preserved; stop and review the earlier installation.'; exit 2; }
    mkdir -m 755 "$install"; mkdir -m 700 "$etc"
    cp -R -- "$base/XelDeviceAuthority/." "$install/"
    chown -R root:root "$install"; chmod -R go-w "$install"
    umask 077
    "$install/XelDeviceAuthority" --new-policy "$2" > "$etc/authority.json"
    # Validate that the exact source identifiers can be represented safely.
    "$install/XelDeviceAuthority" --policy "$etc/authority.json" --guard-rules > "$etc/guard.rules"
    (set -C; umask 022; cat > "$service" <<'UNIT'
[Unit]
Description=Xel development protected USB source authority
After=systemd-udevd.service
ConditionPathExists=/etc/xel-device-authority/enabled
[Service]
ExecStart=/opt/xel-device-authority/XelDeviceAuthority --policy /etc/xel-device-authority/authority.json
User=root
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
CapabilityBoundingSet=CAP_SYS_ADMIN CAP_DAC_OVERRIDE CAP_DAC_READ_SEARCH
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
RuntimeDirectory=xel-device-authority
RuntimeDirectoryMode=0700
RuntimeDirectoryPreserve=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK
[Install]
WantedBy=multi-user.target
UNIT
    )
    systemctl daemon-reload
    echo 'Installed disabled. Disconnect all approved test drives before enabling.'
    ;;
  enable)
    # No generic udev trigger and no action on ordinary disks. The next disk
    # add event establishes the protected kernel-generation receipt.
    [ -f "$etc/guard.rules" ] && [ -f "$service" ] || exit 2
    if [ -e "$rule" ]; then cmp -s "$rule" "$etc/guard.rules" || { echo 'Unexpected existing udev rule' >&2; exit 2; }
    else (set -C; umask 022; cat "$etc/guard.rules" > "$rule"); fi
    (umask 077; : > "$etc/enabled")
    udevadm control --reload
    systemctl enable --now xel-device-authority.service
    echo 'Enabled for approved port/serial pairs on future disk add events.'
    ;;
  disable)
    # Stop new admission first. Never clear a drive's read-only attribute.
    if [ -f "$etc/enabled" ]; then rm -- "$etc/enabled"; fi
    systemctl disable --now xel-device-authority.service
    if [ -e "$rule" ]; then cmp -s "$rule" "$etc/guard.rules" || { echo 'Modified udev rule preserved; review manually.'; exit 2; }; rm -- "$rule"; fi
    udevadm control --reload
    ;;
  receipt) "$install/XelDeviceAuthority" --policy "$etc/authority.json" --receipt ;;
  *) echo 'Usage: setup-linux-authority.sh install APPROVALS.json | enable | disable | receipt'; exit 2;;
esac
