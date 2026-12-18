# Run 6: Protected physical source foundation

**Status:** Planned, not implemented by this document.

**Owns:** F05, F06, F07, F32, F34, F36

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous audit](OPEN_ENDED_AUDIT.md) | [Next: Run 7](RUN_7.md)

## Objective and dependencies

Build the actual C adapter, protected source lease and registry. Reuse 0.5.1 queue, approval and activation contracts. The VM owns only an isolated USB controller; internal RAIDZ2, boot and app disks must never become sources. F36 source and port enforcement delivered here; final destination enforcement checked in Run 7. Start D+ feasibility, not live deployment. Production activation stays gated pending real target qualification.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 6.1 | Read official TrueNAS 25.10 virtualization/PCI passthrough guidance; inventory controller, IOMMU groups and guest/host disks; threat model and architecture decision in deployment/c and docs. Specify provider interface (enumerate, lease, revoke, release) and state machine. | Baseline / M | Reject mixed controller/IOMMU group, host disk and unsupported topology. Model disconnect and ownership loss. Record supported configuration and prerequisite checks. |
| 6.2 | Integrate Linux sysfs/udev inventory, startup enumeration, event reconciliation and removal; secure device/medium/connection identities and editable labels in devices.py, db.py, deployment/c. | 6.1 / L | Test initial insert, hotplug events, duplicates, card swap, path reuse, missing serial and stale/malformed events. Unseen device not auto-approved. Only real USB evidence proves physical discovery. |
| 6.3 | Implement minimal privileged opener, source-only handles and lease checks, block read-only validation before access; disable automount/replay. Match trusted major/minor, geometry and connection; reject forbidden ancestry, writes and TOCTOU replacement. | 6.1, 6.2 / L | On isolated Linux disposable blocks verify denied writable access and unchanged source digest. Exercise absent RO, missing controller, forged device path, reused identity, disconnect/revoke and service restart. |
| 6.4 | Enforce independent port, medium and destination grants at queue start/revalidation; registry labels, allow once/remember/block/revoke, Settings manual activation intent; audit reason codes. | 6.2, 6.3 / M | Independent denials, approval expiry, persistent block, mid-job revocation and no protection bypass after manual request. Saved-image work unaffected. F36 dependency on Run 7 visible. |
| 6.5 | Time-box D+ feasibility: official support, dynamic device events, scoped device access, read-only seekable descriptor and native process inheritance; review revocation limits of duplicated FDs and no host-wide writable access. Restricted probes under deployment/dplus, not active production. | 6.1, 6.3 / M | Record supported path or stop condition; disposable fixture tests distinguish FD open from revocation. Probe alone cannot prove host hotplug/security. Carry findings to Runs 7 and 9. |
| 6.6 | Wire C service and candidate packaging, diagnostics, UI, full regression, audit and successor update. | 6.1–6.5 / M | Clean bundled runtime starts offline, provider failure blocks reads; demonstrate isolated lab test or explicitly blocked physical test. CI, actual screenshots, register and successor remote-verified. |

S/M/L are relative effort, refined at checkpoints, not time guarantees.

## Test matrix and exit gate

- F05/F34: Linux inventory, duplicate devices, swapped cards, rescan, restart and unplug; event flood and ambiguity.
- F06/F07: protection precedes reads; no automatic mounts, reject arbitrary device names, internal disks and stale handles, equality of disposable source bytes; unknown protection blocks all source operations.
- F32: VM controller ownership preflight, service reboot and unaffected unrelated host devices in supported lab if available; true target controller/hotplug is H01/H02 in Run 11.
- F36/F35/F43: source/port/destination independence, denial/revocation, no manual bypass, stop live inputs if provider fails, saved images remain usable.
- Execute full [common execution contract](../tasks/plan.md#mandatory-execution-contract-for-every-run); packaged adapter tests, real desktop/mobile device/registry/Settings/protection-error screenshots. Loop or inventory tests are not C hardware qualification.

Checkpoints after 6.2 and 6.4. Deliver adapter and authority contract, schema migration, lab logs, config, package, result report. Critical protection tests required before candidate live tests. Keep originals disconnected.

## Incoming handoff

Initial baseline from 0.5.1 audit. On start, confirm current repository, tested code, package and outstanding security assumptions. No incoming implementation evidence exists yet.

## Mandatory successor update

Complete common handoff and edit [RUN_7.md](RUN_7.md) before pushing close. Provide exact lease/provider interface, actual supported identity/protection checks, mount constraints and failure events, destination authorization gaps, fixtures and tests, C gate and D+ feasibility. Revise Run 7 tasks/acceptance to match tested foundation; if C is blocked, do not enable real sources. Carry findings to Run 9. Update master plan and checklist from actual evidence.
