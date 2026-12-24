# D+ standard installation and one-button control

D+ is included in the standard Xel offline configuration bundle. The installation phase installs the host helper, udev rule, systemd unit and default host policy. It also creates the helper configuration, state and runtime directories.

Installation does not activate device access. Every fresh install writes:

```json
{"enabled": false, "version": 1}
```

The host rule checks that state before it observes or maps a device. While disabled, no D+ block node is created and no authority process is started.

## User control

After installation and application startup, the administrator uses the **Enable D+** button in Xel. The same control changes to **Disable D+** while enabled.

| State | Behavior |
| --- | --- |
| Disabled, default | The installed host rule is inert. The helper has no source node and the web process has no device access. |
| Enabled, no approved device | The manager waits for one device that satisfies the host policy. |
| Enabled, approved device attached | The host rule records the exact read-only generation. The isolated helper creates one fixed node and starts the non-root authority. |
| Disabled again | Live permission is revoked first; the helper removes its node only after confirmed shutdown. Later host add events are denied. |
| Release blocked | Access stays denied; retry disable for confirmed cleanup. An unknown prior generation after restart cannot be acknowledged automatically. |

A helper/manager restart requires explicit re-enable. A stalled or unconfirmed release never permits a new generation automatically.

The web service controls only the manager's peer-checked Unix socket. It receives no block path, raw file descriptor, Docker socket or host `/dev` mount.

## Standard package contents

- `install_hotplug.sh`, the idempotent default-off host installation step
- `99-xel-dplus-hotplug.rules`, the USB block event rule
- `xel-dplus-hotplug@.service`, the bounded host event service
- `xel_dplus_host.py`, the policy and exclusion broker
- `host-policy.default.json`, the initial host policy
- `compose.example.yaml`, separate web and helper containers

The helper container is not privileged. It has no network and no Docker socket. Its root filesystem is read-only. It receives only `MKNOD`, `SETUID` and `SETGID`, plus read and node-creation cgroup permissions for the configured block majors. It does not receive write permission. The web container receives none of those capabilities.

## Current qualification boundary

The previous disposable OCI tests cover default-off startup, post-start dynamic node creation, an exact bounded read, writable-open denial, web-container isolation, disable-time revocation and unchanged source bytes. The development branch adds real whole/selected TSK import qualification using the isolated bounded reader and separate device-free client, with exact hosted execution pending. The static helper test remains as an independent control. This is not yet an ordinary browser import path.

This is not physical TrueNAS or Lenovo qualification. Original media and production activation remain prohibited until Run 24 completes H01 to H12. Run 22.3 must still prove ordinary import, ddrescue imaging and recovery parity through the D+ application path.

See [Run 22](../../docs/RUN_22.md).
