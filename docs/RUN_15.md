# Run 15: Reviewed disposable imaging, retry, queue and release (0.15.0)

[Home](../README.md) · [Run 14](RUN_14.md) · [Incoming plan](NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29)

**Development-only; physical HTTP jobs remain blocked.** Based on GitHub Run 14 main `e842535c9dae59b35927f9839470fc254df8c11a`.

## Engineering design

- A private `ReviewedImageAdapter` verifies exact job, operator, root, parent and source connection, separate app-level grant, pinned parent/mount and trusted digest. `ReviewedImageRouter` allows multiple reviewed sources in one archive engine. No default service or HTTP route instantiates these types.
- `CaptureLease` owns an already transferred read-only descriptor, either a sealed generated file or a trusted supervisor's independently verified disposable loop. Verify kernel generation, size, sector geometry and RO flag on each authorization check. This path is deliberately capped at 128 MiB; it refuses physical USB and unknown media, even with manual activation. No raw device path from the browser, no source mount, no write or repair.
- In the actual loop lab root preallocates an exclusive, verified FD for each source and hands ownership to one unprivileged private child; an independent source/writer grant broker provides live peer-checked control receipts over a separate socket. Control-only worker never returns raw bytes or FDs. A unique disposable device alias lets GNU ddrescue reopen the exact inherited descriptor; no pre-existing device node or RO flag is modified. The lab tests preallocated descriptors, not a dynamic production FD handoff. The trusted child could read its admitted descriptor outside the IPC guard; that is why this is not a production security boundary. A separately confined native worker and shared source-holder policy are required before physical deployment.
- Genuine GNU ddrescue runs first-pass bounded domains, then up to two requested retry passes, using its own transient map. Reconcile contiguous sector-aligned extents into a durable canonical map; `+` is rescued, `-` known unreadable, other states are untried/pending. Keep committed hashes and reject map regression. Full coverage and independent known source SHA must match before completing. Partial image may be sparse; unreadable/untried bytes are not original zeros. An uncommitted domain may leave bytes but not a trusted map entry. No extra source comparison pass is done. Range attempt values are checkpoint indicators, not a count of actual underlying native reads or retries. Retained permission mode is not ZFS immutability.
- Resume after controlled app stop requires new reviewed attempt ID, exact same observed attachment, current grants, retained image and map digests, pinned folder/file identities, explicit retry budget, committed ranges and geometry. Validate before queueing and again before native execution. Across an abrupt running capture restart, mark source release unconfirmed. Broker restart and new attachment do not automatically rebind; the actual independently trusted identity and ownership rollout remain open.
- Real managed queue retains aggregate reservations and per-device locks. Distinct connections with same physical key queue. Native process group is killed/reaped at checkpoint if denied; unconfirmed release quarantines the device in a durable DB table. A quarantined source remains unavailable across app restart; there is deliberately no web force-clear. Production independent release review workflow is not implemented. Existing job stage, speed and resource views continue to work for fixture jobs; diagnostics explicitly disclose that reviewed physical-like imaging is lab-only.
- Real OCI CPU/RAM ceilings continue to be tested. The reviewed native path does not yet enforce a shared optional I/O transfer-rate cap across native and import processes; target limits and per-controller throughput remain open.

## Test plan and boundaries

| Step | Evidence |
| --- | --- |
| 15.0 | Exact Run 14 baseline, retained C/D+ restrictions and independent receipt contract |
| 15.1 | Read-only and sealed FD contract, kernel loop geometry, exact descriptor, peer-checked control, no raw output paths |
| 15.2 | Real native ddrescue on reviewed generated and disposable loop sources; actual CIFS output and byte checks, test-mode simulated bad sector, bounded retry, retained partial coverage and recovery gate |
| 15.3 | Controlled stop after actual committed domain, app DB restart, fresh reviewed same-attachment resume; changed retained image, missing review and permission failure denied |
| 15.4 | One shared queue, actual two native workers, same-device serialization, combined reservations, source quarantine; prior mixed native job/OCI resource regressions |
| 15.5 | Native build/offline reload, browser capture and all-44 audit; no production activation. Detailed Run 16 handoff. |

[Exact verification evidence](evidence/run15/README.md), [all 44 requirements](RUN_15_AUDIT.md), [browser screenshots](screenshots/run15/README.md). F14/F15/F22/F24/F25/F26/F29 remain partial until their full criteria are satisfied. Actual hardware, arbitrary hotplug, production grants, D+ native imaging and physical interruption are unresolved. [Revised Run 16](NEXT_ACTION.md#run-16-saved-image-recovery-and-image-first-chaining-f18-f19-f20-f21-f40).
