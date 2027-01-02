## Run 23H-R6 | In qualification

Keep the [40 requirements and remaining checks](RUN_23H_R6.md) with the [32 R5 checks](R5_CHECKS.md). Preserve C, standalone D+ and both Combined routes. Finish unresolved engine, interruption, upgrade and control coverage against the packaged runtime. Keep the parent open while a required scenario is unverified. No automatic successor or physical deployment.

## R5 recovery follow-up | 2 January 2027

[Recovery corrections and evidence](R5_RECOVERY_FIXES.md). Keep bounded PhotoRec batches, replay without duplicate exports, a single Performance form and named Unearth checks for supported saved volumes in C, D+ and Combined. Preserve earlier evidence within its original scope. Track packaged verification separately.

## Run 23H-R5 | 2 January 2027

[32-item review](R5_CHECKS.md) · [Current setup](../README.md) · [Button evidence](evidence/run23hr5/january-buttons.tsv)

Retain the newest folder and filter selection across overlapping reads. Never replay a write to refresh status. Ignore inventory captured before a standard USB change and show refusals. Keep R5-11 to R5-13 specific to the card VM. Retain the three-mode checks and earlier requirements below.

## Run 23H-R5 | 1 January 2027

[32 acceptance checks and evidence](R5_ACCEPTANCE.md) · [Retained controls](RUN_23H_R5_CONTROLS.md) · [Previous R5 register](R5_SERVER.md)

**R5 update to rows 26 and 27.** Check the portal, web application and USB service separately. Preserve the configured adapter identity when a connection changes. Keep copying and recovery exports ordered as available resources change. Verify delayed reads, blocked writes, bad readback, resumption and the final bytes. [Corrective audit and package](R5_STARTUP_AND_TRANSFERS.md)

Keep Fast and Advanced results, named lists and exports on the recovery page. Keep ordinary file browsing, copying and storage folders in File explorer. Recoveries, scans and imaging run on the server. Check progress against server receipts after reconnecting. Preserve names where records support them. Display generated names separately. Settings submenus remain within Settings. Use the same workflow for C, D+ and Combined.

Keep the selected subfolder until the user explicitly chooses a different folder or **Use pool root**. A shortcut must open inside Explorer. Retain per-job CPU and memory checks across indexing, verification and recovery windows. [Follow-up checks](R5_ACCEPTANCE.md) cover menu focus before startup finishes, historical job identity and retry settings, ordered concurrent readback, changing resources during native listings and the [separate client VM tests](evidence/run23hr5/client-vm.txt). Keep this distinction between the client closing and the server stopping.

## Run 23H-R4 | 31 December 2026

[Repair and verification record](RUN_23H_R4.md) · [Update and resume](TRUENAS.md) · [R3 baseline](RUN_23H_R3.md)

Preserve all approved functions in C, D+ and Combined. Removing a second USB drive must leave other valid readers running. After interruption restore saved progress from the original job and file, even when a previous open failed. Keep manual Resume for a stopped image and automatic reconnection for an interrupted one. Preserve partials, maps, verified data and recovered files. No additional privileges, credentials, resource limits or user qualification steps. Continue to separate virtual testing from physical evidence.

## Run 23H-R3 | 31 December 2026

[Delivery and evidence](RUN_23H_R3.md) · [Approved scope](RUN_23H_R3_PLAN.md) · [Setup and recovery](TRUENAS.md)

Keep the original [44 product functions and 16 tasks](RUN_23H_RESULTS.md), [repairs F01 to F23](RUN_23H_R.md) and [F24 to F45](RUN_23H_R2.md) distinct. R3 supersedes the earlier deferral of **repair F01**. Retain C, D+ and Combined with one app, one catalog and one owner for each drive. Keep standalone D+ free of a VM. The private C mount follows server encryption policy. Keep source protection, pool exclusions, read-back verification and destination selection. Blank image folder means the displayed folder. Clearing transfer history affects its shared display only. Preserve both imaging engines, direct launch, all workspaces, data-preserving maintenance and user control of resources. Earlier run decisions below are historical where superseded. No mandatory physical qualification.

## Run 23H-R2 | 31 December 2026

[Repair register F24 through F45](RUN_23H_R2.md) · [Setup](TRUENAS.md) · [Screenshots](screenshots/run23hr2/README.md)

Keep the [original product requirements and 16 tasks](RUN_23H_RESULTS.md) separate from [F01 through F23](RUN_23H_R.md) and this repair. Preserve both independent methods, direct access and data-preserving reinstall. The owner approved distinct workspaces, choosing new Xel storage from Settings and deleting only a selected image. Scanning creates nothing. Keep restored files and reports. The earlier setup-only pool selection instructions are superseded. Simultaneous C and D+ ownership remains deferred. The delivery record identifies untested host behavior. Hardware checks remain outside setup.

## Run 23H-R | 31 December 2026

[Repair register and results](RUN_23H_R.md) · [Acceptance criteria](RUN_23H_R_PLAN.md) · [Operator guide](TRUENAS.md)

Keep the 23 repair IDs separate from the [44 product requirements and earlier tasks](RUN_23H_RESULTS.md). Continue to test C and D+ separately. Preserve option 6, saved state, private destinations, direct access, read-only media and the controls for both methods. Track unresolved evidence in the repair register. Hybrid ownership is deferred. Hardware testing is outside the operator workflow.

## Earlier scope | Run 23H revision 2

[Run 23H delivery audit, tasks 01 to 16, F01 to F44 and open points](../docs/RUN_23H_RESULTS.md). This register supersedes earlier completion statements for the two managed TrueNAS methods. No Run 24 work was started.

[Requested behavior, F01 to F44 and two workflows](../docs/RUN_23H.md) supersedes older instructions about runtime qualification, sign-in, fixed ceilings and repeated testing. Both C and D+ must work. H01 to H12 remain unperformed, outside the software run. Preserve automatic read-only enforcement, disk exclusions, independent verification and user data. Earlier records follow for provenance.

# Requirements and acceptance register

## Core workflow

**Scope clarified on 27 December 2026.** The operator should be able to explore a connected drive, choose a verified file copy or a complete disk image, then work from the saved image without the original drive. Apply the same user-facing checks to C and D+. The following checks define how to demonstrate this workflow.

