# Run 11: Real hardware qualification and final release decision

**Status:** Development remediation checkpoint (0.11.0), target hardware unavailable. NO-GO for original devices.

**Owns:** Final acceptance of all F01–F44 (including all 29 earlier audit gaps), H01–H12 on the actual intended server. No new gap counted twice.

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 10](RUN_10.md) | [Full hardware checklist](ACCEPTANCE.md) | [Next action](NEXT_ACTION.md)

## Objective and dependencies

Qualify the actual packaged software on Xel's Lenovo x3650 M5 and installed TrueNAS 25.10, in private offline/LAN operation, first using expendable USB media and an isolated test dataset with known bytes. Run 10 candidate and relevant safety prerequisites required. Record C and D+ separately; neither a CI success nor an isolated Linux test proves the target environment. Run 11 is the first planned user-side testing; provide step-by-step operator/administrator guidance and collect sanitized results where remote agent access is unavailable.

Do not attach Xel's irreplaceable 12 TB originals, overwrite existing pool data, modify active host controller ownership unsafely or fill production pool. No intentional hardware damage. Use test quotas, fault injection and replaceable devices. Use hardware write blocker where appropriate. Abort on unsafe behavior, unexpected writes, overhead threatening pool/OS or unverifiable source protection.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 11.1 | Review all 44 software evidence entries, verify exact artifact digests, hardware configuration, backup, access and trust, isolated test dataset, known test corpus and disposable media. Install offline on target using Run 10 guide. | 10.6 / M | Correct partition/controller and SSD/pool identity, service/reboot/HTTPS, credentials scoped, no unauthorized source access. Record SKUs/versions sanitized, actual accessible test resources and owner. If user hardware unavailable, block target claims. |
| 11.2 | H01–H04: C controller isolation, D+ restricted hotplug and helper loss, device identity, permission approval/revocation, safe release, actual authorized storage tree and full/selected file import from real USB. | 11.1 / L | On genuine disposable media, verify source byte equality, unrelated host devices remain accessible, exact tree/hash, collisions/unsupported metadata visible; actual SMB ACL/quotas and deep names. Test modes separately, not simultaneously. |
| 11.3 | H05/H09: physical disk image, independent geometry/coverage/hash, damaged-range simulation, pause/resume with actual native workers, extract and metadata/signature recovery from saved image with originals unplugged. | 11.2 / L | Known healthy disposable disk full comparison (extra source read only safe fixture), incomplete map visible, no false success, actual recovery bytes and immutable saved-image check; no need to damage a drive. |
| 11.4 | H06–H08: two or more independent source jobs within validated power/thermal and resource budgets, mixed native jobs, pause/cancel/restart/reconnect, lost share/quota, revoked grants and scheduling. Record combined/per-source throughput, CPU and peak RAM, USB mode and bottlenecks. | 11.2, 11.3 / L | No source confusion, other job continues, queue and durable state survive, actual enforced budget; no fallback SSD or production saturation; browser close and return. Include measured performance, no guaranteed transfer speed. |
| 11.5 | H10–H12: offline LAN and mobile trusted HTTPS, diagnostics redaction, actual backup/restore and rollback, stopped migration C to D+ and back, retest ownership and permissions after migration. Validate independent backup sample and administrator-authorized ZFS scrub evidence separately from copy-path verification. | 11.1–11.4 / L | Independent restore compares expected bytes, retained maps/images/history, no split ownership and no unapproved resume. If scrub or either method unavailable, record blocked/not performed, not a pass. |
| 11.6 | Independent open-ended audit of all requirements, code/package/repo, fix regressions with tests and new exact candidate when necessary; rerun affected H checks and full software tests. Refresh all screenshots and acceptance matrix; final report and release decision. | 11.1–11.5 / L | 44 F-ID decisions with spec/test links, C/D+ separate results, all 12 H results, actual commands/log hashes, CI, package hashes, confirmed remote commit and next action. No untested changes represented as qualified. |

## Acceptance mapping and decision

Use the complete original [H01–H12 checklist](ACCEPTANCE.md), not a shortened replacement:
- H01/H02: F05 F06 F07 F26 F32 F33 F34 F35 F36 F43.
- H03/H04: F03 F04 F08 F09 F10 F11 F12 F13 F27 F36 F37 F38.
- H05/H09: F14 F15 F16 F17 F18 F19 F20 F21 F40.
- H06/H07/H08: F09 F22 F23 F24 F25 F26 F28 F29 F39 F41.
- H10/H11/H12: F01 F02 F30 F31 F32 F33 F42 F44, plus protection, authorization and regression of any affected requirements.

This is a cross-check index; use each F's full original acceptance wording. Record pass/fail/blocked/not applicable per scenario and per method, including reason and next verification. Re-run every applicable common test from Runs 6–10. Candidate changes invalidate affected evidence; retest exact final runtime. Checkpoints after 11.2 and 11.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run) with actual target evidence.

**GO:** All 44 requirements implemented and applicable real integration/target acceptance checks passed, both methods qualified as specified, no unresolved safety/data integrity defects or required evidence missing. Complete offline package/installer, support matrix, installation and operator guide, versioned screenshots, evidence and recovery/rollback guide on GitHub.

