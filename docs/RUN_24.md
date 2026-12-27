# Run 24 | Lenovo and TrueNAS physical qualification

**Planned. C 0/12 performed. D+ 0/12 performed.** Use the [Run 23 software decision](RUN_23.md#software-decision), [private server acceptance rules](RUN_EXECUTION_PROTOCOL.md#private-server-acceptance-after-run-225) and [full test procedures](ACCEPTANCE.md). The groupings below let one test session answer several questions. Each H check still needs its own result for each method.

## Entry and limits

[Run 23 software qualification](evidence/run23/README.md) has not authorized a physical trial. The [Run 23F receipt](evidence/run23/receipt-e7be86a.json) is development evidence only. Do not mix it with earlier packages or use it for the target. Keep the two method records empty until the release decision and entry conditions are met.

Require the exact accepted Run 23 package and companion hashes, a verified independent backup, authorized access to the Lenovo x3650 M5 running TrueNAS 25.10, and an isolated quota-limited destination. Record the patch version, controller and IOMMU isolation, drivers, separate approved USB ports and resource settings. Confirm boot, app and pool disks are excluded before allowing any source read. Use expendable USB media with known bytes, including two simultaneous sources, another queue fixture and a saved image with known recoverable samples.

Use the frozen package without rebuilding it or installing new dependencies. Keep originals disconnected. Never induce faults on production storage or interrupt power. Test disconnects only with the approved disposable setup. Record the actual event separately from a simulation. If access, backup or protection is unavailable, mark the affected check BLOCKED. No virtual test can close a physical row.

## Physical checks

Follow each linked procedure in full. Retain the same fixture manifests and test destination where safe. Run one method at a time with exclusive ownership. C is primary. A failure confined to one method need not prevent safe independent tests of the other. Stop both if shared protection is uncertain.

| Group | Check | Depends on | Key observation | C | D+ |
| --- | --- | --- | --- | --- | --- |
| Setup | [H01](ACCEPTANCE.md#h01) | Entry | Correct controller or restricted helper, hotplug during other work, safe restart and loss of authority | Unperformed | Unperformed |
| Setup | [H02](ACCEPTANCE.md#h02) | H01 | Read-only before access, initial approval, reliable recognition, card swap and duplicate model refusal, revoke and exact release | Unperformed | Unperformed |
| Setup | [H03](ACCEPTANCE.md#h03) | H01 | Trusted LAN access, authorized subtree, denied self-grant, ACL and queued grant withdrawal | Unperformed | Unperformed |
| Transfer | [H04](ACCEPTANCE.md#h04) | H02, H03 | Full and selected multi-volume trees match independent manifests, duplicates survive, deliberate mismatch identified | Unperformed | Unperformed |
| Transfer | [H05](ACCEPTANCE.md#h05) | H02, H03 | Healthy image coverage and checksum, incomplete read stays incomplete, foreign map refused | Unperformed | Unperformed |
| Transfer | [H06](ACCEPTANCE.md#h06) | H04, H05 | Two active sources and a queued job, A interrupted while B continues, changed medium refused, actual continuation on return | Unperformed | Unperformed |
| Transfer | [H07](ACCEPTANCE.md#h07) | H04, H05 | Measure single and paired throughput, CPU, peak memory, errors and effective limits during the same trials | Unperformed | Unperformed |
| Transfer | [H08](ACCEPTANCE.md#h08) | H02, H03 | Quota, grant loss, restart and scheduled-source swap preserve partials and maps, prevent fallback and explain the stop | Unperformed | Unperformed |
| Recovery | [H09](ACCEPTANCE.md#h09) | H03 and verified test image | Detached extraction, metadata recovery and signature scan match known samples, image unchanged | Unperformed | Unperformed |
| Recovery | [H10](ACCEPTANCE.md#h10) | H02, H03 | Offline LAN import, browser reconnect, restart, reports, redacted export and optional engine behavior | Unperformed | Unperformed |
| Recovery | [H11](ACCEPTANCE.md#h11) | H03 and populated test state | Restore and rollback preserve evidence, permissions are rechecked, independent backup sample matches | Unperformed | Unperformed |
| Recovery | [H12](ACCEPTANCE.md#h12) | Both methods available, H01 to H03 and H11 on each | Stopped administrator handover, exclusive ownership, fresh checks and rollback in each direction | Unperformed | Unperformed |

For H04, H05 and H09, follow the [core workflow](REQUIREMENTS.md#core-workflow) with the same physical spare drive. Verify the source folder view and NAS copy, create a complete image, release and disconnect the drive, then browse, extract and scan that image. Record the tested size, coverage, hashes and recovery results for each method. Apply the documented scope exclusions.

For H06, retain the imaging pause, resume, cancellation and map tests. Separately interrupt a mounted file import after confirmed publication. Require the original selection to finish in the same folder after reconnect, with no second approval. Check retained file identities and independent hashes. Repeat with a changed source, explicit stop or withdrawn grant and require no unattended continuation. A new copy in another folder fails the continuation check.

For H12 use one round trip. Record C to D+ and D+ to C separately with the receiving method and rollback result. Keep H12 blocked if either method is unavailable. Do not count the first direction twice.

## Evidence and decision

For each method and H ID link the exact package digest, target configuration, fixture, expected result, measured result, failure or limitation, and sanitized evidence. Keep device identifiers and private paths local. Update each cell as soon as its evidence passes. Share links to common observations. Do not average the two columns.

If a target setting changes, repeat affected rows and their dependent checks. If a package correction is needed, retain the failed evidence, qualify the corrected package under the Run 23 release checks and reassess which hardware results still apply. Keep unrelated work moving. Missing hardware alone does not justify a corrective run.

Conduct one consolidated independent review of the physical evidence, fixes and release decision. Reconcile F01 through F44, E01 through E10, OSS01 through OSS16 and both H columns. Record separate C and D+ decisions. Keep any unqualified method unavailable. Full Run 24 acceptance requires both columns complete and all applicable software and extended obligations resolved. Update operator instructions, maintenance, restore, rollback and retest triggers. Require explicit user signoff before any original-media ingestion. Never start it automatically.
