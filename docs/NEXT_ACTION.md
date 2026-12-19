# Run 12 handoff and remaining engineering

**NO-GO.** [Current release audit](RUN_12_AUDIT.md), [test kit](RUN_11_TEST_KIT.md). 0.12.0, 16 S / 27 P / 1 M, 28 open; H01–H12 not performed on either method. Neither original-media testing nor deployment of a physical helper is authorized.

## Run 12 delivery and Run 13

[Run 12](RUN_12.md) introduces an independently privileged guest-only disposable qualification authority, one-way kernel protection, separately reviewed local job and destination tickets, bounded IPC, unprivileged source worker and UI authority health. Physical HTTP jobs remain disabled. The local ticket is an engineering bridge; Run 14 must connect actual app jobs to the internal dual-grant reader, automatic broker grant issuance and TrueNAS destination checks. Do not copy the C root service onto the TrueNAS host. Reuse the bounded peer-checked protocol, not the C service privileges. F06 and F32 now have partially implemented central components; retain the unresolved hardware and integration conditions in the audit. [Exact software evidence and CI](evidence/run12/README.md).

**Run 13 (F33)**: Determine a supported restricted D+ device mechanism in TrueNAS 25.10. Prototype a separate native helper with independent port policy, actual source protection, peer validation, bounded seekable read path, per-connection epoch and no arbitrary host paths. Reuse the C protocol/lifecycle tests without sharing C's root guest deployment assumptions. Test hotplug, power loss, stale IDs, dropped permissions, revoked destination, monitor loss, helper failure, exclusive ownership and worker exit. D+ remains unavailable if a safe supported mechanism cannot be demonstrated. Obtain explicit scope decision before dropping D+. Update Run 14 based on actual results and retain every F06/F32 acceptance gap that is still open.

## Prioritized engineering checkpoints (historical Run 11 handoff, revised ownership below)

| Priority and owner | Exact engineering exit criteria |
| --- | --- |
| 1 Developer, isolated Linux guest lab | Independent C authority service with trusted controller and port ancestry, verified boot/pool exclusion, pre-mount RO protection, capability/FD ownership and bounded IPC. Negative tests: wrong disk, stale path, writable state, monitor loss, idle/in-flight revoke, reboot, duplicate holder and removal, parent death. Integrate with native parser and ddrescue only after actual checks pass. |
| 2 Developer plus TrueNAS administrator | Establish supported D+ device permission mechanism under TrueNAS 25.10; demonstrate hotplug without broad privilege, independent deny/write protection and exclusive handoff. If platform cannot support it safely, obtain explicit user scope decision (C-only or different architecture), not silent removal. |
| 3 Developer, saved-image work | Native recovery sandbox for arbitrary verified saved image, bounded PhotoRec output/cancellation and malformed input tests; full/selected import and physical imaging/retry, known bytes, multi-volume and concurrent resource tests. |
| 4 Developer | Complete portable deployment and verified archive reference migration/partial-work reconciliation, actual offline VM installation prerequisites and full dependency audit. Preserve all originals and history; no automatic rebind of copies. |
| 5 Administrator with developer support | Only after software requirements meet their full acceptance, prepare isolated TrueNAS test dataset and two disposable USB devices; confirm controller isolation and actual backups. Run canonical H01–H12 separately for each supported method, with signed-off exact candidate evidence. |

If hardware is unavailable or a safety gate remains blocked, stop at developer verification and report why. Do not use Xel's irreplaceable 12 TB originals, RAIDZ2 members, or either SSD. [Original acceptance](ACCEPTANCE.md) remains unchanged. [Run 11 baseline evidence](evidence/run11/README.md): 126 tests, 94 captures, all three CI jobs passed.

## Successor ownership

Run 14 F03/F04/F08/F09/F10 integrates C and qualified D+ source sessions into the native parser, real source grant checks and authorized destination workflow; close C's outstanding filesystem/volume metadata and destination bridge. Run 15 F14/F15/F22/F24/F25/F26/F29 integrates physical ddrescue, managed concurrent leases and release. Run 16 F18/F19/F20/F21/F40 completes recovery and chaining. Run 17 F02/F31/F42/F44 delivers packaging, installation and migration; Run 18 checks all F01–F44 and H01–H12 on the actual target. Every run retests the integrated package, updates screenshots and the next run. See [plan](../tasks/plan.md#runs-12-to-18).

## Recovery follow-up after 0.11.1

Retain the saved-image tests for selection, source changes, interrupted scans and mixed native jobs. Extend the seven-format contiguous scanner with validated fragmented-file recovery, wider deleted-filesystem coverage, reviewed free-space allocation maps, bounded PhotoRec isolation and output verification. Exercise large interrupted searches and independent corrupted-media samples. Verify concurrent preview and recovery before relaxing same-image exclusion. The [current support matrix](RECOVERY.md) separates previewable formats, file listing and signature recognition.
