# Run 13 handoff and remaining engineering

**NO-GO.** [Current release audit](RUN_13_AUDIT.md), [test kit](RUN_11_TEST_KIT.md). 0.13.0, 16 S / 28 P / 0 M, 28 open; H01–H12 not performed on either method. Neither original-media testing nor deployment of a physical helper is authorized.

## Run 12 delivery and Run 13

[Run 12](RUN_12.md) introduces an independently privileged guest-only disposable qualification authority, one-way kernel protection, separately reviewed local job and destination tickets, bounded IPC, unprivileged source worker and UI authority health. Physical HTTP jobs remain disabled. The local ticket is an engineering bridge; Run 14 must connect actual app jobs to the internal dual-grant reader, automatic broker grant issuance and TrueNAS destination checks. Do not copy the C root service onto the TrueNAS host. Reuse the bounded peer-checked protocol, not the C service privileges. F06 and F32 now have partially implemented central components; retain the unresolved hardware and integration conditions in the audit. [Exact software evidence and CI](evidence/run12/README.md).

**Run 13 (F33)**: Determine a supported restricted D+ device mechanism in TrueNAS 25.10. Prototype a separate native helper with independent port policy, actual source protection, peer validation, bounded seekable read path, per-connection epoch and no arbitrary host paths. Reuse the C protocol/lifecycle tests without sharing C's root guest deployment assumptions. Test hotplug, power loss, stale IDs, dropped permissions, revoked destination, monitor loss, helper failure, exclusive ownership and worker exit. D+ remains unavailable if a safe supported mechanism cannot be demonstrated. Obtain explicit scope decision before dropping D+. Update Run 14 based on actual results and retain every F06/F32 acceptance gap that is still open.

## Run 13 delivery and Run 14

[Run 13 report](RUN_13.md), [audit](RUN_13_AUDIT.md), [exact build evidence](evidence/run13/README.md). F33 moves from missing to partial: the separate non-root static helper has an actual bounded read and exclusive release path on one read-only OCI loop mapping. Physical arbitrary USB hotplug remains unavailable. The static helper cannot grant or protect a new device on its own. Never enable broad container device access as a workaround. Keep C primary; D+ remains in scope until Sega explicitly approves a scope/architecture change.

### Run 14: Authorized native file import (F03, F04, F08, F09, F10)

| Step | Work and acceptance |
| --- | --- |
| 14.0 | Intake exact Run 13 candidate, independent authority and receipts; retest both restricted reader protocols. C is primary. Static D+ only in disposable engineering lab; do not activate physical HTTP paths. Carry F05/F06/F07/F32/F33/F34/F36 prerequisites rather than assume target qualification. |
| 14.1 | Design automatic grant issuance through an independently trusted broker: scoped durable SMB service identity, server-side operator and destination grant records, exact connection/job/expiry binding, independent source and destination receipt validation; no web root, arbitrary path or untrusted approval input. Test forged/stale/replayed/wrong-operator or destination receipts, revocation while queued and running, broker restart and wrong peer. |
| 14.2 | Exercise a real isolated CIFS share with separate allowed and denied ACLs, independent writer grants, descriptor-relative contained folder creation, no symlink or traversal, no overwrite, real quota/capacity reservation and identity checks. Test loss of share, destination revoke, failed writes, full quota, and no fall-back into local application storage. A lab ACL result is not TrueNAS ACL acceptance. |
| 14.3 | Connect the native unprivileged parser to the authorized bounded C session via a controlled seek/read bridge, not a client-supplied device path. Test static D+ with equivalent disposable reader semantics only. Preserve originals, avoid mounting them, report unreadable ranges, malformed/unsupported filesystems and metadata limits. Test known-byte multi-volume FAT/exFAT/NTFS/ext4 corpus, hidden files, Unicode, deep paths, empty directories, timestamps and consistent selection/inventory. |
| 14.4 | Integrate job queue and preflight: exact source/destination grants, read-only recheck, destination capacity, source health/geometry, file and directory enumeration, verified copy into a fresh folder, full tree/metadata report; immutable output policy where applicable. Test two distinct fixture sessions, source disconnect or generation change, lost broker, destination revoke and process restart; no partial output reported complete. Carry native imaging/parallel hardware integration to Run 15. |
| 14.5 | Verify complete standalone build/independent offline reload, native parser/CIFS/authority tests, all prior functions, actual desktop/mobile UI for authorized folder chooser, preflight, import progress, failure/review and report. Audit all 44 against original criteria and record separate hardware states; update Run 15 with exact contracts/evidence/open gates. |

**Exit criterion:** independently validated source, authorized destination, real native multi-volume copy/reconciliation and safe interruption in disposable labs, with supported metadata and errors reported. No green upgrade for a requirement whose implementation or acceptance is still incomplete. Actual TrueNAS ACL/account configuration, controller ownership, real USB events and hardware checks remain separate. If the supported D+ boundary cannot be demonstrated, do not bypass it or silently remove the requirement; seek a decision on an alternative design. No originals during development.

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

Run 14 F03/F04/F08/F09/F10 integrates C internal disposable source sessions and tests static D+ only in the lab, pending its qualification, into the native parser, real source grant checks and authorized destination workflow; close C's outstanding filesystem/volume metadata and destination bridge. Run 15 F14/F15/F22/F24/F25/F26/F29 integrates physical ddrescue, managed concurrent leases and release. Run 16 F18/F19/F20/F21/F40 completes recovery and chaining. Run 17 F02/F31/F42/F44 delivers packaging, installation and migration; Run 18 checks all F01–F44 and H01–H12 on the actual target. Every run retests the integrated package, updates screenshots and the next run. See [plan](../tasks/plan.md#runs-12-to-18).

## Recovery follow-up after 0.11.1

Retain the saved-image tests for selection, source changes, interrupted scans and mixed native jobs. Extend the seven-format contiguous scanner with validated fragmented-file recovery, wider deleted-filesystem coverage, reviewed free-space allocation maps, bounded PhotoRec isolation and output verification. Exercise large interrupted searches and independent corrupted-media samples. Verify concurrent preview and recovery before relaxing same-image exclusion. The [current support matrix](RECOVERY.md) separates previewable formats, file listing and signature recognition.
