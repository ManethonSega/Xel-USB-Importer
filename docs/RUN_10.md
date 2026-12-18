# Run 10: Standalone installation, diagnostics and portability

**Status:** 0.10.0 development implementation checkpoint; implemented and verified within its development scope. Not software-complete.

**Owns:** F02, F31, F42, F44

[Master plan](../tasks/plan.md) | [Tasks](../tasks/todo.md) | [Previous: Run 9](RUN_9.md) | [Next: Run 11](RUN_11.md)

## Interface handoff before implementation

Start from the [reviewed interface](INTERFACE_REVIEW.md) and its [browser evidence](evidence/pre-run10/README.md). Keep first-time setup separate from everyday tasks, with a way back to Settings and Diagnostics. Test direct navigation, independent split-pane browsing, imaging step reversal, recovery selection across path and type filters, form state on folder return, keyboard access, mobile layouts, blocked activation and job recovery after reload. Retain the source and destination review and the explicit confirmation for recovery of filtered-out entries. Preserve the existing physical restrictions and all requirements below. This review closes no production gaps.

## Objective and dependencies

Produce actual installable offline candidates, not example Compose files alone. C deployment uses a prepared Linux VM appliance/offline installation bundle and documented isolated controller assignment; D+ uses a supported TrueNAS-native app/package and restricted helper only if proved in Run 9. Keep apps/state on designated SSD storage and archive output on selected authorized RAIDZ2 dataset; never place app state on TrueNAS boot SSD by silently modifying host OS. Setup wizard guides necessary administrator and operator steps. No target-user testing until candidate complete.

## Work breakdown

| Task | Work and likely locations | Dependency / size | Acceptance and planned evidence |
| --- | --- | --- | --- |
| 10.1 | Verify supported TrueNAS 25.10 install/import and virtual machine mechanisms, build pinned offline runtime and deployable C VM image/bundle plus D+ install package for proven helper, with manifests/checksums/license inventory/SBOM, integrity and dependency review, trust and storage prerequisites. deployment/standalone, deployment/c, deployment/dplus, CI. | 9.6 / L | Rebuild, validate, transfer to fresh compatible isolated lab environment; start/install with internet disabled, all required binaries/assets available; no unsafe unsupported host modifications. If deployment platform unavailable, label actual artifact and blocked qualification. |
| 10.2 | Setup wizard for method selection, isolated controller/port preflight, trusted HTTPS certificate setup, account/ACL share grant, app/destination capacity, tools, actual CPU/RAM ceilings and safe sample job; beginner instructions with explicit manual administrator actions. | 10.1, 7.1 / L | Walk through clean install and safe blocked states; absent tool, wrong controller, denied share, missing trust and insufficient capacity diagnosed. A sample is never treated as proof of hardware protection. |
| 10.3 | Diagnostics and health checks for real provider/helper, device ownership, port/RO gates, native worker/queue, both storage roles, actual limits and disk/share availability; redacted export and actionable remediation in diagnostics.py/UI. | 10.1, 10.2 / M | Fault-inject lost helper/controller/share, wrong tool/version and resource cap; unrelated saved-image work available as appropriate; no secrets, private paths or identifiers exported. |
| 10.4 | Backup/restore and upgrades: state/settings/registry/queue/history/maps/reports/reference manifest, associated archive transfer/validation or deliberate retained dataset references, protected credentials re-provisioned separately, migration schema and rollback. Never overwrite/delete originals. maintenance.py and deployment scripts. | 10.1, 8.2 / L | Clean install restore, prior runtime upgrade, interrupted migration, missing maps/images, mismatched digest, permission recheck and no auto-resume before approval. Test actual archive copy/reference reconciliation across lab instances, not metadata alone. |
| 10.5 | Stopped C↔D+ installation migration and rollback: stop intake, checkpoint/release all devices, back up state, shut down old service, prove exclusive ownership, validate new method, recover on failure. No live toggle or simultaneous ownership. | 9.2, 10.1, 10.4 / L | Offline clean migration both ways and injected failure, verify map associations/permissions/history, no two owners. If D+ unproved, method migration remains blocked and no dual-mode claim. |
| 10.6 | Full integrated candidate audit and release packaging, version/tag and version-specific installation manual, screenshots of all screens, end-to-end isolated rehearsal and target qualification kit for Run 11. | 10.1–10.5 / M | All executable offline dependencies, actual install/upgrade/uninstall retention behavior, exact artifact tested; clean start without internet, regression tests across all 44, known limits listed, no original data. |

## Test matrix and exit gate

