# Run 13 · D+ static helper candidate (0.13.0)

[Home](../README.md) · [Run 12 handoff](RUN_12.md) · [Requirements](REQUIREMENTS.md) · [Next action](NEXT_ACTION.md)

## Platform feasibility and decision

TrueNAS 25.10 supports Custom Apps and Compose YAML. The [25.10 security context documentation](https://www.truenas.com/docs/scale/25.10/scaleuireference/apps/installcustomappscreens/#security-context-configuration-settings) distinguishes specific capabilities from broad privileged access. [Docker's explicit device mapping documentation](https://docs.docker.com/reference/cli/docker/container/run/#add-host-device-to-container---device) permits an exact device with read-only access. Its [dynamic device section](https://docs.docker.com/reference/cli/docker/container/run/#using-dynamically-created-devices---device-cgroup-rule) explains that mappings are made when a container is created and documents wider device cgroup rules plus a host device-node creation step as a workaround.

Neither documentation establishes a safe TrueNAS-supported arbitrary USB hotplug mechanism that can grant only newly approved whole disks while independently excluding boot/pool devices, protecting them before access and revoking them on disconnect. The default SCSI block-device major/minor namespace does not identify USB ancestry. A writable Docker socket, all /dev, wildcard block permissions, privileged mode, host-root udev helper, host PID namespace or arbitrary mknod capability would weaken the source boundary. No such configuration is shipped. The [TrueNAS 25.10 container device API](https://api.truenas.com/v25.10.0/api_events_container.device.query.html) describes USB passthrough for virtualized instances; that is not proof of safe Docker app hotplug. We do not substitute that API for D+.

**Decision:** Implement a static, explicitly assigned, already read-only D+ sidecar as a bounded engineering candidate. Keep both deployment methods in scope; do not silently select C only. TrueNAS-supported arbitrary hotplug, real controller/port ownership and pre-mount protection are unresolved. No physical deployment is authorized. Run 13 is not a production release.

## New candidate boundary

- Separate helper UID 10002 from app UID 10001, fixed peer UID validation using Linux SO_PEERCRED, capability-free/non-root/NoNewPrivs and read-only filesystem prerequisites; exactly one exposed block node, explicit port and controller, major/minor, kernel diskseq and whole observation digest. No path accepted by the wire protocol. Root-owned read-only policies, separate source ticket and independently issued destination receipt, exact operator/job/destination/connection/expiry, no replay of a job even if expiry changes. The receipt is lab-only authorization, not the TrueNAS ACL. App-side grants must be independently revalidated in Run 14.
- The helper never sets or clears the kernel read-only flag; a device must be protected by independent means before admission. Rechecks block identity and actual RO state on exclusive O_RDONLY opening and every bounded read. One worker, no arbitrary descriptor transfer or web raw endpoint. Reuse Run 12's supervised worker and bounded Unix protocol, not the privileged C service. A distinct non-root worker process inherits the helper's restricted UID and only its admitted FD/channel; no setuid privilege promised.
- Static identity is permanently retired on changed observation, missing mapping, kernel event, monitor loss, policy or runtime prerequisite loss. New insertion needs independent review and a new helper instance, not a stale path or ticket. Host event delivery to a Docker network namespace, actual card swap/diskseq transitions and physical disconnect behavior require target testing. The CI lab injects events and uses an actual disposable preprotected loop, not USB.
- Single lease reservation and kernel exclusive holder, pre/post grant revalidation, idle watcher and confirmed release or blocked busy state. A forced helper container teardown must release the lab descriptor; new process gets a fresh connection ID. No production hotplug, ddrescue source integrating or user-side jobs in this run.
- D+ web mode reads only redacted helper status from a separate Unix socket; even a healthy disposable status cannot activate physical imports. Existing C, fixture, saved-image, recovery and destination flows stay intact.
- Default Compose file remains web-only with no device mapping, helper socket, privileged host components or arbitrary mounts. The separately packaged helper code and deliberately invalid example policy and ticket are developer artifacts. Real Docker mapping is only exercised on a runner-created loop in [the CI lab](../tests/lab_dplus_container.py).

## Acceptance checklist

| Run 13 test / gap | Scope |
| --- | --- |
| Exact port, source generation, external protection, non-root capabilities | Unit coverage / disposable static OCI mapping; USB ancestry generated |
| Bounded seek/read, separate receipts, duplicate holder, stale ID, revoked destination | Unit and disposable OCI loop checks |
| Monitor loss, changed observation, helper teardown/restart, worker release | Generated monitor events and actual forced OCI teardown; target power loss not tested |
| ddrescue partial map resume | Existing sealed synthetic fixture test remains; actual D+ imaging integration deferred to Run 15 |
| New arbitrary physical USB hotplug without elevated device permissions | Unresolved on TrueNAS; cannot be enabled |
| Pre-mount protection, internal-disk exclusion and host ownership | Target administrator evidence needed; unavailable |
| Destination ACL and application jobs | Run 14; no physical web jobs |
| Screenshot and offline package | 106 actual browser captures, exact development package and independent reload evidence in [verification](evidence/run13/README.md) |

F33 advances M to P for the implemented static helper and actual disposable OCI mapping; target qualification remains absent. [Current audit](RUN_13_AUDIT.md): 16 S, 28 P, 0 M; 28 remain open. No green upgrades. H01–H12 remain unperformed. No originals connected. [Revised Run 14](NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10).
