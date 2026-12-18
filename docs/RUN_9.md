# Run 9: D+ and parallel performance

**Status:** Development candidate delivered and audited; production acceptance remains blocked.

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

**Incoming 0.8.0:** [Run 8 result](RUN_8.md), [tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/e9c666aa8483f14f539411f6b944a5f6e0adac3a), [exact evidence](evidence/run8/README.md), [CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50386846196). 105 Python tests; actual managed ddrescue demo and checkpoint/resume, queued catalog registration/verification, bounded native saved-image extraction and conservative FAT deleted metadata, 4Kn geometry preview, native corpus and actual CIFS. F14 M→P, F17 P→S in tested software scope; 16 S/25 P/3 M. 28 gaps still open. Neither physical mode is qualified.

Run 6 [authority and threat model](RUN_6_ARCHITECTURE.md) remains binding: no supported restricted TrueNAS-native dynamic helper demonstrated; SCM_RIGHTS verified child retains FD after helper closes its copy. All holders must stop before release. Never use wildcard block device permissions.

### Revised task order and acceptance

1. **9.0 (L, blocking before 9.1/9.2):** Carry 8.0 / F06/F07/F32/F36. Move raw authority into independently isolated service, authenticated local IPC with peer credential checks, bounded requests and no browser-controlled disk paths. Verify kernel RO before any parser or mount, boot/app/pool disk exclusion, guest automount and revocation of every holder. Reuse typed LeaseChecks / protected_worker.py only as primitives. Test rogue FD duplication, identity substitution, launch failure and process cleanup on disposable block devices; physical gate stays closed unless independent evidence proves it.
2. **9.0a (L, before larger parser/recovery jobs):** Carry 8.0a / F18/F20/F21. Large registered raw files can now be queued for hashing and geometry-only preview; the C reader still requires immutable sealed regular memfd slices (128 MiB cap). Design bounded authenticated read IPC with pinned O_RDONLY identity, chunk digest manifest or verified immutable ZFS snapshot/hold. Validate every read, source mutation/replacement, bounds/time/output, revocation and cleanup without weakening existing sealed reader checks. Qualify generic PhotoRec in independent parser/output sandbox or leave disabled. Preserve all prior fixtures and unsupported-format disclosure.
3. **9.1/9.2 (M/L):** Time-box D+ feasibility to supported TrueNAS mechanisms; no broad helper/container device access. Native process supervisor is fixed trusted fixture only, process group and direct child exit do not prove all holders gone. Validate seekable descriptor transfer, no uncontrolled copies, peer credentials, fail-closed helper loss and actual managed ddrescue resume; document unavailable if unsupported. C remains separate and cannot inherit unsafe privileges.
4. **9.3/9.4 (L/L):** JobManager now also schedules registration and checksum verification; those jobs reserve no output capacity, image/recovery outputs reserve logical space. Reuse schema 8 and grant checks; supervise all workers and preserve maps independently. Test actual concurrent native extraction/verification/imaging, queued third, revoke one root without stopping unrelated job, restart/checkpoint, separate real CIFS roots and denied destinations. Aggregate cgroup ceilings across native children, requested vs effective CPU/RAM, priority and I/O control; measure one vs two real jobs, memory/CPU caps and failure/partial retention. Existing package stress measured 2.03 CPU equivalents and 110,579,712 additional charged bytes for three workers under 2 CPU / 4 GiB; this is only an aggregate lab observation, not native mixed-job measurement.
5. **9.5 (M):** Track actual ddrescue reconciled map extents at 1 MiB safe checkpoints, stage and verified byte counts, time, error and queue reason. Interrupted domains are untried/conservatively reread; do not infer direct USB rates or ETA from synthetic or cached reads. Add worker-scoped instrumentation, real read/write counters and visibility of unsupported progress. Compare actual measured values with map and manifest, browser reconnect.
6. **9.6 (M):** Repeat native corpus, sealed image/4Kn geometry, actual managed ddrescue stop/resume and CIFS extraction/revocation in exact offline build and independent reload. Validate separate C/D+ configs with physical gates disabled; never claim deployability based on OCI archive. Preserve hardware tests H01–H12 for actual target disposable media after complete software. Revise Run 10 with observed access-method and resource limits, package and unresolved gaps.

Reassess after 9.0/9.0a, 9.2 and 9.4; added dependencies are not scope reduction. Original planned acceptance and F ownership remain. Developer owns these open items; target/controller/quota/ACL proof requires administrator and final target in Run 11.