| Operator action | Evidence of success | Existing requirements |
| --- | --- | --- |
| Browse a connected drive | Open a volume, navigate into nested folders and back, and inspect file names and sizes before starting a job. Compare the listing with a known tree. Browsing alone starts no copy or image and leaves the source unchanged. | F05 to F08, F37 |
| Copy everything to the NAS | Copy all accessible files and folders from all supported volumes to an authorized NAS folder. Compare paths, empty folders, hidden files, counts and file hashes against the source manifest. Preserve existing output. Report every exclusion, unreadable file and mismatch. Never claim a complete copy when data is missing. | F09 to F13, F37 |
| Create a complete disk image | Capture the entire device in a raw image, including the partition table and unallocated space. Verify disk size, full sector coverage and the saved image checksum separately. Report unreadable ranges as incomplete. | F14 to F16 |
| Browse the saved image and copy files out | Release and disconnect the drive. Reopen that same image from the library, browse its volumes and folders, and copy selected files or folders to a separate NAS location. Compare the extracted tree and hashes with the expected files. | F17, F18 |
| Find lost or deleted files | Scan that image using filesystem records and file signatures. Recover known test samples to a separate folder. Compare bytes with independent references, distinguish candidates from verified recoveries and report missing or damaged results. Confirm the image remains unchanged. | F19 to F21, F40 |

A normal file copy saves accessible files. Choose a full image when later deleted-file recovery matters. The image preserves sectors that can still be read. Overwritten data may be unrecoverable.

**Deferred for this release.** BitLocker unlocking, VHD, VHDX and DMG files, and advanced recovery on APFS, HFS+ and ReFS. The decision retains connected-drive browsing, verified NAS copies, whole-disk imaging, Xel raw-image browsing and deleted-file recovery. All data protection checks still apply.

**Out of scope.** RAID reconstruction, Windows Storage Spaces recovery, fragmented video reconstruction, video repair, remote SSH recovery and Time Machine recovery were incorrectly attributed to the operator in earlier comparisons. Exclude all six from implementation plans, gap counts, future proposals and release decisions. This does not affect the RAIDZ2 NAS destination, copying or recovering ordinary video files, or reading a saved disk image.