**NO-GO / restricted candidate:** If any requirement missing/partial/unsafe, or a method cannot be qualified, report exact open count and evidence, keep affected capability disabled. Do not describe a C-only or partially qualified candidate as the full two-mode app. Report missing user hardware access honestly; do not automate production deployment or use originals to prove success. Any restricted release requires explicit scope decision.

## Incoming handoff

**0.10.0 development handoff: target acceptance BLOCKED.** The [installation guide](INSTALL_0_10.md) prepares an already installed Linux guest, not a fully bootable VM or qualified TrueNAS app. C still has metadata only; D+ remains unavailable. Do not start testing with Xel's originals, and do not treat the CI package as a production installer. The 44-item register retains 16 S / 25 P / 3 M. See the [Run 10 checkpoint](RUN_10.md).

Before H01–H12 can begin, developer must close the original 10.0/10.0a source authority, general carving, native parser/lease, and D+ qualification blockers, finish supported deployment and resource/app-state review, and cover archive tree/reference migration and backup reconciliation. The local guest smoke is no proof of IOMMU/USB controller or TrueNAS ACL/ZFS integration. **No physical testing is authorized by this handoff.** After software readiness, use a dedicated test dataset and expendable USB media with known bytes, unplug/reconnect and source write-protection checks, never the eleven RAIDZ2 members, boot SSD, apps SSD or any sole copy. Keep the hardware checklist unmodified; record any unavailable gate as blocked. The exact corrected source is [23e56a4](https://github.com/ManethonSega/Xel-USB-Importer/commit/23e56a403bf0f242b19cd4979779401cb223edf8). Independent qualification [workflow](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50409630264) passed all three jobs. [Evidence, exact OCI artifact, SHA-256 and component SBOM](evidence/run10/README.md). The artifact expires; retain the manifest and verify the exact build separately.

### Required developer remediation before target acceptance

| Priority | Missing or partial evidence | Required test/exit condition |
| --- | --- | --- |
| 1, source safety | F06/F32: physical automatic read-only enforcement and separate C source authority missing. F07/F34/F36: device exclusion and per-connection authorization incomplete. | Demonstrate a dedicated controller in a disposable Linux/TrueNAS environment, independent trusted protection/ownership and fail-closed lease before parser access; test old-path replacement, grant loss, reboot, duplicate holder and removal, with verified release. |
| 2, access method | F33 and F31: D+ supported restricted authority and exclusive installation migration absent. | Prove supported method or record it unavailable without weakening access. Stop/drain/checkpoint, back up, revalidate ownership and permissions, prove no overlapping holders, test both directions and rollback or keep blocked. |
| 3, import, imaging and recovery | F03/F04/F05/F08/F09/F10/F14/F15/F18/F19/F20/F21/F22/F24/F25/F26/F29/F40. | Real independent source/ACL and filesystem lifecycle, native damaged-media recovery in a bounded sandbox, checksum and interruption semantics, large multi-volume catalog, real parallel jobs and measured caps. Do not equate fixture carving with arbitrary recovery. |
| 4, full deployment and portability | F02/F42/F44: prepared guest only, no complete appliance or supported D+ installation, no complete archived-tree transfer/rebind. | Qualify offline artifact on a clean compatible guest, full trust/capacity/ACL, actual source checks, backup with retained references, restart/upgrade/rollback and archive reconciliation. Update the all-44 register with exact test evidence. |

If remediation cannot fit the next run, propose a separate engineering run rather than asking Xel to test a knowingly incomplete app. No target access by this developer has occurred. Administrator supplies an isolated server test dataset and expendable drives only after complete software acceptance; controlled target tests must confirm H01–H12 with actual measured values, not synthetic substitutes.

## Mandatory terminal successor update

Edit [NEXT_ACTION.md](NEXT_ACTION.md), the successor handoff for Run 11, and master plan/checklist/requirements register/README. Record final tested artifact/version, counts, per-method status, H01–H12 and residual risk. If all gates pass, hand over supported installation, safe first-use sequence and maintenance/rollback instructions. Otherwise produce a prioritized remedial plan with owners and exact retests (propose Run 12 if necessary, not automatically authorized). Verify remote commit and references. No new run merely to rename unresolved gaps.


## Executed developer checkpoint

| Task | Result |
| --- | --- |
| 11.1 | Read Run 10 exact evidence, versioned development bundle and known-byte acceptance corpus; no target access, no target install. |
| 11.2–11.5 | Physical work blocked; continued independent remediation: completed tree validation, worker idle-revocation/death cleanup and duplicate-holder tests on disposable loop, redacted 12-check readiness display, corpus generator and packaged restore/reload regression. |
| 11.6 | [All-44 audit and 12 hardware decisions](RUN_11_AUDIT.md), [test kit](RUN_11_TEST_KIT.md), [terminal handoff](NEXT_ACTION.md). [126 tests, 94 captures, exact package, independent reload and offline installation evidence](evidence/run11/README.md); all three jobs passed. |

No original media or server storage was accessed. The actual target is unavailable, and 28 software gaps remain; no GO or complete release claim. This is not authorization for Run 12 or user testing.
