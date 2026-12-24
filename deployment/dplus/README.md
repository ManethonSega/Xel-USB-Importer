# D+ standard installation and one-button control

D+ is included in the standard Xel offline configuration bundle. The installation phase installs the host helper, udev rule, systemd unit and default host policy. It also creates the helper configuration, state and runtime directories.

Fresh installation does not activate device access. A reinstall or upgrade preserves the administrator’s previous preference. Every fresh install writes:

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

An enabled helper automatically restores the saved preference on restart and revalidates the currently attached, read-only generation before mapping. There is no second Enable click after a normal restart. Explicit Disable remains disabled; a durable disable-intent record also overrides a stale true flag after an interrupted preference write. Old job receipts and operator grants are not restored.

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

Predecessor `05bee983` passed actual whole/selected TSK import and helper-native ddrescue, detached saved-image recovery, automatic enabled restart, explicit Disable persistence and independent package reload.

The standard installer also creates `/var/lib/xel-dplus/config/review`, mounted read-only into the normal web service as `/etc/xel-dplus-review`. A separately trusted disposable fixture supervisor may publish the versioned `profile.json` there. It specifies the exact attachment epoch/observation, independently reviewed CIFS parent identity, operator, source/destination scope, preflight/job receipts and image domain/retry/digest review. The helper checks the same immutable root-owned profile and its independent host policy; it issues each matching receipt without rotating per-operation files. The browser has no endpoint for creating root reviews. For imaging, the supervisor also independently pins the exact allocated output inode and map in `capture-ticket.json`. A missing profile leaves the normal service control-only; an expired or revoked profile denies work. Fresh installation still requires only the normal Enable/Disable control for mapping. This review pathway is for disposable qualification, not general access to original USB media.

The new original-build and independent-reload HTTPS browser tests use the actual packaged CLI, disposable dynamic loop, isolated CIFS export, normal admin/operator roles and independently verified output. Their results are pending for the new candidate.
This is not physical TrueNAS or Lenovo qualification. Original media and production activation remain prohibited until Run 24 completes H01 to H12. Run 22.3 must still prove the exact new browser gate and remaining stopped handoff/resource criteria. Run 22.4 awaits exact complete package qualification and strict acceptance review.

See [Run 22](../../docs/RUN_22.md).
