# Run 22: D+ independent hotplug and parity

**Status on 23 December 2026: 22.2 dynamic hotplug candidate implemented. Standard installation is default-off. 22.3 application parity and physical qualification remain open.**

Run 22 started from consolidated `main` commit [`14681b3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/14681b3b6daac9bf044eb24cc6c91673dc6c1b64).

## Decision history

The official-interface review did not find a native TrueNAS 25.10 API that satisfied the live, narrow raw-block contract. Sega then explicitly authorized the Docker dynamic-device workaround and the host rule. That authorization supersedes the earlier 22.1 stop decision, but it does not turn an undocumented workaround into an official TrueNAS interface.

The accepted design keeps the web process unprivileged and isolates the wider device rule inside a dedicated helper container.

## Installed but disabled by default

The standard offline configuration bundle includes the host helper, udev rule, systemd unit, default policy and D+ Compose configuration. The installation step creates the required directories and writes `{"enabled": false, "version": 1}`.

Disabled is a real security state:

- the host event helper checks the state before device observation or mutation;
- no D+ block node is present in the helper;
- the non-root authority is not running;
- the web process has no device mapping, Docker socket, host `/dev` bind or device capability.

The administrator uses one **Enable D+** button in the Xel web interface. The same button disables it. Disabling stops the authority before removing the exact helper node and makes the host event rule inert again.

## 22.2 architecture

| Component | Authority |
| --- | --- |
| Web container | Non-root, capability-free, read-only root filesystem. It can only request enable or disable over a root-owned, peer-checked Unix socket. |
| Manager in helper | Container root with only `MKNOD`, `SETUID` and `SETGID`. It validates the root-owned request, creates one fixed `/dev/sdz` block node and launches the authority as UID 10002. |
| D+ authority | UID 10002, no effective or permitted capabilities, no network, one exact read-only generation and one bounded protocol socket. |
| Host helper | Root-owned udev/systemd path. It admits only USB mass storage that is read-only, removable, idle, outside boot and pool devices, on an allowed controller and port, with an allowed block major. |
| Device cgroup | Read and `mknod` only for configured majors. No block write permission. |
| Runtime sockets | Separate setgid manager and authority directories. The web mount is read-only. |

The node is created with the authority group at creation time. No `CAP_CHOWN` is granted. Removal verifies block type, device number, owner, group and mode before unlinking.

## Disposable qualification

The dynamic OCI laboratory starts the helper before allocating a fresh read-only loop device. It then:

1. confirms the helper is disabled;
2. supplies one exact root-owned request and policy;
3. enables D+ through the same manager socket used by the web control;
4. creates the node after container startup;
5. reads the exact expected bytes as UID 10002;
6. rejects a writable open;
7. confirms a separate web container cannot see the node;
8. disables D+, removes the node and confirms the backing hash is unchanged.

The independent static D+ loop control and all earlier Run 21 application, virtual USB, ZFS, SMB, recovery and package regressions remain in the milestone workflow.

## What remains

22.2 qualifies the workaround infrastructure only in a disposable OCI laboratory. It does not yet make D+ a complete importer. `DplusAdapter` still exposes control and health rather than the ordinary import, ddrescue and recovery acquisition contract.

Run 22.3 must connect the bounded D+ authority to the existing reviewed acquisition path and prove:

- whole and selected ordinary import;
- full and selected ddrescue imaging;
- saved-image browse and recovery;
- pause, resume, cancel, disconnect and stale-generation refusal;
- destination authorization and source release;
- parity regression against Option C.

22.4 must close packaging and documentation after 22.3. Physical H01 to H12 for both methods remain Run 24 work. Do not use original media or claim production readiness.