- F02/F31/F42/F44: complete wizard, supported offline actual install candidates, diagnostics, fresh upgrade/restore and cross-install state/archive integrity, stopped migration both ways where available.
- F01/F03/F30/F43: offline assets and local TLS, scoped account, fail closed, retention, no disk data destroyed by uninstall/rollback. Protect originals, output and maps; independent backup/snapshot are not interchangeable.
- H10/H11/H12 rehearsal: clean installs in developer environment, offline restart, browser reconnect, restoration and rollback. Document target-only checks with precise prerequisites.
- Run general packaged tests, actual browser screenshots across desktop/mobile, fixture and controlled native workflows. Produce installer hashes, dependencies/license/SBOM, test bundle and versioned beginner guide. No automatic source access on installation.

Checkpoints after 10.2 and 10.4. Execute [common contract](../tasks/plan.md#mandatory-execution-contract-for-every-run). Only call software-complete if all 29 gaps plus original 15 S integration tests meet software acceptance; otherwise report blockers. This is the intended point to prepare Xel's test kit, not to expose irreplaceable media. No hardware qualification claim.

## Incoming handoff

Incoming 0.9.0 development candidate, [Run 9 task audit](RUN_9.md), [architecture](RUN_9_ARCHITECTURE.md), [exact evidence](evidence/run9/README.md). C remains metadata-only and D+ unavailable; neither has production raw-source authority. No hardware testing yet. The safe prototype and large saved-image reader must not be confused with live USB activation. Original requirements and ownership remain unchanged.

### Revised sequence and blocking acceptance criteria

1. **10.0 (L, before physical installer enablement):** Carry Run 9.0/9.1/9.2, F06/F07/F32/F33/F36. Build a separate least-privilege C source authority in the VM with explicit controller ownership, independently approved port ancestry, internal/boot/app/pool disk exclusion, no automount before kernel RO, typed lease, peer verification, bounded read IPC or controlled seekable reader and termination of every holder. Exercise disposable loop/device identity, duplicate holder, process death, grant loss, reboot and old path substitution. Connect authorized live providers to actual ddrescue/read-only parser only when evidence permits. No raw FD access from browser, web service or unrestricted host. D+ supported access decision is still blocked: no privileged TrueNAS host service, wildcard or generic device passthrough. If unavailable, keep F33 and migration incomplete; do not silently reduce the required scope.
2. **10.0a (L, independent saved-image improvement):** Schema 9 adds trusted SHA-256 chunk digests (4 MiB chunks; 128 MiB to 4 TiB design cap) and recovery payload counts. New parser reads verified bounded IPC instead of mutable image FD. Test malformed/mutated nonadjacent chunks, CIFS revoke/loss, time/size/resource bounds, larger/multi-partition and multiple filesystem fixtures, immutable snapshot/hold where actual ZFS permits. Generic PhotoRec remains fixed-fixture-only; isolate its input, output and native worker before admitting general carving. Never weaken the existing sealed path or treat image hash as coverage.
3. **10.1/10.2 (L/L):** Produce a self-contained offline C development appliance/bundle with pinned runtime, actual compatible VM setup, certificates/trust, source authority disabled on unqualified hardware and scoped NAS account. Document both SSD state and RAIDZ2 destinations without boot-pool modification. D+ config is validation-only until safe mechanism established. Integrate resource envelope review/apply while stopped, restart/read back CPU and RAM, reject over-budget requests, hold/drain queue cleanly; do not give web app cgroup or Docker socket. Explicit pending state and no native imaging I/O throttler claim. Walk through failure states for actual target permissions and source gates.
4. **10.3 (M):** Diagnostics distinguish independent authority service, actual device ownership and guest automount, native channel, manifest eligibility, queue admission, current/requested resource envelope and active child/cgroup counters. Capture real failures and redact all secrets/raw identities. Counter values are not physical USB speed; ETA only when a comparable byte total is known. Show inaccessible/unsupported gates, not a bypass.
5. **10.4 (L):** Versioned backup/restore and migration of schema 8→9 including chunk digest BLOBs, per-image hashes/maps and recovery counts; revalidate root and saved identity independently in clean install, do not trust copied manifests without raw-byte verification. Test actual archive copy/reference reconciliation, missing/corrupt chunks/maps, revoked credentials, low space, interrupted upgrade/rollback, exact original retained and no automatic restart of interrupted jobs. Separate external backup, quotas/ACLs and ZFS snapshots from metadata backup. Preserve user data without cleanup.
6. **10.5 (L):** Rehearse stopped migration on isolated lab installs using backup and ownership lock, with rollback and references/grants. Do not claim real C↔D+ handover unless independent authority and supported D+ actually proven. If either is unqualified, record blocked F31 and maintain separate configs.
7. **10.6 (M):** Rebuild exact standalone runtime including real engines and verified reader, rerun regression, source/lease negative tests, mixed native queue, clean offline install/reload, actual browser screenshots, all 44 pass conditions. Document tested vs untested artifacts and actual tool/license inventory; update Run 11 with explicit blockers and actual C/D+ install status. Full original-media testing remains blocked; developer remediation precedes target acceptance.

Re-evaluate at 10.0, 10.2 and 10.4. The intended Run 11 target validation is not a substitute for missing software. Do not compress unresolved work into a hardware test or present the development OCI as a supported TrueNAS installer.

## Mandatory successor update

Edit [RUN_11.md](RUN_11.md) with exact release candidate commit/tag, artifact locations/hashes, supported setup prerequisites, installation and rollback instructions, complete 44-item software evidence, actual C/D+ status, required disposable drives/isolated test dataset, target-only risks and test parameters. Tailor H01–H12 to verified artifacts; list blocked requirements and owner without skipping any. If software not complete, mark acceptance blocked and propose prerequisite remediation rather than asking Xel to test incomplete or unsafe software. Update master plan/checklist.


## Implementation checkpoint (0.10.0)

The original requirements remain binding. The incoming physical source authority and generic carving blockers were not solved by installation work. No changes to the physical access gate. A C guest installation helper generates restrictive Compose configuration after validating the exact OCI manifest, private state, TLS chain and hostname, and a mounted scoped CIFS share (or a strictly network-disabled no-share lab). It is not a Linux VM appliance or TrueNAS-native installer. The D+ configuration remains disabled. See the [versioned installation guide](INSTALL_0_10.md).

| Work item | Actual code and new test acceptance | Status |
| --- | --- | --- |
| 10.0 / 10.0a | Existing lab protection, native parsing and large saved-image reader unchanged. No production C raw acquisition, general carving or supported D+ helper. | Blocked |
| 10.1 | Digest-derived image ID checks, default pinned base, restrictive guest configuration, package inventory plus CycloneDX component list and actual executable hashes; offline Compose install/check in clean CI. Existing compatible guest and Docker are prerequisites. | Partial |
| 10.2 | Six accessible setup checks (method/protection, HTTPS, SSD state, scoped archive, limits/tools, disposable sample), direct links to relevant screens, backward/forward review, browser regression. Manual administrator steps, no automatic certificate trust or controller setup. | Partial |
| 10.3 | Redacted state capacity, diagnostic tool digest mismatch, destination capacity and current/requested CPU/RAM. Diagnostic hashes are evidence, not runtime execution attestation. | Partial |
| 10.4 | Stopped-service manifest validates actual registered image and canonical map bytes, trusted chunk/full/range digests, copied file bytes against private manifest, and rejects symlinks/missing or mutated bytes. Restored indexing becomes interrupted, review/grants remain blocked. Imported tree and exported reports not included; no automatic rebind of copies or atomic cross-dataset backup. | Partial |
| 10.5 | Existing stopped local mode rehearsal retained. Actual C↔D+ handoff lacks both qualified authorities. | Blocked |
| 10.6 | Version 0.10.0 runtime packaging, standalone CI and browser regression; no production release. | Partial |

**Software counts remain conservative: 16 S, 25 P, 3 M (28 open).** F02, F31, F42, F44 advance within the development scope but do not meet their complete acceptance. Other 40 entries carry forward [Run 9](RUN_9.md) and [requirements register](REQUIREMENTS.md) status, with regression mandatory. No hardware evidence. Run 11 remains gated by developer remediation.


### All 44 status reconciliation

| Status | IDs | Count |
| --- | --- | ---: |
| S (implemented within tested scope, not hardware qualification) | F01 F11 F12 F13 F16 F17 F23 F27 F28 F30 F35 F37 F38 F39 F41 F43 | 16 |
| P (partial) | F02 F03 F04 F05 F07 F08 F09 F10 F14 F15 F18 F19 F20 F21 F22 F24 F25 F26 F29 F31 F34 F36 F40 F42 F44 | 25 |
| M (central production implementation missing) | F06 F32 F33 | 3 |

This reconciles each ID once, including F08, F14 and F17 changes from prior audits. No increase in implemented count based on partial progress. The original software and target pass conditions remain authoritative.


### Final verification and repository audit

[Exact corrected source and all three successful CI jobs](evidence/run10/README.md), [120 regression tests](evidence/run10/regression.txt), [92 browser captures](screenshots/run10/README.md), [offline install check](evidence/run10/guest-install.txt), [verified package manifest](evidence/run10/bundle-manifest.json), [component SBOM](evidence/run10/sbom.cdx.json). The initial browser regression revealed a function-name collision; it was corrected and the full suite was rerun on the corrected source. Visual review of desktop and mobile setup captures shows no clipping. Reconciled all 44 IDs against the original register, kept the source protection gate closed, and revised Run 11 with explicit prerequisite remediation. The tested guest lab uses no NAS mounted archive or real USB; the separate CIFS loopback and block labs cannot substitute for them. The 10.1/10.2/10.3/10.4 checkpoints advance partial requirements only. 10.0/10.0a and 10.5 remain blocked; full 10.6 release gate is not met. No production tag or user test kit is declared.
