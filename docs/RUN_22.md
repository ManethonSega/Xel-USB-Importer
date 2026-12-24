# Run 22: D+ independent hotplug and parity

**Status on 24 December 2026: 22.3 prior ordinary import hosted pass; automatic preference restore, native helper imaging and private browser candidate prepared. Full 22.3 and 22.4 acceptance remain open. Fresh installation is default-off.**

Run 22 started from consolidated `main` commit [`14681b3`](https://github.com/ManethonSega/Xel-USB-Importer/commit/14681b3b6daac9bf044eb24cc6c91673dc6c1b64).

## Decision history

The official-interface review did not find a native TrueNAS 25.10 API that satisfied the live, narrow raw-block contract. Sega then explicitly authorized the Docker dynamic-device workaround and the host rule. That authorization supersedes the earlier 22.1 stop decision, but it does not turn an undocumented workaround into an official TrueNAS interface.

The accepted design keeps the web process unprivileged and isolates the wider device rule inside a dedicated helper container.

## Installed but disabled by default

The standard offline configuration bundle includes the host helper, udev rule, systemd unit, default policy and D+ Compose configuration. The fresh installation step creates the required directories and writes `{"enabled": false, "version": 1}`.

Disabled is a real security state:

- the host event helper checks the state before device observation or mutation;
- no D+ block node is present in the helper;
- the non-root authority is not running;
- the web process has no device mapping, Docker socket, host `/dev` bind or device capability.

The administrator uses one **Enable D+** button in the Xel web interface. The same button disables it. Disabling first revokes the live authority, persists the disabled state and only removes the exact helper node after confirmed teardown. An incomplete release stays blocked. The subsequent user decision supersedes explicit restart re-enablement: restore the persisted enabled preference automatically, revalidate the current generation, and preserve explicit Disable across restarts.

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

## 24 December 2026: review corrections and partial Run 22.3 candidate

Independent and second-model source-protection reviews found that the original host request was incompatible with the strict mapper parser and that admission and teardown could be incorrectly ordered. Candidate changes:

- Verify the live manager, exact effective OCI mounts, previous generation and independent source geometry before attempting read-only protection. Keep the host slot reserved before publishing the actionable request. Serialize host events and retain an unacknowledged or interrupted reservation.
- Emit the exact request schema and canonical partition order, bind the generation to the independently observed kernel boot ID, recreate the private host event-lock directory through systemd on boot, and refuse stale remove events while the same disk generation remains present.
- Revoke active reads through the manager's private pipe even if durable state is stale or a write stalls. Confirm child-worker release before treating authority exit as successful; preserve an uncertain startup reservation. A failed release keeps the mapping blocked. Do not infer the release of a previous generation from a persisted remove command after restart.
- Store the boolean state in a root-owned group-readable directory/file so the capability-free helper can recheck it. Retain the single enable/disable control and display incomplete release rather than reporting false success.
- Expand the standalone dynamic OCI test (both original build and independent archive reload) with a genuine generated FAT16 whole-disk fixture. A separate device-free non-root client uses the existing reviewed TSK import engine and verified writer. The independent fixture supervisor issues distinct root-owned preflight/import source and destination tickets. The test checks whole and selected manifests, exact file bytes, exclusive release and unchanged backing digest.

The ordinary-import addition is a laboratory qualification test, not a deployed browser integration. The following dated update records its hosted result. The local executor cannot run Docker or bind the required Unix sockets; the focused and application tests do not replace the real OCI evidence. No qualification status is promoted by these changes.

### Updated candidate after the hosted import test

Exact predecessor `8ee41e3a8142843f2432bd525e0e5dbb54709db8` was tested in the [PR merge candidate build and regression](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436). Build job [159191510993](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436/job/159191510993) passed actual full and selected D+ TSK import, independent byte/manifest oracle and exclusive release; it also recovered the 712-byte NIST Botein candidate on the 1 GiB combined TSK/Unearth image with exact reference bytes. All three [virtual laboratories](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809397) passed. Browser regression job [159191511281](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/51510809436/job/159191511281) failed because the old assertion expected “D+ is disabled” rather than the correct unavailable and unconfirmed-release message. Independent package reload was skipped. The new candidate corrects that assertion.

- Fresh installations remain disabled, upgrades preserve the preference, normal shutdown leaves it intact. Automatic restart revalidates the exact current boot/device geometry with a fresh authority epoch; old operator grants are invalidated. An interrupted Disable intent overrides a stale enabled flag.
- GNU ddrescue now executes against the actual source descriptor in the isolated D+ helper, not a zero-filled or artificial source copy. Bounded sparse scratch windows pass only newly rescued bytes to an independently pinned regular output descriptor; a separate anonymous map descriptor carries the exact GNU map. The independently owned capture receipt binds output inode, domain, retries and prior map digest; active authorization and cancellation are rechecked, and release uncertainty is quarantined. No block FD enters the web process.
- The private reviewed D+ registry composes the existing import and imaging browser contracts with the peer-checked dynamic authority. Standard deployed D+ is still control-only; this is not general live-media authorization.
- Expanded actual OCI test covers native selected and full acquisition, independent byte/map verification, saved-image extraction after disabling the source mapping, enabled restart restoration and disabled restart persistence. The exact hosted result is pending.
- Focused restart, map, descriptor, registry and HTTP composition tests exercise the new code; the native-pass unit test uses a mock CLI and is not actual GNU qualification. Independent normal and critical-protection reviews identified output substitution, idle revocation and interrupted-disable issues; the candidate implements the corresponding pin, watcher and intent fixes. Exact full milestone qualification is still required.


## What remains

The previous candidate now has real whole/selected TSK import laboratory evidence, but the new native imaging and browser candidate still requires exact hosted qualification. Standard `DplusAdapter` exposes control and health; the private reviewed browser composition is not yet an ordinary deployment. No full parity or merge claim is justified.

Run 22.3 must connect the bounded D+ authority to the existing reviewed acquisition path and prove:

- whole and selected ordinary import;
- full and selected ddrescue imaging;
- saved-image browse and recovery;
- pause, resume, cancel, disconnect and stale-generation refusal;
- destination authorization and source release;
- parity regression against Option C.

22.4 must close packaging and documentation after 22.3. Physical H01 to H12 for both methods remain Run 24 work. Do not use original media or claim production readiness.