## Mandatory successor update

Edit [RUN_10.md](RUN_10.md): supply tested C/D+ deployment contracts, helper privileges, runtime dependencies, system requirements, effective resource controls, process/lease cleanup, security conditions and blocking architecture decisions. Revise install/migration/diagnostic/restore tasks to match proven access methods. Record both method statuses and any F33 blocker; C-only must not be described as both complete. Update master plan/checklist and evidence.


## Run 9 outcome (0.9.0, 2026-12-18)

**Evidence:** [exact tested source](https://github.com/ManethonSega/Xel-USB-Importer/commit/9e7622ad5fa54d8bdb2331911e78ad090b53e64e), [final CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50394760163), [artifact checks and native measurements](evidence/run9/README.md), [actual screenshots](screenshots/run9/README.md), [architecture](RUN_9_ARCHITECTURE.md). 112 tests, 57 actual browser captures (36 desktop, 21 mobile), all three CI jobs passed. Original specification unchanged.

| Task | Result | Remaining acceptance |
| --- | --- | --- |
| 9.0 | Partial: raw prototype inherited private socket, verified peer/parent, bounded read-only requests, typed lease, kernel RO/identity and disposable-loop child cleanup. | Independently privileged authority, all-holder proof, automount, exclusion and actual live acquisition still missing. |
| 9.0a | Partial: catalog-pinned SHA-256 chunk reader and seccomp native socket callback, actual 134,221,824-byte FAT browse/extraction/deleted metadata, changed chunk rejected. | Up to 4 TiB design cap only; large-scale corpus, snapshot/hold and general PhotoRec qualification open. |
| 9.1 | Feasibility decision recorded: no supported restricted TrueNAS-native dynamic mechanism demonstrated; stop unsafe D+ design. | F33 remains M, no host device wildcard, no privileged helper. |
| 9.2 | Blocked for production; independent local protocol primitives only. | Actual scoped host authority, all holders stopped, genuine hotplug and physical ddrescue disconnected resume missing. |
| 9.3 | Partial: real managed demo imaging and native extraction overlap, same-image third verify queued, independent root revocation retains interrupted image; separate native process counters. | Two arbitrary USB sources, full controlled fault/restart/holder lifecycle and destination ACL/quota unqualified. |
| 9.4 | Partial: admin-reviewed stopped Compose envelope and actual hard container ceilings, queue slots and managed copy pacer. | User-requested CPU/RAM pending until administrator applies restart; no general native I/O cap, target or failure under all workloads not demonstrated. |
| 9.5 | Partial: per-stage/unit progress, scoped live native child I/O, cgroup aggregate counters, hash-phase ETA only, coalesced polling. | Physical device rates, sustained load, native per-job physical throughput and durable child I/O history open. |
| 9.6 | Software package, exact clean reload, C and D+ config validation and UI evidence, audit and successor handoff. | Actual C VM appliance, supported D+ installation and target qualification blocked. |

Build mixed run: 1.092 CPU equivalents, 59,813,888 sampled charged bytes, 3.026 s. Reload: 1.084 CPU equivalents, 59,973,632 sampled charged bytes, 2.98 s. Both observed 2 CPU / 4 GiB ceilings; separate offline container confirmed 1 CPU / 2 GiB. Synchronized overlap/revocation is a controlled correctness test, not a throughput benchmark or peak-RAM claim.

**Audit disposition:** F22/F24/F29 remain P; F33 remains M. F18/F20 advance within P; F06/F32 remain M. F21 generic carving remains P. **16 S / 25 P / 3 M, 28 gaps open.** No pass condition upgraded on the basis of partial implementation. Physical activation is still intent only, no bypass and no real USB or target acceptance. Software-complete gate not met. See [Run 10 revised order and prerequisites](RUN_10.md#revised-sequence-and-blocking-acceptance-criteria). Developer owns incomplete software; target administrator owns controller, actual 25.10 ACL/quota/TLS/ZFS and disposable-media qualification in Run 11 after software completion.

**Corrections before final evidence:** Preserve previous deep-scan queue reason when same-image lock also applies (Run 4 regression caught ordering); review caught inaccurate sealed-image and saved-fixture labels on the new large-image path. Corrected and added qualification assertions, then repeated exact software tests. Historical results preserved.
