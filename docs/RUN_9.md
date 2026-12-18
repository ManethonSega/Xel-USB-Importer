# Run 9: D+ and parallel performance

**Status:** Planned, not implemented by this document.

**Owns:** F22, F24, F29, F33

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 8](RUN_8.md) | [Next: Run 10](RUN_10.md)

## Objective and dependencies

Implement D+ as separate restricted TrueNAS-native deployment, using Run 6 feasibility and Run 8 worker contracts. Support independent simultaneous USB and saved-image jobs, user-adjustable CPU/RAM/concurrency budgets and truthful progress. Same read-only and authorization policy as C. Keep both modes disabled for production until target qualification. Do not solve D+ by granting the whole web app unrestricted device or host access.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 9.1 | Re-evaluate official TrueNAS 25.10 supported device/hotplug/service mechanisms, container device policy, helper privilege boundary, and Run 6 probe. Threat model and implementation decision in deployment/dplus. Define authenticated request, identity, RO FD/stream, revocation and cleanup contract. | 6.5, 8.6 / M | Demonstrate dynamic access to allowed disposable sources without granting arbitrary host disk access. Document privileges and isolation. If unsupported or revocation unprovable, stop D+ and carry F33 blocked; continue independent tasks. |
| 9.2 | Implement scoped helper/provider and authenticated local IPC, allowlisted host USB ancestry/ports and deny boot/app/pool/internal disks; securely open O_RDONLY and pass seekable access to managed process. Revalidate each lease; terminate all holder processes on revoke/removal and confirm before release; helper failure fails closed. | 9.1 / L | Test forged IPC, unauthorized peer, path substitution, stale FD, duplicate descriptors, worker/helper crash, reconnect, fd leakage and actual ddrescue seek/resume. Closing helper FD alone is not revocation; prove every holder stopped or refuse success. No in-place repair or arbitrary write privileges. |
| 9.3 | Common scheduler jobs.py and engines: per-medium exclusive leases, independent maps/manifests, queue capacity, recovery/image registration/verification managed; process groups and budget shared across all workers, scheduling and cross-job failure isolation. | 8.6, 9.2 for D+ / L | Two simultaneous independent sources plus queued third, same-device volumes serialized; cancel/revoke/disconnect A, B continues. Reconnect same identity resumes safely; restart preserves state. |
| 9.4 | Actual resource enforcement in performance.py and deployment services: user CPU count, memory limit, max jobs, priorities, supported I/O control, Eco/Balanced/Performance/Intensive/Custom profiles; per-process and aggregate limits across native children. Cap within administrator host/VM/container allowance, protect OS/ZFS memory. | 9.3 / L | Measure actual CPU allowance/RAM under isolated stress, validate requested vs effective/pending, reductions drain safely; prevent limits bypass through native worker, out-of-memory and starvation handling retains partial data. Unsupported I/O cap explicitly unavailable, no false enforcement. |
| 9.5 | Native telemetry and UI: per-job stage, logical/rescued/copied bytes, rate, elapsed, conditional ETA and uncertainty, errors and aggregate throughput; settings persist; avoid busy polling and misleading USB vs cached-read speeds. | 9.3, 9.4 / M | Compare observed progress to maps/file inventory, error/unknown ETA, browser closure/reconnect and scheduling after revocation. Benchmark one/two jobs with controlled corpus, record actual environment and no promised throughput. |
| 9.6 | Build C and D+ separate offline candidate packages with common worker and safety logic; tool and service lifecycle, D+ disabled on unqualified platform, lab proof, review and successor handoff. | 9.1–9.5 / M | Real packaged engines plus capability-gated helper tests, both configs, negative privilege tests, offline reload, actual desktop/mobile queue, settings and blocked-mode screenshots. Record which checks absent. |

## Test matrix and exit gate

- F33/F05/F06/F07/F34/F35/F36/F43: actual available D+ hotplug, seekable source-only access, allowed path denial, helper fail-closed and all holders revoked. Never assume a broad privileged container is safe because the network is private.
- F22/F23/F24/F25/F26/F28/F39: simultaneous mixed import/image/recovery/verify, same medium serialization, partial output, queue restart, scheduling changed source and control/alert propagation.
- F29/F41: requested/effective ceilings, shared CPU/RAM caps, native worker resource use, memory failure, priority, profiles, measured speed and safe pending changes. Measure overhead on lab workloads, not estimated performance on Xel's server.
- H01/H06/H07/H08 lab rehearsal, physical ports/limits/power and sustained performance accepted in Run 11. If no safe D+ mechanism exists, F33 remains open and all dependent H checks blocked.

Checkpoints after 9.2 and 9.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run). Deliver candidate helper and scheduler, measured lab resource enforcement, proof of access restriction, package, documented limits, screenshots and result. If D+ fails, document alternatives and decision required; C must not inherit unsafe privileges.

## Incoming handoff

Pending actual Run 8 result. Run 6 feasibility is recorded in [the authority and threat model](RUN_6_ARCHITECTURE.md): no supported restricted TrueNAS-native dynamic helper demonstrated; sealed fixture SCM_RIGHTS verifies that a child retains read access after the helper closes its copy. All holder processes must be stopped before release; never use wildcard block device permissions. D+ remains blocked. Run 8 must revise this section and tasks with delivered native-worker contracts and remaining gaps.

## Mandatory successor update

Edit [RUN_10.md](RUN_10.md): supply tested C/D+ deployment contracts, helper privileges, runtime dependencies, system requirements, effective resource controls, process/lease cleanup, security conditions and blocking architecture decisions. Revise install/migration/diagnostic/restore tasks to match proven access methods. Record both method statuses and any F33 blocker; C-only must not be described as both complete. Update master plan/checklist and evidence.
