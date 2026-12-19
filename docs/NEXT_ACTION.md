# Terminal handoff after Run 11

**NO-GO.** [Current release audit](RUN_11_AUDIT.md), [test kit](RUN_11_TEST_KIT.md). 0.11.0 baseline with [0.11.1 saved-image recovery update](RECOVERY.md), 16 S / 25 P / 3 M, 28 open; H01–H12 not performed on either method. Neither original-media testing nor deployment of a physical helper is authorized.

## Proposed next engineering run (Run 12, requires user approval)

| Priority and owner | Exact engineering exit criteria |
| --- | --- |
| 1 Developer, isolated Linux guest lab | Independent C authority service with trusted controller and port ancestry, verified boot/pool exclusion, pre-mount RO protection, capability/FD ownership and bounded IPC. Negative tests: wrong disk, stale path, writable state, monitor loss, idle/in-flight revoke, reboot, duplicate holder and removal, parent death. Integrate with native parser and ddrescue only after actual checks pass. |
| 2 Developer plus TrueNAS administrator | Establish supported D+ device permission mechanism under TrueNAS 25.10; demonstrate hotplug without broad privilege, independent deny/write protection and exclusive handoff. If platform cannot support it safely, obtain explicit user scope decision (C-only or different architecture), not silent removal. |
| 3 Developer, saved-image work | Native recovery sandbox for arbitrary verified saved image, bounded PhotoRec output/cancellation and malformed input tests; full/selected import and physical imaging/retry, known bytes, multi-volume and concurrent resource tests. |
| 4 Developer | Complete portable deployment and verified archive reference migration/partial-work reconciliation, actual offline VM installation prerequisites and full dependency audit. Preserve all originals and history; no automatic rebind of copies. |
| 5 Administrator with developer support | Only after software requirements meet their full acceptance, prepare isolated TrueNAS test dataset and two disposable USB devices; confirm controller isolation and actual backups. Run canonical H01–H12 separately for each supported method, with signed-off exact candidate evidence. |

If hardware is unavailable or a safety gate remains blocked, stop at developer verification and report why. Do not use Xel's irreplaceable 12 TB originals, RAIDZ2 members, or either SSD. [Original acceptance](ACCEPTANCE.md) remains unchanged. [Run 11 baseline evidence](evidence/run11/README.md): 126 tests, 94 captures, all three CI jobs passed.

## Recovery follow-up after 0.11.1

Retain the saved-image tests for selection, source changes, interrupted scans and mixed native jobs. Extend the seven-format contiguous scanner with validated fragmented-file recovery, wider deleted-filesystem coverage, reviewed free-space allocation maps, bounded PhotoRec isolation and output verification. Exercise large interrupted searches and independent corrupted-media samples. Verify concurrent preview and recovery before relaxing same-image exclusion. The [current support matrix](RECOVERY.md) separates previewable formats, file listing and signature recognition.