The [extension register](OPEN_SOURCE_INTEGRATION.md#extended-recovery-scope-not-in-the-original-count) retains historical IDs for traceability. This decision supersedes conflicting descriptions in older reports. The original 44 requirements, protection checks and separate physical qualifications are unchanged.

## Run 23F additions

Use [the three walkthroughs](RUN_23F.md#lean-test-plan) for both C and D+. Require two imports on separate ports, independent progress, return of the correct interrupted drive, a direct deleted-record scan to separate storage and a truthful incomplete report. Preserve the previous protections and the five actions above. Scheduling remains a separate outstanding F39 requirement.

## Recorded acceptance

[Run 23 software decision](evidence/run23/release.md) records 44 software checks accepted in the defined scope. See [all 44 software requirements](evidence/run23/software.md) for the observations, limits and tests that supersede the earlier software statuses below. Hardware and production acceptance require Run 24.

### Earlier assessments

[First Run 23F measurements](evidence/run23/run23f.md) retain the original limit and release hold.

**Run 23, 27 December 2026.** [Five operator actions](evidence/run23/README.md#decision-on-27-december-2026) passed in prepared C and D+ labs. T01 through T06 passed, including [clean setup and stopped transfer in both directions](evidence/run23/installation.md). [Strict reassessment](evidence/run23/README.md#software-reassessment) retains 4 S, 40 P and 0 M pending the wider software proof.

**27 December 2026, Run 22.5.** [Current Run 22.5 evidence](evidence/run22-5/automatic-continuation.md) documents generated C and D+ workflows. Strict totals remain 4 S / 40 P / 0 M. E01 through E10 record the scope decisions above. OSS01 through OSS16 retain their component decisions. H01 through H12 remain unperformed for each method.

| Requirements reviewed | Additional development evidence | Remaining acceptance work |
| --- | --- | --- |
| F05 through F09, F34 through F36 | Protected C guest source, per-generation D+ workers, live grants, GPT and MBR routing | Confirm real controller identity, port topology, kernel drivers and exclusions on disposable hardware. |
| F10 through F13, F37 | Whole and selected imports, independent SMB hashes, no replacement, names, precision and collision checks | Verify production destination ACLs and time behavior. ACLs, ownership and alternate streams are outside this copy mode. |
| F22 through F27, F40 | Two overlapping D+ drives, queued third job, cancellation, retained receipts, automatic continuation of matching single and multi-volume C and D+ file imports | Physical disconnect, replacement media, controller and power-loss trials. |
| F29, F41 through F43 | All 24 workload pairs and eight smaller pairs, 1 CPU and 2 CPU resource trials, separate native and mounted controls | Measure the Lenovo, pool, actual dock and sustained transfer rate by workload. |
| F31 through F33, F44 | Exact offline archive checks, clean reload, installed command lifecycle and supported rollback paths | Run 23 installer and migration freeze, Run 24 physical validation. |

The [Run 23 record](evidence/run23/README.md) tracks large-image scanning, connected and saved folder navigation and the detached operator proof. Historical size limits below describe their original builds.

The [Run 23 software audit](RUN_23.md#software-decision) and [Run 24 physical record](RUN_24.md#physical-checks) use the Run 22.5 acceptance method. A task passing does not promote an F or H entry. All other F rows retain their existing evidence and classification. Earlier records follow.

**22 December 2026** · [Run 21 implementation and decision record](RUN_21.md). F23/F27/F28/F39 have new ordinary saved-image software paths, but strict F and physical H classifications do not change before exact hosted acceptance and later C/D+ and target qualification. E01 to E10 now have explicit partial/blocked/proposed dispositions. Earlier dated checkpoints retain their original scope.

**24 December 2026 Run 22 software/disposable-lab exit:** exact `0935c21` passed both native/package builds and all six normal packaged D+ browser scenarios, including independent byte/release, saved-image recovery, paused resume and stopped D+/C migration. All seven virtual-lab/Run 21 jobs and both shared regressions passed. Both independent reload gates passed; all 13 hosted jobs successful. [Shared F/E/OSS reassessment and exact evidence](RUN_22.md#actual-normal-d-https-browser-evidence-24-december-2026). Strict classifications unchanged; H 0/12 per method.

**Run 20 disposable software/lab gate: PASS, 21 December 2026.** [Exact closure and limitations](RUN_20.md#run-20-disposable-software-and-laboratory-closure). Exact implementation `d02cef363b14b6aa04c634908b1ba74904db4bc6` passed 370 tests and all six hosted jobs after one unchanged benchmark failed-job rerun; active qualified implementation promoted by lease. Strict F/H register unchanged. At this checkpoint main still contained Run 19. Run 20 has since been consolidated. Earlier staged statuses below are historical.

**Historical checkpoint:** Exact 0104c4f actual installed native recovery, independent DFTT writer, C/SMB saved-image browser recovery, NIST exFAT, large/multi-volume and full virtual lab passed. Later mobile browser failed stale availability on large 4Kn registration; independent reload skipped. Corrected click-time authorization refresh with focused deterministic test; exact next candidate pending. [Evidence](RUN_20.md#actual-integrated-native-recovery-and-library-race).

**Historical checkpoint:** Exact 800a977 failed regression/build because the locally tested native helper update was omitted from its commit. Direct descendant restores the exact helper blob, all materialized source hashes audited. [Exact evidence and correction](RUN_20.md#corrected-commit-assembly). No qualification/promotion yet.

**Current (21 December 2026):** Exact 9d4dbb1 confined worker and actual independent DFTT #11 diagnostics passed, all three virtual jobs and standalone build passed. Standalone browser regression failed at disabled saved-image Browse button; independent reload skipped. The new isolated descendant integrates bounded TestDisk/PhotoRec into saved-image admission, selected verified writing and installed HTTPS tests. Exact hosted qualification pending; no active promotion. [Evidence and next action](RUN_20.md#confined-worker-actual-results-and-final-integration-candidate).

**Current (21 December 2026):** Exact d24beae packaged/three virtual jobs passed; regression genuine browser recovery passed before test manifest path defect; offline reload skipped. Corrected native clone server harness and actual NIST exFAT exact 4396 bytes, 11 earlier DFTT exact and three diagnostic mismatches rechecked. Actual hosted TestDisk/PhotoRec fixed diagnostics successful and Landlock ABI8 probe; new bounded confined helper staged for qualification, generic operator integration still open. [Evidence and next action](RUN_20.md#21-december-2026-hosted-second-milestone-exfat-and-confined-engine-candidate).

**Current (21 December 2026):** First exact staged candidate failed two standalone jobs on independent FAT metadata; three virtual jobs passed. Corrected descendant actually recovers 11 independent FAT/NTFS cases (including ADS), three known fragmented mismatches, source hashes unchanged, 94 focused tests passed. Exact hosted native/browser/reload and generic TestDisk/PhotoRec sandbox and integration remain open; no qualification or promotion yet. See [current evidence and handoff](RUN_20.md#21-december-2026-corrected-native-metadata-milestone-actual-local-evidence).

**Historical Run 20 partial milestone:** [evidence and open gates](RUN_20.md). F17/F18/F19/F20/F21/F40 remain P; no strict-status or H changes. Historical statuses below preserved.

**Run 19 disposable software/laboratory gate: PASS, 21 December 2026.** [Exact evidence and remaining safety constraints](RUN_19.md#run-19-disposable-lab-exit-and-remaining-safety-constraints). All six hosted jobs passed on `fc6d03e28fdf2bd3f903d221a7646baf35eef45e`; the isolated branch was advanced non-forced from policy-only `6244c61` to that exact implementation. Actual full/selected imaging, durable interrupted damage handling, concurrent acquisitions and measured guest I/O, and four ordinary reviewed C/SMB browser scenarios passed. Managed raw USB replug and an OS reboot during active raw acquisition remain unqualified within the existing loop-only scope. At Run 19 closure, no original media, target hardware, production activation, main merge, timer, or Run 20. The verified development tree is now consolidated into main without new F/H acceptance. See [repository integration record](REPOSITORY_STATUS.md). F14/F15/F16/F22/F24/F25/F29 remain partial. E04 remains partial. Strict count 4 S / 40 P / 0 M. H01–H12 unperformed for each target method. Earlier entries below are historical.

<details>
<summary>Historical Run 18 interim status records</summary>

**Run 18.4 PARTIAL (20 December 2026):** [actual evidence](RUN_18.md#run-184-actual-result-partial-xel-small-file-workload-timed-out-20-december-2026). Rsync 3.2.8 initial verified trial 159.902 MiB/s; Xel 120s timeout (17/33 verified). No comparable full metrics, no adoption. [18A focused correction](RUN_18A.md) on approval, preserve corpus and safeguards. 18.5 blocked; strict F/H unchanged; no production/main/Run 19.

**Run 18.4 measurement candidate (20 December 2026):** [plan and evidence](RUN_18.md#run-184-candidate-measured-detached-rsync-comparison-20-december-2026). Test-only generated detached RO comparison and six focused safety tests; actual hosted measurements and OSS05 disposition pending. 18.5 waits for this gate. Strict F 4 S / 40 P / 0 M, H 0/12 per method. No production activation, main merge, new runtime dependency or Run 19.

</details>

**Historical Run 18 software lab qualified on 20 December 2026.** [Exact evidence and scope](RUN_18.md#run-18-disposable-lab-closure). The Option C browser workflow passed all four cases on `54d1e8b`, alongside the virtual USB, storage, standalone and independent offline archive jobs. The strict register remains 4 S / 40 P / 0 M, with 0/12 target hardware checks executed per method. Run 19 subsequently passed the isolated lab qualification.
[Evidence for the eight Run 18 F items and retained E/OSS/H gates](RUN_18.md#scope-audit-for-run-18).

**Latest 18.3 GPT correction:** [evidence](RUN_18.md#183-corrective-qualification-20-december-2026). Exact 6701175 passed all six hosted jobs including independent offline reload; reviewed GPT ran 62.679/87.789/81.989 s under unchanged 120 s. Real protected loop/CIFS two-frame hash and release passed. Broader inventory bounds remain explicit; no F/H upgrade. 18.4 and 18.5 outstanding; Run 19 blocked.

**Run 18 in progress (20 December 2026):** [18.1 and 18.2 exact software disposition, 18.3 candidate](RUN_18.md). SMART live diagnostics deliberately unavailable; no F promotion. Strict 4 S / 40 P / 0 M, physical H 0/12 per method. Run 19 blocked pending all Run 18 slices.

**Latest 17D evidence: PASS (shared lab development gate).** [Exact final result](RUN_17D.md#final-decision-pass-shared-disposable-lab-gate-run-18-next). All six hosted jobs passed for 3ccc1e8. Run 18 next on user instruction; no new whole F acceptance. 4 S / 40 P / 0 M, H 0/12 per method; all cross-mode/physical conditions retain their owners.

**Run 17D qualification candidate:** [evidence and remaining boundaries](RUN_17D.md). Strict 4 S / 40 P / 0 M, all physical H unperformed. No full requirement status changes until exact gate accepted.

**Run 17C candidate:** [shared safety evidence](RUN_17C.md). Strict 4 S / 40 P / 0 M unchanged pending full acceptance; all physical H unperformed.

**Run 17B.1 correction:** [report and exact evidence](RUN_17B1.md). Strict 4 S / 40 P / 0 M unchanged: F05/F06/F07/F32/F34/F36 remain partial, OSS06 UDisks2 root-only candidate qualified independently in the emulated guest, not adopted; both physical H01–H12 unperformed. Exact laboratory and standalone CI passed; Run 17C is next. Earlier 17B entry is historical.


**Run 17B laboratory:** [Virtual lab contract](VIRTUAL_LAB.md), [evidence](evidence/virtual-lab/README.md), [Run 17C](RUN_17C.md). Infrastructure only: all 44 statuses unchanged (4 S / 40 P / 0 M), all H unperformed. Prior 17A exact CI passed all three jobs.

**Current 0.17.1 Run 17A:** [Report](RUN_17A.md#execution-report-0171), [evidence](evidence/run17a/README.md), [Run 17B gate](RUN_17B.md). Strict 4 S / 40 P / 0 M. All 44 retain their explicit [Run 16 statuses](RUN_16_COMPONENTS.md); exact owned IDs and remaining tests below in the Run 17A report. Every H remains unperformed for both methods. No source activation. Earlier statuses are historical.

**Current Run 17 candidate 0.17.0:** [implementation/evidence](RUN_17.md), [corrective Run 17A](RUN_17A.md). Strict status unchanged 4 S / 40 P / 0 M; ten Run 17 P requirements have new partial safety evidence, no complete acceptance. All H not performed. Earlier register entries remain historical.

**Current after Run 16 and roadmap revision:** [All-44 component and ownership map](RUN_16_COMPONENTS.md), 4 S / 40 P / 0 M, all hardware checks not performed. [Active primary owners, Runs 17–24](REMAINING_RUNS.md#dependency-and-primary-ownership-ledger), [component integration matrix](OPEN_SOURCE_INTEGRATION.md), [mandatory Agent Skills/corrective-run protocol](RUN_EXECUTION_PROTOCOL.md). Exact [Run 16 CI](https://github.com/ManethonSega/Xel-USB-Importer/actions/runs/50516882354) passed; roadmap revision introduces no implementation or status change. New engine-integrity and independent corpus evidence do not yet close any whole F item. **Baseline independent assessment:** [Post-Run-15 open-ended audit](POST_RUN_15_OPEN_ENDED_AUDIT.md), 4 S / 40 P / 0 M with stricter software closure criteria, no target H tests performed. Prior fixture-scope entries below are historical and must not override this assessment.

**Historical Run 15 status** · [Run 15 (0.15.0) reviewed imaging](RUN_15.md) · [Run 14 (0.14.0) reviewed native import](RUN_14.md) · [Run 13 (0.13.0) static D+ helper checkpoint](RUN_13.md) · [Run 12 (0.12.0) guest authority checkpoint](RUN_12.md) · [Recovery 0.11.1](RECOVERY.md) · [Run 11 baseline (0.11.0)](RUN_11.md), [current open-ended audit](RUN_15_AUDIT.md). Historical results below remain revision-specific.

[Home](../README.md) · [Plan](FIVE_RUNS.md) · [Hardware checklist](ACCEPTANCE.md) · [Original requirements](Xel_USB_Importer_Functional_Specification.md#2-functional-requirements)

**Continuation:** [Runs 6 to 11 master plan](../tasks/plan.md) and [living checklist](../tasks/todo.md) assign the 29 audited gaps exactly once and retest all 44. Historical ownership below is preserved; use the continuation plan for upcoming work. Each run must update the next run and this register with actual implementation, test evidence and separate C/D+ hardware status. Publishing the plan does not change any existing result.

### Run 6 candidate status (new continuation evidence)

The [0.6.0 Run 6 report](RUN_6.md) and [authority contract](RUN_6_ARCHITECTURE.md) supplement the original register below. [Final CI evidence](evidence/run6/README.md) for exact 0.6.0 revision: 85 regression tests, real disposable-loop RO kernel check, C metadata browser flows, offline bundle build/reload all passed. No claim of physical qualification or closing outstanding requirements.

| F ID | Current implementation status | Software evidence and remaining dependency | Target C / D+ |
| :-- | :-- | :-- | :-- |
| F05 | Partial | Actual Linux sysfs/netlink metadata provider, generated sysfs and event tests; genuine controller hotplug not yet proven. | Blocked / blocked |
| F06 | Central production implementation missing; source-only primitive candidate | Kernel RO verification and typed lease primitive, no source acquisition path, no auto protection/automount qualification. Run 7 isolated worker; Run 11 target. | Blocked / blocked |
| F07 | Partial | Pinned controller/port/ancestry, read-only descriptor identity and denied stale observation; live internal disk exclusion must be verified. | Blocked / blocked |
| F32 | Central production acquisition missing; C metadata adapter implemented | Real guest metadata integration, preflight and package template; no controller assignment, worker or VM qualification. Run 7/10/11. | Blocked / not applicable |
| F34 | Partial | Per-user reader labels, distinct medium/connection epoch, approval expiry. Reliable physical medium identity and genuine swap require target proof. | Blocked / blocked |
| F36 | Partial | Port policy and source intent separate, typed destination check; real TrueNAS ACL/worker revalidation Run 7. | Blocked / blocked |

Baseline counts remain **15 S, 24 P, 5 M** until complete applicable implementation/evidence is available. The added candidate logic advances these gaps but does not close them. F35/F43 regression checked within software scope; manual activation remains intent only.

### Run 7 candidate status

[Final CI evidence](evidence/run7/README.md): 94 tests; native real corpus and isolated CIFS and block process lab checks; package and independent reload. No target qualification.

| F ID | Current status | Software evidence and remaining dependency | Target C / D+ |
| --- | --- | --- | --- |
| F03 | P | Explicit independent admin review and grant revoke, schema 8; actual scoped TrueNAS service account and trusted TLS setup open. | Blocked / blocked |
| F04 | P | Registered writable CIFS root, verified server-side bytes, server denied read-only share; true target ACL/quota/TOCTOU and subtree scope open. | Blocked / blocked |
| F08 | P (previous M) | Actual bounded, isolated multi-format allocated-entry parsing and copy; real FAT16/FAT32/ext4/NTFS/exFAT, MBR/GPT; fixed native UI sample only. Arbitrary/large and damaged originals open. | Blocked / blocked |
| F09 | P | Existing preflight and native parser bounded/refusal checks; live disk health and fragile-drive policy incomplete. | Blocked / blocked |
| F10 | P | Actual native fixture full tree and verified content; real arbitrary device, full metadata, quota and long path limits open. | Blocked / blocked |
| F25 | P | Child termination and grant revocation on disposable loop; physical unplug/restart and resume incomplete. | Blocked / blocked |
| F26 | P | Confirmed child exit and unchanged read-only loop; all physical handles and exclusive release remain unqualified. | Blocked / blocked |
| F36 | P | Independent typed checks and destination grants, actual root service denied unauthorized write, mid-job revoked; production authority wiring incomplete. | Blocked / blocked |
| F06, F32 | M | RO worker on disposable loop strengthens primitive; no physical automatic protection/acquisition or controller/automount qualification. | Blocked / blocked (D+ N/A for F32) |
| F07 | P | Managed child, read-only FD verified at kernel ABI, independent denials; genuine controller ancestry and pool/host exclusion open. | Blocked / blocked |

**Updated counts: 15 S, 25 P, 4 M.** All other historical classifications unchanged. F11/F37 remain S only within already tested fixture scope; native reader's 512 depth, 128 MiB source and unsupported metadata limits must not be presented as complete preservation on arbitrary media. F14 and F33 are the other two M items. All 29 remaining gaps stay open. [Run 8 handoff](RUN_8.md).

### Run 8 candidate status

[Final CI evidence](evidence/run8/README.md), [task audit and supported formats](RUN_8.md). 105 tests, real managed demo ddrescue, actual bounded multi-format saved-image extraction and deleted FAT metadata, queued catalog and 4Kn geometry, actual CIFS. No target qualification.

| F ID | Current status | Software evidence and remaining dependency | Target C / D+ |
| --- | --- | --- | --- |
| F14 | P (previous M) | Actual managed GNU ddrescue on disposable sealed full-disk demo; canonical map and stopped/resumed byte comparison. Physical input, large source and fault lifecycle open. | Blocked / blocked |
| F15 | P | Bounded retry and supervised checkpoint on demo; fault injection separately tested. Genuine deteriorating HDD and disconnect not tested. | Blocked / blocked |
| F17 | S (previous P, tested software only) | Queue-backed authorized registration/verification, metadata and tags/date/device/status/location filters, partition geometry for 512/4096, coverage/hash separation and linked report authorization. Larger files indexed and previewed, not recovered. | Not target-tested / not target-tested |
| F18 | P | Real detached allocated extraction via sealed TSK, multi-volume and actual CIFS. 128 MiB / depth 512 cap, unsupported names/metadata, large immutable reader open. | Blocked / blocked |
| F19 | P | Saved-image recovery and existing chain, no direct physical healthy source scan. | Blocked / blocked |
| F20 | P | Actual non-digest-known FAT16 deleted entries and verified recovered bytes, limited FAT metadata, unknown path/first-character warning. Broader filesystems and timestamps open. | Blocked / blocked |
| F21 | P | Actual PhotoRec known-fixture PDF/PNG, generic carving disabled, safe parser/output sandbox open. | Blocked / blocked |
| F40 | P | Existing chain plus managed native demo map, checksum, extraction and catalog jobs; real physical chain, review and concurrency open. | Blocked / blocked |

**Updated counts: 16 S, 25 P, 3 M, 28 gaps open.** Remaining M: F06, F32, F33. All prior statuses remain unless superseded above. No F is hardware-qualified by this evidence. F17 software pass is not approval of large-image extraction (F18) or ZFS snapshot policy. [Revised Run 9](RUN_9.md).

### Run 9 candidate status

[Final CI evidence](evidence/run9/README.md), [task audit](RUN_9.md), [architecture](RUN_9_ARCHITECTURE.md). 112 tests, 57 actual browser captures (36 desktop, 21 mobile), all three CI jobs passed. No target qualification.

| F ID | Current status | Software evidence and remaining dependency | Target C / D+ |
| --- | --- | --- | --- |
| F22 | P | Actual mixed managed ddrescue and large-image native extraction, third same-image verify queued, revoke unrelated destination and retain partial. Two physical sources and all-holder fault lifecycle open. | Blocked / blocked |
| F24 | P | Stage-specific rescued/hashed/copied/recovered work, conditional hash-phase ETA, live child and cgroup counters; actual USB throughput and reconnect with physical jobs open. | Blocked / blocked |
| F29 | P | Actual aggregate container limits 2 CPU / 4 GiB and alternate 1 CPU / 2 GiB, administrator-reviewed stopped apply, slots and copy pace. No native I/O limit; settings are pending without apply and read-back. | Blocked / blocked |
| F33 | M | Supported restricted TrueNAS-native hotplug authority not demonstrated; private raw IPC prototype only, D+ disabled. | Not applicable / blocked |
| F18, F20 | P | Actual verified large saved-image native FAT tree, deleted metadata and recovery beyond sealed cap; 4 TiB design cap, no actual multi-TB, ZFS immutability or broad metadata qualification. | Blocked / blocked |
| F06, F32 | M | Kernel read-only and peer-checked disposable worker primitives only; physical authority/controller/automount still missing. | Blocked / blocked (D+ N/A for F32) |
| F21 | P | General carving still disabled, fixed fixture only. | Blocked / blocked |

**Current counts: 16 S, 25 P, 3 M, 28 open.** All prior classifications remain. No automatic increment from a lab scope advance. [Run 10 blocking handoff](RUN_10.md).

Each F-number links to its full wording in Revision 1.1. The checks below give a concrete way to challenge the implementation. They supplement the baseline. Each requirement appears once under the run responsible for it. Run 5 reviews every requirement across the integrated application. See [Run 5 release audit](RELEASE_AUDIT.md) for precise limitations.

**How to read priorities**

- **MUST** blocks a candidate for the selected method. Protection rules always apply.
- **SHOULD** is planned within the five runs. A gap requires an explicit limitation and an open item. Access-method requirements become mandatory for that method.
- **MAY** is planned after the higher priorities in its run. A deferred item remains visible. All 44 are required before claiming complete coverage in the product.

**How to record progress**

Begin at **Planned**. Change to **In progress**, **Blocked** or **Software passed** with a link to a sanitized test report and the tested commit. Use **Hardware passed** only for actual tests, recording C and D+ separately. For a blocked item give the reason and next check. A simulated result cannot qualify physical USB access. Test every applicable condition in the full specification before closing the item.

| Primary run | MUST | SHOULD | MAY | Total |
| :-- | --: | --: | --: | --: |
| [Run 1](#run-1) | 8 | 1 | 0 | 9 |
| [Run 2](#run-2) | 11 | 2 | 0 | 13 |
| [Run 3](#run-3) | 4 | 5 | 0 | 9 |
| [Run 4](#run-4) | 6 | 0 | 3 | 9 |
| [Run 5](#run-5) | 3 | 1 | 0 | 4 |
| **Total** | 32 | 9 | 3 | 44 |

## Run 12 candidate work

The [Option C authority checkpoint](RUN_12.md) records new independent protection and bounded-read candidates for F05, F06, F07, F32, F34 and F36. Actual web physical job integration and H01/H02 remain blocked. F06 and F32 advance M to P based on the implemented guest-only authority and real disposable-loop/IPC evidence, not target qualification. The [Run 12 44-item audit](RUN_12_AUDIT.md) records 16 S, 27 P, 1 M, 28 open; [exact evidence](evidence/run12/README.md). The [updated successor](NEXT_ACTION.md) preserves D+ and all 44 requirements.

## Run 1

[Work plan](FIVE_RUNS.md#run-1)

| ID | Function | Priority | Pass condition | Test | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [F01](Xel_USB_Importer_Functional_Specification.md?plain=1#L36) | Offline interface | MUST | Start the app offline with networking restricted to the LAN. Desktop and mobile clients load all assets and complete sign-in without external requests. | [H10](ACCEPTANCE.md#h10) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F02](Xel_USB_Importer_Functional_Specification.md?plain=1#L37) | Setup wizard | MUST | Remove a required tool and deny the destination in turn. The wizard identifies each problem, blocks affected actions and offers a disposable test import when restored. | [H01](ACCEPTANCE.md#h01) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F03](Xel_USB_Importer_Functional_Specification.md?plain=1#L38) | Authorization | MUST | Reject expired sessions and unapproved roots. A folder request cannot grant itself access. Completing a permitted job needs no TrueNAS admin password. | [H03](ACCEPTANCE.md#h03) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F04](Xel_USB_Importer_Functional_Specification.md?plain=1#L39) | Actual destination tree | MUST | Create a nested output under an allowed share. Hidden roots, parent traversal, a symlink escape and a read-only target remain inaccessible. | [H03](ACCEPTANCE.md#h03) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F07](Xel_USB_Importer_Functional_Specification.md?plain=1#L42) | Prevent wrong-disk access | MUST | Reject boot, app and pool devices, unapproved ports, stale device handles and every physical output target. | [H01](ACCEPTANCE.md#h01) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F32](Xel_USB_Importer_Functional_Specification.md?plain=1#L72) | Option C | MUST | Assign one isolated controller and insert an unseen drive during another operation. The VM stays up, unrelated host devices remain available and reboot works. | [H01](ACCEPTANCE.md#h01) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked physical qualification ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F33](Xel_USB_Importer_Functional_Specification.md?plain=1#L73) | Option D+ | SHOULD | Prove hot-plug, restricted seekable read access, genuine ddrescue resume and revocation. Reject forged requests, internal disks and helper failure without widening permissions. | [H01](ACCEPTANCE.md#h01) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked physical qualification ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F36](Xel_USB_Importer_Functional_Specification.md?plain=1#L76) | Separate permissions | MUST | Vary port policy, medium permission and destination rights individually. Denial at any layer prevents execution even for a remembered drive. | [H03](ACCEPTANCE.md#h03) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |
| [F43](Xel_USB_Importer_Functional_Specification.md?plain=1#L83) | Safe degradation | MUST | Force an unknown protection state. Source operations are disabled with a reason while authorized saved-image work remains available. | [H01](ACCEPTANCE.md#h01) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress ([Run 1 evidence](RUN_1.md#run-1-requirements-and-evidence)) |

## Run 2

[Work plan](FIVE_RUNS.md#run-2)

| ID | Function | Priority | Pass condition | Test | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [F05](Xel_USB_Importer_Functional_Specification.md?plain=1#L40) | Device discovery | MUST | Discover connected and newly inserted devices. Display correct partitions and connection identity. A card swap creates a fresh medium event. | [H02](ACCEPTANCE.md#h02) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F06](Xel_USB_Importer_Functional_Specification.md?plain=1#L41) | Protect originals | MUST | Prove protection precedes access. Unsafe mounts are refused. Compare source bytes before and after import, including a dirty filesystem fixture. | [H02](ACCEPTANCE.md#h02) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked physical qualification ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F08](Xel_USB_Importer_Functional_Specification.md?plain=1#L43) | Filesystems and partitions | MUST | Exercise NTFS, exFAT, FAT32 and ext4 fixtures with multiple volumes. Only qualified drivers import. Locked or unsupported volumes receive explicit results. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked physical qualification ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F09](Xel_USB_Importer_Functional_Specification.md?plain=1#L44) | Preflight | MUST | Two requests that fit separately but exceed the combined budget cannot both start. Recheck quotas and never fall back to local storage. | [H08](ACCEPTANCE.md#h08) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F10](Xel_USB_Importer_Functional_Specification.md?plain=1#L45) | Complete file import | MUST | Compare file and folder inventories including hidden files, empty folders, Unicode and timestamps. List unsupported metadata without silently dropping entries. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F11](Xel_USB_Importer_Functional_Specification.md?plain=1#L46) | Deep directory trees | MUST | Reproduce a deep tree exactly where allowed. Report the exact source path for overlong components and case collisions without flattening or renaming. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F12](Xel_USB_Importer_Functional_Specification.md?plain=1#L47) | Safe output | MUST | Interrupt publication and race two writes to one name. Existing bytes survive, the incomplete file remains distinct and reports stay outside the tree. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F13](Xel_USB_Importer_Functional_Specification.md?plain=1#L48) | Integrity | MUST | Inject one byte mismatch and one missing directory. The report identifies both. Success requires matching hashes and the selected inventory. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F25](Xel_USB_Importer_Functional_Specification.md?plain=1#L60) | Interruption | MUST | Disconnect A and attach an identical model. A stays interrupted until identity and output match. B continues. Reused device paths confer no trust. | [H06](ACCEPTANCE.md#h06) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F26](Xel_USB_Importer_Functional_Specification.md?plain=1#L61) | Safe removal | MUST | Hold one source handle open. Safe removal stays unavailable until every volume and worker releases the source. | [H02](ACCEPTANCE.md#h02) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F34](Xel_USB_Importer_Functional_Specification.md?plain=1#L74) | Device registry | SHOULD | Store device, medium and connection separately across restarts. Two identical models and swapped cards never inherit an ambiguous approval. | [H02](ACCEPTANCE.md#h02) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F35](Xel_USB_Importer_Functional_Specification.md?plain=1#L75) | Approval and revocation | MUST | Check once-only access, persistent approval, block, unblock and mid-job revocation. Stop all new reads after revocation and preserve partial output. | [H02](ACCEPTANCE.md#h02) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |
| [F37](Xel_USB_Importer_Functional_Specification.md?plain=1#L77) | Selective imports | SHOULD | Select one deep subtree from a multi-volume source. Preserve relative paths, name the selection in the report and exclude all unrelated entries. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (synthetic checks) ([Run 2 evidence](RUN_2.md#requirement-results)) |


## Run 3

[Work plan](FIVE_RUNS.md#run-3)

| ID | Function | Priority | Pass condition | Test | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [F14](Xel_USB_Importer_Functional_Specification.md?plain=1#L49) | Disk imaging | MUST | Image a known whole disk including its partition table and unallocated area. Verify logical size, sector geometry, unique map and identity after restart. | [H05](ACCEPTANCE.md#h05) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F15](Xel_USB_Importer_Functional_Specification.md?plain=1#L50) | Damaged drives | MUST | Simulate bad sectors and repeated removal. Accessible data is captured first, retry limits hold, missing ranges remain visible and stop works. | [H05](ACCEPTANCE.md#h05) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F16](Xel_USB_Importer_Functional_Specification.md?plain=1#L51) | Image integrity | MUST | Hash a partial image and change a saved byte. Missing coverage remains partial and later comparison detects the edit. No forced second source read. | [H05](ACCEPTANCE.md#h05) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F17](Xel_USB_Importer_Functional_Specification.md?plain=1#L52) | Image library | SHOULD | Register an existing image, search by device, tag and date and distinguish interrupted, partial and complete entries with linked runs. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F18](Xel_USB_Importer_Functional_Specification.md?plain=1#L53) | Browse and extract | MUST | With the source unplugged, extract a known subtree into another permitted folder. Its hashes match and the image remains unchanged. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F19](Xel_USB_Importer_Functional_Specification.md?plain=1#L54) | Deleted-file recovery | SHOULD | Offer image-first recovery. A direct scan of a healthy disposable source requires confirmation, read-only protection and a separate output. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F20](Xel_USB_Importer_Functional_Specification.md?plain=1#L55) | Metadata recovery | SHOULD | Select a recoverable deleted sample with surviving metadata. Recover available names and relationships and explicitly flag unknown paths or incomplete data. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F21](Xel_USB_Importer_Functional_Specification.md?plain=1#L56) | Deep recovery | SHOULD | Recover a signature-only fixture with selected file types. Show only supported scan modes. Keep results separate and flag lost names. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Blocked native/physical qualification; fixture tested ([Run 3 evidence](RUN_3.md#requirement-results)) |
| [F40](Xel_USB_Importer_Functional_Specification.md?plain=1#L80) | Chained jobs | SHOULD | Chain image, hash, review and recovery. Insufficient space or incomplete coverage pauses the chain. Retain the original job identity through every stage. | [H09](ACCEPTANCE.md#h09) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was In progress (fixture checks) ([Run 3 evidence](RUN_3.md#requirement-results)) |


## Run 4

[Work plan](FIVE_RUNS.md#run-4)

| ID | Function | Priority | Pass condition | Test | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [F22](Xel_USB_Importer_Functional_Specification.md?plain=1#L57) | Parallel work | MUST | Run two independent sources. Queue two partitions of one source. Each running job has an independent map or manifest and output. | [H06](ACCEPTANCE.md#h06) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture concurrency tested; physical-source integration open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F23](Xel_USB_Importer_Functional_Specification.md?plain=1#L58) | Job controls | MUST | Pause at a checkpoint, reorder, restart and cancel. A tool without resume starts in a distinct directory and keeps its earlier results. | [H06](ACCEPTANCE.md#h06) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture controls tested; native checkpoint integration open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F24](Xel_USB_Importer_Functional_Specification.md?plain=1#L59) | Progress | MUST | After a browser reconnect, stage, rates, bytes, errors and queue reason match worker events. Unknown completion time is shown honestly. | [H06](ACCEPTANCE.md#h06) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture progress and UI implemented; real throughput/ETA qualification open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F27](Xel_USB_Importer_Functional_Specification.md?plain=1#L62) | Reports and history | MUST | Compare history with a known fixture after restart. Summary and export agree on counts, hashes, bad sectors and errors. No secrets appear. | [H10](ACCEPTANCE.md#h10) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture report/export tested; production and upgrade acceptance open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F28](Xel_USB_Importer_Functional_Specification.md?plain=1#L63) | Alerts | MUST | Exercise completion, low space, approval, interruption, cancellation and partial results. A skipped item prevents an unqualified success notice. | [H08](ACCEPTANCE.md#h08) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture alerts implemented and interruption/space tested; hardware alerts open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F29](Xel_USB_Importer_Functional_Specification.md?plain=1#L64) | Resource settings | MUST | Measure the combined CPU and memory ceiling across two workers. Settings survive restart. Pending changes and unavailable rate limits are explicit. | [H07](ACCEPTANCE.md#h07) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Requested/effective controls and managed copy pacer tested; target C/D+ limits open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F38](Xel_USB_Importer_Functional_Specification.md?plain=1#L78) | Duplicate awareness | MAY | Find identical files with different names and distinguish equal-size files with different bytes. Warn without deleting, merging or replacing. | [H04](ACCEPTANCE.md#h04) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture exact-hash duplicate warning tested; full archive scale open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F39](Xel_USB_Importer_Functional_Specification.md?plain=1#L79) | Scheduling | MAY | Schedule a job, change the medium or revoke access before it runs and confirm it waits. Show what happened to a missed start after reboot. | [H08](ACCEPTANCE.md#h08) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Fixture schedule, changed source, revoked approval and restart tested; hardware open ([Run 4 evidence](RUN_4.md#requirement-results)) |
| [F41](Xel_USB_Importer_Functional_Specification.md?plain=1#L81) | Resource profiles | MAY | Validate Eco, Balanced, Performance, Intensive and Custom. Reject oversized requests and distinguish requested, pending and enforced limits. | [H07](ACCEPTANCE.md#h07) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Profiles validated against ceilings; target installation qualification open ([Run 4 evidence](RUN_4.md#requirement-results)) |

## Run 5

[Work plan](FIVE_RUNS.md#run-5)

| ID | Function | Priority | Pass condition | Test | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [F30](Xel_USB_Importer_Functional_Specification.md?plain=1#L65) | Data retention | MUST | Verify original files, images, maps, reports and partial outputs survive a failed upgrade and cancellation. Unrelated accounts cannot open sensitive results. | [H11](ACCEPTANCE.md#h11) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Retention and restore exercised with fixtures; actual ZFS/SMB protection open ([Run 5](RUN_5.md)) |
| [F31](Xel_USB_Importer_Functional_Specification.md?plain=1#L71) | Installation and switching | SHOULD | Rehearse stopped migration C to D+ and back. Concurrent ownership is refused. Failed transfer rolls back without two active services. | [H12](ACCEPTANCE.md#h12) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Local stopped migration and lock exercised; physical install/switch blocked ([Run 5](RUN_5.md)) |
| [F42](Xel_USB_Importer_Functional_Specification.md?plain=1#L82) | Diagnostics | MUST | Remove the helper or a required tool. Diagnostics identify the problem and remedy. Export hides credentials, paths and device identifiers. | [H10](ACCEPTANCE.md#h10) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Redacted diagnostics and activation preference implemented; target integration open ([Run 5](RUN_5.md)) |
| [F44](Xel_USB_Importer_Functional_Specification.md?plain=1#L84) | Upgrade and portability | MUST | Restore settings, registry, queue, reports and maps on a clean installation. Revalidate ports, source and destination before resuming any job. | [H11](ACCEPTANCE.md#h11) | [Software passed](evidence/run23/software.md) ([cd90b59](https://github.com/ManethonSega/Xel-USB-Importer/tree/cd90b59b56345b90d4ee087db2741bc2c75d329c)). Earlier status was Metadata backup, clean restore and schema rollback exercised; cross-host archive portability open ([Run 5](RUN_5.md)) |


### Run 10 candidate delta

| Requirement | Status | Evidence and remaining gap |
| --- | --- | --- |
| F02 | P | Offline importable OCI package and actual guest preparation path, setup guide, trust and storage checks; no complete VM appliance or qualified TrueNAS installer. |
| F31 | P | Stopped local transition preserved, image/map portability checking; genuine C/D+ handover blocked. |
| F42 | P | Setup checklist, state/resources/tool/permission diagnostics and redacted download; no independently qualified hardware/host service checks. |
| F44 | P | Pinned base, dependency inventory, component SBOM, offline image hash, TLS/config checks, backup and retained image/map validation; no fully supported physical install or complete archived tree migration. |

All other rows retain the Run 9 classification after [120 passing tests and exact packaging evidence](evidence/run10/README.md); remaining production implementation is still absent. Counts 16 S / 25 P / 3 M; physical no-go.


### Run 11 terminal status

See [all 44 IDs and separate H01–H12 method decisions](RUN_11_AUDIT.md). 16 S / 25 P / 3 M, 28 open. New full-tree reconciliation and idle worker reaping passed in the [exact software evidence](evidence/run11/README.md) but do not prove physical implementation. No target access.

### Saved-image recovery update 0.11.1

F18, F19, F20, F21 and F40 remain partial. The [updated workspace](RECOVERY.md) adds explicit deleted-name and existing-file search, saved checkpoints, a bounded contiguous signature scanner, actual previews, a file and image hex viewer, filtering and selected reconstruction through the existing verified writer. The general scanner recognizes seven formats. The bundled PhotoRec path and free-space-only choice still apply to the known demonstration image. No new physical or target acceptance evidence. [Software tests](evidence/recovery-0.11.1/README.md).

### Run 13 candidate delta

See [all 44 requirements and separate H01–H12 results](RUN_13_AUDIT.md). F33 moves M to P because a separate non-root helper with actual exact read-only OCI device mapping, independent receipts, bounded reads, exclusive ownership, revocation and release now exists. TrueNAS-supported arbitrary dynamic USB assignment, actual pre-mount protection, internal-disk exclusion and native physical job integration are not proven. F06/F07/F26/F34/F36/F42 remain P, F43 remains S in the tested software scope. **16 S / 28 P / 0 M, 28 open.** See [verified evidence](evidence/run13/README.md) and [Run 14](NEXT_ACTION.md#run-14-authorized-native-file-import-f03-f04-f08-f09-f10). No hardware acceptance.

### Run 14 candidate delta

F03/F04/F08/F09/F10 are still P, with independently reviewed source/writer receipts, native parser via bounded C/D+ generated session streams, actual C disposable loop to verified CIFS import and full-tree/selection/permission/capacity/restart tests. F06/F22/F25/F32/F33/F36/F42 remain P, F43 remains S in software scope. **16 S / 28 P / 0 M, 28 open.** No production service enables the private broker; target scope, TrueNAS ACL and hardware acceptance remain unresolved. [All 44 and target gates](RUN_14_AUDIT.md) · [Exact evidence](evidence/run14/README.md) · [Run 15 handoff](NEXT_ACTION.md#run-15-physical-source-imaging-retry-concurrency-and-release-f14-f15-f22-f24-f25-f26-f29).

### Run 15 candidate delta

F14/F15/F22/F24/F25/F26/F29 remain P, with private reviewed GNU ddrescue descriptor acquisition, actual map checkpoints and simulated bad sectors, same-device serialization, controlled same-attachment restart review and durable uncertain-release quarantine. F06/F32/F33/F36/F40/F42 remain P, F43 remains S in software scope. **16 S / 28 P / 0 M, 28 open.** No physical HTTP endpoint, arbitrary USB, real TrueNAS grant or D+ native imaging. [All 44 and target gates](RUN_15_AUDIT.md) · [Exact evidence](evidence/run15/README.md) · [Run 16 handoff](NEXT_ACTION.md#run-16-saved-image-recovery-and-image-first-chaining-f18-f19-f20-f21-f40).


### Run 22 continued evidence, 24 December 2026

Exact implementation `0935c21` passed all 13 hosted jobs including independent reload. F33 and the shared physical/source, acquisition, resource, handoff and destination criteria gain documented disposable software evidence but remain partial pending later strict/target acceptance. The normal D+ review profile and operation-specific receipt authority with separately pinned capture output/map passed the tested restricted browser scope. Actual HTTPS full/selected import, imaging, interruption/resume, cancel and detached recovery over isolated CIFS passed both build and reload runners. No new S or hardware status is asserted. See [Run 22](RUN_22.md).
